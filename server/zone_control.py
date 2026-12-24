"""Zone control with the five zones A-E and the original spawn points of the map (data/maps.json).
The player attacks: each pair of zones is taken to open the next and the spawn moves forward. What was taken is not lost.
From the game: 60 s per zone for a single player, 3 min match. FR_CAPTURE changes the 60 s. FR_EXTRA = seconds each zone adds (90; the real value is not known).
"""

import os

from server.capture import CONTROL, NOBODY, Capture
from server.match_state import IN_GAME

RIVAL = 1


class Control(Capture):
    SCORES = False  # here the point is each zone taken
    TAKES = 60
    KIND = CONTROL
    ROLES = (1, 2)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.extra = float(os.environ.get("FR_EXTRA", "90"))

    def charge(self):
        self.roles()
        self.phase = 0
        for f, L in enumerate(self.arena["phases"]):
            for i, n in enumerate(L):
                self.place(**self.arena["zones"][n], owner=RIVAL, title=n, phase=f, letter=i + 1, locked=f > 0)

    def new_one(self, pos):
        pass  # the zones of this mode are fixed

    def store(self):
        pass

    def restart(self):
        self.phase = 0
        for z in self.Z:
            z.update(owner=RIVAL, capture=NOBODY, prog=0.0, locked=z["phase"] > 0)
            self.send_to(z)

    def zone(self, z, inside, dt):
        if z["locked"] or z["owner"] == self.own_team:
            return
        if not inside:
            z["outside"] = z.get("outside", 0) + dt
            if z["prog"] and z["outside"] >= 30:
                z.update(prog=0.0, capture=NOBODY)  # 30 s with nobody inside: the progress is lost (wiki)
            return
        z["outside"] = 0
        z["capture"] = self.own_team
        z["prog"] += dt / self.take
        if z["prog"] < 1:
            return
        z.update(owner=self.own_team, capture=NOBODY, prog=0.0)
        self.send_to(z)
        self.pvp.point(self.own_team)
        if self.pvp.stage != IN_GAME:
            return
        self.pvp.extend(self.extra)
        if all(y["owner"] == self.pvp.mine for y in self.Z if y["phase"] == self.phase):
            self.phase += 1
            for y in self.Z:
                if y["phase"] == self.phase:
                    y["locked"] = False
                    self.send_to(y)
