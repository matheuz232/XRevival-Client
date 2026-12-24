"""Where a person can walk on each map, read from the navigation meshes of the game: data/nav/MAP.json.gz

.navmeshinfo  text with all the chunks of a world, 96 m wide: the map each one belongs to, its place and the number in the name of its file.
.navmesh    vertices from 0x49 on, 16 bytes each (local x, local z, height), and triangles of 28 bytes: three vertices, three
            neighbours (0xffff = border; number k is the one across edge k, k+1) and flags.

The result has v = vertices, t = triangles, e = seams between chunks and s = steps between islands (from, to, end, end), one way only:
climbing up to 1.2 m or dropping up to 6 m over a border.
"""

import collections
import gzip
import json
import math
import os
import re
import struct

import numpy as np

import paths
from gamefiles import image
from gamefiles.archive import Archive

INDEX = re.compile(r"battlecat/maps/(\w{32})/settings/\w{32}/pilotnavmesh\.navmeshinfo")
SECTOR = re.compile(
    r"myLayerUID = #&(\w{32}),\s+myMultiStateID = l(\d+),\s+myMultiStateStage = (\d+),\s+mySectorID = l(-?\d+),.*?myTileCoord = (-?\d+) (-?\d+),", re.S
)
CHUNK = 96
MARGIN = 40  # metres kept around the zones and the spawn points
BORDER = 0xFFFF


def read_mesh(d):
    """Vertices and triangles. How many there are is not at a fixed place, so each candidate is checked against all its indices and neighbours."""
    for count in range(3, (len(d) - 0x49) // 16):
        p = 0x49 + 16 * count
        extra = struct.unpack_from("<I", d, p)[0]  # a short list of u16 goes before the number of triangles
        if extra > 5000 or p + 8 + 2 * extra > len(d):
            continue
        p += 8 + 2 * extra
        n = struct.unpack_from("<I", d, p - 4)[0]
        if not 0 < n < 200000 or p + 28 * n > len(d):
            continue
        rows = np.frombuffer(d[p : p + 28 * n], "<u2").reshape(n, 14)
        corners, neighbours = rows[:, :3], rows[:, 3:6]
        if not count - 9 <= corners.max() < count or ((neighbours >= n) & (neighbours != BORDER)).any():
            continue
        i, e = np.nonzero(neighbours != BORDER)
        if (rows[neighbours[i, e], 3:6] == i[:, None]).any(1).all():
            return [struct.unpack_from("<3f", d, 0x49 + 16 * j) for j in range(count)], [tuple(map(int, t[:6])) for t in rows]
    return [], []


def points(m):
    """The places of a map a player has to be able to walk to"""
    return [tuple(z["position"]) for z in m["zones"].values()] + [tuple(p[:3]) for side in ("attack", "defence") for phase in m[side] for p in phase]


def indexes(archive):
    """{world: name of the file that lists its chunks}"""
    return {found[1].upper(): name for name in archive for found in [INDEX.fullmatch(name)] if found}


def find_chunks(archive, index):
    """{uid of the map: {corner: file without its ending}} and {uid of the map: [key, variant]}, which is how the game is told to use the mesh of that map"""
    chunks, states = collections.defaultdict(dict), {}
    for uid, key, variant, number, x, z in SECTOR.findall(archive.read(index).decode("utf-8", "replace")):
        chunks[uid][int(x) * CHUNK, int(z) * CHUNK] = index.replace("pilotnavmesh.navmeshinfo", f"pilot{int(number) % 2**64}")
        states[uid] = [int(key), int(variant)]
    return chunks, states


def join_chunks(chunks, load, around):
    """All the chunks near those points as a single mesh, plus the border edges that touch the side of their chunk"""
    xs, zs = [p[0] for p in around], [p[2] for p in around]
    vertices, triangles, sides = [], [], collections.defaultdict(list)
    for corner in sorted(chunks):
        if corner[0] + CHUNK < min(xs) - MARGIN or corner[0] > max(xs) + MARGIN or corner[1] + CHUNK < min(zs) - MARGIN or corner[1] > max(zs) + MARGIN:
            continue
        v, t = load(chunks[corner])
        v0, t0 = len(vertices), len(triangles)
        vertices += [(round(x + corner[0], 3), round(h, 3), round(z + corner[1], 3)) for x, z, h in v]
        for i, row in enumerate(t):
            triangles.append([c + v0 for c in row[:3]] + [n + t0 if n != BORDER else -1 for n in row[3:]])
            for e in range(3):
                if row[3 + e] != BORDER:
                    continue
                first, second = row[e], row[(e + 1) % 3]
                for axis in (0, 1):
                    for side in (0, CHUNK):
                        if abs(v[first][axis] - side) < 0.05 and abs(v[second][axis] - side) < 0.05:
                            sides[(axis, corner[axis] + side)].append((t0 + i, corner, vertices[v0 + first], vertices[v0 + second]))
    return vertices, triangles, sides


def find_seams(sides):
    """Border edges of different chunks that overlap at the same height"""
    seams = []
    for (axis, _), edges in sides.items():
        j = 2 if axis == 0 else 0
        edges = sorted(edges, key=lambda r: min(r[2][j], r[3][j]))

        def height(p, q, at):
            return p[1] + (q[1] - p[1]) * (at - p[j]) / ((q[j] - p[j]) or 1)

        for i, (ta, chunk_a, a, b) in enumerate(edges):
            if a[j] > b[j]:
                a, b = b, a
            for tb, chunk_b, c, d in edges[i + 1 :]:
                if c[j] > d[j]:
                    c, d = d, c
                if c[j] >= b[j] - 0.05:
                    break
                low, high = max(a[j], c[j]), min(b[j], d[j])
                if chunk_a == chunk_b or high - low < 0.2:
                    continue
                if any(abs(height(a, b, x) - height(c, d, x)) > 0.6 for x in (low, high)):
                    continue
                ends = []
                for x in (low, high):
                    y = round(height(a, b, x), 3)
                    ends += [a[0], y, round(x, 3)] if axis == 0 else [round(x, 3), y, a[2]]
                seams.append([ta, tb] + ends)
    return seams


def find_steps(mesh, around):
    """Ways of going from one island of the mesh to another by climbing or dropping"""
    island, sizes = [-1] * len(mesh.T), []
    for i in range(len(mesh.T)):
        if island[i] >= 0:
            continue
        waiting = [i]
        island[i] = len(sizes)
        sizes.append(0)
        while waiting:
            a = waiting.pop()
            sizes[-1] += 1
            for b, _, _ in mesh.steps(a):
                if island[b] < 0:
                    island[b] = island[i]
                    waiting.append(b)
    useful = {island[i] for i in (mesh.ground(p)[0] for p in around) if i is not None}
    steps, seen = [], set()
    for i, t in enumerate(mesh.T):
        if sizes[island[i]] < 3:
            continue
        corners = [mesh.V[x] for x in t[:3]]
        centre = [sum(c[x] for c in corners) / 3 for x in range(3)]
        for e in range(3):
            if t[3 + e] >= 0:
                continue
            a, b = corners[e], corners[(e + 1) % 3]
            width = math.hypot(b[0] - a[0], b[2] - a[2])
            if width < 0.5:
                continue
            nx, nz = (b[2] - a[2]) / width, -(b[0] - a[0]) / width  # outwards
            middle = [(a[x] + b[x]) / 2 for x in range(3)]
            if nx * (middle[0] - centre[0]) + nz * (middle[2] - centre[2]) < 0:
                nx, nz = -nx, -nz
            for distance in (0.5, 0.9, 1.3):
                x, z = middle[0] + nx * distance, middle[2] + nz * distance
                found = []
                for h in mesh.G.get((int(x // 4), int(z // 4)), ()):
                    other = island[h]
                    if other == island[i] or sizes[other] < 3 or not (other in useful or island[i] in useful or min(sizes[other], sizes[island[i]]) > 60):
                        continue
                    y = mesh.height(h, x, z)
                    if y is not None and -6 < y - middle[1] < 1.2:
                        found.append((abs(y - middle[1]), h))
                if found:
                    h = min(found)[1]
                    if (i, h) not in seen:
                        seen.add((i, h))
                        steps.append([i, h] + list(a) + list(b))
                    break
    return steps


def build(maps, tell=print):
    from server.navigation import NavMesh

    archive = Archive(lambda name: INDEX.fullmatch(name) or name.endswith(".navmesh"))
    chunks = {}
    for index in indexes(archive).values():
        chunks |= find_chunks(archive, index)[0]

    def save(name, table):
        with gzip.open(paths.data("nav", name + ".json.gz"), "wt", encoding="ascii") as f:
            json.dump(table, f, separators=(",", ":"))

    os.makedirs(paths.data("nav"), exist_ok=True)
    for name, m in maps.items():
        around = points(m)
        vertices, triangles, sides = join_chunks(chunks[m["uid"]], lambda n: read_mesh(archive.read(n + ".navmesh")), around)
        table = dict(v=vertices, t=triangles, e=find_seams(sides))
        save(name, table)
        table["s"] = find_steps(NavMesh(name), around)
        save(name, table)
        tell(f"nav {name}: {len(vertices)} vertices, {len(triangles)} triangles, {len(table['e'])} seams, {len(table['s'])} steps")


if __name__ == "__main__":
    image.receive()
    build(paths.load_json(paths.data("maps.json")))
