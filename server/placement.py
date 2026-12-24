"""Hold the player where they appear while the game loads the floors. The game lets go before having them: the character sinks and gets stuck underneath.
It switches off as soon as they walk a few steps on firm ground: after that they are never moved."""

import math
import time

SINKS, STEPS, EVERY, CAP = 1.0, 1.5, 0.4, 60  # metres below, metres walked, seconds between notices and cap


class Placement:
    def __init__(self, watch=time.time):
        self.watch = watch
        self.spot = None
        self.active = self.seen = False
        self.tries = 0
        self.t0 = self.another = 0

    def places(self, spot):
        """has just appeared (or has just been sent) at spot"""
        self.spot = spot
        self.active = True
        self.seen = False
        self.tries = 0
        self.t0 = self.watch()
        self.another = self.t0 + 1

    def drop(self):
        self.active = False

    def near(self, p):
        return bool(self.spot and p) and math.hypot(p[0] - self.spot[0], p[2] - self.spot[2]) < STEPS

    def look(self, p):
        """True if they have to be put back on their spot"""
        t = self.watch()
        if not self.active or not p:
            return False
        if t > self.t0 + CAP:
            self.active = False
            return False
        deep = p[1] < self.spot[1] - SINKS
        if self.near(p):
            self.seen = True
        elif self.seen and not deep:
            self.active = False
            return False  # walks on their own
        if t < self.another or self.seen and not deep:
            return False
        self.another = t + EVERY
        self.tries += 1
        return True
