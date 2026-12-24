"""server/zone_control.py without the game: the three phases with the original zones, and every message through the real reader."""

import os

os.environ["FR_PREPARES"] = "0"  # without waiting for closed doors
import os

from gamefiles.emulator import Emulator
from server import modes
from server.capture import inside
from server.match_state import Match

t = [0.0]
me = [None]
n = [10]
o = []


def send(op, b, x):
    o.append((op, b, x))
    if op == 26:
        n[0] += b[1]  # the first byte is a zero; then how many


p = Match(send, watch=lambda: t[0])
c = modes.create("zonecontrol", "midway", send, lambda: n[0], p, lambda: me[0], watch=lambda: t[0])


def run_for(s):
    for _ in range(int(s * 4)):
        t[0] += 0.25
        p.turn()
        c.turn()


p.begins()
c.charge()
assert p.limit == 5 and p.lasts == 180
Z = {z["title"]: z for z in c.Z}
import random


def en(k):
    z = Z[k]
    x, y, w = z["pos"]
    while 1:
        q = (x + random.uniform(-9, 9), y, w + random.uniform(-9, 9))
        if inside(z, q):
            return q


a = c.spawn_point()
assert 1640 < a[0] < 1680, a
p.kill()
assert p.points == [0, 0]  # kills give no points
me[0] = en("C")
run_for(10)
assert Z["C"]["prog"] == 0  # locked
me[0] = en("A")
run_for(30)
assert 0.4 < Z["A"]["prog"] < 0.6
me[0] = None
run_for(20)
assert Z["A"]["prog"] > 0.4  # kept for 30 s
run_for(12)
assert Z["A"]["prog"] == 0
q = p.until
me[0] = en("A")
run_for(61)
assert Z["A"]["owner"] == 0 and p.points == [1, 0] and p.until == q + 90 and Z["C"]["locked"]
me[0] = en("B")
run_for(61)
assert c.phase == 1 and not Z["C"]["locked"] and Z["D"]["locked"] and Z["E"]["locked"]
for k in ("C", "D", "E"):
    me[0] = en(k)
    run_for(60.5)
assert p.points == [5, 0] and p.stage == 15, (p.points, p.stage)
me[0] = None
run_for(28)
assert p.stage == 11 and c.phase == 0 and Z["A"]["owner"] == 1 and Z["C"]["locked"] and p.points == [0, 0]
run_for(181)
assert p.stage == 15  # time runs out
e = Emulator()
e.uids += [bytes([k & 255, k >> 8] + [7] * 14) for k in range(1, 900)]
D = {(a, b): x for a, b, x in o if a != 26}
for (a, b), x in D.items():
    r = e.parse(a, b)
    assert r[1:] == (True, 1, 0), (x, b.hex(), r[1:])
print("good:", len(o), "messages,", len(D), "distinct and valid")
