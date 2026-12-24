"""op335 (active layer of the navigation mesh) of each map, read by the game's own code in the emulator."""

import struct

from gamefiles.emulator import Emulator
from server import modes

e = Emulator()
known = {"foundry": 0, "signal": 1, "times": 2, "daytona": 3, "zoo": 4, "midway": 6}  # climbing was seen to work on them with these
assert all(modes.MAPS[m]["mesh"] == [1, v] for m, v in known.items())
assert len({(M["world"], *M["mesh"]) for M in modes.MAPS.values()}) == len(modes.MAPS)
for m, M in modes.MAPS.items():
    r = e.parse(335, modes.op335(m))
    assert r[1:] == (True, 1, 0), (m, r)
    k, x = struct.unpack("<QH", e.read(e.read_u64(r[0] + 0x10), 10))
    assert [k, x] == M["mesh"], (m, k, x)
print("op335 fine on", len(modes.MAPS), "maps")
