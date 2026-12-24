"""The match shared by all the players: scores, zones, bots, abilities and sheets. A single simulation; each game gets its own version.
Rules of the network:
- Messages carry indices of the UID table (op26). Every op26, even private ones, goes to all the players: that keeps the table equal in all the games.
- Everybody is index 2 in their own game; in the others they are another player (op32) with their own UID: their Double. What changes depending on who looks goes through each_one().
- Whoever arrives halfway gets the accumulated table, the bodies there are and the state; op3 orders are numbered from zero for them (otherwise the game piles them up).
- Things are touched with the lock k. Each session sends its own from its thread: here they are only left in its queue."""

import collections
import math
import os
import random
import re
import struct
import threading
import time
import traceback
import types

import paths
from server import admin, attachments, equipment, modes, tables, weapons
from server.bots import ANNOUNCER, FAC, MATERIAL, Bot, Bots, mounted_weapon, op26, op32, op153, shot, zz
from server.effects import Effects
from server.match_state import PREPARES, Match
from server.navigation import NavMesh
from server.proxy import rd_varint, varint
from server.scoreboard import Scoreboard, bot_account
from server.scripts import ScriptRunner

RIVALS, ALLIES = int(os.environ.get("FR_RIVALS", "3")), int(os.environ.get("FR_ALLIES", "2"))  # size of the teams: yours is ALLIES + 1; bots fill the gaps
TOGETHER = os.environ.get("FR_TEAMS", "share_out") == "together"  # all the players against the bots; otherwise they are shared out between both teams
BOTS_DELAY = float(os.environ.get("FR_BOTS_DELAY", "13"))  # seconds from your spawn until the bots come out
AGENT = 2
PERSONAL = "5844454649414E54"
SELF = varint(1) + varint(int(PERSONAL, 16))  # one's own character: index, high half of the UID and inline UID
MAX_QUEUE = 30000  # unsent messages: that game cannot be followed any more


def mesh_nav(arena):
    """navigation mesh of the map, or None if it has not been built (gamefiles/nav.py): then the bots walk in a straight line"""
    try:
        return NavMesh(arena)
    except (OSError, ValueError, KeyError):
        return None


PLACES = int(os.environ.get("FR_PLACES", "12"))  # players at once
RESERVE = paths.state("table.lock")


def reserved():
    """a script is working out positions of the op26 table: the bots wait so as not to move them"""
    try:
        return time.time() - os.path.getmtime(RESERVE) < 6
    except OSError:
        return False


def op27(pos, yaw, agent, sheet, agent_no, health, owner=0):
    """Creates a non-player agent (indices of the table; agent_no = number of agent, > 0)"""
    return (
        struct.pack("<4f", *pos, yaw)
        + b"\0" * 6
        + b"\2"
        + b"\0" * 36
        + varint(agent)
        + varint(agent_no)
        + b"\1\0\4"
        + zz(health)
        + b"\0" * 17
        + b"\3"
        + varint(int(owner))
        + b"\xff\xff\xff\xff\x0f\0"
        + varint(sheet)
        + b"\0\x74"
        + b"\0" * 4
    )


def read_order(m):
    """first order of an op2 (it is complete; the following ones, if any, only bring the changes): (movement and look as they are, position relative to the last forced spot, state, where it ends) or None"""
    try:
        _, p = rd_varint(m, 1)
        n, p = rd_varint(m, p)
        if not n or m[p] != 0xFF:
            return None
        _, p = rd_varint(m, p + 1)
        _, a = rd_varint(m, p + 1)
        p = a
        for _ in range(4):
            _, p = rd_varint(m, p)  # direction of walking
        p += 2  # heading, 16 bits
        for _ in range(2):
            _, p = rd_varint(m, p)  # pitch and distance of the look
        pos = struct.unpack_from("<3f", m, p)
        q = p + 24
        _, q = rd_varint(m, q)
        e = q
        _, q = rd_varint(m, q)
        return (m[a:p], pos, m[e:q], q) if all(abs(x) < 5000 for x in pos) else None
    except (IndexError, struct.error):
        return None


def read_shot(m):
    """(model of the weapon, origin, impact, key) of the shot action of an op2, or None. The game repeats it until the acknowledgement: count each key once"""
    k = m.find(SELF)
    i = m.find(b"\x81\x32", max(k, 0))
    if k < 0 or i < 0:
        return None
    try:
        p = k + len(SELF)
        for _ in range(3):
            lo, p = rd_varint(m, p)  # instance and low half of the model
        hi, p = rd_varint(m, p)
        a = struct.unpack_from("<3f", m, i + 2)
        _, p = rd_varint(m, i + 14)
        b = struct.unpack_from("<3f", m, p)
    except (IndexError, struct.error):
        return None
    return (f"{hi:016X}{lo:016X}", a, b, bytes(m[k : i + 26])) if all(abs(x) < 1e5 for x in a + b) else None


WIELD = re.compile(rb"\x07([\x00-\x7f]|[\x80-\xff][\x00-\x7f])\x02\x00" + re.escape(SELF))


def read_weapon(m):
    """model of the weapon just drawn (action 7 of an op2), or None. Also repeated until the acknowledgement"""
    x = WIELD.search(m)
    if not x:
        return None
    try:
        p = x.end()
        for _ in range(3):
            lo, p = rd_varint(m, p)
        hi, p = rd_varint(m, p)
        return f"{hi:016X}{lo:016X}"
    except IndexError:
        return None


GESTURE = re.compile(rb"\x01\x01([\x00-\x7f]|[\x80-\xff][\x00-\x7f])([\x02-\x40])[\s\S]\Z")


def read_gestures(m, stage):
    """actions 1 of an op2: [(number, kind)]. A jump is four: 0e take-off, 10 in the air, 12 fall, 14 end. stage = end of the first order (where its list of actions starts).
    Those of the first order come first; those of the following orders of the same message, at the end"""
    L = []
    try:
        if m[stage] == 0x7F:
            n, p = m[stage + 1], stage + 2
            while n and m[p] == 1:
                k, q = rd_varint(m, p + 1)
                L.append((k, m[q]))
                p = q + 1
                n -= 1
    except IndexError:
        pass
    x = GESTURE.search(m)
    if x:
        L.append((rd_varint(x[1], 0)[0], x[2][0]))
    return [g for i, g in enumerate(L) if g not in L[:i] and g[1] <= 0x40]


class Broadcaster:
    """send(op, body, text) to everybody inside, except one if given"""

    def __init__(self, room, less=None):
        self.room, self.less = room, less

    def __call__(self, op, b, text=None):
        self.room.emit(op, lambda q: b, text, self.less)

    def each_one(self, op, f, text=None):
        self.room.emit(op, f, text, self.less)


class Double:
    """the body of a player in the games of the others: clothes, weapon and the same movement orders sent by their game"""

    def __init__(self, room, h):
        self.S, self.h = room, h
        self.send = Broadcaster(room, h)
        self.placed = False
        self.n = -1
        self.red = []
        self.anchor = None
        self.weapon = None
        self.shots = set()
        self.gestures = collections.deque(maxlen=40)
        self.k = 0
        self.t0 = self.last = 0
        self.preview = None

    def new_uid(self):
        return PERSONAL + "%016X" % random.randrange(1 << 40, 1 << 48)

    def send_to(self, op, b, text):
        self.red.append((op, b))
        self.send(op, b, text)

    def create(self, pos, yaw, e):
        self.take_off()
        h, S = self.h, self.S
        f = FAC.get(str(e["faction"])) or FAC["0"]
        j = S.n
        U = []
        for L, k in ((f["skills"] or FAC["0"]["skills"], e.get("ability") or 0), ([c["uid"] for c in f["characters"]], e.get("character") or 0)):
            U.append(L[min(k, len(L) - 1)])
        S.send(26, op26(U + [ANNOUNCER]), "op26 double")
        S.fresh(h.i)
        self.red = []
        self.n = -1
        self.t0 = time.time()
        self.anchor = self.preview = None
        self.placed = True
        self.send_to(
            32,
            op32(pos[:3], yaw, h.i, random.randrange(1000, 30000), 100, h.team, e["faction"], j, j + 1, j + 2, h.account, h.title),
            f"op32 {h.title} appears at {[round(v, 1) for v in pos[:3]]}",
        )
        r = equipment.clothes(e)
        if r:
            j = S.n
            S.send(26, op26([r, self.new_uid()]), "op26 clothes of the double")
            self.send_to(153, op153(h.i, j + 1, j, 2), "op153 clothes of the double")
        u = attachments.weapons_of(e["loadout"])[0]
        self.carries(u, attachments.fitted(u, e["loadout"], e))

    def carries(self, u, P):
        """weapon in hand"""
        j = self.S.n
        a, b = mounted_weapon(self.h.i, j, u, P, self.new_uid)
        self.S.send(26, a, "op26 weapon of the double")
        self.red = self.red[:2]
        self.send_to(153, b, f"op153 {self.h.title} carries {weapons.title(u)}")
        self.weapon = u
        self.i_arma = (j + 1, j)
        self.i_mat = self.S.n
        self.S.send(26, op26([MATERIAL]), "op26 material of the impact")

    def take_off(self):
        if self.placed:
            self.send(79, b"\1" + varint(self.h.i), f"op79 removes the body of {self.h.title}")
        self.placed = False

    def order(self, look, pos, stage, A=()):
        self.preview = (look, pos, stage)
        self.n += 1
        self.last = time.time()
        self.send(
            3,
            varint(self.h.i)
            + b"\x6a\x01\xff"
            + varint(2 * self.n + 1)
            + b"\0"
            + zz(int((self.last - self.t0) * 1000))
            + look
            + struct.pack("<3f", *pos)
            + bytes(12)
            + zz(max(0, self.h.health))
            + stage
            + b"\x7f"
            + bytes([len(A)])
            + b"".join(A)
            + (b"\x81" if self.n else b"\x80"),
            f"op3 shoots {self.h.title}" if A else None,
        )

    def move_it(self, m, fitted):
        """an op2 of its game. fitted(weapon) = attachments it carries"""
        if not self.placed or not self.h.lives():
            return
        u = read_weapon(m)
        if u and u != self.weapon and u in attachments.WEAPONS:
            self.carries(u, fitted(u))
        t = read_shot(m)
        t = t if t and t[3] not in self.shots else None
        o = read_order(m)
        G = [g for g in read_gestures(m, o[3]) if g not in self.gestures] if o else []
        if not o or not t and not G and time.time() - self.last < 0.03:
            return
        p = self.h.pos()
        if p:  # the order brings the position from the last forced spot: the origin comes from the one read by the helper
            d = [a - b for a, b in zip(p, o[1])]
            self.anchor = d if not self.anchor or math.dist(d, self.anchor) > 1.5 else [a + (b - a) * 0.1 for a, b in zip(self.anchor, d)]
        if not self.anchor:
            return
        A = []
        for g in G:
            self.gestures.append(g)
            self.k += 1
            A.append(b"\1" + varint(0x40 + self.k) + bytes([g[1]]))
        if t:
            self.shots.add(t[3])
            self.k += 1
            if t[0] != self.weapon and t[0] in attachments.WEAPONS:
                self.carries(t[0], fitted(t[0]))
            A = [shot(self.h.i, *self.i_arma, self.i_mat, self.k, t[1], t[2])]
        self.order(o[0], [a + b for a, b in zip(self.anchor, o[1])], o[2], A)

    def dies(self):
        """the health is already zero: the body falls"""
        if self.placed and self.preview:
            self.order(*self.preview)


class Room:
    def __init__(self, log, faction=-1):
        self.k = threading.RLock()
        self.log = log
        self.J = []
        self.H = []  # J = connected, H = those already playing
        self.n = 0
        self.extra = []
        self.ap = {}
        self.devices = set()
        self.phase = None
        self.living = True
        self.over = False  # the match goes on in another world: a new room
        self.failures = 0
        self.send = Broadcaster(self)
        self.uid_table = lambda: self.n
        self.mode, self.arena = modes.chosen()
        self.pvp = Match(self.send)
        self.zones = modes.create(self.mode, self.arena, self.send, self.uid_table, self.pvp, lambda: None)
        self.scoreboard = Scoreboard(self.send, self.uid_table)
        self.pvp.order = self.scoreboard.order
        self.pvp.goes_on = self.rotate
        self.rv = Bots(
            self.send,
            self.uid_table,
            self.zones,
            None,
            None,
            None,
            self.pvp,
            mesh_nav(self.arena),
            RIVALS,
            ALLIES,
            int(os.environ.get("FR_RIVAL_FACTION", "-1")),
            faction,
            scoreboard=self.scoreboard,
            H=self.H,
        )
        self.rv.room = True
        self.rv.fresh = self.fresh
        nobody = types.SimpleNamespace(
            pos=lambda: None, yaw=lambda: 0, lives=lambda: False, healing=lambda n: None, extra=lambda n: None, team=1, u="", attacker=None
        )
        self.E = []
        self.efb = self.effects(nobody, None)  # abilities and grenades of the bots

    def start_up(self):
        threading.Thread(target=self.run, daemon=True).start()

    def effects(self, me, h):
        """the abilities of a player (h) or of the bots (None)"""
        ef = Effects(self.send, self.device(h), self.remove_device, me, self.rv, paint=ScriptRunner(self.send, self.uid_table, AGENT, h))
        self.E.append(ef)
        b = self.E[0]
        for e in self.E:
            e.active = self.E
            e.ground = b.ground
        self.rv.__dict__.pop("hidden", None)
        self.rv.cover = lambda x, y: any(e.cover(x, y) for e in self.E)
        self.rv.grenade, self.rv.drop, self.rv.able = b.roll, b.drop, b.bot_uses
        return ef

    # --- network
    def emit(self, op, f, text=None, less=None):
        if op == 26:
            b = f(None)
            c, p = rd_varint(b, 1)
            self.n += c
            self.extra.append((c, b[p:]))
            self.note_count()
        for h in self.J:
            if not h.inside or h is less and op != 26:
                continue
            b = f(h)
            if b is None:
                continue
            if op in (17, 79, 315) and h.ignore:
                i, _ = rd_varint(b, op == 79)
                if i in h.ignore:  # a device that was already there when they arrived: they do not know it
                    if op == 79:
                        h.ignore.discard(i)
                    continue
            if op == 3 and h.base:
                i, p = rd_varint(b, 0)
                if i in h.base:
                    v, r = rd_varint(b, p + 3)
                    n = (v >> 1) - h.base[i]
                    b = b[: p + 3] + varint(2 * n + 1) + b[r:-1] + (b"\x81" if n else b"\x80")
            h.send_out(op, b)
        if text:
            self.log(f"[GAME] -> {text} {op} {(f(None) or b'').hex()}")  # without text it is not logged (movement)

    def note_count(self):
        """size of the table for the test tools"""
        for _ in range(20):
            try:
                with open(paths.state("table_n.txt"), "w") as g:
                    g.write(str(self.n))
                return
            except OSError:
                time.sleep(0.01)

    def fresh(self, i):
        """agent i is created again: its orders start from zero for everybody"""
        for h in self.J:
            h.base.pop(i, None)

    def device(self, h):
        def spawn(sheet, pos, yaw, by=None):
            u = f"{PERSONAL}{(int(time.time() * 1000) % 0x7fffffff << 16) + 0x200000000 + self.n:016X}"
            i = self.n
            self.ap[i] = u
            self.devices.add(i)
            self.send(26, op26([u, sheet]), "op26 device")
            self.send.each_one(
                27,
                lambda q: op27(pos, yaw, i, i + 1, i + 1000, 100, by.i if by else AGENT if q is h or not h or not q else h.i),
                f"op27 device {sheet} at {[round(v, 1) for v in pos]}",
            )
            return i

        return spawn

    def remove_device(self, i):
        self.devices.discard(i)
        self.send(79, b"\1" + varint(i), f"op79 removes the device {i}")

    # --- players
    def enter(self, h):
        """connected: they get a team"""
        c = [sum(j.team == e for j in self.J) for e in (0, 1)]
        h.team = 0 if TOGETHER or c[0] <= c[1] else 1
        h.u = PERSONAL + "%016X" % random.randrange(1 << 40, 1 << 48)
        h.account = bot_account(h.u, h.title)
        h.inside = False
        h.base = {}
        h.ignore = set()
        h.i = None
        h.ef = None
        h.double = Double(self, h)
        self.J.append(h)
        self.log(f"[ROOM] {h.title} joins team {h.team} ({len(self.J)} connected)")

    def appears(self, h, pos, yaw, e):
        """starts to play (or respawns). e = their choice"""
        if not h.inside:
            h.inside = True
            self.up_to_date(h)
            h.i = self.n
            self.send(26, op26([h.u]), "op26 player")
            self.H.append(h)
            first = self.pvp.stage is None
            if first:
                self.pvp.begins()
                self.zones.charge()
            else:
                self.pvp.repeats()
                self.zones.repeats()
                for op, m, _ in [m for z in self.zones.Z for m in self.zones.drawing(z)] + [self.zones.ties()]:
                    h.send_out(op, m)
            self.scoreboard.join_up(h.u, h.i, h.title, h.team, h.account)
            for u in self.scoreboard.J:
                u == h.u or first or self.scoreboard.send_to(u)
            self.share_out()
            if first:
                self.rv.create(BOTS_DELAY)
        h.double.create(pos, yaw, e)

    def up_to_date(self, h):
        """what somebody who arrives now has missed"""
        for k in range(0, len(self.extra), 100):
            L = self.extra[k : k + 100]
            h.send_out(26, b"\0" + varint(sum(c for c, _ in L)) + b"".join(b for _, b in L))
        h.ignore = set(self.devices)
        for b in [b for b in self.rv.L if b.placed] + [q.double for q in self.H if q.double.placed]:
            for op, m in b.red:
                h.send_out(op, m)
            h.base[b.i if isinstance(b, Bot) else b.h.i] = b.n + 1

    def share_out(self):
        c = [sum(h.team == e for h in self.H) for e in (0, 1)]
        self.rv.adjust(ALLIES + 1 - c[0], RIVALS - c[1])

    def leaves(self, h):
        if h in self.J:
            self.J.remove(h)
        if h.ef in self.E:
            self.E.remove(h.ef)
            h.ef.ground = []
            h.ef.outside()
        if h in self.H:
            self.H.remove(h)
            h.double.take_off()
            self.scoreboard.outside(h.u)
            self.share_out()
        self.log(f"[ROOM] {h.title} leaves ({len(self.J)} connected)")
        self.living = bool(self.J) and not self.over

    # --- running
    def run(self):
        while self.living:
            time.sleep(0.02)
            with self.k:
                try:
                    self.turn()
                except Exception:
                    self.failures += 1
                    if self.failures < 20:
                        self.log("[ROOM] FAILURE " + traceback.format_exc())

    def turn(self):
        if self.pvp.stage is None:
            return
        self.pvp.turn()
        if self.pvp.stage != self.phase:
            new_one = self.pvp.stage == PREPARES and self.phase is not None
            self.phase = self.pvp.stage
            if new_one:  # new match: everybody to the spawn
                for e in self.E:
                    e.outside()
                self.zones.restart()
                self.scoreboard.zero()
                self.rv.create()
                for h in self.H:
                    h.translate()
        self.zones.turn()
        self.scoreboard.turn()
        if not reserved():
            self.rv.turn()
            self.efb.turn()

    def rotate(self):
        """at the end of the match: the next one of the rotation, if any"""
        n = admin.next_match(self.mode, self.arena)
        if n:
            self.scoreboard.zero()
            self.change(*n)
        return bool(n)

    def change(self, mode, arena):
        """another mode or map. Those of the same world, without reloading; for another one everybody has to join again, which their launcher does by itself"""
        modes.store(mode, arena)
        "FR_MODE" in os.environ and os.environ.update(FR_MODE=mode, FR_MAP=arena)
        if not modes.same_world(self.arena, arena):
            self.log(f"[ROOM] {mode} on {arena}: another world, everybody joins again")
            self.over, self.living = True, False
            for h in self.J:
                admin.kick(h, "world", "")
            return
        self.mode, self.arena = mode, arena
        self.zones.take_off()
        i = self.n
        for e in self.E:
            e.outside()
        op267 = dict(tables.entry_messages())[267]
        self.send(26, modes.op26_mode(mode, arena), "op26 mode and map")
        self.send(267, modes.op267(i, op267, mode), f"op267 {mode} on {arena}")
        self.zones = modes.create(mode, arena, self.send, self.uid_table, self.pvp, lambda: None)
        self.send(335, modes.op335(arena), f"op335 ledges to climb on {arena}")
        self.rv.place(self.zones, mesh_nav(arena))
        self.pvp.begins()
        self.zones.charge()
        self.rv.create()
        self.phase = self.pvp.stage
        for h in self.H:
            h.translate(True)


_S = None
_K = threading.Lock()


def enter(h, log, faction):
    """the room in use, or a new one if there is nobody"""
    global _S
    with _K:
        for _ in range(2):  # the second, in case it was just emptying
            if not _S or not _S.living:
                _S = Room(log, faction)
                _S.start_up()
            with _S.k:
                if _S.living:
                    _S.enter(h)
                    return _S
