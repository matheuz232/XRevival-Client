"""helper.py GAME_PID [SERVER]: what the match server needs from the player's computer. It closes with the game. Protocol in server/bridge.py.
It sends the position, the orders of the companion scripts and the profile (choice.json, loadouts.json, FR_NAME).
From the server it only accepts what is in SCRIPTS, prepare, the signs, and the data of the profile."""

import ctypes
import json
import math
import os
import struct
import subprocess
import sys
import threading
import time

import paths
from companion.prepare import ORDERS
from companion.signs import INSIDE, NEAR, NOTICE

NAMES_FILE = paths.state("names.json")
SCRIPTS = {"faction": 2, "respawn_button": 1, "team": 1}  # script -> how many whole numbers it takes
HIDDEN = 0x08000000
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def log_line(*x):
    print(time.strftime("%H:%M:%S"), *x, flush=True)


def launch(script, *a, log="helper_scripts.log", mode="a"):
    with open(paths.state(log), mode) as h:
        subprocess.Popen(
            [paths.python_executable(console=True), "-m", "companion." + script, *map(str, a)], cwd=paths.ROOT, stdout=h, stderr=h, creationflags=HIDDEN
        )


class Helper:
    def __init__(self, pid, host, port):
        self.pid, self.host, self.port = pid, host, port
        self.c = None
        self.k = threading.Lock()
        self.seen = [None, None]
        self.playing = False
        self.failures = 0
        self.pause = 0
        self.signs = False

    def send_to(self, **d):
        try:
            with self.k:
                self.c.sendall((json.dumps(d) + "\n").encode())
            return True
        except (OSError, AttributeError):
            return False

    def profiles(self):
        """what changed in choice.json and loadouts.json since last time"""
        from server import attachments, loadouts

        n = [attachments.selection(), loadouts.fetch()]
        d = {k: v for k, v, a in zip(("selection", "loadouts"), n, self.seen) if v and v != a}
        self.seen = [v or a for v, a in zip(n, self.seen)]
        return d

    def enter(self):
        from server import channel

        c, p = channel.connect(self.host, self.port, os.environ.get("FR_SERVER_PASSWORD", ""))
        self.seen = [None, None]
        self.c = c
        self.send_to(hello=1, title=os.environ.get("FR_NAME", "Player"), proof=p, sheet=os.environ.get("FR_TICKET", ""), **self.profiles())
        threading.Thread(target=self.hear, args=(c,), daemon=True).start()
        log_line("connected to", self.host)

    def cut(self, what):
        if self.playing:
            self.playing = False
            log_line("CUT_OFF", what)

    def hear(self, c):
        b = b""
        try:
            while True:
                d = c.recv(65536)
                if not d:
                    break
                b += d
                while b"\n" in b:
                    l, b = b.split(b"\n", 1)
                    self.handle(json.loads(l))
        except (OSError, ValueError) as e:
            log_line("ended", repr(e))
        if self.c is c:
            self.c = None
        c.close()

    def handle(self, d):
        from server import attachments, loadouts
        from server.profiles import PlayerProfile

        if "refused" in d:
            self.pause = time.time() + 30
            self.playing = False
            log_line("REFUSED", str(d["refused"])[:20], "|", str(d.get("text") or "")[:120])
        if "notice" in d:
            with open(NOTICE, "w", encoding="utf-8") as f:
                f.write(str(d["notice"])[:120])
            log_line("NOTICE", str(d["notice"])[:120])
        if d.get("script") in SCRIPTS:
            launch(d["script"], *[int(x) for x in d.get("a", [])][: SCRIPTS[d["script"]]])
        layer = str(d.get("layer") or "")
        layer = layer if layer.isalnum() else ""
        if "prepare" in d and layer:
            launch("prepare", layer, log="prepare.log", mode="w")
        elif layer:
            launch("map_layer", layer)  # map change
        if "near" in d:
            with open(NEAR, "w", encoding="utf-8") as f:
                f.write(str(d["near"])[:40])
        if "welcome" in d and not d.get("resumed"):
            self.cut("the server has started again")
        if "inside" in d:
            self.playing = True
            open(INSIDE, "w").close()
            log_line("INSIDE")
        if "ended" in d:
            self.playing = True
            self.cut(d["ended"])
        if isinstance(d.get("names"), dict) and self.host != "127.0.0.1":
            names = {str(k)[:64]: str(v)[:40] for k, v in list(d["names"].items())[:200]}
            for _ in range(40):
                try:
                    paths.save_json(NAMES_FILE, names)
                    break
                except PermissionError:
                    time.sleep(0.02)  # they are being read
        if "begins" in d:
            log_line("LOADING")
            if not self.signs:
                self.signs = True
                launch("signs", self.pid, log="signs.log", mode="w")
        if "begins" in d and os.path.exists(ORDERS):
            os.remove(ORDERS)  # leftover orders
        if "selection" in d or "loadouts" in d:  # changed with the menus of the game
            p = PlayerProfile(d.get("selection"), d.get("loadouts"))
            if "selection" in d:
                v = attachments.selection() | p.selection
                self.seen[0] = v
                attachments.store(v)
            if "loadouts" in d:
                self.seen[1] = p.loadouts
                loadouts.store(p.loadouts)

    def orders(self):
        if not os.path.exists(ORDERS):
            return
        try:
            os.replace(ORDERS, ORDERS + ".taken")
            with open(ORDERS + ".taken") as f:
                L = f.read().split("\n")
        except OSError:
            return
        d = self.profiles()
        d and self.send_to(**d)  # the choice is saved and asked for right after
        for l in L:
            l.strip() and self.send_to(order=l)


def positions(s):
    from companion import agent, process

    while True:
        try:
            m = struct.unpack("<15f", process.rd(agent.local_fast() + 0x40, 60))
            s.send_to(p=[round(x, 3) for x in m[12:15]], m=round(math.atan2(m[8], m[10]), 4))
            time.sleep(0.05)
        except (Exception, SystemExit):
            time.sleep(1)


if __name__ == "__main__":
    P = int(sys.argv[1])
    s = Helper(P, sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1", int(os.environ.get("FR_HELPER_PORT", "11020")))
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = ctypes.c_void_p(k.OpenProcess(0x100000, False, P))
    t = 0
    threading.Thread(target=positions, args=(s,), daemon=True).start()
    while k.WaitForSingleObject(h, 30) == 258:
        if not s.c:
            if time.time() < max(t, s.pause):
                continue
            t = time.time() + 2
            try:
                s.enter()
                s.failures = 0
            except OSError as e:
                s.failures += 1
                if s.failures < 4:
                    log_line("without server", repr(e))
                elif s.failures == 4:
                    s.cut("the server does not answer")
            continue
        s.orders()
        if time.time() > t:
            t = time.time() + 1
            s.send_to(alive=1, **s.profiles())
    log_line("game closed")
