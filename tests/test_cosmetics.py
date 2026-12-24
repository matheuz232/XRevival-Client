"""Skins and outfits: the game accepts the messages (emulator) and what comes from outside is filtered."""

import struct

from gamefiles.emulator import Emulator
from server import attachments, cosmetics, equipment, profiles, tables, weapons

A = cosmetics
M = "6ACD23B05EDFC6A500033109DC46488C"  # M4A1
D = [u for u, d in A.SKINS.items() if d["weapon"] == M]
print(len(D), "M4A1 skins")
without = [weapons.title(d["weapon"]) for u, d in A.SKINS.items() if attachments.slot(d["weapon"], u) is None]
assert not without, set(without)
P = attachments.fitted(M, 0, dict(skins={M: D[0]}, fittings={}))
assert P[-1] == (D[0], len(attachments.WEAPONS[M]["sockets"]) - 1), P
assert attachments.clip(M, P) == attachments.clip(M, P[:-1])
p = profiles.PlayerProfile(
    dict(faction=9, character=1, skins={M: D[0], "x": D[0], M[::-1]: D[1]}, outfits={"9/1": next(iter(A.outfits_for("fac010_char037"))), "9/2": "nothing"})
)
assert p.selection["skins"] == {M: D[0]} and list(p.selection["outfits"]) == ["9/1"]
assert (
    equipment.clothes(p.selection) == next(iter(A.outfits_for("fac010_char037")))
    and equipment.clothes(p.selection | dict(character=2)) == equipment.CLOTHING[9][2]
)
e = Emulator()
n = [0]


def new_uid():
    n[0] += 1
    return "5844454649414E54%016X" % (0x500000000 + n[0])


k = equipment.Kit(2, 40, new_uid)
k.weapon(M, 0, P)
k.place(equipment.clothes(p.selection), 0, 0, 2)
e.uids = [bytes(16)] + [struct.pack("<QQ", 0xBEEF, i) for i in range(1, 90)]
for b in k.L:
    r = e.parse(153, b)
    assert r[1:] == (True, 1, 0), r
PEOPLE = [A.person(f, n) for f, d in tables.load("factions").items() for n, c in enumerate(d["characters"]) if c["outfit"]]
assert all(PEOPLE)
print("all fine:", len(k.L), "valid messages;", sum(len(A.outfits_for(p)) > 0 for p in PEOPLE), "characters with outfits")
