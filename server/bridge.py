"""Link with the helper of each player (companion/helper.py, on their computer): one JSON line per message, port 11020, encrypted (channel.py).
The server starts with a challenge. From the helper: hello (ticket, proof of the password, name, choice, own loadouts), p and m (position and where they look), order (one line), choice, loadouts.
To the helper: script (from a closed list), prepare, menu, near, begins, choice, loadouts.
It is matched with the connection of the game by the ticket: a number the launcher gives to the helper and to the local login, and that the game presents on entry. Without a ticket, by the IP address.
"""

import collections
import hmac
import json
import os
import re
import secrets
import socket
import threading
import time

from server import admin, channel
from server.profiles import PlayerProfile

PORT = int(os.environ.get("FR_HELPER_PORT", "11020"))
PASSWORD = os.environ.get("FR_PASSWORD", "")
FREE = {"equip", "pick_up", "begin"}  # orders of any player; the rest, only from the computer of the server itself
STRICT = os.environ.get("FR_STRICT") == "1"  # treat this computer as if it were another one (tests)
MAXIMUM = 65536  # bytes per line
LIVING = {}
IN_MATCH = {}
_C = threading.Condition()


class Bridge:
    """Called like a position reader: bridge() = position or None; .look in radians"""

    def __init__(self, conn=None, ip="", hello=None):
        self.conn, self.ip, self.who = conn, ip, ip
        self.pos = None
        self.clock = 0
        self.look = 0.0
        self.orders = collections.deque(maxlen=400)
        self.local = ip == "127.0.0.1" and not STRICT
        self._k = threading.Lock()
        h = hello or {}
        n = h.get("title")
        n = "".join(c for c in n if c.isprintable())[:20].strip() if isinstance(n, str) else ""
        self.profiles = PlayerProfile(h.get("selection"), h.get("loadouts"), n or "Player", self.send_to)

    def __call__(self):
        return self.pos if time.time() - self.clock < 2 else None

    def send_to(self, **d):
        if not self.conn:
            return
        try:
            with self._k:
                self.conn.sendall((json.dumps(d) + "\n").encode())
        except OSError:
            pass

    def script(self, title, *a):
        self.send_to(script=title, a=list(a))

    def receive(self, d):
        p = d.get("p")
        if isinstance(p, list) and len(p) == 3 and all(isinstance(x, (int, float)) and abs(x) < 1e5 for x in p) and isinstance(d.get("m"), (int, float)):
            self.pos, self.look, self.clock = tuple(p), float(d["m"]), time.time()
        o = d.get("order")
        if isinstance(o, str) and (self.local or o.strip() in FREE):
            self.orders.append(o)
        if "selection" in d or "loadouts" in d:
            self.profiles.receive(d.get("selection"), d.get("loadouts"))


def wait_for(ip, t=20):
    """the bridge of the player with that ticket (or that IP); None if it does not arrive in time"""
    f = time.time() + t
    with _C:
        while ip not in LIVING:
            if time.time() >= f:
                return None
            _C.wait(f - time.time())
        return LIVING[ip]


def sheet(x):
    """14 hex digits, or None"""
    return x if isinstance(x, str) and re.fullmatch("[0-9a-f]{14}", x) and x != "00000000000001" else None


def _attend(conn, ip, log, ctx, fingerprint):
    P = None
    b = b""
    who = ip
    challenge = secrets.token_hex(16)
    try:
        conn = channel.receive(conn, ctx)
        conn.settimeout(30)
        conn.sendall(json.dumps(dict(challenge=challenge)).encode() + b"\n")
        while True:
            d = conn.recv(65536)
            if not d:
                break
            b += d
            while b"\n" in b:
                l, b = b.split(b"\n", 1)
                try:
                    x = json.loads(l)
                except ValueError:
                    raise OSError("odd line")
                if not isinstance(x, dict):
                    raise OSError("odd line")
                if P:
                    P.receive(x)
                    continue
                if "hello" not in x:
                    raise OSError("no greeting")
                if ip in admin.bans():
                    conn.sendall(b'{"refused": "banned"}\n')
                    log(f"[BRIDGE] {ip}: banned")
                    return
                p = x.get("proof")
                who = sheet(x.get("sheet")) or ip
                if PASSWORD and not (isinstance(p, str) and p.isascii() and hmac.compare_digest(p, channel.proof(PASSWORD, challenge, fingerprint))):
                    conn.sendall(b'{"refused": "password"}\n')
                    log(f"[BRIDGE] {ip}: wrong password")
                    return
                v = IN_MATCH.get(who)
                goes_on = bool(v and not v.conn)
                if goes_on:
                    P = v
                    P.conn = conn
                    P.profiles.receive(x.get("selection"), x.get("loadouts"))  # it had been cut halfway through the match
                else:
                    P = Bridge(conn, ip, x)
                P.who = who
                with _C:
                    LIVING[who] = P
                    _C.notify_all()
                P.send_to(welcome=1, resumed=goes_on)
                log(f"[BRIDGE] {ip}: {P.profiles.title}, {P.profiles.selection}")
            if len(b) > MAXIMUM:
                raise OSError("line too long")
    except OSError as e:
        log(f"[BRIDGE] {ip}: {e!r}")
    finally:
        with _C:
            if P and LIVING.get(who) is P:
                del LIVING[who]
            if P and P.conn is conn:
                P.conn = None
        conn.close()
        log(f"[BRIDGE] {ip}: end")


def open_it(log, host="127.0.0.1"):
    ctx, h = channel.context()
    s = socket.socket()
    s.bind((host, PORT))
    s.listen(16)

    def run():
        while True:
            c, a = s.accept()
            threading.Thread(target=_attend, args=(c, a[0], log, ctx, h), daemon=True).start()

    threading.Thread(target=run, daemon=True).start()
    log(f"[BRIDGE] listening on {host}:{PORT}")
