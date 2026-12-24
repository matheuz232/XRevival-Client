"""Profile of each player inside the server: what they chose, their own loadouts and the cooldowns of their abilities.
It arrives through the bridge (bridge.py) and is saved on the player's computer. Every connection has its own thread: the current profile is the one of that thread.
Without a profile (tests and launcher), attachments.py and loadouts.py use the files in state/."""

import json
import os
import threading

import paths

_L = threading.local()


def current():
    return getattr(_L, "p", None)


def use(p):
    _L.p = p


def whole(v, a, b, d):
    return v if isinstance(v, int) and not isinstance(v, bool) and a <= v <= b else d


class PlayerProfile:
    def __init__(self, selection=None, loadouts=None, title="Player", warn=None):
        self.warn = warn or (lambda **k: None)
        self.cooldowns = {}
        self.title = title
        self.receive(selection, loadouts)

    def receive(self, selection=None, loadouts=None):
        """data sent by the player: only what is known gets through"""
        from server import cosmetics
        from server import equipment as ER
        from server import loadouts as PR

        if selection is not None or not hasattr(self, "selection"):
            v = selection if isinstance(selection, dict) else {}
            f = whole(v.get("faction"), 0, 30, 2)
            a = v.get("fittings")
            self.selection = dict(
                faction=f if ER.ABILITIES.get(str(f)) else 2,
                loadout=whole(v.get("loadout"), 0, PR.BASE + PR.N - 1, 0),
                ability=whole(v.get("ability"), 0, 2, 0),
                character=whole(v.get("character"), 0, 2, 0),
                fittings=(
                    {u: {str(h): m for h, m in d.items() if str(h).isdigit() and (not m or isinstance(m, str))} for u, d in a.items() if isinstance(d, dict)}
                    if isinstance(a, dict)
                    else {}
                ),
                **cosmetics.clean(v),
            )
            if len(ER.OFFICIAL) <= self.selection["loadout"] < PR.BASE:
                self.selection["loadout"] = 0
        if loadouts is not None or not hasattr(self, "loadouts"):
            self.loadouts = PR.clean(loadouts)

    def store(self, **k):
        """a change made during the match (menus of the game): it stays and is sent to the player's computer"""
        for a, b in k.items():
            setattr(self, a, b)
        self.warn(**k)


def cooldowns():
    p = current()
    if p:
        return p.cooldowns
    try:
        with open(paths.state("cooldowns.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def set_cooldowns(R):
    p = current()
    if p:
        p.cooldowns = R
        return
    f = paths.state("cooldowns.json")
    with open(f + ".tmp", "w") as h:
        json.dump(R, h)
    os.replace(f + ".tmp", f)
