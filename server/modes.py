"""Modes and maps that can be played. Zones (outline and height) and spawn points: original ones of the game (data/maps.json).
The chosen mode is saved in state/mode.json; FR_MODE and FR_MAP win over it. Live change: order "mode MODE MAP"."""

import json
import os
import random

import paths
from server import tables
from server.capture import Capture
from server.match_state import IN_GAME, op487, varint, zz
from server.zone_control import Control

FILE = paths.state("mode.json")
MAPS = tables.maps()


class Domination(Capture):
    """Three zones at once. The linear maps did not have it: their zones A, C and E are used (own adaptation)"""

    def charge(self):
        for n, k in enumerate(self.arena["domination"]):
            self.place(**self.arena["zones"][k], letter=n + 1)
        super().charge()  # and the ones placed by hand


class Occupy(Capture):
    """A zone that moves every 60 s; it belongs to whoever is inside and gives 1 point per second (game: 200 % per step, also when losing it)"""

    TAKES = 1
    MOVES = 60

    def charge(self):
        self.roles()
        self.order = list(self.arena["occupy"])
        if self.arena["phases"]:  # a linear map: it did not have this mode, nor an order
            random.shuffle(self.order)
        self.n = 0
        self.place(**self.arena["zones"][self.order[0]], letter=4)
        self.changes_at = None  # the clock starts with the match

    def new_one(self, pos):
        pass

    def store(self):
        pass

    def restart(self):
        super().restart()
        self.changes_at = None

    def start_up(self):
        self.changes_at = self.watch() + self.MOVES
        self.send(487, op487(self.MOVES), f"op487 the zone changes in {self.MOVES} s")

    def repeats(self):
        super().repeats()
        if self.changes_at:
            self.send(487, op487(max(0, self.changes_at - self.watch())), None)

    def turn(self):
        if self.Z and self.pvp.stage == IN_GAME:
            if self.changes_at is None:
                self.start_up()
            elif self.watch() >= self.changes_at:  # remove one and place another: the game does not move zones
                self.take_off()
                self.n = (self.n + 1) % len(self.order)
                self.place(**self.arena["zones"][self.order[self.n]], letter=4)
                self.start_up()
        super().turn()

    def zone(self, z, inside, dt):
        z["owner"] = self.own_team if inside else 12


# name: (text, UID of the mode, class, limit, minutes)
MODES = {
    "domination": ("Domination", "32D246155A84B74C000081A5896DB545", Domination, 750, 10),
    "occupy": ("Occupy", "32D246155B16ED5F0000E1F253397A48", Occupy, 250, 5),
    "zonecontrol": ("Zone Control", "4EF8D9875F2891120002D553BFFEDF15", Control, 5, 3),
}


def fits(mode, arena):
    """whether that mode can be played on that map"""
    return mode in MODES and arena in MAPS and mode in MAPS[arena]["modes"]


def closest(mode, arena):
    """that map, or the first one where the mode can be played"""
    return arena if fits(mode, arena) else next(a for a in MAPS if fits(mode, a))


def same_world(a, b):
    """the game only loads another world when it joins a match"""
    return MAPS[a]["world"] == MAPS[b]["world"]


def chosen():
    """(mode, map) to start with"""
    v = paths.load_json(FILE, {})
    if not isinstance(v, dict):
        v = {}
    m, p = os.environ.get("FR_MODE") or v.get("mode"), os.environ.get("FR_MAP") or v.get("arena")
    m = m if m in MODES else "domination"
    return m, closest(m, p if p in MAPS else "midway")


def store(mode, arena):
    if mode not in MODES or arena not in MAPS or not fits(mode, arena):
        raise ValueError("The selected mode and map are not compatible.")
    paths.save_json(FILE, dict(mode=mode, arena=arena))


def create(mode, arena, send, uid_table, pvp, where, **k):
    """Prepares the match (limit and duration) and returns the zones of the mode"""
    _, _, group, limit, minutes = MODES[mode]
    pvp.limit = int(os.environ.get("FR_LIMIT", limit))
    pvp.lasts = 60 * float(os.environ.get("FR_MINUTES", minutes))
    pvp.kills = False
    z = group(send, uid_table, pvp, where, **k)
    z.arena = MAPS[arena]
    z.returns = z.arena["returns"].get(mode, [])
    return z


def uids(mode, arena):
    return [MODES[mode][1], MAPS[arena]["uid"]]


def uid_bytes(u):
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16))


def op335(arena):
    """Active layer of the navigation mesh: [key, variant]. Without it the game does not load the mesh and climbing is impossible (the ledges come from there)"""
    key, variant = MAPS[arena]["mesh"]
    return b"\1" + varint(key) + varint(variant)


def change_table(b, mode, arena):
    """Puts world, mode and map in the op26 table generated with Domination and Times Square"""
    first = MAPS["times"]
    for a, n in zip((first["world"], MODES["domination"][1], first["uid"]), (MAPS[arena]["world"], *uids(mode, arena))):
        assert b.count(uid_bytes(a)) == 1
        b = b.replace(uid_bytes(a), uid_bytes(n))
    return b


def op26_mode(mode, arena):
    return b"\0\2" + b"".join(map(uid_bytes, uids(mode, arena)))


ICON = {"domination": 2015809202, "occupy": 2171751626, "zonecontrol": 3327647141}  # identifiers in the icon sheet of the game
KIND = {"domination": 3, "occupy": 5, "zonecontrol": 18}  # PvPGameModeType: picks the scoreboard of each mode (46 = one without its own)


def icon(mode, b):
    """puts in an op267 the kind of mode (third value), the points to win (byte 35: the arcs of the scoreboard) and the icon between the scores (the two empty texts at the end). Both indices of b take one byte"""
    t = f'mySpriteId = {ICON[mode]}, mySpritesheet = F"battlecat/ui/spritesheets/bc_ui_gamemode.spritesheet"'.encode()
    t = varint(len(t)) + t
    i = b.rindex(b"\0\0\2\0\0")
    assert i == 37
    return b[:2] + zz(KIND[mode]) + b[3:35] + zz(int(os.environ.get("FR_LIMIT", MODES[mode][3]))) + b[36:37] + t + t + b[39:]


def op267(i, b, mode):
    """mode, map and the map again (the drawing of the radar comes from it): positions i and i+1 of the table; b = the op267 of entry_messages.json"""
    b = icon(mode, b)
    return varint(i) + varint(i + 1) + b[2:16] + varint(i + 1) + b[17:]
