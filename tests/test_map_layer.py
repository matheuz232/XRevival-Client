"""companion/layers.py without the game: which layers of the world go on and off for each map."""

import paths
from companion.layers import choose

M = paths.load_json(paths.data("maps.json"))
for light in (False, True):
    kind = "light_layers" if light else "layers"
    for world in {m["world"] for m in M.values()}:
        here = {k: m for k, m in M.items() if m["world"] == world}
        names = ["terrain", None, *sorted({n for m in here.values() for x in ("layers", "light_layers") for n in m[x]})]
        for m in here.values():
            on, off = choose(m["uid"][:16], names, M, light)
            assert {names[i] for i in on} == set(m[kind])
            assert not set(on) & set(off) and len(on) + len(off) == len(names) - 2  # what is not of any map stays as it was
assert choose("0" * 16, ["terrain"], M) == ([], [])  # an unknown map: nothing is touched
print("good:", len(M), "maps")
