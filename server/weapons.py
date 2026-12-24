"""Original numbers of the weapons (data/weapons.json): damage by distance, head, fire rate and magazine."""

import os

from server import tables

WEAPONS = tables.load("weapons")
FIXED = os.environ.get("FR_DAMAGE")  # the same damage for all
M4 = "6ACD23B05E72824C00032D52D965FED5"  # player_weapon_bc_assaultrifle_m4a1_item
BOTS = {"6ACD23B05E72824C00032D52D965FED5": 30}  # weapon -> weight when bots pick one
OFFICIAL_LOADOUTS = [dict(e, fittings=e["primary_attachments"], fittings2=e["secondary_attachments"], weapon=e["primary"]) for e in tables.load("loadouts")]
for e, p in zip(OFFICIAL_LOADOUTS, (15, 25, 12, 6, 5, 7)):
    BOTS[e["weapon"]] = p  # M4A1, MP5A2, M249, M870, M44, MK20
PISTOLS = {e["secondary"] for e in OFFICIAL_LOADOUTS}


def sheet(u):
    return WEAPONS.get(u) or WEAPONS[M4]


def title(u):
    a = sheet(u)
    return tables.text(a["title"]) or a["id"]


def damage(u, dist=0, head=False):
    a = sheet(u)
    d = float(FIXED) if FIXED else a["damage"][0 if dist <= a["ranges"][0] else 1 if dist <= a["ranges"][1] else 2]
    return round(d * (float(os.environ.get("FR_HEAD") or a["head"]) if head else 1))


def pellets(u):
    return 6 if sheet(u)["group"] == "Shotgun" else 1  # only for bots: the game reports yours one by one
