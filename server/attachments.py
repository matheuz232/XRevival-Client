"""Original attachments of each weapon (data/weapons.json and data/attachments.json): where they go, what they do and which ones each official loadout carries.
What the player chose is in choice.json: "fittings": {weapon: {slot: attachment}}; without it, those of the official loadout."""

import json
import os

import paths
from server import cosmetics, loadouts, profiles, tables, weapons

CHOICE = paths.state("choice.json")
SLOTS = dict(  # kind of attachment -> name, in the order of the menu
    UI_Optic="Sight",
    UI_Muzzle="Muzzle",
    UI_Barrel="Barrel",
    UI_Underbarrel="Foregrip",
    UI_Magazine="Magazine",
    UI_TriggerGrip="Grip",
    UI_Buttstock="Stock",
)


def _attachments():
    A = {}
    for u, d in tables.load("attachments").items():
        effects = [(tables.text(t) or e, how, v) for e, how, v, t in d["effects"]]
        A[u] = dict(id=d["id"], title=d["title"], tags=d["tags"], effects=effects, kind=next((t for t in d["tags"] if t.startswith("UI_")), None))
    for u, d in cosmetics.SKINS.items():  # skins, as an attachment that changes nothing
        A[u] = dict(id=d["id"], title=d["title"], tags=[cosmetics.TAG], effects=[], kind=cosmetics.KIND)
    return A


WEAPONS, ATTACHMENTS = tables.load("weapons"), _attachments()
# effect -> (key of its name in the launcher, "effect.*", and whether more is better)
EFFECTS = {
    "Weapon Damage": ("damage", 1),
    "Headshot Damage": ("head", 1),
    "Rate of Fire": ("rpm", 1),
    "Short Range": ("short_range", 1),
    "Medium Range": ("medium_range", 1),
    "Ammunition Capacity": ("bullets", 1),
    "Extra Magazines": ("magazines", 1),
    "Reload Speed": ("reload", 1),
    "ADS Speed": ("aim_time", 0),
    "Sprint-Shoot Time": ("sprint_to_shoot", 1),
    "Vertical Recoil Control": ("vertical_recoil", 0),
    "Horizontal Recoil Control": ("horizontal_recoil", 0),
    "Recoil Recovery": ("recoil_recovery", 1),
    "ADS Stability": ("stability", 1),
    "ADS Flinch Control": ("flinch", 1),
    "Movement Speed": ("speed", 1),
    "ADS Walking Speed": ("aim_speed", 1),
    "Min Spread": ("spread", 0),
    "Magnification": ("zoom", 1),
}


def selection():
    if profiles.current():
        return json.loads(json.dumps(profiles.current().selection))
    try:
        with open(CHOICE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def fits(weapon, kind):
    """[(attachment, slot, level)] of that kind that fit the weapon, by unlock level"""
    return [(m, h, n) for m, h, n in WEAPONS.get(weapon, {"attachments": []})["attachments"] if h is not None and ATTACHMENTS[m]["kind"] == kind]


def slot(weapon, m):
    """slot of the weapon where it fits: the one in its list or, if it is not there (the M44 booster), by tags"""
    a = WEAPONS.get(weapon)
    h = next((h for x, h, _ in a["attachments"] if x == m), None) if a else None
    if h is None and a and m in ATTACHMENTS:
        h = next((i for i, (_, e) in enumerate(a["sockets"]) if set(e) & set(ATTACHMENTS[m]["tags"])), None)
    return h


def names(weapon, kind):
    """[(attachment, name)] of one kind for the menus; if two share a name, the second gets II"""
    R, V = [], {}
    for m, _, _ in fits(weapon, kind):
        n = tables.text(ATTACHMENTS[m]["title"])
        V[n] = V.get(n, 0) + 1
        R.append((m, n + (" " + "I" * V[n] if V[n] > 1 else "")))
    return R


def loadout(n):
    """loadout sheet: 0-5 official, 10-19 the player's own"""
    return loadouts.fetch()[n - loadouts.BASE] if n >= loadouts.BASE else weapons.OFFICIAL_LOADOUTS[n]


def weapons_of(n):
    e = loadout(n)
    return e["weapon"], e["secondary"]


def pick(weapon, loadout, kind, m):
    """saves the attachment m (None = none) of that kind; the rest of the weapon stays as it was"""
    if loadout >= loadouts.BASE:
        return _choose_own(weapon, loadout - loadouts.BASE, kind, m)
    v = selection()
    P = {str(h): x for x, h in fitted(weapon, loadout, v) if ATTACHMENTS[x]["kind"] != cosmetics.KIND}
    for k, x in list(P.items()):
        if ATTACHMENTS[x]["kind"] == kind:
            del P[k]
    if m:
        P[str(slot(weapon, m))] = m
    v.setdefault("fittings", {})[weapon] = P
    store(v)


def _choose_own(weapon, n, kind, m):
    L = loadouts.fetch()
    e = L[n]
    k = "fittings" if e["weapon"] == weapon else "fittings2"
    e[k] = [x for x in e[k] if ATTACHMENTS[x]["kind"] != kind] + ([m] if m else [])
    e[k] = e[k][-loadouts.MAX :]
    loadouts.store(L)  # when they do not fit, the oldest one goes


def forget(weapon):
    v = selection()
    (v.get("fittings") or {}).pop(weapon, None)
    store(v)


def store(v):
    if profiles.current():
        return profiles.current().store(selection=v)
    with open(CHOICE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(v, f)
    os.replace(CHOICE + ".tmp", CHOICE)


def placed(weapon, loadout, kind):
    return next((m for m, _ in fitted(weapon, loadout) if ATTACHMENTS[m]["kind"] == kind), None)


def official(weapon, n=None):
    """[(attachment, slot)] of the official loadout. Pistols change with the loadout. With an own loadout, its own"""
    L = weapons.OFFICIAL_LOADOUTS if n is None else [loadout(n)]
    for a, x in (("weapon", "fittings"), ("secondary", "fittings2")):
        for e in L:
            if e[a] == weapon:
                return [(m, slot(weapon, m)) for m in e[x] if slot(weapon, m) is not None]
    return []


def fitted(weapon, loadout=None, el=None):
    """[(attachment, slot)] on the player's weapon"""
    v = selection() if el is None else el
    u = cosmetics.skin(v, weapon)
    D = [(u, slot(weapon, u))] if u and slot(weapon, u) is not None else []
    p = None if (loadout or 0) >= loadouts.BASE else (v.get("fittings") or {}).get(weapon)
    if p is None:
        return official(weapon, loadout) + D
    return [(m, int(h)) for h, m in p.items() if m and slot(weapon, m) == int(h) and ATTACHMENTS[m]["kind"] != cosmetics.KIND] + D


def add_up(P, effect, group):
    return sum(v for m, _ in P for e, c, v in ATTACHMENTS[m]["effects"] if e == effect and c == group)


def clip(weapon, P):
    return max(1, round((weapons.sheet(weapon)["clip"] or 30) + add_up(P, "Ammunition Capacity", "add")))


def reserve(weapon, P):
    return clip(weapon, P) * round((weapons.sheet(weapon).get("spare_clips") or 4) + add_up(P, "Extra Magazines", "add"))


def damage(weapon, P, dist=0, head=False):
    """damage with what the attachments change: damage and ranges"""
    a = weapons.sheet(weapon)
    c, m = a["ranges"]
    d = weapons.damage(
        weapon,
        0 if dist <= c * (1 + add_up(P, "Short Range", "percent")) else (c + m) / 2 if dist <= m * (1 + add_up(P, "Medium Range", "percent")) else 1e9,
        head,
    )
    return round(d * (1 + add_up(P, "Weapon Damage", "percent")) * (1 + add_up(P, "Headshot Damage", "percent") * head))


def summary(m):
    """[(effect, amount, good)] of what an attachment does. "hidden" and "quiet" are about showing up on the minimap when firing"""
    R = []
    for e, how, v in ATTACHMENTS[m]["effects"]:
        if e.startswith("Minimap"):
            if e.endswith("Range"):
                R.append(("hidden" if v < 0.01 else "quiet", "", True))
        elif e in EFFECTS:
            amount = f"{v:g}x" if e == "Magnification" else f"{100 * v:+g} %" if how == "percent" else f"{v:+g}"
            R.append((EFFECTS[e][0], amount, (v > 0) == bool(EFFECTS[e][1])))
    return R
