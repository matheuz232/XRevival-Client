"""Follows a match from the launcher: local server and game (run_game.py), progress, another try if the graphics driver fails, and closing. Without a window."""

import os
import re
import secrets
import socket
import subprocess
import threading
import time

import paths
from launcher import run_game
from launcher.i18n import t

SETTINGS_FILE = paths.state("launcher.json")
RUN_LOG, HELPER_LOG, SERVER_LOG = paths.state("run_game.log"), paths.state("helper.log"), paths.state("server.log")
HIDDEN = 0x08000000
MATCH_PORTS = (11010, 11020)
CONTROL_PORT = 11030  # of server/admin.py
# Web listeners bind OS-assigned loopback ports; unrelated desktop software may own 8080.
PORTS = (11000, 11001, 11002, *MATCH_PORTS)
RETRIES = 5
# what appears in the logs as the game moves on: (mark, text, percent)
STEPS = (
    ("kind=push_message", "progress.connecting", 25),
    ("kind=profile_client", "progress.login", 45),
    ("[SERVER_LIST] ->", "progress.finding", 55),
    ("LOADING", "progress.loading", 70),
    ("INSIDE", "progress.inside", 100),
)
DEFAULTS = dict(
    warmup=20,
    minutes=None,
    rivals=4,
    allies=3,
    level=2,
    rival_faction=-1,
    name="Player",
    server="",
    servers=[],
    master="",
    avatar="",
    updates=True,
    pictures=False,
)


def _clean_text(value, limit, fallback):
    if not isinstance(value, str):
        return fallback
    cleaned = "".join(char for char in value if char.isprintable()).strip()[:limit]
    return cleaned or fallback


def normalize_settings(value):
    """Return a complete, type-safe settings object without trusting disk or API input."""
    source = value if isinstance(value, dict) else {}
    result = DEFAULTS.copy()
    result["servers"] = []

    for key, (least, most) in {
        "warmup": (0, 60),
        "rivals": (0, 6),
        "allies": (0, 5),
        "level": (1, 3),
    }.items():
        candidate = source.get(key)
        if isinstance(candidate, int) and not isinstance(candidate, bool) and least <= candidate <= most:
            result[key] = candidate

    minutes = source.get("minutes")
    if minutes is None or isinstance(minutes, int) and not isinstance(minutes, bool) and 1 <= minutes <= 60:
        result["minutes"] = minutes

    faction = source.get("rival_faction")
    if isinstance(faction, int) and not isinstance(faction, bool) and faction >= -1:
        result["rival_faction"] = faction

    result["name"] = _clean_text(source.get("name"), 20, DEFAULTS["name"])
    for key in ("server", "master", "avatar"):
        result[key] = _clean_text(source.get(key), 200, DEFAULTS[key])

    servers = source.get("servers")
    if isinstance(servers, list):
        result["servers"] = list(
            dict.fromkeys(
                cleaned
                for item in servers
                if (cleaned := _clean_text(item, 200, "")) and cleaned
            )
        )[:10]

    for key in ("updates", "pictures"):
        if isinstance(source.get(key), bool):
            result[key] = source[key]
    return result


def settings():
    return normalize_settings(paths.load_json(SETTINGS_FILE, {}))


def save(value):
    paths.save_json(SETTINGS_FILE, normalize_settings(value))


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def chosen_map():
    from server import modes

    return modes.chosen()[1]


def far(server):
    """whether that address is another computer"""
    return server.strip().lower() not in ("", "127.0.0.1", "localhost")


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.15)
        return s.connect_ex(("127.0.0.1", port)) == 0


def server_open():
    """a match server on this computer, whatever address it listens on"""
    return any(map(listening, (*MATCH_PORTS, CONTROL_PORT)))


def busy_ports(server_is_far):
    """the ones another program is using. When the match is somewhere else its two ports are not needed here"""
    return [port for port in PORTS if not (server_is_far and port in MATCH_PORTS) and listening(port)]


def driver_failed():
    """Windows noted in the last 90 s that the graphics driver restarted"""
    query = "*[System[(EventID=4101 or EventID=153) and Provider[@Name='Display' or @Name='nvlddmkm'] and TimeCreated[timediff(@SystemTime)<=90000]]]"
    r = subprocess.run(["wevtutil", "qe", "System", "/c:1", "/f:text", "/q:" + query], capture_output=True, text=True, errors="replace", creationflags=HIDDEN)
    return bool(r.stdout.strip())


def heavy_programs(least=1 << 30):
    """[(name, GB)] of the other programs that use a lot of graphics memory: when it fills up the game stutters"""
    script = (
        r"$s=(Get-Counter '\GPU Process Memory(*)\Dedicated Usage').CounterSamples|?{$_.CookedValue -gt LEAST};"
        r"foreach($x in $s){$i=[int][regex]::Match($x.InstanceName,'pid_(\d+)').Groups[1].Value;"
        r"'{0}|{1}' -f (Get-Process -Id $i).Name,[int64]$x.CookedValue}"
    ).replace("LEAST", str(least))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, errors="replace", creationflags=HIDDEN, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    game = os.path.splitext(os.path.basename(paths.program() or ""))[0].lower()
    rows = [line.rsplit("|", 1) for line in r.stdout.split("\n") if "|" in line]
    found = [(name, round(int(size) / (1 << 30), 1)) for name, size in rows if name.lower() not in (game, "dwm", "csrss")]
    return sorted(found, key=lambda x: -x[1])


class Session:
    """changed() tells the window that there is something new"""

    def __init__(self, changed=lambda: None):
        self.changed = changed
        self.process = None  # run_game.py while there is a match
        self.failures = 0
        self.password = ""
        self.map = None  # the one the game was opened with, when the match is on this computer
        self.heavy = []
        self.lock = threading.RLock()
        self._reset()
        self.say("", 0)
        self._look_for_heavy()

    def _reset(self):
        self.game = None  # its process number
        self.inside = self.lost = self.closing = self.reopening = False
        self.read_so_far, self.log = 0, ""

    def say(self, text, percent=None, error=False):
        self.text, self.error = text, error
        self.percent = self.percent if percent is None else percent
        self.changed()

    def _look_for_heavy(self):
        def look():
            self.heavy = heavy_programs()
            self.changed()

        threading.Thread(target=look, daemon=True).start()

    def state(self):
        phase = "inside" if self.inside else "entering" if self.process else "stopped"
        return dict(phase=phase, text=self.text, percent=self.percent, error=self.error, heavy=self.heavy, map=self.map)

    def _environment(self, s, address):
        env = {k: v for k, v in os.environ.items() if k not in ("FR_MODE", "FR_MAP", "FR_MINUTES")}
        env |= dict(FR_NAME=s["name"], FR_SERVER=address, FR_TICKET=secrets.token_hex(7), FR_SERVER_PASSWORD=self.password)
        env |= dict(FR_PREPARES=str(s["warmup"]), FR_RIVALS=str(s["rivals"]), FR_ALLIES=str(s["allies"]))
        env |= dict(FR_RIVAL=str(s["level"]), FR_RIVAL_FACTION=str(s["rival_faction"]))
        if s["minutes"]:
            env["FR_MINUTES"] = str(s["minutes"])
        return env

    def play(self, password=None, again=False):
        """None if it starts; otherwise why not. again = automatic retry"""
        with self.lock:
            if self.process:
                return t("play.already_open")
            if not again:
                self.failures, self.password = 0, password or ""
            if not paths.program():
                return t("play.no_game")
            s = settings()
            server, address = s["server"].strip(), "127.0.0.1"
            busy = busy_ports(far(server))
            if busy:
                return t("play.server_here") if set(busy) <= set(MATCH_PORTS) else t("play.busy_ports", ports=", ".join(map(str, busy)))
            if far(server):
                try:
                    address = socket.gethostbyname(server)
                    socket.create_connection((address, 11020), 3).close()
                except OSError:
                    return t("play.no_answer", server=server)
                s["servers"] = ([server] + [x for x in s["servers"] if x != server])[:10]
                save(s)
            for old in (HELPER_LOG, SERVER_LOG):
                if os.path.exists(old):
                    os.remove(old)
            self._reset()
            self.map = None if far(server) else chosen_map()
            self.process = run_game.module("launcher.run_game", log=os.path.basename(RUN_LOG), env=self._environment(s, address))
        self.say(t("progress.starting"), 5)
        self._look_for_heavy()
        threading.Thread(target=self._follow, daemon=True).start()

    def _follow(self):
        while self.process and self.process.poll() is None:
            time.sleep(1)
            try:
                self._look()
            except Exception as e:
                self.say(t("error.internal", what=repr(e)), error=True)
        was_inside, driver = self.inside, driver_failed()
        self.process, self.inside = None, False
        if self.reopening:  # the match goes on in a map that is only loaded on entering
            for _ in range(20):  # the ports of the server of before
                if not busy_ports(far(settings()["server"])):
                    break
                time.sleep(0.5)
            problem = self.play(again=True)
            return problem and self.say(problem, 0, True)
        if self.closing or was_inside and not driver:
            return self.say("", 0)
        if driver and self.failures < RETRIES:  # some graphics cards do it a few seconds after entering
            self.failures += 1
            self.say(t("play.driver_retry", n=self.failures, most=RETRIES), 3)
            time.sleep(4)
            problem = None if self.process else self.play(again=True)
            return problem and self.say(problem, 0, True)
        self.say(t("play.driver_failed") if driver else t("play.closed_early"), 0, True)

    def _progress(self, log):
        text, percent = "progress.starting", 8
        for mark, key, n in STEPS:
            if mark in log:
                text, percent = key, n
        return t(text), percent

    def _look(self):
        helper = read(HELPER_LOG)
        if not self.game:
            found = re.search(r"game=(\d+)", read(RUN_LOG))
            self.game = int(found[1]) if found else None
        if self.closing:
            return
        if self.game and not self.inside:
            try:
                with open(SERVER_LOG, encoding="utf-8", errors="replace") as f:
                    f.seek(self.read_so_far)
                    self.log += f.read()
                    self.read_so_far = f.tell()
            except OSError:
                pass
            text, percent = self._progress(self.log + helper)
            if percent == 100:
                self.inside, self.log = True, ""
            if (text, percent) != (self.text, self.percent):
                self.say(text, percent)
        if " REFUSED world" in helper:
            self.reopening = True
            threading.Thread(target=self.stop, args=(t("play.reopening"),), daemon=True).start()
        elif " REFUSED " in helper:
            self.error or self.say(refusal(helper), 0, True)
        elif self.inside and " CUT_OFF " in helper and not self.lost:
            self.lost = True
            self.say(t("play.lost"), 0, True)

    def change_map(self, mode, arena):
        """during a match on this computer"""
        from companion.prepare import ask

        ask(f"mode {mode} {arena}", patience=2)
        self.map = arena

    def stop(self, why=None):
        """closes only the game opened by this launcher; run_game.py then closes the server"""
        if not self.process:
            return
        self.closing = True
        self.say(why or t("play.closing"), 0)
        for _ in range(12):  # right after pressing PLAY it is not known yet which one it is
            if self.game or not self.process:
                break
            time.sleep(1)
        if self.game:
            subprocess.run(["taskkill", "/PID", str(self.game), "/T", "/F"], capture_output=True, creationflags=HIDDEN)


def refusal(log):
    """why the server does not let you in, from the log of the helper: "... REFUSED reason | explanation" """
    reason, _, explanation = log.rsplit(" REFUSED ", 1)[1].split("\n")[0].partition("|")
    key, explanation = "refused." + reason.strip(), explanation.strip()
    text = t(key) if t(key) != key else t("refused.other")
    return " ".join(filter(None, (text, explanation and t("refused.reason", why=explanation), t("refused.close_game"))))
