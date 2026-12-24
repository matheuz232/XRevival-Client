"""server/doors.py and the preparation, without the game: messages through the real deserializer and the moment they open."""

import struct

from gamefiles.emulator import Emulator
from server.doors import *

e = Emulator()
n = 0
maps = tables.maps()
assert set(DOORS) == set(maps)
for m, L in DOORS.items():
    if not maps[m]["phases"]:  # the three-zone maps have none
        assert not L, m
        continue
    assert len({d[0] for d in L}) == len(L) and len(L) >= 20, m
    o = []
    t = [0.0]
    T = [50]
    p = [None]

    def send(op, b, x):
        o.append((op, b))
        if op == 26:
            T[0] += len(L)

    P = Doors(send, lambda: T[0], m, lambda: p[0], watch=lambda: t[0])
    P.open_it()
    assert not o  # without a position it does nothing
    p[0] = tuple(L[0][1:])
    P.open_it()
    assert [x for x, _ in o].count(26) == 1
    k = len(o)
    P.open_it()
    assert len(o) == k  # it does not repeat before time
    t[0] += EVERY
    P.open_it()
    assert [x for x, _ in o].count(26) == 1 and len(o) == 2 * k - 1
    e.uids = [bytes(16)] * 50 + [struct.pack("<QQ", int(d[0][:16], 16), int(d[0][16:], 16)) for d in L]
    for op, b in o:
        q, *r = e.parse(op, b)
        assert r == [True, 1, 0], (m, op, r)
        if op == 315:
            u = e.read(q + 0x18, 16)
            x = struct.unpack("<3f", e.read(q + 0x38, 12))
            d = next(d for d in L if struct.pack("<QQ", int(d[0][:16], 16), int(d[0][16:], 16)) == u)
            assert max(abs(x[0] - d[1]), abs(x[1] - d[2] + KILL), abs(x[2] - d[3])) < 0.01
            n += 1
print("good:", n, "op315 en", sum(map(bool, DOORS.values())), "maps")
