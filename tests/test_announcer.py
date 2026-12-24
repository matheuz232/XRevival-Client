"""Score notices (op6): the game reads them, they add up, they go away, and the bots share out kills, streaks, assists and defence."""

import types

from gamefiles.emulator import Emulator
from server import announcer as A
from server import bots as BT
from server import scoreboard as FI
from server import tables
from server.scoreboard import Scoreboard

e = Emulator()
L = []
t = [100.0]
a = A.Announcer(lambda o, b, q: L.append((o, b)), lambda: t[0])
a.grant(A.KILL, "Sidney")
a.grant(A.KILL, "Sa'id", [A.STREAK, A.SAVIOUR])
a.grant(A.CAPTURED)
a.grant(A.DEFENDS)
n = len(L)
t[0] += 3
a.turn()
assert len(L) == n
t[0] += 2
a.turn()
assert len(L) == n + 3
a.turn()
assert len(L) == n + 3
for o, b in L:
    r = e.parse(o, b)
    assert r[1:] == (True, 1, 0), b.hex()
assert e.read_u32(e.parse(6, L[1][1])[0] + 0x28) == 2 and e.read_u32(e.parse(6, L[-1][1])[0] + 0x28) == 0 and e.read_u32(e.parse(6, L[1][1])[0] + 0x44) == 250
# bots
P = types.SimpleNamespace(stage=11, kill=lambda: 0, dies=lambda: 0)
z = dict(pos=(0, 0, 0), owner=12)
Z = types.SimpleNamespace(Z=[z])
S = []
send = lambda o, b, q=None: S.append((o, q))
av = A.Announcer(send)
F = Scoreboard(send)
g = BT.Bots(send, lambda: 1, Z, lambda: (0, 0, 0), lambda: True, lambda d: True, P, None, 3, 1, thread=False, scoreboard=F, announcer=av)
F.join_up(BT.SELF, 0, "Yo", 0, b"\1\1a")
for k, b in enumerate(g.L):
    b.create((k * 30, 0, 0), 0)
r1, r2, r3, am = g.L
grant = []
av.grant = lambda t, n="", b=(): (grant.append((t, n, list(b))), 100)[1]
assert g.yours(r1.u, 100)
r2.touched[am.u] = BT.time.time()
r2.seen = 1
r2.aim_at = (am.u, (0, 0, 0), None)
assert g.yours(r2.u, 100)
z["owner"] = 0
z["pos"] = (60, 0, 0)
assert g.yours(r3.u, 50)
r3.blow(99, am.pos, am.u) and g.falls(r3, am)
r1.health = 100
r1.touched = {}
g.yours(r1.u, 100)
assert grant == [(1, r1.title, []), (1, r2.title, [A.SAVIOUR]), (2, r3.title, []), (1, r1.title, [A.STREAK])], grant
J = F.J
assert J[BT.SELF]["assists"] == 1 and J[am.u]["assists"] == 1 and J[am.u]["kills"] == 1 and J[BT.SELF]["kills"] == 3
g.note_down(r1.u, BT.SELF)
assert g.streak == 0
print("good")
# kill feed (op34) and weapon of the shot
from server import game_server as G

m = bytes.fromhex("00" * 51 + "01d49c85cae4a891a2588600d49c85cae4a891a200d1e0e8f69a92c20193afd6f2c5aca6aedd01")
a = G.weapon_of_shot(m)
assert a in tables.load("weapons")
assert G.weapon_of_shot(b"\2\3") is None
e.uids = [bytes(16)] + [bytes([i % 255 + 1]) * 16 for i in range(1, 600)]
S2 = []
n = [300]


def send2(o, b, q=None):
    S2.append((o, b))
    n[0] += 2 if o == 26 else 0


F2 = Scoreboard(send2, lambda: n[0])
F2.join_up("A", 5, "Ann", 0, FI.account("0-1"))
F2.join_up("B", 200, "Leo", 1, FI.account("0-22"))
F2.kill("A", "B", a, True, (1, 2, 3))
F2.kill("B", "A", a)
F2.kill("B", "X", a)
K = [b for o, b in S2 if o == 34]
assert len(K) == 2
r = e.parse(34, K[0])
assert r[1:] == (True, 1, 0)
q = r[0]
assert (
    e.read(q + 0xB0, 16) == e.uids[5]
    and e.read(q + 0xD0, 16) == e.uids[200]
    and e.read(q + 0xE0, 16) == e.uids[301]
    and e.read(q + 0x138, 1) == b"\1"
    and (e.read_u32(q + 0x120), e.read_u32(q + 0x124)) == (0, 1)
)
assert e.parse(34, K[1])[1:] == (True, 1, 0)
print("kills fine")
# medals: the game reads op19 and they appear when they should
from server import announcer as AV

m = Emulator()
m.uids = [bytes(16)] + [bytes([i]) * 16 for i in range(1, 200)]
X = []
T0 = [100.0]
tb = [20]
md = AV.Medals(
    lambda o, b, t="": (
        X.append((o, t)),
        o == 26 and tb.__setitem__(0, tb[0] + 1),
        o == 19 and (lambda r: (_ for _ in ()).throw(AssertionError(r)) if r[1:] != (True, 1, 0) else 0)(m.parse(19, b)),
    ),
    lambda: tb[0],
    lambda: T0[0],
)
N = lambda: [t.split()[-1] for o, t in X if o == 19]
md.kill(True, 35, False, 1)
T0[0] += 2
md.kill(True, 10, True, 2)
T0[0] += 9
md.kill(True, 2, False, 3)
md.kill(False)
print(N())
assert N() == ["first_blood", "longshot", "multikill", "headshot", "killstreak", "pointblank"]
md.zero()
X.clear()
md.kill(False)
md.kill(True, 10, False, 1)
assert N() == []
[md.zone() for _ in range(3)]
assert N() == ["objective"] and not [1 for o, _ in X if o == 26 and 0]
print("medals fine")
