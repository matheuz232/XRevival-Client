"""Attachments: the numbers, and that everything official fits."""

from server import attachments as P
from server import tables, weapons

M4 = "6ACD23B05EDFC6A500033109DC46488C"
for e in range(6):
    for a in (weapons.OFFICIAL_LOADOUTS[e]["weapon"], weapons.OFFICIAL_LOADOUTS[e]["secondary"]):
        L = P.official(a, e)
        x = weapons.OFFICIAL_LOADOUTS[e]
        o = x["fittings"] if a == x["weapon"] else x["fittings2"]
        assert len({h for _, h in L}) == len(L)
        print(weapons.title(a), len(L), "of", len(o), "clip", P.clip(a, L), "/", P.reserve(a, L))
weight = next(m for m, _, _ in P.fits(M4, "UI_Barrel") if tables.text(P.ATTACHMENTS[m]["title"]) == "Heavy Barrel")
stopwatch = next(m for m, _, _ in P.fits(M4, "UI_Barrel") if tables.text(P.ATTACHMENTS[m]["title"]) == "Chrome-Lined Barrel")
assert (
    [P.damage(M4, [], d) for d in (10, 45, 90)] == [18, 16, 14]
    and P.damage(M4, [(weight, 4)], 10) == 19
    and P.damage(M4, [], 44) == 16
    and P.damage(M4, [(stopwatch, 4)], 44) == 18
)
assert (
    P.fitted(M4, 0, {"fittings": {M4: {"4": weight, "1": ""}}}) == [(weight, 4)]
    and P.fitted(M4, 0, {}) == P.official(M4, 0)
    and P.fitted(M4, 0, {"fittings": {M4: {"0": weight}}}) == []
)
print([(P.SLOTS[t], len(P.fits(M4, t))) for t in P.SLOTS])
print(P.summary(weight))
print("all fine")
