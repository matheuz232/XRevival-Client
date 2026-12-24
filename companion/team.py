"""team.py NEW: team of the local character (12 = none). It swaps the colours and the scores at once; no op17 changes it."""

import struct
import sys

from companion.agent import local
from companion.process import M, b1, d, q, ror, write


def team_object(a):
    rounds = b1(a + 0xE18) & 3 or 1
    r = q(a + 0xE20)
    for i in range(rounds - 1, -1, -1):
        e = a + 0xDF0 + i * 0x18
        kind = b1(e - 4) & 3
        if kind == 0:
            r = (ror(r, d(e) & 0x3F) + 0x9573E39BFA3A044A) & M
        elif kind == 1:
            r = ror(r ^ q(e), 0x35)
    return r


if __name__ == "__main__":
    team = int(sys.argv[1])
    if team in (0, 1, 12):
        write(team_object(local()) + 0x10, struct.pack("<I", team))
        print("team", team)
