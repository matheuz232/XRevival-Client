"""Service 'profile_cache_front' (client 0x2ce1000): the game asks for the name of every account it sees in the match and paints it on the scoreboard and screens.
op1 request = account, 1 ; op2 answer = seconds of age, account, name (< 64), flags (8 = apply that name, 0x2ca1298; 1 = carries the profile block; 2 and 4, others).
Profile block (0x2c9ae00): varint length, 16 B, 3 u32, 4 texts, u32, 2 texts (u32 length + bytes). The scoreboard shows the THIRD one (0x1c97950)."""

import json
import struct
import time

import paths
from server.proxy import kstr, varint
from server.service_auth import NAME, Auth, msg

NAMES = {}  # account text -> name; scoreboard.py fills it with the bots
OTHERS_OWN = paths.state("names.json")  # the ones sent by a server on another computer (companion/helper.py)


def foreign(c):
    try:
        with open(OTHERS_OWN, encoding="utf-8") as f:
            return json.load(f).get(c)
    except (OSError, ValueError):
        return None


MINE = "00000000-0000-4000-8000-000000000001"  # yours


def title(c, t=1.5):
    """the one of another account; with the server on another computer it can take a moment to arrive"""
    f = time.time() + t
    while True:
        n = NAMES.get(c) or foreign(c)
        if n or time.time() > f:
            return n
        time.sleep(0.05)


class Names(Auth):
    tag = "NAMES"

    def handle(self, op, body):
        if op != 1 or len(body) < 2 or len(body) < 2 + body[1]:
            return []
        c = body[2 : 2 + body[1]].decode("ascii", "replace")
        n = NAME if c == MINE else title(c) or "Player"
        t = struct.pack("<I", len(n.encode())) + n.encode()
        b = bytes(28) + t * 4 + bytes(4) + t * 2
        return [msg(2, varint(0) + body[: 2 + body[1]] + kstr(n) + varint(9) + varint(len(b)) + b)]
