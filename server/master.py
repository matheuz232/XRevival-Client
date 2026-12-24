"""Master server: the list of open match servers. It does not touch the matches: if it goes down, players still join by address.
usage: master.py [ADDRESS=127.0.0.1] [PORT=11040]     (0.0.0.0 = the whole network)
GET /list -> {"servers": [...]} ; POST /pulse (JSON) = a server says how it is, every 30 s; with "closed" it is erased.
The address of each server is that of whoever sends the beat, and before listing it the master checks that it answers. Off the list after 90 s without news."""

import http.client
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = 2  # of the protocol between launcher, helper and server: raise it when it stops understanding the previous one
PORT = 11040
SERVER_PORT = 11020
EVERY, EXPIRES = 30, 90
MINIMUM = 3
MAXIMUM = 4096
CAP = 500
TEXTS = dict(title=40, mode=20, arena=20)
NUMBERS = ("version", "players", "seats", "bots")


def clean(d):
    """only the known fields, with their type and length; None if something is missing"""
    if not isinstance(d, dict):
        return None
    o = {}
    for k, n in TEXTS.items():
        v = d.get(k)
        if not isinstance(v, str):
            return None
        o[k] = "".join(c for c in v if c.isprintable()).strip()[:n]
    for k in NUMBERS:
        v = d.get(k)
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 999:
            return None
        o[k] = v
    o["password"] = bool(d.get("password"))
    return o


def answer(ip, t=3):
    try:
        socket.create_connection((ip, SERVER_PORT), t).close()
        return True
    except OSError:
        return False


class Listing:
    def __init__(self, watch=time.time, answer=answer):
        self.watch, self.answer = watch, answer
        self.S = {}
        self.seen = {}
        self.k = threading.Lock()

    def prune(self):
        t = self.watch()
        self.S = {ip: x for ip, x in self.S.items() if t - x[0] < EXPIRES}
        self.seen = {ip: v for ip, v in self.seen.items() if t - v < EXPIRES}

    def pulse(self, ip, d):
        """HTTP code"""
        t = self.watch()
        with self.k:
            self.prune()
            if isinstance(d, dict) and d.get("closed"):
                self.S.pop(ip, None)
                return 200
            if t - self.seen.get(ip, -99) < MINIMUM:
                return 429
            if len(self.seen) >= 4 * CAP:
                return 503
            self.seen[ip] = t
            fresh = ip not in self.S
            if fresh and len(self.S) >= CAP:
                return 503
        o = clean(d)
        if not o:
            return 400
        if fresh and not self.answer(ip):
            return 409  # it cannot be reached: it is not listed
        with self.k:
            self.S[ip] = (t, o)
        return 200

    def rows(self):
        with self.k:
            self.prune()
            return [dict(address=ip, **o) for ip, (_, o) in sorted(self.S.items(), key=lambda x: -x[1][1]["players"])]


def make_server(host, port, L=None, says=print):
    L = L or Listing()

    class H(BaseHTTPRequestHandler):
        timeout = 10
        server_version = "master"
        sys_version = ""

        def log_message(self, *a):
            pass

        def grant(self, n, d):
            b = json.dumps(d, ensure_ascii=False).encode()
            self.send_response(n)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self.grant(200, dict(version=VERSION, servers=L.rows())) if self.path == "/list" else self.grant(404, {})

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if self.path != "/pulse" or not 0 < n <= MAXIMUM:
                return self.grant(400, {})
            try:
                d = json.loads(self.rfile.read(n))
            except ValueError:
                return self.grant(400, {})
            c = L.pulse(self.client_address[0], d)
            says(time.strftime("%H:%M:%S"), self.client_address[0], c, str(clean(d) or d)[:200])
            self.grant(c, dict(ok=c == 200))

    h = ThreadingHTTPServer((host, port), H)
    h.daemon_threads = True
    return h


# --- for the match server and the launcher
def address_of(m):
    """ "house.example:11040" -> (host, port)"""
    h, _, p = m.strip().partition(":")
    return h, int(p) if p.isdigit() else PORT


def ask(m, verb, route, d=None, since=None, t=5):
    """(code, answer); OSError if nobody is there"""
    c = http.client.HTTPConnection(*address_of(m), timeout=t, source_address=(since, 0) if since else None)
    try:
        c.request(verb, route, json.dumps(d).encode() if d is not None else None, {"Content-Type": "application/json"} if d is not None else {})
        r = c.getresponse()
        return r.status, json.loads(r.read(1 << 20))
    except (http.client.HTTPException, ValueError) as e:
        raise OSError(repr(e))
    finally:
        c.close()


def search(m):
    """the servers announced by that master, already cleaned"""
    n, r = ask(m, "GET", "/list")
    o = []
    for x in (r.get("servers") if isinstance(r, dict) else None) or []:
        y = clean(x)
        if y and isinstance(x.get("address"), str) and len(x["address"]) < 64:
            o.append(dict(address=x["address"], **y))
    return o[:CAP]


# answer of the master -> how the announcement goes (the launcher has the texts, "master.*")
RESULT = {200: "announced", 409: "unreachable", 429: "too_often", 503: "full", 400: "not_understood"}


class Pulses:
    """tells the master every 30 s how the server is. info() -> dict; since = address the match listens on"""

    def __init__(self, m, since, info, log):
        self.m, self.since, self.info, self.log = m, since if since not in ("0.0.0.0", "") else None, info, log
        self.says = "calling"
        self.alive = True
        threading.Thread(target=self.run, daemon=True).start()

    def send_to(self, **k):
        try:
            n = ask(self.m, "POST", "/pulse", self.info() | k, self.since)[0]
            d = RESULT.get(n, "not_understood")
        except OSError:
            d = "silent"
        if d != self.says:
            self.log(f"[MASTER] {self.m}: {d}")
        self.says = d

    def run(self):
        while self.alive:
            self.send_to()
            time.sleep(EVERY)

    def stop(self):
        self.alive = False
        self.send_to(closed=1)


if __name__ == "__main__":
    a = sys.argv[1:] + ["127.0.0.1", str(PORT)][len(sys.argv) - 1 :]
    h = make_server(a[0], int(a[1]))
    print(f"Master server on {a[0]}:{a[1]}. To close it, close this window.", flush=True)
    h.serve_forever()
