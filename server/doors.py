"""Doors of the spawn zones: close during the preparation and open at the start (op315).
op315 = move an entity of the map: UID, UID of an agent (empty) and three f32. The door and the colour barrier go down; the collision goes with them.
The game only listens if the entity is loaded, so it is repeated for those near the player. data/doors.json: {map: [[UID, x, y, z], ...]}"""

import math
import struct
import time

from server import tables
from server.match_state import varint

KILL = 15.0
NEAR = 150.0
EVERY = 3.0
TIMES = 4  # repetitions per door every time you come near
try:
    DOORS = tables.load("doors")
except OSError:
    DOORS = {}


def op26(uids):
    return b"\0" + varint(len(uids)) + b"".join(varint(int(u[16:], 16)) + varint(int(u[:16], 16)) for u in uids)


def op315(i, x, y, z):
    return varint(i) + b"\0" + struct.pack("<3f", x, y, z)


class Doors:
    """send(op, body, text); table() = op26 entries already sent; where() = position of the player or None"""

    def __init__(self, send, uid_table, arena, where, watch=time.time):
        self.send, self.uid_table, self.where, self.watch = send, uid_table, where, watch
        self.L = DOORS.get(arena, [])
        self.i = None
        self.sig = 0
        self.n = {}

    def close(self):
        self.sig = 0
        self.n = {}  # when the map reloads, the game shuts them again

    def open_it(self):
        """Call it often during the match"""
        t = self.watch()
        if not self.L or t < self.sig:
            return
        p = self.where()
        if not p:
            return
        self.sig = t + EVERY
        if self.i is None:
            self.i = self.uid_table()
            self.send(26, op26([d[0] for d in self.L]), "op26 doors")
        for n, (u, x, y, z) in enumerate(self.L):
            if math.hypot(x - p[0], z - p[2]) >= NEAR:
                self.n[n] = 0
                continue
            self.n[n] = self.n.get(n, 0) + 1
            if self.n[n] <= TIMES:
                self.send(315, op315(self.i + n, x, y - KILL, z), f"op315 opens the door {n}")
