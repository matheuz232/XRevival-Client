"""server/loadouts.py: op190, reading the real messages of the editor, and editing."""

import os
import tempfile

from gamefiles.emulator import Emulator
from gamefiles.wire import uid_memory
from server import attachments
from server import equipment as ER
from server import loadouts as P
from server import weapons

P.FILE = os.path.join(tempfile.mkdtemp(), "loadouts.json")
e = Emulator()
T = ["5844454649414E540000000900000%03X" % k for k in range(60)]
e.uids = [bytes(16), b"\1" * 16] + [uid_memory(u) for u in T]


def emu(b):
    p, ok, val, spare = e.parse(190, b)
    assert ok and spare == 0, (b.hex(), ok, val, spare)
    return p


p = emu(P.message(P.PUTS, n=2, cell=4, i_object=9, own=True))
assert (e.read_u32(p + 0x10), e.read_u32(p + 0x28), e.read_u32(p + 0x34), e.read_u32(p + 0x30), e.read(p + 0x2C, 1)) == (1, 2, 4, 0, b"\1") and e.read(
    p + 0x38, 16
) == uid_memory(T[7])
p = emu(P.message(P.MARK, 5, own=True))
assert e.read_u32(p + 0x10) == 4 and e.read(p + 0x18, 16) == uid_memory(T[3]) and e.read(p + 0x2C, 1) == b"\1"
# whole sheet
for n, x in enumerate(P.fetch()):
    U, f = P.sheet(x, 2)
    assert len(U) == 3 + len(x["fittings"]) + len(x["fittings2"])
    e.uids = [bytes(16), b"\1" * 16] + [uid_memory(u) for u in U]
    p = emu(P.message(P.SHEET, n=n, own=True, sheet=f)) + 0x78
    L = lambda o: [e.read(e.read_u64(p + o) + 16 * k, 16) for k in range(e.read_u32(p + o + 8) & 0x7FFFFFFF)]
    assert (
        e.read(p + 0x78, 16) == uid_memory(x["weapon"])
        and e.read(p + 0xB8, 16) == uid_memory(x["secondary"])
        and e.read(p + 0x108, 16) == uid_memory(x["grenade"])
        and L(0x88) == [uid_memory(u) for u in x["fittings"]]
        and L(0xC8) == [uid_memory(u) for u in x["fittings2"]]
    ), (n, x)
print("messages fine")
# real messages: remove the barrel of the M249 and fit the suppressor; 93R pistol
R = [
    P.read_request(bytes.fromhex(h + "00" * 20))
    for h in (
        "be010400000408b285fd92c6c7de02c7ffec9196c49db91c000001000101",
        "be010200000408e3bec085fff3ae01bbc0ee9196c49db91c000001000101",
        "be010200000402d0b2d7c4e0b8c2018387d1f2c5aca6aedd010000010001",
    )
]
assert [(q["kind"], q["n"], q["cell"], q["own"]) for q in R] == [(2, 2, 4, True), (1, 2, 4, True), (1, 2, 1, True)], R
a = P.fetch()[2]
assert P.edit(R[0]) == [(2, 4, R[0]["object_uid"])]
assert P.edit(R[1]) == [(1, 4, R[1]["object_uid"])]
b = P.fetch()[2]
assert set(a["fittings"]) - set(b["fittings"]) == {R[0]["object_uid"]} and R[1]["object_uid"] in b["fittings"]
assert len(attachments.fitted(b["weapon"], 12)) == 5 and attachments.official(b["weapon"], 12) == attachments.fitted(b["weapon"], 12)
assert P.edit(R[0]) is None  # no longer there
r = P.edit(R[2])
c = P.fetch()[2]
assert c["secondary"] == R[2]["object_uid"] and attachments.weapons_of(12)[1] == c["secondary"] and r[0][0] == 2 and (1, 1, R[2]["object_uid"]) in r, r
r = P.edit(R[2] | dict(object_uid=a["secondary"]))
assert P.fetch()[2]["fittings2"] == a["fittings2"]  # on coming back, the ones it had
E = ER.Choice()
m = lambda t, u, z: b"\xbe\1" + P.zz(t) + ER.uid_wire(u) + b"\1\x10\0\0\0\0" + bytes([z]) + b"\0\1\1" + b"\0" * 18
assert E.loadout(m(4, weapons.OFFICIAL_LOADOUTS[0]["uid"], 0)) is None
assert E.loadout(m(3, P.uid(6), 1)) and E.fresh == {"loadout": 16}
print(ER.title(16), ER.title(19), "all fine")
