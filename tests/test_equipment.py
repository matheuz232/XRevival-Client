"""server/equipment.py: op153 and reading the real messages of the menus."""

import itertools
import struct

from gamefiles.emulator import Emulator
from gamefiles.wire import uid_memory
from server import attachments
from server import equipment as ER
from server import tables

N = 300
e = Emulator()


def accepted(k):
    """the game reads op153 with the table as it stands after op26"""
    e.uids = [bytes(16)] + [struct.pack("<QQ", 0xDD, i) for i in range(1, N)] + [uid_memory(u) for u in k.U]
    r = e.parse(153, k.L[0])
    assert r[1:] == (True, 1, 0), (k.L[0].hex(), r)


# weapons with attachments, in both slots
for n, d in enumerate(ER.OFFICIAL):
    for u, slot_index in ((d["weapon"], 0), (d["secondary"], 2)):
        P = attachments.fitted(u, n, {})
        k = ER.Kit(2, N, lambda c=itertools.count(): "5844454649414E54%016X" % (0x400000000 + next(c)))
        k.weapon(u, slot_index, P)
        accepted(k)
        assert ER.rd_varint(k.op26(), 1)[0] == len(k.U)
print("weapons fine")
for f, F in ER.ABILITIES.items():
    if f == "10":
        continue  # prototype, empty
    for o, slot_index in [(h, 3) for h in F["abilities"]] + [(F["ultra"], 4)]:
        k = ER.Kit(2, N, lambda: "5844454649414E540000000400000001")
        k.ability(o, slot_index)
        accepted(k)
for d in ER.OFFICIAL:
    k = ER.Kit(2, N, lambda: "5844454649414E540000000400000001")
    k.place(d["grenade"], 5, 8, 0)
    accepted(k)
print("abilities, Ultras and grenades fine")
# real messages
E = ER.Choice()
M4 = bytes.fromhex("be0108cedde2d38d81c001a8fccdfb95acdbaaec010110" + "00" * 8)
MP5 = bytes.fromhex("be0106dee4dfa8f985c001b2fccdfb95acdbaaec010110" + "00" * 8)
assert ER.loadout(M4) == (4, 0) and ER.loadout(MP5) == (3, 1), (ER.loadout(M4), ER.loadout(MP5))
assert E.loadout(M4) is None and not E.fresh
assert E.loadout(MP5) and E.fresh == {"loadout": 1}
m = bytes.fromhex(
    "00" * 47
    + "100901d49c85cae4a891a25810c0bef3c5a9e7be008e8e8b92d696afebeb00000016"
    + "00" * 46
    + "100a01d49c85cae4a891a258000000000016"
    + "00" * 62
    + "100b01d49c85cae4a891a258020000000016"
    + "00" * 62
    + "100c01d49c85cae4a891a2580ac0bef3c5a9e7be018e8e8b92d696afebeb010000160000"
)
A = ER.actions(m)
assert [(n, k, f) for n, k, _, f, _ in A] == [(9, 8, 11), (10, 0, 11), (11, 1, 11), (12, 5, 11)], A
print(E.faction(m), E.fresh)
assert E.fresh["faction"] == 11 and E.faction(m) is None
print("clothes", ER.clothes({"faction": 11, "character": E.fresh["character"]}))
print("all fine")
# entry: op26 and op147 with what was chosen
J = dict(tables.entry_messages())
b26, b147 = J[26], J[147]
from gamefiles.emulator import Emulator
from gamefiles.wire import uid_memory

for own_team, fac, ability_id, per in ((0, 2, 0, 0), (3, 11, 1, 2), (5, 4, 1, 1)):
    x, y = ER.entry(b26, b147, dict(loadout=own_team, faction=fac, ability=ability_id, character=per))
    e = Emulator()
    e.uids = [uid_memory(u) for u in ER.uid_table(x)]
    r = e.parse(147, y)
    assert r[1:] == (True, 1, 0), r
    q = r[0]
    F = ER.FACTIONS[str(fac)]
    assert (
        e.read(q + 0xDD0, 16) == uid_memory(ER.OFFICIAL[own_team]["uid"])
        and e.read_u32(q + 0x790) == fac
        and e.read(q + 0x798 + 16 * fac, 16) == uid_memory(F["skills"][ability_id])
        and e.read(q + 0x988 + 16 * fac, 16) == uid_memory(F["characters"][per]["uid"])
    ), (own_team, fac)
print("entry fine")
