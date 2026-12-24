"""Charge of the Ultra of one player, with the rules of the game itself (data/ultra.json): waiting does not fill it, but kills, assists and playing for the objective do.
FR_ULTRA=SECONDS also fills it with time, from empty to full in that long (0 = always full)."""

import os
import time

from server import tables
from server.capture import NOBODY, inside
from server.match_state import varint, zz
from server.proxy import rd_varint

SECONDS = os.environ.get("FR_ULTRA")
NAMES = {"domination": "Domination", "occupy": "GameMode_101", "zonecontrol": "Control2"}  # our modes, as the rules of the game call them
QUIET = 12  # seconds without telling the charge after using one that is not held in the hand
LASTS = 45  # seconds until its new copy: the longest one lasts 40
AFTER = 3  # the same after putting away one that is held
LOOKS = 0.5  # seconds between two looks for rivals of the goggles


def op17(points):
    """property 38 of the character: points of the Ultra. 2 = index of the character, 2 = block of properties"""
    return b"\2\2" + varint(1 << 38) + zz(points)


def child(execution):
    """name of the first script that another one runs, from its own (two varints, as in op26): the game works it out in the same way"""
    low, p = rd_varint(execution, 0)
    return varint(low >> 32 << 32 | low * 100 + 1 & 0xFFFFFFFF) + execution[p:]


def op358(i, node):
    """answer of the server to that node of the script i (index of its name in the UID table); the first 2 = its owner is a character, without it the game drops it"""
    return b"\2\2" + varint(i) + zz(node) + b"\0\0"


def doing(z, team, mode=None):
    """what somebody of that team does for the objective by being in zone z, as the game calls it, or None"""
    if z.get("locked"):
        return None
    if z.get("contest"):
        return "Contesting"
    if z["owner"] == team:
        if mode == "occupy":
            return "DefendingGameMode_101"
        return "ReCapturing" if z["prog"] > 0 and z["capture"] not in (team, NOBODY) else None
    return "Capturing"


class Ultra:
    """send(op, body, text); fresh() = gives a new copy of the object, unspent; mode() = the mode being played; tell(text) = for the log"""

    def __init__(self, send, fresh, mode=lambda: None, tell=lambda text: None, watch=time.time):
        self.send, self.fresh, self.mode, self.tell, self.watch = send, fresh, mode, tell, watch
        self.rules = tables.load("ultra")
        self.most = self.rules["most"]
        self.points = 0.0
        self.shown = None  # last points told to the game
        self.owned = self.held = False
        self.began = self.renews = None  # when it was used and when the spent copy is changed for a new one
        self.told = self.t = watch()
        self.looks = None  # [node, index of its script, time of the next answer]
        self.last = {}

    def worth(self, event):
        """(points, least seconds between two)"""
        return self.rules["modes"].get(NAMES.get(self.mode()), {}).get(event) or self.rules["always"].get(event) or (0, 0)

    def delivered(self, empty=False):
        """the player has just received the object, new. empty = with another faction: from zero"""
        self.owned, self.shown, self.renews = True, None, None
        if empty:
            self.points = 0.0

    def zero(self):
        """another match"""
        self.points = 0.0

    def add(self, event, every=False):
        """something that charges it. every = it goes on for a while: it counts once per interval"""
        value, interval = self.worth(event)
        t = self.watch()
        if not value or not self.owned or every and t - self.last.get(event, -99) < interval:
            return
        self.last[event] = t
        self.points = min(self.most, self.points + value)

    def used(self):
        """they use it: back to zero"""
        t = self.watch()
        if self.renews and self.points < self.most:
            return  # the same use: some say so several times
        self.points, self.held = 0.0, False
        self.began, self.renews = t, t + LASTS
        self._show(t)

    def runs(self, script, execution, place):
        """that script of the Ultra begins (uid and name of this execution); place(name) = puts it in the UID table and says where.
        The goggles look for rivals twice a second and wait 5 s for an answer to each look: without the first one the game puts them away halfway"""
        node = self.rules.get("pulses", {}).get(script)
        self.looks = None if node is None else [node, place(child(execution)), self.watch() + LOOKS]

    def _answer(self, t, holds):
        if not holds and t - self.began > 1:
            self.looks = None
        elif t >= self.looks[2]:
            self.looks[2] += LOOKS
            self.send(358, op358(self.looks[1], self.looks[0]), "op358 answer to a look of the goggles")

    def _spent(self, t, holds):
        """the meter of the game follows the bullets of the copy: a used one never fills again"""
        if holds:
            self.held, self.renews = True, t + AFTER
        elif self.held:
            self.held = False
            self.tell(f"the Ultra was in the hand for {t - self.began:.1f} s")
        elif t >= self.renews:
            self.renews = self.shown = None
            self.fresh()

    def turn(self, playing, zones=(), pos=None, team=0, holds=False):
        """playing = alive and with the match under way; holds = the Ultra is the weapon in the hand"""
        t = self.watch()
        dt, self.t = min(1, t - self.t), t
        if not self.owned:
            return
        if self.looks:
            self._answer(t, holds)
        if self.renews:
            self._spent(t, holds)
        if playing and pos:
            z = next((z for z in zones if inside(z, pos)), None)
            event = z and doing(z, team, self.mode())
            if event:
                self.add(event, True)
        if SECONDS is not None:
            self.points = min(self.most, self.points + (self.most * dt / float(SECONDS) if float(SECONDS) else self.most))
        in_use = self.renews and (holds or t - self.began < QUIET)
        if int(self.points) != self.shown and not in_use and (self.shown is None or t - self.told >= 0.25):
            self._show(t)

    def _show(self, t):
        self.shown, self.told = int(self.points), t
        self.send(17, op17(self.shown), f"op17 Ultra {self.shown}/{self.most}")
