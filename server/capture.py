"""Capture zones (op43): going in fills the progress, changes the owner and gives points.
The original ones of the map bring outline and height (modes.py); the ones placed by hand, in state/zones.json: [[x, y, z], ...], are a cylinder. Settings: FR_CAPTURE seconds to take one for a single player (10), FR_POINT seconds per point and zone (1); real values of Domination.
"""

import hashlib
import json
import math
import os
import random
import struct
import threading
import time

import paths
from server.match_state import IN_GAME, PREPARES, op488, varint, zz

F = paths.state("zones.json")
NOBODY = 12
SAFE = 45  # metres from a rival from which being further does not matter
RADIUS, HEIGHT = 6.0, 4.0
VISIBLE, LOCKED = 1, 2  # switches; bit 3 belongs to the message and delays it: do not use it
NORMAL, CONTROL = 18, 19  # list of the op43. 18: neutral white with CAPTURE (Domination, Occupy). 19: Zone Control (a neutral one would show blue with DEFEND)
BIT = {NORMAL: 23, CONTROL: 24}


def op43(i, pos, owner, capture, progress, visible=True, locked=False, letter=1, kind=NORMAL):
    """i = position in the op26 table of the first of its two identifiers. letter: 1 A, 2 B, 3 C, 4 star, 0 empty.
    The last value is the team the progress belongs to: a neutral zone being taken without it hides its edge"""
    return (
        b"\3"
        + varint(1 << BIT[kind])
        + b"\1"
        + varint(i)
        + varint(i + 1)
        + struct.pack("<3f", pos[0], pos[1] + 1, pos[2])
        + bytes([(VISIBLE if visible else 0) | (LOCKED if locked else 0)])
        + zz(owner)
        + zz(capture)
        + b"\0"
        + struct.pack("<f", progress)
        + zz(letter)
        + (varint(0) + zz(NOBODY) + zz(NOBODY) + zz(0) + zz(0) if kind == CONTROL else zz(NOBODY) + zz(capture))
    )


def uids(kind, letter, pos, uid=None):
    """Two identifiers per zone, different in each place: the game does not move a zone it already knows. The second one, when known, is that of the original
    volume of the map (vol_CaptureX): with it the game knows who is inside and draws the defend or capture sign"""
    if uid:
        return [hashlib.md5(repr((kind, letter, *map(float, pos), 0)).encode()).digest(), struct.pack("<QQ", int(uid[:16], 16), int(uid[16:], 16))]
    return [hashlib.md5(repr((kind, letter, *map(float, pos), k)).encode()).digest() for k in (0, 1)]


PROPS = 3  # bit of the list of objects in the op43 and the op401
WALL, RING = 0x43015F65, 0x92050DA6  # pieces of the edge of a zone: a wall of one metre along its z axis, and a cylinder of one metre across
PER_MESSAGE = 20


def edge(z):
    """pieces that draw the edge of a zone on the ground: [(piece, position, heading, scale)]"""
    x, y, w = z["pos"]
    L = z.get("contour")
    if not L:
        return [(RING, (x, y, w), 0.0, (2 * RADIUS, 1.0, 2 * RADIUS))]
    sides = [(a, b, math.dist(a, b)) for a, b in zip(L, L[1:] + L[:1])]
    return [(WALL, (a[0], y, a[1]), math.atan2(b[0] - a[0], b[1] - a[1]), (1.0, 1.0, long)) for a, b, long in sides if long > 0.01]


def op43_props(i, pieces):
    """creates objects; i = position in the op26 table of the first one. The switches of a message share bytes, eight in each: here one per object
    (loose, with physics) and the one of the message, all off"""
    b = b"\3" + varint(1 << PROPS) + varint(len(pieces))
    for k, (piece, pos, yaw, scale) in enumerate(pieces):
        b += varint(i + k) + struct.pack("<9f", *pos, yaw, 0, 0, *scale) + varint(piece)
        b += (b"" if k % 8 else b"\0") + b"\0"  # switches; empty name
    return b if len(pieces) % 8 else b + b"\0"


def op401_props(i, n):
    """removes them"""
    return b"\3" + varint(1 << PROPS) + varint(n) + b"".join(varint(i + k) for k in range(n)) + b"\0"


def op470(pairs):
    """says which zone each object belongs to, all in one list that replaces the previous one: [(object, second identifier of its zone)]. They take the
    colour of its state from it, and without a zone they are not seen. The last byte at 1 would keep the message only for the replay of a death"""
    return varint(len(pairs)) + b"".join(varint(i) + varint(zone) for i, zone in pairs) + b"\0"


def op26(L):
    return b"\0" + varint(len(L)) + b"".join(varint(b) + varint(a) for a, b in (struct.unpack("<QQ", u) for u in L))


def fetch():
    try:
        with open(F) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def inside(z, p):
    """p inside the zone: original outline of the game, or a cylinder without it"""
    x, y, w = z["pos"]
    if not p:
        return False
    if not z.get("contour"):
        return math.hypot(p[0] - x, p[2] - w) < RADIUS and abs(p[1] - y) < HEIGHT
    if not y - 1 < p[1] < y + z["height"]:
        return False
    d = False
    L = z["contour"]
    for (a, b), (c, e) in zip(L, L[-1:] + L[:-1]):
        if (b > p[2]) != (e > p[2]) and p[0] < (c - a) * (p[2] - b) / (e - b) + a:
            d = not d
    return d


class ByteReader:
    """Position of the player read from the memory of the game, in its own thread (finding it the first time takes a few seconds)"""

    def __init__(self):
        self.pos = None
        self.clock = 0
        self.look = 0.0  # look = where they look, in radians (0 = +z)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            from companion import agent, process
        except (Exception, SystemExit):
            return
        while True:
            try:
                m = struct.unpack("<15f", process.rd(agent.local_fast() + 0x40, 60))
                self.pos = m[12:15]
                self.look = math.atan2(m[8], m[10])
                self.clock = time.time()
                time.sleep(0.1)
            except (Exception, SystemExit):
                time.sleep(1)

    def __call__(self):
        return self.pos if time.time() - self.clock < 2 else None


class Capture:
    """send(op, body, text); table() = op26 entries already sent; pvp = Match; where() = position of the player or None"""

    KIND = NORMAL
    TAKES = 10
    arena = None  # sheet of the map in maps.json, and its points to return to the match in this mode (modes.py sets both)
    returns = ()
    phase = 0

    def __init__(self, send, uid_table, pvp, where, watch=time.time):
        self.send, self.uid_table, self.pvp, self.where, self.watch = send, uid_table, pvp, where, watch
        self.take = float(os.environ.get("FR_CAPTURE", self.TAKES))
        self.every = float(os.environ.get("FR_POINT", "1"))
        self.Z = []
        self.used = {}  # when somebody last appeared at each point to return
        self.edges = {}  # position in the table of the pieces of the edge of each zone, once named
        self.t = watch()
        self.before = None
        self.own_team = pvp.mine if pvp else 0
        self.people = lambda e: []
        self.on_taking = lambda team, inside: None  # team inside the zone being judged; positions of the bots of team e (bots.py)

    def place(self, pos, **more):
        z = dict(i=self.uid_table(), pos=tuple(pos), owner=NOBODY, capture=NOBODY, prog=0.0, points=0.0, seen=None, locked=False, letter=1) | more
        self.send(26, op26(uids(self.KIND, z["letter"], pos, z.get("uid"))), "op26 zone")
        self.Z.append(z)
        self.send_to(z)
        self.draw(z)

    def draw(self, z):
        """the visible edge of the zone: once for those who are playing, because the game counts the repeated objects"""
        if z["pos"] not in self.edges:
            self.edges[z["pos"]] = self.uid_table()
            L = [hashlib.md5(repr(("edge", self.KIND, *map(float, z["pos"]), k)).encode()).digest() for k in range(len(edge(z)))]
            self.send(26, op26(L), "op26 edge of the zone")
        for m in self.drawing(z):
            self.send(*m)
        self.send(*self.ties())

    def drawing(self, z):
        """[(op, message, text)] that draw the edge of a zone; ties() goes after them"""
        i, L = self.edges[z["pos"]], edge(z)
        parts = [(i + k, L[k : k + PER_MESSAGE]) for k in range(0, len(L), PER_MESSAGE)]
        return [(43, op43_props(i, part), f"op43 edge of the zone, {len(part)} pieces") for i, part in parts]

    def ties(self):
        pairs = [(self.edges[z["pos"]] + k, z["i"] + 1) for z in self.Z for k in range(len(edge(z)))]
        return 470, op470(pairs), "op470 zone of each piece"

    def erase(self, z):
        n = len(edge(z))
        for k in range(0, n, PER_MESSAGE):
            self.send(401, op401_props(self.edges[z["pos"]] + k, min(PER_MESSAGE, n - k)), "op401 removes the edge of the zone")

    def send_to(self, z):
        v = (z["owner"], z["capture"], round(z["prog"] * 20) / 20, True, z["locked"], z["letter"])
        if v != z["seen"]:
            z["seen"] = v
            self.send(43, op43(z["i"], z["pos"], *v, self.KIND), f"op43 zone {self.Z.index(z)}: owner {v[0]}, capture {v[1]}, {v[2]:.0%}")

    def starts(self, team):
        """original spawn points of the side in the current phase (0 attacks, 1 defends): x, y, z, heading in degrees"""
        phases = self.arena["defence" if team else "attack"]
        return phases[min(self.phase, len(phases) - 1)]

    def spawn_point(self, team=0, order=None):
        """where somebody of that team appears. order = which one of the starting points; without it, any.
        On the maps with points to return, once the match is on: far from the rivals and near the team"""
        rivals = [p for p in self.people(1 - team) if p]
        if not self.returns or self.pvp.stage != IN_GAME or not rivals:
            points = self.starts(team)
            return random.choice(points) if order is None else points[order % len(points)]
        mates = [p for p in self.people(team) if p]
        t = self.watch()

        def worth(k):
            p = self.returns[k][:3]
            nearest = min(self.Z, key=lambda z: math.dist(z["pos"], p), default=None)
            value = min(SAFE, min(math.dist(p, q) for q in rivals)) * 2 - (min(SAFE, min(math.dist(p, q) for q in mates)) if mates else 0) / 2
            if nearest:
                value += 15 * (nearest["owner"] == team) - 15 * (nearest["owner"] == 1 - team) - min(100, math.dist(nearest["pos"], p)) / 5
            return value - 40 * (t - self.used.get(k, -99) < 4) + random.uniform(0, 8)

        k = max(range(len(self.returns)), key=worth)
        self.used[k] = t
        return self.returns[k]

    def repeats(self):
        """for whoever arrives halfway through the match"""
        self.roles()
        for z in self.Z:
            z["seen"] = None
            self.send_to(z)

    ROLES = (0, 0)

    def roles(self):
        self.send(488, op488(self.ROLES), f"op488 roles {self.ROLES}")  # who attacks and who defends: it changes the labels

    def charge(self):
        self.roles()
        for p in fetch():
            self.place(p, hand=True)

    def new_one(self, pos):
        self.place(pos, hand=True)
        self.store()

    def take_off(self):
        for z in self.Z:
            self.erase(z)
            self.send(43, op43(z["i"], z["pos"], NOBODY, NOBODY, 0, False, kind=self.KIND), "op43 remove zone")
        self.Z = []

    def outside(self):
        self.take_off()
        self.store()

    def store(self):
        with open(F, "w") as f:
            json.dump([z["pos"] for z in self.Z if z.get("hand")], f)

    def restart(self):
        for z in self.Z:
            z.update(owner=NOBODY, capture=NOBODY, prog=0.0, points=0.0)
            self.send_to(z)

    SCORES = True  # zones with an owner give points all the time

    def zone(self, z, inside, dt):
        """Progress of a zone. When left, the progress stays (decay 0 in the game)"""
        if inside and z["owner"] != self.own_team:
            if z["capture"] not in (self.own_team, NOBODY):
                z["prog"] = 0.0  # the other team starts from zero
            z["capture"] = self.own_team
            z["prog"] += dt / self.take
            if z["prog"] >= 1:
                z.update(owner=self.own_team, capture=NOBODY, prog=0.0, points=0.0)

    def turn(self):
        t = self.watch()
        dt = min(1, t - self.t)
        if dt < 0.2:
            return
        self.t = t
        e = self.pvp.stage
        if e == IN_GAME and self.before not in (None, PREPARES, IN_GAME):
            self.restart()  # new match
        self.before = e
        if e != IN_GAME:
            return
        p = self.where()
        mine_all = [q for q in (p, *self.people(self.pvp.mine)) if q]
        R = self.people(1 - self.pvp.mine)
        for z in self.Z:
            me = any(inside(z, q) for q in mine_all)
            el = any(inside(z, q) for q in R)
            z["contest"] = me and el
            if not z["contest"]:  # contested (both inside): nobody advances
                self.own_team = self.pvp.mine if me or not el else 1 - self.pvp.mine
                before = z["owner"]
                self.zone(z, me or el, dt)
                if z["owner"] != before and z["owner"] != NOBODY and self.TAKES > 1:
                    self.on_taking(z["owner"], lambda p, z=z: inside(z, p))
            if self.pvp.stage != IN_GAME:
                return
            self.send_to(z)
            if self.SCORES and z["owner"] != NOBODY:
                z["points"] += dt / self.every
                if z["points"] >= 1:
                    z["points"] -= 1
                    self.pvp.point(z["owner"])
                    if self.pvp.stage != IN_GAME:
                        return
