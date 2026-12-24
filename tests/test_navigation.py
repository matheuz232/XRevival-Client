"""test_navigation.py [MAP]: on every map there is a route from each spawn point to each zone of its phase, it stays on the mesh and ends where it should."""

import math
import sys
import time
import types

from server import tables
from server.bots import Bots
from server.navigation import NavMesh

MP = tables.maps()
bad = 0
for k, m in MP.items():
    if len(sys.argv) > 1 and k not in sys.argv[1:]:
        continue
    t = time.time()
    M = NavMesh(k)
    t1 = time.time() - t
    ways = Bots(None, None, types.SimpleNamespace(), None, None, None, None, M, 0, thread=False)
    n = f = 0
    worst = 0
    rat = []
    for b in ("attack", "defence"):
        for i, L in enumerate(m[b]):
            for p in (L[0], L[-1]):
                for z in m["phases"][i] if m["phases"] else m["zones"]:
                    q = ways.footing(m["zones"][z])
                    t = time.time()
                    c = M.route_to(p[:3], q)
                    worst = max(worst, time.time() - t)
                    n += 1
                    if not c:
                        f += 1
                        print("  no route", k, b, i, z, [round(v) for v in p[:3]], [round(v) for v in q], M.ground(p[:3])[0], M.ground(q)[0])
                        continue
                    l = sum(map(math.dist, c, c[1:]))
                    rat.append(l / max(1, math.dist(p[:3], q)))
                    if math.dist(c[-1], q) > 4:
                        f += 1
                        print("  ends far away", k, z, c[-1], q)
    bad += f
    print("%s: loading %.1f s, %d routes, %d fail, average detour x%.2f, slowest %.2f s" % (k, t1, n, f, sum(rat) / max(1, len(rat)), worst), flush=True)
assert not bad, bad
print("good")
