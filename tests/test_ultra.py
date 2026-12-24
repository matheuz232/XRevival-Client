"""Charge of the Ultra (server/ultra.py): what fills it, how fast, and what happens on using it."""

import struct

from gamefiles.emulator import Emulator
from server import tables
from server import ultra as U
from server.match_state import varint
from server.proxy import rd_varint

T = [100.0]
S, fresh, said = [], [], []
MODE = ["domination"]
EMPTY = dict(owner=U.NOBODY, capture=U.NOBODY, prog=0.0, locked=False, contest=False, pos=(0, 0, 0))


def new():
    S.clear()
    fresh.clear()
    said.clear()
    u = U.Ultra(lambda o, b, t: S.append((o, b)), lambda: fresh.append(T[0]), lambda: MODE[0], said.append, lambda: T[0])
    u.delivered(True)
    u.turn(True)
    assert S == [(17, U.op17(0))]
    return u


def run(u, seconds, zone=None, pos=(0, 0, 0), team=0, holds=False, playing=True):
    for _ in range(round(seconds / 0.05)):
        T[0] += 0.05
        u.turn(playing, [EMPTY | zone] if zone is not None else [], pos, team, holds)


assert tables.load("ultra")["most"] == 2000

# waiting does not charge it
u = new()
run(u, 60)
assert u.points == 0 and len(S) == 1

# kills, assists and devices
u.add("Kill")
u.add("KillOffensiveBonus")
u.add("DamageAssist")
u.add("SkillDestroyed")
u.add("Nothing of the game")
assert u.points == 225
run(u, 1)
assert S[-1] == (17, U.op17(225))
for _ in range(30):
    u.add("Kill")
assert u.points == u.most

# playing for the zones, as each mode counts it
taken = dict(owner=1, capture=U.NOBODY)
for mode, zone, each in (
    ("domination", {}, 10),
    ("domination", taken, 10),
    ("domination", dict(owner=0), 0),
    ("domination", dict(owner=0, capture=1, prog=0.4), 10),
    ("domination", dict(contest=True), 0),
    ("domination", dict(locked=True), 0),
    ("zonecontrol", dict(contest=True), 10),
    ("zonecontrol", {}, 10),
    ("occupy", {}, 0),
    ("occupy", dict(owner=0), 5),
):
    MODE[0] = mode
    u = new()
    run(u, 10, zone)
    print(mode, zone, u.points)
    assert abs(u.points - each * 10) <= each, (mode, zone, u.points)
    run(u, 5, zone, pos=(80, 0, 0))
    run(u, 5, zone, playing=False)
    assert u.points <= each * 11
u = new()
MODE[0] = "domination"
u.add("Captured")
assert u.points == 50
MODE[0] = "zonecontrol"
u.add("Captured")
assert u.points == 150

# one held in the hand: nothing is said while it lasts, and there is a new copy when it is over
u = new()
u.points = 2000.0
run(u, 1)
S.clear()
u.used()
u.used()
assert S == [(17, U.op17(0))]
run(u, 10, {}, holds=True)
assert len(S) == 1 and u.points > 0 and not fresh, "the meter stays quiet"
run(u, 1)
assert "10." in said[0], said
run(u, 2.5)
assert len(fresh) == 1
assert S[-1] == (17, U.op17(int(u.points)))
run(u, 60)
assert len(fresh) == 1

# one that is placed: the copy comes when any of them is over
u.points = 2000.0
u.used()
run(u, 44)
assert len(fresh) == 1
run(u, 2)
assert len(fresh) == 2

# another faction starts from zero; the same one keeps what it had
u.points = 700.0
u.delivered()
assert u.points == 700
u.delivered(True)
assert u.points == 0

# with FR_ULTRA it also fills with time
U.SECONDS = "60"
u = new()
run(u, 30)
assert 990 < u.points < 1010, u.points
U.SECONDS = "0"
run(u, 0.1)
assert u.points == u.most
U.SECONDS = None

# the goggles look for rivals all the time and the game puts them away if the server does not answer
low, high = lambda b: rd_varint(b, 0)[0], lambda b: rd_varint(b, rd_varint(b, 0)[1])[0]
name = varint(0xFB2891005938) + varint(0x937885056B2C2A66)
assert (low(U.child(name)), high(U.child(name))) == (0xFB28A422D9E1, 0x937885056B2C2A66), "as the game names it"
script, node = next(iter(tables.load("ultra")["pulses"].items()))
u = new()
u.points = 2000.0
u.used()
placed = []
u.runs(script, name, lambda b: placed.append(b) or 300)
S.clear()
run(u, 10, holds=True)
run(u, 5)
assert placed == [U.child(name)]
looks = [b for o, b in S if o == 358]
assert 19 <= len(looks) <= 21 and set(looks) == {U.op358(300, node)}, len(looks)
u.used()
u.runs("0" * 32, name, placed.append)
S.clear()
run(u, 10, holds=True)
assert len(placed) == 1 and not S, "the other Ultras wait for nothing"

# and the game reads the answer
e = Emulator()
e.uids = [bytes(16)] + [struct.pack("<QQ", 0xDD, i) for i in range(1, 400)]
m, ok, valid, left = e.parse(358, U.op358(300, node))
assert (ok, valid, left) == (True, 1, 0)
assert e.read_u32(m + 0x40) == node and e.read(m + 0x30, 16) == e.uids[300]
assert (e.read_u32(m + 0x18), e.read(m + 0x48, 1)) == (1, b"\0"), "of a character, as the game writes it: without that it drops it"
