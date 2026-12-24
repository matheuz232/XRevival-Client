"""The player's launcher: prepares the game, picks faction, loadout, weapons, skins and match, and opens the game. The page is web/player.html.  py -m launcher.player
FR_WINDOW_TEST=1 opens no window: it prints the address."""

import atexit
import functools
import json
import os
import random
import re
import socket
import threading
import time
from concurrent import futures

import paths
from launcher import assets, i18n, install, profile as player_profile, session, update, window
from launcher.i18n import t
from launcher.window import UserError

WELCOME_FILE = paths.state("xrevival.json")


def welcome_pending():
    value = paths.load_json(WELCOME_FILE, {})
    return not (isinstance(value, dict) and value.get("welcome_seen") is True)


def mark_welcome_seen():
    value = paths.load_json(WELCOME_FILE, {})
    if not isinstance(value, dict):
        value = {}
    if value.get("welcome_seen") is not True:
        paths.save_json(WELCOME_FILE, value | {"welcome_seen": True})


THUMBNAILS = os.path.join(paths.ASSETS, "thumbnails")
THUMBNAIL_LIMIT = 1 << 20
LIMITS = dict(warmup=(0, 60), rivals=(0, 6), allies=(0, 5), level=(1, 3))


def whole(value, least, most):
    if not isinstance(value, int) or isinstance(value, bool) or not least <= value <= most:
        raise UserError("error.range")
    return value


def plain(value, most):
    return "".join(c for c in str(value) if c.isprintable()).strip()[:most]


SETTINGS_EXPORT_FORMAT = "xrevival-player-settings"
SETTINGS_EXPORT_VERSION = 1
SETTINGS_EXPORT_LIMIT = 256 * 1024


def export_settings(path):
    """Export only portable Player preferences, never runtime secrets or game files."""
    paths.save_json(
        path,
        {
            "format": SETTINGS_EXPORT_FORMAT,
            "version": SETTINGS_EXPORT_VERSION,
            "settings": session.settings(),
        },
        indent=2,
    )


def import_settings(path):
    """Read a bounded, versioned settings file and normalize it before applying."""
    try:
        with open(path, "rb") as stream:
            content = stream.read(SETTINGS_EXPORT_LIMIT + 1)
    except OSError as error:
        raise UserError("settings.file_error", why=str(error))
    if len(content) > SETTINGS_EXPORT_LIMIT:
        raise UserError("settings.too_large")
    try:
        package = json.loads(content.decode("utf-8-sig"))
    except (UnicodeError, ValueError):
        raise UserError("settings.invalid")
    if (
        not isinstance(package, dict)
        or package.get("format") != SETTINGS_EXPORT_FORMAT
        or package.get("version") != SETTINGS_EXPORT_VERSION
        or not isinstance(package.get("settings"), dict)
    ):
        raise UserError("settings.invalid")
    return session.normalize_settings(package["settings"])


def thumbnail(key):
    return os.path.join(THUMBNAILS, key + ".webp") if re.fullmatch(r"[A-Za-z0-9_]{1,80}", key) else None


@functools.lru_cache(4)
def _catalogue(language, pictures):
    from launcher import catalogue

    return catalogue.everything(pictures.__contains__ if pictures else lambda name: False)


class Api:
    changed = restart = staticmethod(lambda: None)

    def __init__(self):
        from launcher.host import Api as HostApi

        player_profile.ensure()
        self.assets = assets.Assets()
        self.session = session.Session(lambda: self.changed())
        self.host_api = HostApi()
        self.host_api.changed = lambda: self.changed()
        atexit.register(self.host_api.shutdown)
        self.task = dict(busy=False, text="", error=False)
        self._steps = None
        self.leaving = ""  # what the page says while another process takes over
        self.lock = threading.RLock()
        self._read_game()
        self.version, self.newer = (update.installed() or {}).get("version"), None
        self._look_for_update()

    def busy(self):
        return self.session.process is not None or self.task["busy"]

    # --- installation
    def steps(self, again=False):
        if again or self._steps is None or self._steps[0] != i18n.language():
            self._steps = i18n.language(), install.steps()
        return self._steps[1]

    def ready(self):
        return install.ready(self.steps())

    def _read_game(self):
        def read():
            self.assets.open()
            self.changed()

        if self.ready():
            threading.Thread(target=read, daemon=True).start()

    def do_folder(self, d):
        folder = d.get("folder") or window.ask_folder(t("install.choose_title"), paths.game() if os.path.isdir(paths.game()) else paths.ROOT)
        if not folder:
            return
        game = install.search(folder)
        if not game:
            raise UserError("install.wrong_folder")
        paths.set_game(game)
        self.assets.close()
        self.steps(True)
        self._read_game()
        self.changed()

    def do_search(self, d):
        game = install.locate()
        if not game:
            raise UserError("install.not_found")
        self.do_folder(dict(folder=game))

    def _start(self, work):
        """work(tell) in the background, one at a time"""
        with self.lock:
            if self.busy() or self.host_api.busy():
                raise UserError("install.wait")
            self.task.update(busy=True, text="", error=False)

        def tell(text, error=False):
            self.task.update(text=text, error=error)
            self.steps(True)
            self.changed()

        def run():
            try:
                work(tell)
            except Exception as e:
                tell(str(e) or repr(e), True)
            finally:
                self.task["busy"] = False
                self.steps(True)
                if self.ready() and not os.path.exists(assets.LIST):
                    self._want_pictures(False)  # they were left half done
                self._read_game()
                self.changed()

        threading.Thread(target=run, daemon=True).start()

    def do_install(self, d):
        def work(tell):
            self.assets.close()
            install.install(paths.game(), tell, session.settings()["pictures"])

        self._start(work)

    def _want_pictures(self, on):
        s = session.settings()
        if s["pictures"] != on:
            session.save(s | dict(pictures=on))

    def do_pictures(self, d):
        """takes them out of the game, or erases them. Before installing, only the choice is kept"""
        on = bool(d.get("on"))

        def work(tell):
            self._want_pictures(on)
            self.assets.close()
            if on:
                install.build_tables(paths.game(), tell, True)
            else:
                install.remove_pictures()
            tell("")

        if self.ready():
            if self.session.process:
                raise UserError("install.game_open")
            return self._start(work)
        self._want_pictures(on)
        self.changed()

    def do_restore(self, d):
        self._start(lambda tell: tell(t("install.restored", n=install.restore(paths.game()))))

    # --- new versions
    def _look_for_update(self):
        def look():
            try:
                self.newer = update.look()
            except Exception:
                return  # without internet there is nothing to say
            self.changed()

        if self.version and session.settings()["updates"]:
            threading.Thread(target=look, daemon=True).start()

    def do_update(self, d):
        newer = self.newer
        if not newer:
            raise UserError("update.no_answer")
        if self.session.process:
            raise UserError("update.close_game")
        if self.host_api.busy() or session.server_open():
            raise UserError("update.close_server")

        def work(tell):
            tell(t("update.downloading", version=newer["version"]))
            files = update.download(newer)
            tell(t("update.placing"))
            update.place(files)
            self.leaving = t("update.restarting")
            tell(self.leaving)
            time.sleep(0.5)  # for the page to say so
            self.restart()

        self._start(work)

    def do_export_settings(self, d):
        path = window.ask_file(t("settings.export_title"), paths.ROOT, save=True)
        if not path:
            return {}
        try:
            export_settings(path)
        except OSError as error:
            raise UserError("settings.file_error", why=str(error))
        return {}

    def do_import_settings(self, d):
        if self.busy() or self.host_api.busy():
            raise UserError("settings.busy")
        path = window.ask_file(t("settings.import_title"), paths.ROOT)
        if not path:
            return {}
        previous = session.settings()
        session.save(import_settings(path))
        player_profile.rename(session.settings()["name"])
        if previous["updates"] != session.settings()["updates"]:
            self.newer = None
            self._look_for_update()
        self.changed()
        return {}

    # --- first-run welcome
    def do_dismiss_welcome(self, d):
        mark_welcome_seen()
        self.changed()
        return {}

    # --- unified hosting API
    def do_host_prepare(self, d):
        return self.host_api.do_prepare(d)

    def do_host_settings(self, d):
        return self.host_api.do_settings(d)

    def do_host_open(self, d):
        return self.host_api.do_open(d)

    def do_host_close(self, d):
        return self.host_api.do_close(d)

    def do_host_order(self, d):
        return self.host_api.do_order(d)

    def do_host_pardon(self, d):
        return self.host_api.do_pardon(d)

    def do_host_master(self, d):
        return self.host_api.do_master(d)

    def shutdown(self):
        self.host_api.shutdown()

    # --- state
    def do_catalogue(self, d):
        if not self.ready() or not self.assets.tried.is_set():
            return dict(missing=True)
        return _catalogue(i18n.language(), self.assets.pictures)

    def do_avatars(self, d):
        if not self.assets.pictures:
            raise UserError("error.no_pictures")
        people = [p["picture"] for f in _catalogue(i18n.language(), self.assets.pictures)["factions"] for p in f["people"]]
        badges = sorted(filter(assets.badge, self.assets.pictures))
        return dict(pictures=people + badges)

    def state(self):
        r = dict(
            language=i18n.language(),
            steps=self.steps(),
            ready=self.ready(),
            task=self.task,
            match=self.session.state(),
            settings=session.settings(),
            looked=self.assets.tried.is_set(),
            pictures=bool(self.assets.pictures),
            problem=self.assets.problem,
            version=self.version,
            leaving=self.leaving,
            newer=self.newer and {k: self.newer[k] for k in ("version", "notes")},
            welcome_pending=welcome_pending(),
            profile=player_profile.summary(),
        )
        try:
            r["host"] = self.host_api.state()
        except Exception as error:
            r["host"] = {
                "language": i18n.language(),
                "ready": False,
                "missing": [],
                "tables": False,
                "preparing": False,
                "open": False,
                "opening": False,
                "text": f"Host status unavailable: {type(error).__name__}: {error}",
                "error": True,
                "live": {},
                "pictures": False,
                "addresses": [],
                "only_here": "127.0.0.2",
                "master": False,
            }
        if r["ready"]:
            from launcher import catalogue
            from server import attachments, modes

            choice = attachments.selection()
            faction = choice.get("faction", 2)
            r["mode"], r["map"] = modes.chosen()
            r["loadouts"] = catalogue.carried_loadouts()
            r["choice"] = dict(
                faction=faction if faction in catalogue.FACTIONS else 2,
                **{k: choice.get(k) or 0 for k in ("character", "ability", "loadout")},
                **{k: choice.get(k) or {} for k in ("outfits", "skins")},
            )
        return r

    # --- choices
    def _choose(self, change):
        from server import attachments

        with self.lock:
            choice = attachments.selection()
            change(choice)
            attachments.store(choice)
        self.changed()

    def do_choose(self, d):
        """faction, character, ability or loadout"""
        from launcher import catalogue
        from server import loadouts, tables

        def change(choice):
            if "faction" in d:
                if d["faction"] not in catalogue.FACTIONS:
                    raise UserError("error.faction")
                if choice.get("faction") != d["faction"]:
                    choice.update(faction=d["faction"], character=0, ability=0)
            if "character" in d:
                people = tables.load("factions")[str(choice.get("faction", 2))]["characters"]
                choice["character"] = whole(d["character"], 0, len(people) - 1)
            if "ability" in d:
                choice["ability"] = whole(d["ability"], 0, 2)
            if "loadout" in d:
                n = whole(d["loadout"], 0, loadouts.BASE + loadouts.N - 1)
                if len(tables.load("loadouts")) <= n < loadouts.BASE:
                    raise UserError("error.range")
                choice["loadout"] = n

        self._choose(change)

    def _wear(self, kind, key, uid):
        def change(choice):
            worn = choice.setdefault(kind, {})
            worn.pop(key, None)
            if uid:
                worn[key] = uid

        self._choose(change)

    def do_skin(self, d):
        from server import cosmetics

        weapon, uid = d.get("weapon"), d.get("skin")
        if uid and cosmetics.SKINS.get(uid, {}).get("weapon") != weapon:
            raise UserError("error.skin")
        self._wear("skins", weapon, uid)

    def do_outfit(self, d):
        from server import cosmetics

        faction, character, uid = d.get("faction"), d.get("character"), d.get("outfit")
        if uid and (uid not in cosmetics.OUTFITS or cosmetics.OUTFITS[uid]["character"] != cosmetics.person(faction, character)):
            raise UserError("error.outfit")
        self._wear("outfits", f"{faction}/{character}", uid)

    def do_attachment(self, d):
        from server import attachments

        n, weapon, kind, uid = d.get("loadout"), d.get("weapon"), d.get("kind"), d.get("attachment")
        if weapon not in attachments.weapons_of(n) or kind not in attachments.SLOTS or uid and uid not in [m for m, *_ in attachments.fits(weapon, kind)]:
            raise UserError("error.attachment")
        with self.lock:
            attachments.pick(weapon, n, kind, uid)
        self.changed()

    def do_official(self, d):
        """the weapon goes back to the attachments of its official loadout"""
        from server import attachments

        with self.lock:
            attachments.forget(d.get("weapon"))
        self.changed()

    def do_swap(self, d):
        """weapon (cell 0 or 1) or grenade (2) of one of the player's own loadouts"""
        from launcher import catalogue
        from server import loadouts

        n, cell, uid = d.get("loadout"), d.get("cell"), d.get("uid")
        fits = {0: loadouts.CARRIED - loadouts.CARRIED_PISTOLS, 1: loadouts.CARRIED_PISTOLS, 2: catalogue.grenades()}
        if not isinstance(n, int) or not loadouts.BASE <= n < loadouts.BASE + loadouts.N or uid not in fits.get(cell, ()):
            raise UserError("error.swap")
        with self.lock:
            loadouts.change(n - loadouts.BASE, cell, uid)
        self.changed()

    def do_settings(self, d):
        from launcher import catalogue

        s = session.settings()
        for k, v in d.items():
            if k in LIMITS:
                s[k] = whole(v, *LIMITS[k])
            elif k == "minutes":
                s[k] = whole(v, 1, 60) if v else None
            elif k == "rival_faction":
                s[k] = v if v in catalogue.FACTIONS else -1
            elif k == "updates":
                s[k] = bool(v)
            elif k in ("name", "server", "master", "avatar"):
                s[k] = plain(v, 20 if k == "name" else 200) or session.DEFAULTS[k]
        session.save(s)
        player_profile.rename(s["name"])
        if "updates" in d:
            self.newer = None
            self._look_for_update()
        self.changed()

    # --- match
    def do_map(self, d):
        from server import modes

        mode, arena = modes.chosen()
        mode, arena = d.get("mode", mode), d.get("map", arena)
        if mode not in modes.MODES or arena not in modes.MAPS or "map" in d and not modes.fits(mode, arena):
            raise UserError("error.map")
        modes.store(mode, modes.closest(mode, arena))
        self.changed()

    def do_random_map(self, d):
        """Choose a random map compatible with the selected local game mode."""
        from server import modes

        mode, current = modes.chosen()
        candidates = [arena for arena in modes.MAPS if modes.fits(mode, arena)]
        if not candidates:
            raise UserError("error.map")
        alternatives = [arena for arena in candidates if arena != current]
        selected = random.choice(alternatives or candidates)
        self.do_map({"mode": mode, "map": selected})
        return {"mode": mode, "map": selected}

    def do_play(self, d):
        from server import modes

        if self.task["busy"]:
            raise UserError("install.wait")
        if self.session.process:
            if session.far(session.settings()["server"]):
                raise UserError("play.their_server")
            if not self.session.inside:
                raise UserError("play.wait_inside")
            return self.session.change_map(*modes.chosen())
        if not self.ready():
            raise UserError("play.not_installed")
        problem = self.session.play(str(d.get("password") or ""))
        if problem:
            return dict(error=problem)

    def do_stop(self, d):
        threading.Thread(target=self.session.stop, daemon=True).start()

    def do_servers(self, d):
        """the ones announced by a master server, with their delay"""
        from server import master

        address = plain(d.get("master") or "", 200)
        self.do_settings(dict(master=address))
        if not address:
            raise UserError("servers.no_master")
        try:
            listed = master.search(address)
        except (OSError, ValueError):
            raise UserError("servers.master_silent")

        def delay(ip):
            start = time.time()
            try:
                socket.create_connection((ip, master.SERVER_PORT), 2).close()
                return round(1000 * (time.time() - start))
            except OSError:
                return None

        with futures.ThreadPoolExecutor(16) as pool:
            delays = list(pool.map(delay, [x["address"] for x in listed]))
        rows = [x | dict(ms=ms) for x, ms in zip(listed, delays) if ms is not None and x["version"] == master.VERSION]
        return dict(servers=rows, left_out=len(listed) - len(rows))

    # --- pictures
    def do_weapon(self, d):
        from server import tables

        if d.get("weapon") not in tables.load("weapons"):
            raise UserError("error.weapon")
        fitted = [x for x in d.get("attachments") or [] if isinstance(x, str)][:9]
        try:
            return self.assets.weapon(d["weapon"], fitted, d.get("skin"))
        except OSError as e:
            return dict(error=str(e))

    def file(self, route, query):
        if route.startswith("/thumbnail/"):
            return thumbnail(route.removeprefix("/thumbnail/").removesuffix(".webp"))
        return self.assets.serve(route, query)

    def do_thumbnail(self, picture, key=""):
        """small picture of a weapon, drawn by the page itself"""
        f = thumbnail(key)
        if not f or picture[:4] != b"RIFF" or len(picture) > THUMBNAIL_LIMIT:
            raise UserError("error.range")
        if not self.assets.pictures:
            return  # they were erased while the page was drawing it
        os.makedirs(THUMBNAILS, exist_ok=True)
        with open(f + ".tmp", "wb") as h:
            h.write(picture)
        os.replace(f + ".tmp", f)


if __name__ == "__main__":
    api = Api()
    try:
        window.Window("player", api).open()
    finally:
        api.shutdown()
