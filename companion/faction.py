"""faction.py INDEX ABILITY: faction of the local character (agent+0xfc8: +0x14 index, 0x1f = none; +0x28 UID of the chosen ability, taken from the list
of the faction [[agent+0xc0]+0x1a8]+0x2e8 -> F+0x1c0, records of 0x38 with the UID at +0x20)."""

import struct
import sys

from companion.agent import local
from companion.process import d, q, rd, write


def set_faction(index, ability):
    a = local()
    f = q(a + 0xFC8)
    faction = q(q(q(q(a + 0xC0) + 0x1A8) + 0x2E8) + 0x10 + 8 * index)
    count, first = d(faction + 0x1C8) & 0x7FFFFFFF, q(faction + 0x1C0)
    write(f + 0x14, struct.pack("<I", index))
    if count:
        write(f + 0x28, rd(first + 0x38 * ability + 0x20, 16))
    print("faction", index, "ability", ability, "of", count)


if __name__ == "__main__":
    set_faction(int(sys.argv[1]), int(sys.argv[2]))
