"""The player's own loadouts ("Custom" tab of the C menu, with Edit): 10, saved in loadouts.json.
op190 works both ways: the game asks for the change and does not show it until the server returns it. Identifiers go inline upwards and as an index into the op26 table downwards.
  kind 0 erases, 1 sets, 2 removes, 3 equips, 4 marks the equipped one, 5 whole sheet, 6 name
  cell 0 primary, 1 secondary, 2 grenade, 4 and 5 attachments of each, 6 and 7 skin
In the rest of the server the own loadout n is number 10 + n (0-5 = official)."""

import json
import os

import paths
from server import profiles, tables, weapons
from server.proxy import rd_varint, varint

FILE = paths.state("loadouts.json")
N, BASE = 10, 10
MAX = 5  # loadouts, first number and most attachments per weapon
PUTS, REMOVES, EQUIP, MARK, SHEET, NAME_OF = 1, 2, 3, 4, 5, 6
PASSWORD = {4: ("weapon", "fittings"), 5: ("secondary", "fittings2")}
NAMES = (
    "Alpha",
    "Bravo",
    "Charlie",
    "Assault",
    "Support",
    "Defense",
    "Dark Zone Assault",
    "Dark Zone Support",
    "Dark Zone Defense",
    "Custom 10",
)  # the ones the game shows for each number (0-9)
OTHERS = (
    "DD5C99645E55979300030891AEDA3051",
    "6ACD23B05F5FDB5700042E7EA68EBA32",
    "6ACD23B05EE02ED30003EAB4FBB06551",
    "6ACD23B05FA87974000341C5CB55E892",
)  # AK47, P90, TAC50 and double-barrelled shotgun

CARRIED_PISTOLS = set(tables.weapon_groups()["Pistol"])
CARRIED = {u for group in tables.weapon_groups().values() for u in group}


def uid(n):
    return f"5844454649414E54{0x600000000 + n:016X}"


def number(u):
    return next((BASE + n for n in range(N) if uid(n) == u), None)


def zz(v):
    return varint((v << 1) ^ (v >> 63))


def factory():
    R = [{k: e[k] for k in ("weapon", "fittings", "secondary", "fittings2", "grenade")} for e in weapons.OFFICIAL_LOADOUTS]
    return R + [R[0] | dict(weapon=u, fittings=[]) for u in OTHERS]


def clean(L):
    """loadouts from outside: only weapons, attachments and grenades that exist"""
    from server import attachments

    G = {e["grenade"] for e in weapons.OFFICIAL_LOADOUTS}
    R = []
    for d, x in zip(factory(), L if isinstance(L, list) else []):
        if isinstance(x, dict):
            for a, k in PASSWORD.values():
                u, m = x.get(a), x.get(k)
                if isinstance(u, str) and u in CARRIED and (u in CARRIED_PISTOLS) == (a == "secondary"):
                    d[a] = u
                    d[k] = [y for y in m if isinstance(y, str) and attachments.slot(u, y) is not None][:MAX] if isinstance(m, list) else []
            if x.get("grenade") in G:
                d["grenade"] = x["grenade"]
            g = x.get("mounted")
            d["mounted"] = (
                {
                    u: [y for y in v if isinstance(y, str) and attachments.slot(u, y) is not None][:MAX]
                    for u, v in g.items()
                    if u in weapons.WEAPONS and isinstance(v, list)
                }
                if isinstance(g, dict)
                else {}
            )
        R.append(d)
    return R + factory()[len(R) :]


def fetch():
    if profiles.current():
        return json.loads(json.dumps(profiles.current().loadouts))
    L = paths.load_json(FILE, None)
    if not isinstance(L, list):
        L = factory()
    else:
        L = (L + factory()[len(L) :])[:N]
    if not os.path.isfile(FILE) or paths.load_json(FILE, None) != L:
        paths.save_json(FILE, L, indent=1)
    return L


def store(L):
    if profiles.current():
        return profiles.current().store(loadouts=L)
    paths.save_json(FILE, L, indent=1)


def _uid(m, p):
    lo, p = rd_varint(m, p)
    hi, p = rd_varint(m, p)
    return f"{hi:016X}{lo:016X}", p


def _zz(m, p):
    v, p = rd_varint(m, p)
    return (v >> 1) ^ -(v & 1), p


def read_request(m):
    """op190 from the game -> dict or None"""
    if m[:2] != b"\xbe\1":
        return None
    try:
        t, p = _zz(m, 2)
        e, p = _uid(m, p)
        n, p = _zz(m, p)
        c, p = _zz(m, p)
        o, p = _uid(m, p)
        q, p = _uid(m, p)
        z = m[p]
        l, _ = _zz(m, p + 1)
    except IndexError:
        return None
    return dict(kind=t, loadout=e, n=n, cell=c, object_uid=o, other=q, own=bool(z), rows=l)


def message(t, i_loadout=0, n=-1, cell=8, i_object=0, own=False, sheet=b"", rows=0):
    """op190 towards the game (same bytes as the emulator)"""
    return zz(t) + varint(i_loadout) + zz(n) + zz(cell) + varint(i_object) + b"\0" + bytes([own]) + zz(rows) + b"\1\1" + (sheet or b"\0" * 18)


def sheet(e, base):
    """(UIDs, body) of a whole sheet; base = next index of the table"""
    U = []

    def i(u):
        U.append(u)
        return varint(base + len(U) - 1)

    def weapon(a, k):
        u = i(e[a])
        L = e[k][:MAX]
        return u + varint(len(L)) + b"".join(map(i, L)) + b"\0\0"  # without skin or picture

    return U, b"\0\0\0\0\0\0\0\3" + weapon("weapon", "fittings") + weapon("secondary", "fittings2") + b"\0" + i(e["grenade"])


def change(n, cell, u):
    """the same as the editor of the game, from the launcher: 0 primary, 1 secondary, 2 grenade"""
    return edit(dict(kind=PUTS, n=n, cell=cell, object_uid=u, rows=0))


def edit(q):
    """applies an edit request and saves it. Returns [(kind, cell, object)] to confirm, or None if it is not valid"""
    from server import attachments

    L = fetch()
    n, c, u = q["n"], q["cell"], q["object_uid"]
    if q["rows"] or not 0 <= n < N or q["kind"] not in (PUTS, REMOVES):
        return None
    e = L[n]
    R = [(q["kind"], c, u)]
    if c in PASSWORD:
        a, k = PASSWORD[c]
        h = attachments.slot(e[a], u)
        if q["kind"] == REMOVES:
            if u not in e[k]:
                return None
            e[k] = [x for x in e[k] if x != u]
        else:
            if h is None:
                return None
            outside = [x for x in e[k] if attachments.slot(e[a], x) == h]
            e[k] = [x for x in e[k] if x not in outside] + [u]
            if len(e[k]) > MAX:
                return None
            R = [(REMOVES, c, x) for x in outside] + R
    elif q["kind"] == PUTS and c in (0, 1):
        a, k = PASSWORD[c + 4]
        if u not in attachments.WEAPONS:
            return None
        g = e.setdefault("mounted", {})
        g[e[a]] = e[k]  # each weapon remembers its attachments
        R = [(REMOVES, c + 4, x) for x in e[k]] + R
        e[a] = u
        e[k] = g.pop(u, None) or [m for m, _ in attachments.official(u)]
        R += [(PUTS, c + 4, x) for x in e[k]]
    elif q["kind"] == PUTS and c == 2:
        e["grenade"] = u
    else:
        return None
    store(L)
    return R
