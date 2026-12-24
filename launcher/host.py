"""The server's launcher: opens a match for others, shows it live and runs it (server/standalone.py and server/admin.py). The page is web/host.html.  py -m launcher.host
This computer needs a copy of the game once, to build the tables of data/; the game itself is not opened to host."""

import json
import os
import socket
import subprocess
import threading
import time

import paths
from launcher import assets, i18n, install, run_game, window
from launcher.i18n import t
from launcher.window import UserError

LOG, MASTER_LOG = "host.log", "master.log"
ONLY_HERE = "127.0.0.2"  # another address of this same computer: the player's own launcher uses 127.0.0.1
ORDERS = {"warn": ("u", "text"), "expel": ("u", "text"), "ban": ("u",), "team": ("u", "team"), "match_state": (), "extend": ("minutes",)}
TEXTS = dict(title=40, password=120, listen=120, master=200)
NUMBERS = dict(warmup=(0, 60), allies=(0, 5), rivals=(0, 6), level=(1, 3), seats=(1, 12), minutes=(1, 60))
TEAMS = ("share_out", "together")
CLOSED_ONLY = {"title", "password", "listen", "master", "seats", "teams", "warmup", "minutes"}


def addresses():
    """the ones of this computer on the network (and on the VPN, if any)"""
    try:
        return [x for x in socket.gethostbyname_ex(socket.gethostname())[2] if not x.startswith("127.")]
    except OSError:
        return []


def running(process):
    return process is not None and process.poll() is None


class Api:
    changed = staticmethod(lambda: None)

    def __init__(self):
        self.assets = assets.Assets()
        self.link = None  # admin.Client while the server is open
        self.live = {}
        self.process = self.master = None
        self.opening = 0  # seconds left to give up
        self.quiet_until = 0
        self.text, self.error, self.preparing = "", False, False
        self.lock = threading.RLock()
        self.stopping = False
        self._check()
        threading.Thread(target=self._watch, daemon=True).start()

    def _check(self):
        """what this computer still needs"""
        self.missing = install.missing()
        self.certificates = not self.missing and install.certificates_ok()
        self.tables = install.tables_ok()
        if not self.missing and self.tables and install.is_game(paths.game()) and not self.assets.pictures:
            threading.Thread(target=lambda: (self.assets.open(), self.changed()), daemon=True).start()
        if self.ready():
            from server import standalone

            if not os.path.exists(standalone.FILE):
                self._save(title=t("host.default_name"))

    def ready(self):
        return not self.missing and self.certificates and self.tables

    def busy(self):
        return bool(self.link or self.opening or self.preparing or running(self.master))

    def say(self, text, error=False):
        self.text, self.error = text, error
        self.changed()

    def state(self):
        r = dict(
            language=i18n.language(),
            ready=self.ready(),
            missing=self.missing,
            tables=self.tables,
            preparing=self.preparing,
            open=self.link is not None,
            opening=bool(self.opening),
            text=self.text,
            error=self.error,
            live=self.live,
            pictures=bool(self.assets.pictures),
            addresses=addresses(),
            only_here=ONLY_HERE,
            master=running(self.master),
        )
        if r["ready"]:
            from launcher import catalogue
            from server import admin, standalone

            settings = standalone.fetch()
            settings["rotation"] = admin.rotation(settings["rotation"])
            r |= dict(settings=settings, bans=admin.bans(), modes=catalogue.play_modes(), maps=catalogue.maps())
        return r

    # --- prepare this computer
    def do_prepare(self, d):
        def tell(text, error=False):
            self.say(text, error)

        def run():
            try:
                install.install_components(tell)
                tell(t("install.certificates"))
                install.make_certificates()
                if not self.tables:
                    raise install.Failure("host.needs_game")
                tell("")
            except Exception as e:
                tell(str(e) or repr(e), True)
            finally:
                self.preparing = False
                self._check()
                self.changed()

        with self.lock:
            if self.preparing:
                return
            self.preparing = True
        threading.Thread(target=run, daemon=True).start()

    # --- settings
    def _save(self, **values):
        from server import standalone

        with self.lock:
            settings = standalone.fetch() | values
            paths.save_json(standalone.FILE, settings, indent=1)
        self.changed()
        return settings

    def _clean(self, k, v):
        from server import admin, modes

        if k in TEXTS:
            return "".join(c for c in str(v) if c.isprintable()).strip()[: TEXTS[k]] or (t("host.default_name") if k == "title" else "")
        if k == "rotation":
            return admin.rotation(v)
        options = {"teams": TEAMS, "mode": modes.MODES, "arena": modes.MAPS}.get(k)
        least, most = NUMBERS.get(k, (0, -1))
        if options and v in options or k == "minutes" and v is None or isinstance(v, int) and not isinstance(v, bool) and least <= v <= most:
            return v
        raise UserError("error.range")

    def do_settings(self, d):
        from server import standalone

        new = {k: self._clean(k, v) for k, v in d.items()}
        if {"mode", "arena"} & set(new):  # not every mode is played on every map
            from server import modes

            both = standalone.fetch() | new
            new |= dict(mode=both["mode"], arena=modes.closest(both["mode"], both["arena"]))
        if self.link:  # what can be changed live; the rest, with the server closed
            if CLOSED_ONLY & set(new):
                raise UserError("host.close_first")
            after = standalone.fetch() | new
            if {"allies", "rivals", "level"} & set(new):
                self._ask("adjust", allies=after["allies"], rivals=after["rivals"], level=after["level"])
            if {"mode", "arena"} & set(new):
                self._ask("mode", mode=after["mode"], arena=after["arena"])
            if "rotation" in new:
                self._ask("rotate", rows=new["rotation"])
        self._save(**new)

    # --- open, close and run
    def do_open(self, d):
        with self.lock:
            if self.link or self.opening:
                return
            if not self.ready():
                raise UserError("host.not_ready")
            if running(self.process) and self.quiet_until:
                try:
                    self.process.wait(6)  # the previous one, still releasing the ports
                except subprocess.TimeoutExpired:
                    raise UserError("host.still_closing")
            self.quiet_until, self.opening = 0, 20
            self.process = run_game.module("server.standalone", log=LOG)
        self.say("")

    def do_close(self, d):
        with self.lock:  # without letting go: otherwise _watch takes it for a crash
            if not self.link:
                return
            self.quiet_until = time.time() + 6
            self._ask("close")
            self._drop()
        self.say("")

    def _drop(self):
        with self.lock:
            if self.link:
                self.link.close()
            self.link, self.live = None, {}

    def _ask(self, order, **d):
        with self.lock:
            if not self.link:
                raise UserError("host.closed")
            try:
                r = self.link(order, **d)
            except (OSError, ValueError):
                self._drop()
                self.say(t("host.has_closed"), True)
                raise UserError("host.has_closed")
        if "error" in r:
            key = "admin." + r["error"]
            raise UserError(key if t(key) != key else "error.internal", what=r["error"])
        return r

    def do_order(self, d):
        order = d.get("order")
        if order not in ORDERS:
            raise UserError("error.unknown_request")
        self._ask(order, **{k: d[k] for k in ORDERS[order] if d.get(k) is not None})
        self._read()
        self.changed()

    def do_pardon(self, d):
        from server import admin

        bans = admin.bans()
        bans.pop(d.get("ip"), None)
        admin.save_bans(bans)
        self.changed()

    def _read(self):
        self.live = {k: v for k, v in self._ask("status").items() if k not in ("ok", "bans")}

    def _why(self):
        """the last thing the server said before it stopped"""
        try:
            with open(paths.state(LOG), encoding="utf-8", errors="replace") as f:
                last = [line for line in f.read().split("\n") if line.strip()][-1]
        except (OSError, IndexError):
            return "state/" + LOG
        return t("host.address_in_use") if "10048" in last else last[:200]

    def _look(self):
        from server import admin

        if self.link:
            before = json.dumps(self.live)
            self._read()
            if json.dumps(self.live) != before:
                self.changed()
            return
        if time.time() < self.quiet_until:
            return
        try:
            link = admin.Client()  # also a server that was already open
        except (OSError, ValueError):
            if self.opening:
                self.opening -= 1
                if not running(self.process) or not self.opening:
                    self.opening = 0
                    self.say(t("host.could_not_open", why=self._why()), True)
            return
        self.link, self.opening = link, 0
        self.say("")
        self._read()
        self.changed()

    def _watch(self):
        """once per second"""
        while not self.stopping:
            if self.ready():
                try:
                    self._look()
                except UserError:
                    pass
                except Exception as e:
                    print("watching:", repr(e), flush=True)
            time.sleep(1)

    def shutdown(self):
        """Stop host and master workers when the unified launcher closes."""
        self.stopping = True
        try:
            if self.link:
                try:
                    self._ask("close")
                except Exception:
                    pass
                self._drop()
            if running(self.master):
                self.master.terminate()
                try:
                    self.master.wait(5)
                except subprocess.TimeoutExpired:
                    self.master.kill()
            if running(self.process):
                run_game.stop(self.process)
        finally:
            self._drop()

    # --- master server on this computer
    def do_master(self, d):
        if running(self.master):
            self.master.terminate()
            self.master.wait(5)
            self.master = None
            return self.changed()
        ip = d.get("listen") or "127.0.0.1"
        if ip not in ["127.0.0.1", *addresses()]:
            raise UserError("host.not_my_address")
        self.master = run_game.module("server.master", ip, log=MASTER_LOG)
        time.sleep(1)
        if not running(self.master):
            self.master = None
            raise UserError("host.master_port")
        if self.link:
            self.changed()
        else:
            self._save(master=ip)

    def file(self, route, query):
        return self.assets.serve(route, query)


if __name__ == "__main__":
    window.Window("host", Api(), 1440, 900).open()
