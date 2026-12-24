"""Weapon skins and character outfits (data/skins.json and data/outfits.json).
What was chosen is in choice.json: "skins": {weapon: skin}, "outfits": {"faction/character": outfit}. A skin is one more attachment, in the last slot of the weapon.
"""

from server import tables

TAG, KIND = "Skin", "skin"
SKINS, OUTFITS = tables.load("skins"), tables.load("outfits")


def person(fac, n):
    """facNNN_charNNN of character n of a faction"""
    L = tables.load("factions").get(str(fac), {}).get("characters") or []
    garment = OUTFITS.get(L[min(n or 0, len(L) - 1)]["outfit"]) if L else None
    return garment and garment["character"]


def outfits_for(p):
    return {u: a for u, a in OUTFITS.items() if a["character"] == p}


def skin(e, weapon):
    u = (e.get("skins") or {}).get(weapon)
    return u if u in SKINS and SKINS[u]["weapon"] == weapon else None


def outfit(e):
    """the one chosen for the character in use, or None (the default one)"""
    f, n = e.get("faction"), e.get("character") or 0
    u = (e.get("outfits") or {}).get(f"{f}/{n}")
    return u if u in OUTFITS and OUTFITS[u]["character"] == person(f, n) else None


def clean(e):
    """what comes from outside"""
    d, a = e.get("skins"), e.get("outfits")
    return dict(
        skins={k: v for k, v in d.items() if isinstance(v, str) and v in SKINS and SKINS[v]["weapon"] == k} if isinstance(d, dict) else {},
        outfits=(
            {k: v for k, v in list(a.items())[:60] if isinstance(k, str) and len(k) < 8 and isinstance(v, str) and v in OUTFITS} if isinstance(a, dict) else {}
        ),
    )
