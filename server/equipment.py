"""Original menus of the death screen (C = loadout, Z = faction) and delivery of the equipment over the network.
What the player picks is kept aside and applied on respawn, as in the original game:
  op190 = loadout picked (kind 3; the game sends 4 on its own the first time the menu opens)
  op2, action 0x10 = faction (0 ability of a faction, 1 faction to return with, 5 character to return with, 8 character of a faction)
The op153 are the same byte by byte as those of the emulator (tests/test_equipment.py)."""

import re

from server import attachments, cosmetics, loadouts, profiles, tables, weapons
from server.bots import CLOTHING, NAMES, op26, zz
from server.proxy import rd_varint, varint

OFFICIAL = weapons.OFFICIAL_LOADOUTS
FACTIONS, ABILITIES = tables.load("factions"), tables.abilities()
PRIMARY, SECONDARY, ABILITY, ULTRA, GRENADE = 0, 2, 3, 4, 5  # slots


def _uid(m, p):
    lo, p = rd_varint(m, p)
    hi, p = rd_varint(m, p)
    return f"{hi:016X}{lo:016X}", p


def uid_wire(u):
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16))


SELF = varint(1) + varint(0x5844454649414E54)  # the player's character, inline


def loadout(m):
    """op190 -> (kind, number of the official or own loadout, or None)"""
    q = loadouts.read_request(m)
    if not q:
        return None
    n = loadouts.number(q["loadout"])
    return q["kind"], next((i for i, e in enumerate(OFFICIAL) if e["uid"] == q["loadout"]), None) if n is None else n


def actions(m):
    """op2 -> [(number, kind, object1, faction, object2)] of its 0x10 actions"""
    R = []
    for x in re.finditer(rb"\x10([\x80-\xff]{0,4}[\0-\x7f])" + re.escape(SELF), m):
        try:
            n, _ = rd_varint(x[1], 0)
            k, p = rd_varint(m, x.end())
            a, p = _uid(m, p)
            if m[p : p + 2] != b"\0\0":
                continue
            f, p = rd_varint(m, p + 2)
            b, p = _uid(m, p)
        except IndexError:
            continue
        if not k & 1 and not f & 1:
            R.append((n, k >> 1, a, f >> 1, b))
    return R


def title(n):
    return (
        weapons.title(OFFICIAL[n]["weapon"])
        if n < loadouts.BASE
        else f"own {loadouts.NAMES[n - loadouts.BASE]} ({weapons.title(attachments.loadout(n)['weapon'])})"
    )


class Choice:
    """What was picked in the menus of the game, waiting for the next respawn"""

    def __init__(self):
        self.fresh = {}
        self.views = set()
        self.opened = self.edited = False

    def loadout(self, m):
        r = loadout(m)
        if not r or r[1] is None:
            return None
        if r[0] == loadouts.MARK and not self.opened:
            self.opened = True
            return None  # the automatic one of the first menu: it is not a choice
        self.opened = True
        self.fresh["loadout"] = r[1]
        return f"loadout {title(r[1])}"

    def faction(self, m):
        T = []
        for n, k, a, f, b in actions(m):
            if n in self.views:
                continue  # the game repeats them until they are confirmed
            self.views.add(n)
            F = FACTIONS.get(str(f))
            if not F:
                continue
            if k == 1:
                self.fresh["faction"] = f
                self.fresh["ability"] = next((i for i, u in enumerate(F["skills"]) if u == b), 0)
                T.append(f"faction {f}, ability {self.fresh['ability']}")
            elif k == 5:
                q = next((i for i, x in enumerate(F["characters"]) if x["uid"] == a), None)
                if q is not None:
                    self.fresh["character"] = q
                    T.append(NAMES[f][q] if f in NAMES else F["characters"][q]["id"])
        return ", ".join(T) or None

    def apply(self):
        """(before, now) of choice.json, already saved"""
        before = attachments.selection()
        now = {"faction": 2, "loadout": 0, "ability": 0} | before | self.fresh
        if self.fresh.get("faction", before.get("faction")) != before.get("faction") and "character" not in self.fresh:
            now["character"] = 0
        if self.fresh:
            self.fresh = {}
            attachments.store(now)
        return before, now


def clothes(e):
    """outfit of the chosen character"""
    u = cosmetics.outfit(e)
    if u:
        return u
    L = CLOTHING.get(e["faction"])
    return L[min(e.get("character") or 0, len(L) - 1)] if L else None


def op153(op, i_who, i, cat, slot_no, sub=()):
    """object with its attachments. i = (instance, model); sub = [(instance, model, slot)]. One-bit fields go in eights: every fourth attachment opens one more byte"""
    return (
        zz(op)
        + varint(i_who)
        + varint(i[0])
        + varint(i[1])
        + bytes.fromhex("0000000001000100002200")
        + zz(cat)
        + b"\0"
        + zz(slot_no)
        + varint(len(sub))
        + b"".join(varint(a) + varint(b) + b"\0" * (11 if k % 4 == 3 else 10) + b"\2" + zz(h) + b"\0" for k, (a, b, h) in enumerate(sub))
        + b"\0\0\0\xff"
    )


class Kit:
    """Gathers objects in a single op26 and their op153"""

    def __init__(self, who, base, instance):
        self.who, self.base, self.new_uid = who, base, instance
        self.U = []
        self.L = []

    def place(self, model, slot_no, op, cat, sub=()):
        i = self.base + len(self.U)
        self.U += [model, self.new_uid()]
        for u, _ in sub:
            self.U += [u, self.new_uid()]
        b = op153(op, self.who, (i + 1, i), cat, slot_no, [(i + 3 + 2 * k, i + 2 + 2 * k, h) for k, (_, h) in enumerate(sub)])
        self.L.append(b)
        return i + 1, b

    def weapon(self, u, slot_no, P):
        return self.place(u, slot_no, 0, 0, P)[0]

    def ability(self, o, slot_no):
        return self.place(o["object"], slot_no, 8, 5, [(o["module"], 0)] if o.get("module") else [])

    def op26(self):
        return op26(self.U)


def abilities(k, e):
    """abilities, Ultra and grenade; sets the cooldowns (profiles.py). Returns the index of the grenade (None = carries none)"""
    F = ABILITIES.get(str(e["faction"]))
    R = {}
    g = None
    if F and int(F["ultra"]["object"], 16):  # number 10 (prototype) comes empty
        H = F["abilities"]
        n = e.get("ability", 0)
        for o, r in zip(H[:2] if n > 1 else H[min(n, len(H) - 1) :][:1], (ABILITY, GRENADE)):
            R[o["definition"]] = k.ability(o, r)[1].hex()
        o = F["ultra"]
        R[o["definition"]] = k.ability(o, ULTRA)[1].hex()
        R["ultra"] = o["definition"]
        profiles.set_cooldowns(R)
    if e.get("ability", 0) < 2:
        g = k.place(attachments.loadout(e["loadout"])["grenade"], GRENADE, 8, 0)[0]
    return g


def uid_table(b26):
    """UIDs of the op26, in order (0 is index 0)"""
    n, p = rd_varint(b26, 1)
    T = []
    for _ in range(n):
        u, p = _uid(b26, p)
        T.append(u)
    return T


def entry(b26, b147, e, team=0):
    """op26 and op147 of the entry with what was chosen in the launcher, so that the menus show it as equipped."""
    f = e.get("faction", 2)
    F = FACTIONS.get(str(f))
    for k, q in (("skills", min(e.get("ability", 0), 1)), ("characters", e.get("character", 0) or 0)):
        L = F[k] if F else []
        if 0 < q < len(L):
            b26 = b26.replace(*(uid_wire(L[x]["uid"] if k == "characters" else L[x]) for x in (0, q)), 1)
    n = e.get("loadout", 0)
    b = bytearray(b147)
    b[FACTION_147 : FACTION_147 + 1] = zz(f)
    b[TEAM_147] = 2 * team
    if 0 < n < loadouts.BASE:
        b26 = b26.replace(uid_wire(OFFICIAL[0]["uid"]), uid_wire(OFFICIAL[n]["uid"]), 1)  # the own ones are marked later (op190 kind 4)
    return b26, bytes(b)


TEAM_147, FACTION_147 = 213, 234  # bytes of op147: team (0 or 1) and faction (tests/test_equipment.py checks them with the emulator)
