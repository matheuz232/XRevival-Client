"""Control of the match server, used by the server window. It only listens on this computer (127.0.0.1:11030) and asks for the token of state/admin.token, which changes on every start.
One JSON line per request and one per answer: {"secret": ...} and then {"make": NAME, ...}. Answer: {"ok": true, ...} or {"error": reason}.
Bans (by IP address) and the map rotation are kept here too."""

import json
import os
import secrets
import socket
import threading
import time

import paths

PORT = int(os.environ.get("FR_ADMIN_PORT", "11030"))
TOKEN = paths.state("admin.token")
BANNED = paths.state("banned.json")
MAXIMUM = 65536
T0 = time.time()


# --- bans: {ip: name they had when banned}
def bans():
    try:
        with open(BANNED, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def save_bans(v):
    with open(BANNED + ".tmp", "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
    os.replace(BANNED + ".tmp", BANNED)


# --- rotation: [[mode, map], ...]; empty = the same one again
def rotation(L):
    from server import modes

    return [list(x) for x in L if isinstance(x, (list, tuple)) and len(x) == 2 and modes.fits(*x)] if isinstance(L, list) else []


ROTATION = []
PULSES = None  # if it is announced on a master server


def announce(a, log):
    global PULSES
    from server import master

    def info():
        e = status({})
        return dict(
            version=master.VERSION,
            title=a["title"],
            mode=e["mode"],
            arena=e["arena"],
            players=len(e["players"]),
            seats=e["seats"],
            bots=e["rivals"] + e["allies"],
            password=bool(a["password"]),
        )

    PULSES = master.Pulses(a["master"], a["listen"], info, log)


def next_match(mode, arena):
    """what comes after that match, or None if it repeats"""
    if not ROTATION:
        return None
    x = [mode, arena]
    n = ROTATION[(ROTATION.index(x) + 1) % len(ROTATION)] if x in ROTATION else ROTATION[0]
    return None if n == x else tuple(n)


class Error(Exception):
    pass


def live_room():
    from server import room

    S = room._S
    if not S or not S.living:
        raise Error("empty")
    return S


def player(S, d):
    h = next((h for h in S.J if h.u == d.get("u")), None)
    if not h:
        raise Error("gone")
    return h


def whole(d, k, a, b):
    v = d.get(k)
    if not isinstance(v, int) or isinstance(v, bool) or not a <= v <= b:
        raise Error("range")
    return v


def status(d):
    from server import bots, modes, room

    S = room._S
    m, p = modes.chosen()
    r = dict(
        mode=m,
        arena=p,
        players=[],
        bots=[],
        since=int(time.time() - T0),
        rotation=ROTATION,
        bans=bans(),
        rivals=room.RIVALS,
        allies=room.ALLIES,
        level=bots.LEVEL,
        seats=room.PLACES,
        stage=None,
        master=PULSES.says if PULSES else "",
    )
    if not S or not S.living:
        return r
    with S.k:
        P = S.pvp
        r.update(mode=S.mode, arena=S.arena, stage=P.stage, points=list(P.points), limit=P.limit, failures=S.failures)
        if P.stage is not None and P.until < 1e18:
            r["remains"] = max(0, int(P.until - time.time()))
        for h in S.J:
            f = S.scoreboard.J.get(h.u, {})
            r["players"].append(
                dict(
                    u=h.u,
                    title=h.title,
                    ip=getattr(h, "ip", ""),
                    team=h.team,
                    inside=h.inside,
                    health=h.health if h.inside else 0,
                    since=int(time.time() - getattr(h, "arrives", time.time())),
                    waiting=len(h.leaves),
                    **{k: f.get(k, 0) for k in ("points", "kills", "deaths")},
                )
            )
        for b in S.rv.L:
            f = S.scoreboard.J.get(b.u, {})
            r["bots"].append(dict(title=getattr(b, "title", "…"), team=b.team, **{k: f.get(k, 0) for k in ("points", "kills", "deaths")}))
    return r


def warn(d):
    """a sign on the screen of one (u) or of everybody"""
    t = d.get("text")
    t = "".join(c for c in t if c.isprintable()).strip()[:120] if isinstance(t, str) else ""
    if not t:
        raise Error("blank")
    S = live_room()
    with S.k:
        L = [player(S, d)] if d.get("u") else list(S.J)
        for h in L:
            h.pu.send_to(notice=t)
    return dict(a=len(L))


def kick(h, reason, text):
    h.pu.send_to(refused=reason, text=text)
    h.outside = reason


def expel(d):
    S = live_room()
    with S.k:
        h = player(S, d)
        kick(h, "expelled", str(d.get("text") or "")[:120])


def ban(d):
    S = live_room()
    with S.k:
        h = player(S, d)
        v = bans()
        v[h.ip] = h.title
        save_bans(v)
        for q in S.J:
            if q.ip == h.ip:
                kick(q, "banned", "")


def pardon(d):
    v = bans()
    if v.pop(d.get("ip"), None) is None:
        raise Error("not_banned")
    save_bans(v)


def team(d):
    S = live_room()
    e = whole(d, "team", 0, 1)
    with S.k:
        h = player(S, d)
        if not h.inside:
            raise Error("joining")
        if h.team != e:
            h.swap(e)


def mode(d):
    from server import modes, room

    m, p = d.get("mode"), d.get("arena")
    if not modes.fits(m, p):
        raise Error("unknown_map")
    S = room._S
    os.environ.update(FR_MODE=m, FR_MAP=p)  # also for whoever comes in later
    if S and S.living:
        with S.k:
            S.change(m, p)


def match_state(d):
    S = live_room()
    with S.k:
        S.pvp.begins()


def extend(d):
    S = live_room()
    n = whole(d, "minutes", 1, 60)
    with S.k:
        if S.pvp.stage != 11:
            raise Error("not_playing")
        S.pvp.extend(60 * n)


def adjust(d):
    """size of the teams (bots fill the gaps) and difficulty"""
    from server import bots, room

    r, a, n = whole(d, "rivals", 0, 6), whole(d, "allies", 0, 5), whole(d, "level", 1, 3)
    room.RIVALS, room.ALLIES = r, a
    bots.difficulty(n)
    S = room._S
    if S and S.living:
        with S.k:
            S.share_out()
            for b in S.rv.L:
                if hasattr(b, "damage"):
                    b.rpm = bots.FIRE_RATE * b.damage / bots.DAMAGE  # those not out yet work it out on spawning


def rotate(d):
    L = rotation(d.get("rows"))
    ROTATION[:] = L
    return dict(rotation=L)


def close(d):
    from server import room

    S = room._S
    if S and S.living:
        with S.k:
            [kick(h, "closed", "") for h in S.J]
    PULSES and threading.Thread(target=PULSES.stop, daemon=True).start()
    threading.Timer(1.0, lambda: os._exit(0)).start()


DO = {f.__name__: f for f in (status, warn, expel, ban, pardon, team, mode, match_state, extend, adjust, rotate, close)}


def _attend(c, secret, log):
    b = b""
    inside = False
    try:
        c.settimeout(60)
        while True:
            d = c.recv(65536)
            if not d:
                return
            b += d
            while b"\n" in b:
                l, b = b.split(b"\n", 1)
                try:
                    x = json.loads(l)
                except ValueError:
                    return
                if not isinstance(x, dict):
                    return
                if not inside:
                    if not isinstance(x.get("secret"), str) or not secrets.compare_digest(x["secret"].encode(), secret.encode()):
                        return
                    inside = True
                    r = dict(ok=True)
                else:
                    f = DO.get(x.get("make"))
                    try:
                        if not f:
                            raise Error("unknown")
                        r = dict(ok=True) | (f(x) or {})
                        f is status or log(f"[ADMIN] {l.decode('utf-8', 'replace')[:200]}")
                    except Error as e:
                        r = dict(error=str(e))
                    except Exception as e:
                        log(f"[ADMIN] FAILURE in {x.get('make')}: {e!r}")
                        r = dict(error=f"server failure: {e!r}")
                c.sendall((json.dumps(r, ensure_ascii=False) + "\n").encode())
            if len(b) > MAXIMUM:
                return
    except OSError:
        pass
    finally:
        c.close()


def open_it(log):
    secret = secrets.token_hex(16)
    s = socket.socket()
    s.bind(("127.0.0.1", PORT))
    s.listen(4)
    with open(TOKEN, "w") as f:
        f.write(secret)

    def run():
        while True:
            c, _ = s.accept()
            threading.Thread(target=_attend, args=(c, secret, log), daemon=True).start()

    threading.Thread(target=run, daemon=True).start()
    log(f"[ADMIN] listening on 127.0.0.1:{PORT}")


class Client:
    """for the window and the tests: Client()("stats") -> dict; raises OSError without a server"""

    def __init__(self, port=PORT):
        with open(TOKEN) as f:
            k = f.read()
        self.c = socket.create_connection(("127.0.0.1", port), 2)
        self.c.settimeout(5)
        self.b = b""
        self.send_to(dict(secret=k))

    def send_to(self, d):
        self.c.sendall((json.dumps(d) + "\n").encode())
        while b"\n" not in self.b:
            x = self.c.recv(65536)
            if not x:
                raise OSError("the server has closed")
            self.b += x
        l, self.b = self.b.split(b"\n", 1)
        return json.loads(l)

    def __call__(self, make, **d):
        return self.send_to(dict(make=make, **d))

    def close(self):
        self.c.close()
