"""Team match (times and limit of Domination from the game): scores, clock, winner and end screens.
op272 = state, duration, time left, 0, paused; op33 = points of the 12 teams; op277 = limit; op282 = visible clock;
op278 = list of winning teams (empty = draw). States: 10 preparation (doors close), 11 in game, 15 VICTORY/DEFEAT/DRAW, 17 WINNERS/DEFEATED."""

import os
import time


def varint(v):
    o = b""
    while v > 0x7F:
        o += bytes([v & 0x7F | 0x80])
        v >>= 7
    return o + bytes([v])


def zz(v):
    return varint(v << 1)


PREPARES, IN_GAME, ENDED, RESULTS = 10, 11, 15, 17


def op272(stage, lasts=0, remains=None, pause=False):
    ms = int(lasts * 1000)
    return zz(stage) + zz(ms) + zz(ms if remains is None else int(remains * 1000)) + zz(0) + bytes([pause])


def op487(lasts, pause=False):
    ms = int(lasts * 1000)
    return zz(ms) + zz(ms) + bytes([pause]) + zz(ms)  # second clock: in Occupy, "the zone expires in"


def op488(roles):
    return b"".join(map(zz, (list(roles) + [0] * 12)[:12])) + b"\0"  # role of each team: 1 attacker, 2 defender, 0 none


def op33(points):
    return b"".join(map(zz, list(points) + [0] * (12 - len(points))))


def op273(lasts):
    return zz(int(lasts * 1000)) * 22  # duration of each state; it starts the clock even when the state does not change


def op278(winners):
    return varint(len(winners)) + b"".join(map(zz, winners)) + b"\0"


BIT = None


def combine(parts):
    """Message with one-bit fields: the game keeps them eight by eight in a byte, which goes where the first of each eight falls"""
    o = bytearray()
    n = 8
    for p in parts:
        if p is not BIT:
            o += p
            continue
        if n == 8:
            o += b"\0"
            n = 0
        n += 1  # all at zero
    return bytes(o)


def op285(wins, mvp, mine, teams):
    """Summary of the match (mode+0x558): winning team, team of the best player, mine (12 = none) and the players of each team, the best first.
    teams = [[op26 index of the player, ...], ...], six at most. Only account and team are filled for each player; the rest are statistics."""
    P = [bytes(9) + b"\1" + bytes(23) + zz(wins) + zz(mvp) + zz(mine)]
    for e in range(12):
        L = teams[e][:6] if e < len(teams) else []
        P.append(varint(len(L)))
        for i in L:
            P += [varint(i) + varint(e) + bytes(295), BIT]
        P.append(bytes(2))
    return combine(P + [BIT] * 3 + [bytes(13), BIT, bytes(20), BIT, bytes(6), BIT, bytes(1)] + [BIT] * 3 + [bytes(46), BIT])


class Match:
    """send(op, body, text) sends to the game. mine = team of the player (op147+0x74c)"""

    kills = True  # kills give points (not in the zone modes)

    def __init__(self, send, minutes=None, limit=None, mine=0, watch=time.time, warmup=None):
        self.send, self.mine, self.watch = send, mine, watch
        self.lasts = 60 * float(os.environ.get("FR_MINUTES", "10") if minutes is None else minutes)
        self.limit = int(os.environ.get("FR_LIMIT", "750") if limit is None else limit)  # points to win (0 = by time only)
        self.warmup = float(os.environ.get("FR_PREPARES", "20") if warmup is None else warmup)  # seconds with the doors close (Zone Control: 20)
        self.stage = None
        self.until = 0
        self.points = [0, 0]
        self.goes_on = None  # goes_on() -> True if it has already started something else (map rotation)
        self.order = None  # order() -> [[players of team 0, the best first], [team 1]] for the final summary

    def place(self, stage, lasts):
        self.stage = stage
        self.until = self.watch() + lasts
        self.send(272, op272(stage, lasts), f"op272 state {stage}, {lasts:g} s")

    def begins(self):
        self.points = [0, 0]
        self.send(278, op278([]), "op278 without winner")
        self.send(277, zz(self.limit), f"op277 limit {self.limit}")
        self.send(33, op33(self.points), "op33 0-0")
        self.send(282, b"\1", "op282 visible clock")
        if self.warmup:
            self.start_up(PREPARES, self.warmup)
        else:
            self.start_up(IN_GAME, self.lasts)

    def start_up(self, stage, lasts):  # from paused to running: that is how the clock starts
        self.send(273, op273(lasts), "op273 duration of the states")
        self.send(272, op272(stage, lasts, pause=True), "op272 paused")
        self.place(stage, lasts)

    def repeats(self):
        """the whole state, for whoever arrives halfway through the match"""
        q = max(0, self.until - self.watch())
        self.send(278, op278([]), None)
        self.send(277, zz(self.limit), None)
        self.send(33, op33(self.points), None)
        self.send(282, b"\1", None)
        self.send(273, op273(q), None)
        self.send(272, op272(self.stage, q, pause=True), None)
        self.send(272, op272(self.stage, q), f"op272 repeats the state {self.stage}, left {q:.0f} s")

    def point(self, team):
        if self.stage != IN_GAME:
            return
        self.points[team] += 1
        self.send(33, op33(self.points), f"op33 {self.points[0]}-{self.points[1]}")
        if self.limit and self.points[team] >= self.limit:
            self.finish()

    def extend(self, seconds):
        """Adds time to the match under way"""
        self.until += seconds
        q = max(0, self.until - self.watch())
        self.send(272, op272(IN_GAME, max(self.lasts, q), q), f"op272 left {q:.0f} s")

    def kill(self):
        self.kills and self.point(self.mine)  # the player kills an enemy

    def dies(self):
        self.kills and self.point(1 - self.mine)  # the player dies

    def falls(self, team):
        self.kills and self.point(1 - team)  # somebody of that team dies

    def finish(self):
        a, b = self.points
        g = [] if a == b else [0 if a > b else 1]
        if self.order:
            from server.scoreboard import stop  # scoreboard does not depend on match_state, but this way the module can be used on its own

            w = g[0] if g else 12
            e = lambda q: q.team if q else self.mine
            stop(self.send, 285, lambda q: op285(w, g[0] if g else e(q), e(q), self.order(q)), f"op285 summary: winner {w}, players {self.order(None)}")
        self.send(278, op278(g), f"op278 winner {g}")
        self.place(ENDED, 7)

    def manual(self, op, b):
        """Somebody has sent these messages by hand: keep track of them"""
        v = []
        n = i = 0
        for x in b[:-1] if op == 272 else b:
            n |= (x & 0x7F) << i
            i += 7
            if x < 0x80:
                v.append(n >> 1)
                n = i = 0
        if op == 33:
            self.points = v[:2]
        elif op == 272:
            self.stage = v[0]
            self.until = float("inf") if b[-1] or not v[1] else self.watch() + v[2] / 1000

    def turn(self):
        """Call it often: moves to the next state when the time runs out"""
        if self.stage is None or self.watch() < self.until:
            return
        if self.stage == PREPARES:
            self.start_up(IN_GAME, self.lasts)
        elif self.stage == IN_GAME:
            self.finish()
        elif self.stage == ENDED:
            self.place(RESULTS, 20)
        elif not self.goes_on or not self.goes_on():
            self.begins()  # another match
