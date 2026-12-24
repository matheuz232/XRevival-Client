"""The bots (server/bots.py) on the real maps, without the game and with a simulated clock. A lone rival waits for the doors, takes the zones without going through walls, sees you
only ahead and without walls between, hits you, dies and returns. And 4 against 4 for three minutes: kills on both sides, zones that change hands and nobody gets stuck.
"""

import math
import random
import sys
import time as watch
import types

from server import bots as BT
from server import tables
from server.capture import Capture
from server.navigation import NavMesh
from server.scoreboard import Scoreboard

T = [1000.0]
BT.time = types.SimpleNamespace(time=lambda: T[0])
random.seed(3)
MP = tables.maps()
for k, m in MP.items():
    if len(sys.argv) > 1 and k not in sys.argv[1:]:
        continue
    M = NavMesh(k)
    jumps = [(p, q) for i, L in M.J.items() for _, p, q in L]
    P = types.SimpleNamespace(stage=10, b=[0, 0])
    P.kill = lambda: P.b.__setitem__(0, P.b[0] + 1)
    P.dies = lambda: P.b.__setitem__(1, P.b[1] + 1)
    n = [100]
    me = [None]
    D = []
    op = []
    worst = 0
    changes = 0
    moving_while_firing = 0

    def send(o, b, q):
        op.append(o)
        n[0] += b[1] if o == 26 else 0

    def active(r, a):
        Z = Capture(None, None, None, None)
        Z.arena, Z.pvp, Z.returns = m, P, m["returns"].get("domination", [])
        Z.Z = [m["zones"][z] | dict(owner=12, n=z) for z in m["domination"]]
        g = BT.Bots(send, lambda: n[0], Z, lambda: me[0], lambda: True, D.append, P, M, r, a, thread=False, scoreboard=Scoreboard(send))
        g.create()
        return g

    def jumping(p):
        """in the air between two places the game joins with a jump: on the line between its ends, seen from above"""
        for a, b in jumps:
            dx, dz = b[0] - a[0], b[2] - a[2]
            f = max(0, min(1, ((p[0] - a[0]) * dx + (p[2] - a[2]) * dz) / (dx * dx + dz * dz or 1)))
            if math.hypot(a[0] + dx * f - p[0], a[2] + dz * f - p[2]) < 1 and min(a[1], b[1]) - 2 < p[1] < max(a[1], b[1]) + 2:
                return True
        return False

    def run(g, s, until=lambda: False):
        global worst, changes, moving_while_firing
        outside = 0
        for _ in range(int(s / 0.05)):
            T[0] += 0.0501
            w = watch.time()
            g.turn()
            worst = max(worst, watch.time() - w)
            moving_while_firing += sum(1 for b in g.L if b.alive() and b.seen and b.walks and b.shot == T[0])
            for b in g.L:
                if b.alive():
                    outside += M.ground(b.pos, 0.6)[0] is None and not jumping(b.pos)
            for z in g.zones.Z:
                e = {b.team for b in g.L if b.alive() and math.dist(z["pos"], b.pos) < 4.5}
                if len(e) == 1 and z["owner"] not in e:
                    z["owner"] = e.pop()
                    changes += 1
            if until():
                return True
        return outside

    P.stage = 10
    g = active(1, 0)
    run(g, 2)
    r = g.L[0]
    p0 = tuple(r.pos)
    run(g, 2)
    assert tuple(r.pos) == p0
    P.stage = 11
    Z = g.zones.Z
    t1 = T[0]
    assert run(g, 240, lambda: all(z["owner"] == 1 for z in Z)) is True, (k, "does not take the zones", [z["n"] for z in Z if z["owner"] != 1], r.pos)
    t1 = T[0] - t1
    f = run(g, 25)
    assert f < 20, (k, "off the mesh", f)
    q = None
    while not q:
        run(g, 1)
        spots = (M.random_point(r.pos, 14) for _ in range(600))
        q = next((q for q in spots if q and 6 < math.dist(q, r.pos) < min(14, r.ranges) and abs(q[1] - r.pos[1]) < 3 and M.straight(r.pos, q)), None)
    a = math.atan2(q[0] - r.pos[0], q[2] - r.pos[2])
    r.hunt = None
    r.seen = 0
    r.heading = a + math.pi
    assert not r.sees(q), (k, "sees through its back")
    r.heading = a
    assert r.sees(q), (k, "does not see you")
    me[0] = q
    r.think = 0
    run(g, 60, lambda: D)
    assert D, (k, "does not shoot")
    d = len(D)
    me[0] = None
    run(g, 2)
    d = len(D)
    run(g, 2)
    assert len(D) == d
    u = r.u
    assert g.yours("nobody", 9) is None and g.yours(u, 60) and P.b == [0, 0] and g.yours(u, 60) and P.b == [1, 0] and not g.targets()
    run(g, 4.2)
    assert r.placed and not r.alive()
    run(g, 0.5)
    assert not r.placed
    run(g, 0.6)
    assert r.alive() and r.u == u and 79 in op
    F = g.scoreboard.J
    assert F[u]["deaths"] == 1 and F[u]["stage"] == 0 and 13 in op
    P.b[:] = [0, 0]
    changes = 0
    worst = 0
    moving_while_firing = 0
    g = active(4, 4)
    s = []
    f = 0
    for _ in range(18):
        before = [(b.u, tuple(b.pos or (0, 0, 0))) for b in g.L]
        f += run(g, 10)
        s.append(sum(1 for (u, p), b in zip(before, g.L) if b.u == u and b.alive() and math.dist(p, b.pos) < 0.01 and not b.seen))
    F = g.scoreboard.J
    assert len({j["title"] for j in F.values()}) == 8 and sum(j["kills"] for j in F.values()) == sum(j["deaths"] for j in F.values()) == sum(P.b), (k, F, P.b)
    assert min(P.b) >= 1, (k, "no kills", P.b)
    assert f < 200, (k, "off the mesh", f)
    assert sum(s) < 45, (k, "standing_ones", s)
    assert moving_while_firing > 0, (k, "bots never moved while tracking a target")
    print(
        "%s: alone, three zones in %.0f s; 4 against 4: kills %s, %d zone changes, %d off the mesh, %d stuck, slowest turn %.0f ms"
        % (k, t1, P.b, changes, f, sum(s), worst * 1000),
        flush=True,
    )
print("good")
