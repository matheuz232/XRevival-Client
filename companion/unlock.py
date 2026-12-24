"""What the original server used to release once the match began, done here on the data of the open game: walking, abilities and reloading."""

import struct
import time

from companion.agent import K, agents, local
from companion.process import B, M, allocate, b1, find, q, rd, ror, rva, write

# The script node 0x49a0658 (method +0x78 = 0x17a6440) freezes the local player on every frame ([agent+0x350]+0x2d8 bit 0)
FREEZE_NODE, METHOD, FREEZE, NOTHING = 0x49A0658, 0x78, 0x17A6440, 0xE590E0
WHOLE_NUMBER = 0x6945770  # type of a script variable that holds an integer
PREVENT_RELOAD = 0x260  # counter at [agent+0x350]: above 0 there is no reloading (0x27fe5a0 -> 0x23096d0)


def walking():
    """The freezing node gets a copy of its table of methods in which that method does nothing"""
    a = next(x for x in agents() if rva(q(x)) == "47412c0")
    q(q(a + 0x348) ^ q(a + 0x340) ^ K)  # unreadable while the character is not ready
    if q(B + FREEZE_NODE + METHOD) != B + FREEZE or rd(B + NOTHING, 1) not in (b"\xc2", b"\xc3"):
        raise RuntimeError("this is not the version of the game this project knows")
    nodes = [p for p, _ in find([B + FREEZE_NODE])]
    if nodes:
        table = bytearray(rd(B + FREEZE_NODE - 0x10, 0x210))
        struct.pack_into("<Q", table, 0x10 + METHOD, B + NOTHING)
        copy = allocate(0x1000)
        write(copy, bytes(table))
        for p in nodes:
            write(p, struct.pack("<Q", copy + 0x10))
    frozen = q(a + 0x350) + 0x2D8
    write(frozen, bytes([b1(frozen) & 0xFE]))
    time.sleep(1)
    print("nodes", len(nodes), "frozen after 1 s:", b1(frozen) & 1, flush=True)


def _decipher(at):
    rounds = b1(at + 0x3D) & 3 or 1
    v, e = q(at), at + 0x10 + (rounds - 1) * 0x18
    for _ in range(rounds):
        kind = b1(e + 0xC) & 3
        if kind == 0:
            v = (v ^ q(e)) ^ 0x69CF2A726BD645A7
        elif kind in (1, 2):
            v = ror(v ^ q(e), {1: 0x2B, 2: 0x20}[kind])
        e -= 0x18
    return v & M


def ability_slots():
    """Ability manager = [decipher(agent+0xee0) + 0x80] (0x11369c0). 0x27742d0: with manager+0xc8 set every slot is open"""
    manager = q(_decipher(local() + 0xEE0) + 0x80)
    write(manager + 0xC8, b"\1")


def reloading():
    v = q(q(local() + 0x350) + PREVENT_RELOAD)
    if v and q(v + 0x28) == B + WHOLE_NUMBER:
        write(v + 0x10, struct.pack("<i", 0))
