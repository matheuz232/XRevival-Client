"""The messages that server/bots.py builds by hand are accepted by the game."""

import random
import struct

from unicorn import UC_HOOK_MEM_READ_UNMAPPED

from gamefiles.emulator import Emulator
from server import bots as RV
from server import tables

random.seed(1)
bad = 0
e = Emulator()
e.uids = [bytes(16)] + [struct.pack("<QQ", 0xDD, i) for i in range(1, 700)]
for op, b in (
    (32, RV.op32((1, 2, 3), 0.3, 600, 1500, 100, 1, 0, 601, 602, 603)),
    (153, RV.op153(600, 605, 604, 2)),
    (3, RV.op3(600, 5, 1234, (1, 2, 3), 1.0, True, 77)),
):
    r = e.parse(op, b)
    ok = r[1:] == (True, 1, 0)
    bad += not ok
    print("op%d accepted" % op, ok, r[1:])
from server import scoreboard as FI


def zero(u, t, a, n, v, x):
    u.mem_map(a & ~0xFFF, 0x1000)
    return True


e = Emulator()
e.cpu.hook_add(UC_HOOK_MEM_READ_UNMAPPED, zero)
e.uids = [bytes(16), b"\1" * 16] + [struct.pack("<QQ", 0xDD, i) for i in range(2, 700)]
for i, n, q, state, fu in ((2, "Player", 0, 0, False), (300, "Sa'id 2", 1, 3, False), (300, "Morgan", 1, 0, True)):
    E = [(0x11, 5), (0x10, 3), (0x44, 2), (4, 0)]
    r = e.parse(35, FI.op35(i, q, FI.bot_account("%032X" % i, n), state, 7, E, fu))
    a = r[0]
    l = e.read_u64(a + 0x30)
    m = FI.account("00000000-0000-4000-8000-%012x" % i)
    ok = (
        r[1:] == (True, 1, 0)
        and e.read(a + 0x40, 16) == e.uids[i]
        and e.read(a + 0x60, len(m)) == m
        and e.read_u32(a + 0xE0) == state
        and e.read_u32(a + 0xE4) == q
        and e.read(a + 0xE8, 1)[0] == fu
        and e.read_u32(a + 0xF4) == 7
        and [(e.read_u32(l + 24 * k + 8), struct.unpack("<f", e.read(l + 24 * k + 16, 4))[0]) for k in range(e.read_u32(a + 0x38))] == E
    )
    bad += not ok
    print("sheet", n, ok)
r = e.parse(13, FI.op13(300, 1234))
ok = r[1:] == (True, 1, 0) and e.read(r[0] + 0x10, 16) == e.uids[300] and e.read_u32(r[0] + 0x20) == 1234
bad += not ok
print("points", ok)
r = e.parse(32, RV.op32((1, 2, 3), 0.3, 600, 1500, 100, 1, 0, 601, 602, 603, FI.account(FI.MINE), "Morgan 2"))
ok = r[1:] == (True, 1, 0) and e.read(r[0] + 0xD98, 38) == FI.account(FI.MINE) and e.read(r[0] + 0x30, 9) == b"Morgan 2\0" == e.read(r[0] + 0x148, 9)
bad += not ok
print("op32 with account", ok)
b = dict(tables.entry_messages())[147]
b = b[:144] + FI.account(FI.MINE) + b[182:]
r = e.parse(147, b)
ok = r[1:] == (True, 1, 0) and e.read(r[0] + 0x5D0, 38) == FI.account(FI.MINE)
bad += not ok
print("op147 with account", ok)
from server.op_names import Names

r = Names(print).handle(1, FI.account("00000000-0000-4000-8000-%012x" % 300) + b"\1")[0]
ok = r[1 + (r[0] > 127) :][:3] == b"\2\0\2" and r[41 + (r[0] > 127) :].startswith(b"\6Morgan\x09") and r.count(b"Morgan") == 7
bad += not ok
print("title", ok, r.hex())
print("good" if not bad else "BAD %d" % bad)
