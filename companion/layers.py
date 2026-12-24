"""Which streaming layers of the world each map needs. The rest of the world stays off: all together fill the graphics card."""

import os

LIGHT = os.environ.get("FR_SCENERY") == "light"


def choose(uid, names, maps, light=LIGHT):
    """(layers to switch on, layers to switch off), by their place in names. uid = that of the map, or how it begins"""
    names = [(n or "").upper() for n in names]
    kinds = ("layers", "light_layers")
    wanted = next((m[kinds[light]] for m in maps.values() if m["uid"].startswith(uid.upper())), None)
    chosen = [i for i, n in enumerate(names) if n and (n in wanted if wanted else n.startswith(uid.upper()))]
    known = {layer for m in maps.values() for kind in kinds for layer in m[kind]}
    return chosen, [i for i, n in enumerate(names) if n in known and i not in chosen] if chosen else []
