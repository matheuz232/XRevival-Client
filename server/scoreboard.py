"""Players of the match: teams and scoreboard (Tab). Without a sheet the game treats everybody as loose and the scoreboard is empty.
op35 = join, state and statistics of a player; op13 = their points. The game asks for the name of each account identity (op_names.py), which has to be the same in op147 (you), op32 and op35.
Statistics: number -> value."""

import random
import struct
import time

from server.op_names import MINE, NAMES


def varint(v):
    o = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            o.append(b | 0x80)
        else:
            o.append(b)
            return bytes(o)


def zz(v):
    return varint(v << 1 if v >= 0 else (-v << 1) - 1)


PC = 2  # kinds of account (0x4533cb8): 1 Test (shown as "Test:text"), 2 PC, 3 Xbl, 4 Psn, 5 Ggp, 6 Bot (shown blank); 2 to 5 only allow hex digits and dashes


def account(text, kind=PC):
    """account identity: kind, length and text"""
    b = text.encode()
    return bytes([kind, len(b)]) + b


def bot_account(uid, title):
    """new account for a bot (the game remembers names: it cannot be reused with another one)"""
    c = "00000000-0000-4000-8000-" + uid[-12:].lower()
    NAMES[c] = title
    return account(c)


ALIVE, DEAD = 0, 3  # DEAD = skull
KILLS, DEATHS, OBJECTIVE, SUPPORT = 0x11, 0x10, 0x44, 4  # columns KILLS, DEATHS, OBJECTIVE and SUPPORT; ASSISTS goes apart (bit 8)


def op35(i, team, ident, stage=ALIVE, assists=0, state=(), outside=False):
    """i = position of the UID of the character in the op26 table; stats = [(statistic, value)]"""
    m = 1 << 1 | 1 << 2 | 1 << 4 | 1 << 8 | (1 << 3 if outside else 0) | (1 << 18 if state else 0)
    return (
        varint(m)
        + varint(i)
        + zz(stage)
        + zz(team)
        + (b"\1" if outside else b"")
        + ident
        + zz(assists)
        + (varint(len(state)) + b"".join(zz(k) + struct.pack("<f", v) for k, v in state) if state else b"")
    )


def op13(i, points):
    return varint(i) + zz(points)


def uid_bytes(u):
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16))


def op34(event, killer, dies, weapon, head=False, pos=(0, 0, 0), ability_id=0):
    """a kill, for the feed at the top right and the death screen. killer, dies = sheets (index, team, identity);
    event = index of a new UID per kill (the game keeps the history with it); weapon = index of the model (player_weapon_*, not the instance). Whoever kills themselves shows without a name in front
    """
    return (
        varint(event)
        + killer["ident"]
        + dies["ident"]
        + struct.pack("<3f", *pos)
        + zz(killer["team"])
        + zz(dies["team"])
        + varint(killer["i"])
        + varint(dies["i"])
        + varint(ability_id)
        + varint(weapon)
        + b"\0\0\0\0\0"
        + bytes([bool(head)])
        + b"\0"
    )


def stop(send, op, f, text):
    """sends f(who): in the room (room.py) each player gets their own, because oneself is always number 2 of the table and another for the rest. Without a room, f(None)"""
    g = getattr(send, "each_one", None)
    return g(op, f, text) if g else send(op, f(None), text)


I_AM = account(MINE)  # your identity in the scoreboard


class Scoreboard:
    ZERO = dict(points=0, kills=0, deaths=0, assists=0, zones=0, support=0)  # kills = made, deaths = suffered

    def __init__(self, send, uid_table=None):
        self.send, self.uid_table = send, uid_table
        self.J = {}
        self.another = []  # table() = op26 entries already sent

    def join_up(self, uid, i, title, team, ident):
        self.J.setdefault(uid, dict(self.ZERO)).update(i=i, title=title, team=team, stage=ALIVE, ident=ident)
        self.send_to(uid)
        self.another = sorted(self.another + [(time.time() + x, uid) for x in (4, 9)])

    def turn(self):
        """every sheet is repeated: the first arrives before the game knows the name, and on leaving it would say "has left the match" without it"""
        if self.another and time.time() >= self.another[0][0]:
            u = self.another.pop(0)[1]
            u in self.J and self.send_to(u)

    def send_to(self, uid):
        j = self.J[uid]
        v = lambda q: self.sees(uid, q)
        E = [(KILLS, j["kills"]), (DEATHS, j["deaths"]), (OBJECTIVE, j["zones"]), (SUPPORT, j["support"])]
        stop(
            self.send,
            35,
            lambda q: op35(v(q)["i"], j["team"], v(q)["ident"], j["stage"], j["assists"], E),
            f"op35 {j['title']}, team {j['team']}, state {j['stage']}, {[v for _, v in E]}",
        )
        stop(self.send, 13, lambda q: op13(v(q)["i"], j["points"]), f"op13 {j['title']}: {j['points']} points")

    def sees(self, uid, q):
        """the sheet as player q (Human) sees it: their own always has index 2 and their own account"""
        j = self.J[uid]
        return j | dict(i=2, ident=I_AM) if q and q.u == uid else j

    def outside(self, uid):
        """left the match"""
        j = self.J.pop(uid, None)
        if j:
            self.send(35, op35(j["i"], j["team"], j["ident"], outside=True), f"op35 {j['title']} leaves")

    def stage(self, uid, e):
        if uid in self.J and self.J[uid]["stage"] != e:
            self.J[uid]["stage"] = e
            self.send_to(uid)

    def add_up(self, uid, **k):
        if uid not in self.J:
            return
        for a, b in k.items():
            self.J[uid][a] += b
        self.send_to(uid)

    def kill(self, killer, dies, weapon, head=False, pos=None, ability_id=None):
        """ability_id = definition of the ability that kills, instead of the weapon"""
        if not self.uid_table or killer not in self.J or dies not in self.J:
            return
        i = self.uid_table()
        self.send(
            26, b"\0\2" + uid_bytes("5844454649414E54%016X" % random.randrange(1 << 48, 1 << 56)) + uid_bytes(ability_id or weapon), "op26 kill and weapon"
        )
        stop(
            self.send,
            34,
            lambda q: op34(i, self.sees(killer, q), self.sees(dies, q), 0 if ability_id else i + 1, head, pos or (0, 0, 0), i + 1 if ability_id else 0),
            f"op34 {self.J[killer]['title']} kills {self.J[dies]['title']}" + (" in the head" if head else ""),
        )

    def order(self, q=None):
        return [[self.sees(u, q)["i"] for u, j in sorted(self.J.items(), key=lambda x: -x[1]["points"]) if j["team"] == e] for e in (0, 1)]  # the best first

    def zero(self):
        for u, j in self.J.items():
            j.update(self.ZERO)
            self.send_to(u)
