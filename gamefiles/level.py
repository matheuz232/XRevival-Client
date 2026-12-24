"""Zones, spawn points and doors of every map, from the baked levels of the installed game."""

import collections
import math
import re

from gamefiles import bv2

BAKED = "battlecat/baked_maps/"
# The game keeps its maps in three worlds, and loads one when it joins a match. World: {short name used everywhere: sheet of the map}
WORLDS = {
    "1246CAC96373D7F60004B07352021EB0": {
        "midway": "map_coneyisland_escort",
        "daytona": "map_street_race",
        "zoo": "map_nationalzoo",
        "times": "map_timessquare",
        "foundry": "map_foundry",
        "signal": "map_signal",
        "jorvik": "map103",
    },
    "3668D4135E956C9F00031B698F4DFE2F": {
        "arena": "map_arena",
        "attica": "map301",
        "dumbo": "map_brooklyn",
        "echelon": "map302",
        "emporium": "map_broadway",
        "liberty": "map_libertyisland",
        "mayday": "map_mayday",
        "nudleplex": "map_nudle",
        "pueblito": "map_washington_memorial",
        "showtime": "map_broadcast_center",
        "clubhouse": "map303",
        "rockefeller": "map_rockefeller",
        "waterfront": "map_waterfront",
        "airspace": "map_aerospace",
        "mykonos": "map104",
        "barrio": "map108",
    },
    "71D852A85FB2F6030004321A380434F7": {
        "westend": "map_westend",
        "forest": "map304",
        "killstar": "map308",
        "razia": "map307",
        "skellcity": "map105",
        "carlyle": "map106",
        "skellcomplex": "map_bunker",
        "esperanza": "map305",
        "himalaya": "map212",
    },
}
MAPS = {short: sheet for maps in WORLDS.values() for short, sheet in maps.items()}
DOMINATION, OCCUPY, ZONE_CONTROL = 3, 5, 18  # PvPGameModeType
START_SECTORS = (1, 2)  # where each team starts; the following ones are the places to return to
ATTACK_SECTORS, DEFENCE_SECTORS = (3, 5, 7), (4, 6, 8)  # one per phase of Zone Control
OCCUPY_SCRIPT, CONTROL_SCRIPT = "scr_pvp_hdp.mscript", "scr_pvp_ctrl2.mscript"
OCCUPY_ZONES, CONTROL_PHASES = 171, (204, 205, 206)  # inputs of those scripts that list their zones, in order
DOORWAY = 1.6  # metres around a barrier where the door it belongs to can be
SPAWN_AREA = 120
FAR = 300  # metres from the zones of a map from where a point is not of that map
LOWEST_ZONE = 1.8  # metres; some have no height of their own
MARKS = (b"coreVolume", b"spawnPointType", b"spawn_barrier", b"oor", b"Interactable", b"Elevator_Gate", b"scr_pvp_")


def folder(world):
    return f"{BAKED}{world.lower()}/"


def _position(node):
    rows = [bv2.floats(r) for r in node["matrix"][:3]]
    return [r[3] for r in rows], rows


def _entities(archive, world):
    """(uid of the layer it belongs to, entity)"""
    for name in archive:
        if not name.startswith(folder(world)) or not name.endswith((".mbucket", ".mbakedlevel")):
            continue
        data = archive.read(name)
        if not any(m in data for m in MARKS):
            continue
        tag = re.search(r"\[([0-9a-f]{32})\]\.mbucket$", name)
        try:
            nodes = bv2.read(data)
        except ValueError:
            continue
        for node in nodes:
            if isinstance(node, dict) and isinstance(node.get("matrix"), list) and isinstance(node.get("uid"), tuple):
                if len(node["uid"]) == 4 and all(isinstance(r, tuple) and len(r) == 4 for r in node["matrix"][:3]):
                    yield tag and tag[1].upper(), node


def _opens(name):
    """Doors, gates and breakable panels that close a spawn room; not their frames nor the doors that never move."""
    lower = name.lower()
    if any(x in lower for x in ("frame", "static", "fake")):
        return False
    return "door" in lower or "interact" in lower or "gate" in lower


def _letter(node):
    """A-E when it is a capture zone with its letter"""
    volume = node.get("coreVolume")
    modifiers = volume.get("modifiers") if isinstance(volume, dict) else None
    label = next((m.get("myLabel") for m in modifiers or [] if isinstance(m, dict) and m.get("type") == "VolumeModifier_CapturePoint"), None)
    return "ABCDE"[label - 1] if label and 1 <= label <= 5 else None


def _zone(node):
    """Outline, floor and height of a volume"""
    (x, y, z), rows = _position(node)
    volume = node["coreVolume"]
    points, height = volume.get("vertices"), bv2.floats(volume["scale"])[1]
    if points:
        points = [bv2.floats(p) for p in points]
    else:  # a box: one metre wide before its scale, with its position in the middle
        points = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
        y -= height / 2
    outline = [[round(x + rows[0][0] * a + rows[0][2] * b, 2), round(z + rows[2][0] * a + rows[2][2] * b, 2)] for a, b in points]
    return {"position": [round(v, 2) for v in (x, y, z)], "height": round(max(height, LOWEST_ZONE), 2), "outline": outline, "uid": bv2.uid(node["uid"])}


class _World:
    """What there is in one world, sorted by what it is for"""

    def __init__(self, archive, world):
        self.volumes, self.scripts = {}, []
        self.spawns, self.barriers, self.doors = [], [], []
        seen = set()
        for tag, node in _entities(archive, world):
            uid, name = bv2.uid(node["uid"]), str(node.get("name", ""))
            if uid in seen:
                continue
            seen.add(uid)
            script = str(node.get("resource") or "").lower().rsplit("/", 1)[-1]
            if script in (OCCUPY_SCRIPT, CONTROL_SCRIPT):
                self.scripts.append((tag, script, node.get("scriptInput") or {}))
            elif isinstance(node.get("coreVolume"), dict):
                self.volumes[uid] = tag, node
            elif "spawnPointType" in node:
                position, rows = _position(node)
                sectors = {(c.get("gameModeType"), c.get("sectorType")) for c in node.get("components") or [] if isinstance(c, dict)}
                heading = round(math.degrees(math.atan2(rows[0][2], rows[2][2])))
                self.spawns.append((tag, sectors, position, [*(round(v, 2) for v in position), heading]))
            elif "spawn_barrier" in name.lower() or "spawn_barrier" in script:
                self.barriers.append((uid, _position(node)[0]))
            elif _opens(name):
                self.doors.append((uid, _position(node)[0]))

    def listed(self, script, field):
        """uids of the zones a script lists in one of its inputs"""
        return [bv2.uid(u) for u in script.get(field) or [] if isinstance(u, tuple) and len(u) == 4]

    def letters(self, tag):
        """{uid: letter} of the capture zones of a map"""
        return {uid: _letter(node) for uid, (t, node) in self.volumes.items() if t == tag and _letter(node)}


def _map(world, tag):
    """zones, phases and scripts of one map. The three-zone maps bring five more zones for Occupy: 1 to 5"""
    letters = world.letters(tag)
    zones = {letter: _zone(world.volumes[uid][1]) for uid, letter in letters.items()}
    scripts = {name: inputs for t, name, inputs in world.scripts if t == tag}
    m = {"zones": dict(sorted(zones.items()))}
    if CONTROL_SCRIPT in scripts:
        found = ["".join(sorted(letters[u] for u in world.listed(scripts[CONTROL_SCRIPT], field))) for field in CONTROL_PHASES]
        return m | {"phases": found, "domination": "ACE", "occupy": "ABCDE"}
    places = [u for u in world.listed(scripts[OCCUPY_SCRIPT], OCCUPY_ZONES) if u in world.volumes]
    m["zones"] |= {str(n): _zone(world.volumes[u][1]) for n, u in enumerate(places, 1)}
    return m | {"phases": [], "domination": "ABC", "occupy": "".join(map(str, range(1, len(places) + 1)))}


def _build_world(archive, uid, sheets):
    """maps and doors of one world"""
    world = _World(archive, uid)
    by_layer = {sheets[m]["uid"]: m for m in WORLDS[uid]}
    maps = {m: {**sheets[m], "world": uid, **_map(world, sheets[m]["uid"])} for m in WORLDS[uid]}
    centres = [(z["position"], m) for m, found in maps.items() for z in found["zones"].values()]

    def owner(tag, p):
        if tag in by_layer:
            return by_layer[tag]
        distance, m = min((math.dist(centre, p), m) for centre, m in centres)
        return m if distance < FAR else None

    spawns = collections.defaultdict(list)
    for tag, sectors, position, spot in world.spawns:
        m = owner(tag, position)
        for kind, sector in sectors if m else ():
            spawns[m, kind, sector].append(spot)
    for m, found in maps.items():
        if found["phases"]:
            found["attack"] = [spawns[m, ZONE_CONTROL, s] for s in ATTACK_SECTORS]
            found["defence"] = [spawns[m, ZONE_CONTROL, s] for s in DEFENCE_SECTORS]
            found["returns"] = {}
            continue
        found["attack"], found["defence"] = ([spawns[m, DOMINATION, s]] for s in START_SECTORS)
        found["returns"] = {}
        for mode, kind in (("domination", DOMINATION), ("occupy", OCCUPY)):
            points = [p for (a, k, s), listed in spawns.items() if (a, k) == (m, kind) and s and s not in START_SECTORS for p in listed]
            found["returns"][mode] = sorted(map(list, set(map(tuple, points))))
    gates = {m: [] for m in maps}
    for barrier, p in world.barriers:
        m = min((math.dist(centre, p), m) for centre, m in centres)[1]
        points = [s for side in ("attack", "defence") for phase in maps[m][side] for s in phase]
        if not any(math.hypot(s[0] - p[0], s[2] - p[2]) < SPAWN_AREA for s in points):
            continue
        leaves = [d for d in world.doors if math.hypot(d[1][0] - p[0], d[1][2] - p[2]) < DOORWAY and abs(d[1][1] - p[1]) < 3]
        for u, q in [(barrier, p), *leaves]:
            entry = [u, *(round(v, 3) for v in q)]
            if entry not in gates[m]:
                gates[m].append(entry)
    return maps, gates


def build(archive, sheets):
    """sheets = {short name: {"uid": ...}}. Returns (maps with their zones and spawn points, doors)."""
    maps, doors = {}, {}
    for world in WORLDS:
        found, gates = _build_world(archive, world, sheets)
        maps |= found
        doors |= gates
    return maps, doors
