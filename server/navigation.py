"""Navigation on the original meshes of the game (data/nav/MAP.json.gz, built by gamefiles/nav.py): walking route, straight line without walls and random point.
A triangle has 3 vertices and 3 neighbours (-1 = edge: wall, railing or fall; number k is that of side k, k+1). e = seams between chunks: [ta, tb, end, end]."""

import gzip
import heapq
import json
import math
import os
import random

import paths

DIR = paths.data("nav")
C = 4.0  # side of the search grid


class NavMesh:
    def __init__(self, arena, folder=DIR):
        with gzip.open(os.path.join(folder, arena + ".json.gz"), "rt", encoding="ascii") as f:
            j = json.load(f)
        self.V, self.T = j["v"], j["t"]
        self.E = {}
        self.J = {}
        self.G = {}
        self.last = {}
        for a, b, *p in j["e"]:
            self.E.setdefault(a, []).append((b, p[:3], p[3:]))
            self.E.setdefault(b, []).append((a, p[:3], p[3:]))
        for a, b, *p in j.get("s", ()):
            self.J.setdefault(a, []).append((b, p[:3], p[3:]))  # jumps between islands, one way only
        for i, t in enumerate(self.T):
            P = [self.V[k] for k in t[:3]]
            for x in range(int(min(p[0] for p in P) // C), int(max(p[0] for p in P) // C) + 1):
                for z in range(int(min(p[2] for p in P) // C), int(max(p[2] for p in P) // C) + 1):
                    self.G.setdefault((x, z), []).append(i)
        self.traps = self.dead_ends()

    def dead_ends(self):
        """triangles one can drop into but not leave: from them there is no way to the largest part of the mesh"""
        pending, largest = set(range(len(self.T))), []
        while len(pending) > len(largest):
            part = [pending.pop()]
            for i in part:  # it grows while it is read
                for j, _, _ in self.steps(i, False):
                    if j in pending:
                        pending.remove(j)
                        part.append(j)
            largest = max(largest, part, key=len)
        into = {}
        for i in range(len(self.T)):
            for j, _, _ in self.steps(i):
                into.setdefault(j, []).append(i)
        leaves = set(largest)
        for i in largest:
            for j in into.get(i, ()):
                if j not in leaves:
                    leaves.add(j)
                    largest.append(j)
        return set(range(len(self.T))) - leaves

    def height(self, i, x, z):
        """height of triangle i at (x, z), or None if it falls outside"""
        a, b, c = (self.V[k] for k in self.T[i][:3])
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(d) < 1e-9:
            return None
        u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
        v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
        w = 1 - u - v
        return u * a[1] + v * b[1] + w * c[1] if min(u, v, w) > -1e-4 else None

    def ground(self, p, radius=3.0):
        """(triangle, point on the ground) under p; if p is not on the mesh, the nearest walkable spot closer than radius metres"""
        m = (2.5, None, None)
        for i in self.G.get((int(p[0] // C), int(p[2] // C)), ()):
            y = self.height(i, p[0], p[2])
            if y is not None and abs(y - p[1]) < m[0]:
                m = (abs(y - p[1]), i, [p[0], y, p[2]])
        if m[1] is not None:
            return m[1], m[2]
        n = int(radius // C) + 1
        x, z = int(p[0] // C), int(p[2] // C)
        m = (radius, None, None)
        for i in {i for a in range(x - n, x + n + 1) for b in range(z - n, z + n + 1) for i in self.G.get((a, b), ())}:
            P = [self.V[k] for k in self.T[i][:3]]
            c = [sum(q[k] for q in P) / 3 for k in range(3)]
            for q in range(3):
                a, b = P[q], P[(q + 1) % 3]
                dx, dz = b[0] - a[0], b[2] - a[2]
                f = max(0, min(1, ((p[0] - a[0]) * dx + (p[2] - a[2]) * dz) / (dx * dx + dz * dz or 1)))
                e = [a[k] + (b[k] - a[k]) * f for k in range(3)]
                d = math.dist(e, p)
                if d < m[0]:
                    m = (d, i, [e[k] + (c[k] - e[k]) * 0.05 for k in range(3)])
        return m[1], m[2]

    def steps(self, i, jumps=True):
        """(neighbour triangle, ends of the crossing)"""
        t = self.T[i]
        for k in range(3):
            if t[3 + k] >= 0:
                yield t[3 + k], self.V[t[k]], self.V[t[(k + 1) % 3]]
        yield from self.E.get(i, ())
        if jumps:
            yield from self.J.get(i, ())

    def landing(self, i, p):
        """the place of triangle i closest to p, seen from above, a little inside"""
        P = [self.V[k] for k in self.T[i][:3]]
        c = [sum(q[k] for q in P) / 3 for k in range(3)]
        best = (9e9, c)
        for a, b in zip(P, P[1:] + P[:1]):
            dx, dz = b[0] - a[0], b[2] - a[2]
            f = max(0, min(1, ((p[0] - a[0]) * dx + (p[2] - a[2]) * dz) / (dx * dx + dz * dz or 1)))
            e = [a[k] + (b[k] - a[k]) * f for k in range(3)]
            best = min(best, (math.hypot(e[0] - p[0], e[2] - p[2]), [e[k] + (c[k] - e[k]) * 0.1 for k in range(3)]))
        return best[1]

    def straight(self, a, b, ta=None, jumps=True):
        """True if one can go in a straight line from a to b without leaving the mesh. jumps = climbing or dropping on the way is fine"""
        if ta is None:
            ta, a = self.ground(a, 1.0)
        if ta is None:
            return False
        i, came_from, dx, dz = ta, -1, b[0] - a[0], b[2] - a[2]
        f0 = 0.0
        for _ in range(600):
            y = self.height(i, b[0], b[2])
            if y is not None:
                return abs(y - b[1]) < 2.0
            m = None
            for j, p, q in self.steps(i, jumps):
                ex, ez = q[0] - p[0], q[2] - p[2]
                d = dx * ez - dz * ex
                if j == came_from or abs(d) < 1e-9:
                    continue
                f = ((p[0] - a[0]) * ez - (p[2] - a[2]) * ex) / d
                g = ((p[0] - a[0]) * dz - (p[2] - a[2]) * dx) / d
                if -0.001 <= g <= 1.001 and f >= f0 - 1e-4 and (m is None or f > m[0]):
                    m = (f, j)
            if m is None:
                return False
            f0, came_from, i = m[0], i, m[1]
        return False

    def route_to(self, a, b, cap=None):
        """points from a to b (A* over triangles, then cutting corners), or None. cap = most metres to explore"""
        (i, a), (j, b) = self.ground(a), self.ground(b)
        if i is None or j is None:
            return None
        cap = cap or 4 * math.dist(a, b) + 60
        h = lambda p: math.dist(p, b)
        Q = [(h(a), 0, i, a)]
        g = {i: 0.0}
        came_from = {}
        ended = set()
        n = 0
        best = (9e9, i)
        while Q:
            _, _, k, p = heapq.heappop(Q)
            if k in ended:
                continue
            ended.add(k)
            if k == j:
                break
            best = min(best, (h(p), k))
            if g[k] + h(p) > cap:
                continue
            for t, u, v in self.steps(k):
                if t in ended or t in self.traps and i not in self.traps:
                    continue
                w = math.hypot(v[0] - u[0], v[2] - u[2])
                r = min(0.5, 0.45 / w) if w else 0.5  # the body fits: the side is crossed leaving 45 cm
                dx, dz = v[0] - u[0], v[2] - u[2]
                f = max(r, min(1 - r, ((p[0] - u[0]) * dx + (p[2] - u[2]) * dz) / (w * w or 1)))
                q = [u[x] + (v[x] - u[x]) * f for x in range(3)]
                c = g[k] + math.dist(p, q) + (1.5 if w < 0.5 else 0)
                if c < g.get(t, 9e9):
                    g[t] = c
                    came_from[t] = (k, q)
                    n += 1
                    heapq.heappush(Q, (c + 1.3 * h(q), n, t, q))  # 1.3: slightly less exact and much faster
        else:  # b is on an island (on top of an object): up to the nearest point that can be reached
            if best[0] > 8:
                return None
            j = k = best[1]
            b = came_from[j][1] if j != i else a
        P = [(b, j)]
        while k != i:
            r, q = came_from[k]
            if all(t != k for t, _, _ in self.steps(r, False)):
                P.append((self.landing(k, q), k))  # a jump: from the edge to where it lands
            P.append((q, r))
            k = r
        P.append((a, i))
        P.reverse()
        o = [a]
        x = 0
        while x < len(P) - 1:  # the furthest point reachable in a straight line
            y = min(len(P) - 1, x + 24)
            while y > x + 1 and not self.straight(P[x][0], P[y][0], P[x][1], False):
                y -= 1
            o.append(P[y][0])
            x = y
        return o

    def nearest(self, p, fits, radius=12):
        """the middle of the triangle closest to p that passes fits(point) and is not a dead end, or None"""
        n = int(radius // C)
        x, z = int(p[0] // C), int(p[2] // C)
        near = {i for a in range(x - n, x + n + 1) for b in range(z - n, z + n + 1) for i in self.G.get((a, b), ()) if i not in self.traps}
        middles = [[sum(self.V[k][axis] for k in self.T[i][:3]) / 3 for axis in range(3)] for i in near]
        return min(filter(fits, middles), key=lambda c: math.dist(c, p), default=None)

    def random_point(self, p, radius=15):
        """a walkable spot closer than radius metres"""
        n = int(radius // C)
        x, z = int(p[0] // C), int(p[2] // C)
        for _ in range(30):
            L = self.G.get((x + random.randint(-n, n), z + random.randint(-n, n)))
            if not L:
                continue
            i = random.choice(L)
            if i in self.traps:
                continue
            P = [self.V[k] for k in self.T[i][:3]]
            c = [sum(q[k] for q in P) / 3 for k in range(3)]
            if math.dist(c, p) < radius and abs(c[1] - p[1]) < 5:
                return c
