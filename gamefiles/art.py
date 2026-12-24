"""Pictures and meshes of the installed game, for the launcher. launcher/prepare.py takes them from the game of each user when installing; the result stays in assets/
(outside git)."""

import io
import json
import os
import struct

from PIL import Image

from gamefiles import bv2
from gamefiles.archive import Archive, package_file, read_chunks, texture_header


class Pictures:
    """The files of interest of the installed game, by name"""

    def __init__(self, wanted):
        self.files = Archive(wanted).files

    def __contains__(self, n):
        return n in self.files

    def __iter__(self):
        return iter(self.files)

    def read(self, n):
        return read_chunks(self.files[n].chunks)

    def image(self, n, largest=None):
        """DDS -> image. If the download of large textures is missing, the next level. largest = longest side needed"""
        L, h = self.files[n]
        if h is None:
            return Image.open(io.BytesIO(self.read(n)))  # small ones carry their own header
        c = bytearray(texture_header(h))
        high, wide = struct.unpack_from("<2I", c, 12)
        f = struct.unpack_from("<I", c, 128)[0] if c[84:88] == b"DX10" else 0
        bl = 8 if c[84:88] == b"DXT1" or f in (70, 71, 72, 79, 80, 81) else 16
        L = list(L)
        extent = lambda a, b: max(1, (a + 3) // 4) * max(1, (b + 3) // 4) * bl

        def take_off(t, wide, high):  # size of the first level of the next chunk
            while t >= extent(wide, high) and (wide > 1 or high > 1):
                t -= extent(wide, high)
                wide, high = max(1, wide // 2), max(1, high // 2)
            return wide, high

        while len(L) > 1 and (not package_file(L[0].package) or largest and max(take_off(L[0].size, wide, high)) >= largest):
            wide, high = take_off(L.pop(0).size, wide, high)
        b = read_chunks(L[:1])
        p = 0
        while largest and max(wide, high) >= 2 * largest and len(b) - p > extent(wide, high):
            p += extent(wide, high)
            wide, high = max(1, wide // 2), max(1, high // 2)
        struct.pack_into("<2I", c, 12, high, wide)
        struct.pack_into("<I", c, 28, 1)
        struct.pack_into("<I", c, 20, extent(wide, high))
        return Image.open(io.BytesIO(bytes(c) + b[p : p + extent(wide, high)]))


def read_mesh(b, only_h=False):
    """.mmb -> (bones {name:(x,y,z)}, [(name, V x 3, N x 3, UV x 2, triangles)]) with the most detailed level.
    Header: bones (name, 4x4 matrix, parent), headers of the meshes (name, box, u8, u8 columns, columns of 4 B, u16 bones x 66 B, levels, strides, size), with levels of 36 B
    [vertices, indices, 1st index, from pos, from normals, from indices, place in the file, size, distance], and then the data of all, in a row: position i16/32767 x w, normal/tangent u8, uv i16
    """
    import numpy as np

    u = lambda f, o: struct.unpack_from("<" + f, b, o)
    p = 8
    nb = u("I", p)[0]
    p += 4
    H = {}
    P = []
    for i in range(nb):
        l = u("H", p)[0]
        nm = b[p + 2 : p + 2 + l].decode("latin1")
        p += 2 + l
        m = np.array(u("16f", p)).reshape(4, 4)
        p += 64
        pa = u("h", p)[0]
        p += 2
        m = m @ P[pa] if 0 <= pa < len(P) else m
        P.append(m)
        H[nm] = tuple(float(x) for x in m[3, :3])
    k = u("I", p)[0]
    p += 4
    R = []
    K = []
    if only_h:
        return H, R
    for _ in range(k):
        l = u("H", p)[0]
        nm = b[p + 2 : p + 2 + l].decode("latin1")
        p += 50 + l
        q = p + 3 + 4 * b[p + 1]
        q += 2 + 66 * u("H", q)[0]
        q += not b[q]
        r = [u("8I", q + 5 + 36 * i) for i in range(b[q])]
        s = q + 5 + 36 * b[q]
        s += 1 + 4 * b[s] + 4
        nu = max(1, b[s])
        unit = u("f", s + 1)[0] if b[s] else 32767.0
        s += 1 + 4 * b[s]
        # after the levels: n x f32, 0, n x f32 (scale of each set of UV), strides of both streams, 32-bit indices, V, I, size
        if not r or u("I", s + 4)[0] > 1:
            raise ValueError("header of mesh " + nm)
        K.append((nm, r[0], *u("2H", s), unit, nu, u("I", s + 4)[0]))
        p = s + 20
    for nm, (V, I, _, o1, o2, o3, p, _), a, c, unit, nu, g in K:
        A = np.frombuffer(b, np.uint8, V * a, p).reshape(V, a)
        C = np.frombuffer(b, np.uint8, V * c, p + o2 - o1).reshape(V, c)
        T = np.frombuffer(b, "<u4" if g else "<u2", I, p + o3 - o1).reshape(-1, 3)
        X = A[:, :8].copy().view("<i2").astype(float)
        X = X[:, :3] / 32767 * X[:, 3:4]
        N = C[:, :3].view(np.int8) / 127.0
        W = C[:, c - 4 * nu :][:, :4].copy().view("<i2") / unit if unit else C[:, c - 8 * nu :][:, :8].copy().view("<f4").astype(float)
        R.append((nm, X, N, W, T, a, c, C))
    return H, R


class Assembly:
    """.mgraphobject: meshes of a weapon with their place and textures. Connection = (node, output, node, input).
    Inputs of a mesh: 1 what it hangs from, 2 position, 3 rotation, 4 scale, 9101-9103 textures d/n/m, 10110 and 10111 scale and offset of the UV. Skeleton: output 2000+i = bone i of OutBoneData
    """

    PIECE = ("Magazine", "Optic", "Muzzle", "ButtStock", "Grip", "Barrel", "Rail")

    def __init__(self, b, bones=None):
        r = bv2.read(b)[-1]
        self.N = {k: v for k, v in r["nodesById"].items() if isinstance(v, dict)}
        self.E = {}
        self.H = bones or {}
        for a, p, q, e in r["connectionsById"]:
            self.E.setdefault(q, {})[e] = (a, p)

    def value(self, i, e, d=None):
        """constant connected to that input"""
        x = self.E.get(i, {}).get(e)
        n = self.N.get(x[0], {}) if x else {}
        if "value" not in n:
            return d
        v = n["value"]
        f = lambda z: float(z) if not isinstance(z, int) or abs(z) < 1 << 16 else struct.unpack("<f", struct.pack("<I", z & 0xFFFFFFFF))[0]
        return tuple(f(z) for z in v) if isinstance(v, tuple) and v and not isinstance(v[0], tuple) else v

    def piece(self, i):
        """which attachment the stock part belongs to: the one hidden when XxxIsModified"""
        V = set()
        Q = [(x[0], 0) for e, x in self.E.get(i, {}).items() if e in (5, 6, 1000, 9301)]
        p = self.N.get(self.N[i].get("editorData", {}).get("parentId"), {}).get("text", "")
        while Q:
            k, n = Q.pop()
            if k in V or n > 6:
                continue
            V.add(k)
            m = self.N.get(k, {})
            t = m.get("IO_Name", "")
            if t.endswith("IsModified"):
                return t[:-10]
            Q += [(x[0], n + 1) for x in self.E.get(k, {}).values()]
        return next((k for k in self.PIECE if "Default" in p and k.lower() in p.lower()), "")

    def matrix(self, i, n=0):
        """place of node i (mesh or locator) in the weapon, row vectors"""
        import numpy as np

        M = np.eye(4)
        if n > 8:
            return M
        t = np.array(self.value(i, 2, (0, 0, 0)), float) if isinstance(self.value(i, 2), tuple) else np.zeros(3)
        g = self.value(i, 3)
        k = self.value(i, 4)
        if isinstance(g, tuple) and any(g):
            for axis_index, a in zip((0, 1, 2), g):
                c, z = np.cos(np.radians(a)), np.sin(np.radians(a))
                R = np.eye(4)
                u, v = [(1, 2), (2, 0), (0, 1)][axis_index]
                R[u, u] = R[v, v] = c
                R[u, v] = z
                R[v, u] = -z
                M = M @ R
        if isinstance(k, tuple):
            M = np.diag([*k, 1]) @ M
        M[3, :3] = t
        x = self.E.get(i, {}).get(1)
        return M @ self.origin(*x, n + 1) if x else M

    def origin(self, i, p, n=0):
        import numpy as np

        d = self.N.get(i, {})
        t = d.get("type", "")
        if t == "prefab:Skeleton":
            B = d.get("OutBoneData") or []
            b = B[p - 2000]["BoneName"] if 0 <= p - 2000 < len(B) else ""
            M = np.eye(4)
            M[3, :3] = self.H.get(b, (0, 0, 0))
            return M
        if t == "prefab:Locator":
            return self.matrix(i, n)
        if t == "internal:Compound" and "reload" in d.get("filename", "").lower():
            M = np.eye(4)
            M[3, :3] = self.H.get("W_Magazine_JNT", (0, 0, 0))
            return M
        if t == "prefab:WeaponToCameraSpace":
            x = self.E.get(i, {})
            x = x.get(p) or x.get(1)
            return self.origin(*x, n + 1) if x and n < 8 else np.eye(4)
        return np.eye(4)

    def meshes(self):
        return [i for i, n in self.N.items() if n.get("type", "").startswith("prefab:Mesh") and n.get("ModelFile")]

    def sockets(self):
        return {
            n["editorData"]["nodeName"]: self.matrix(i)
            for i, n in self.N.items()
            if n.get("type") == "prefab:Locator" and n.get("editorData", {}).get("nodeName")
        }


def skeleton(J, b):
    """bones {name: position} of the assembly, from the mesh with a skeleton"""
    m = Assembly(b)
    for i, n in m.N.items():
        f = n.get("MMAFile") if n.get("type") == "prefab:Skeleton" else None
        if f and f.lower() in J:
            return read_mesh(J.read(f.lower()), True)[0]
    return {}


TEXTURE_SIDE = 1024  # longest side of the textures of a weapon
OUTSIDE = (
    "_ammo",
    "follower",
    "organic",
    "_m_sl_",
    "_sw586_att_rm",
    "_snp_001_att_m_rm",
)  # loose bullets and things with their own movement: only if they do not get in the way (see assembly)


def drawn(J, m):
    """[(node, name of the mesh, file, textures d/m/n and mask)] of the meshes of an Assembly that are seen"""
    L, found = m.meshes(), []
    names = " ".join(m.N[i]["MeshName"].lower() for i in L)
    for i in L:
        n = m.N[i]
        mn = n["MeshName"].lower()
        f = n["ModelFile"].lower()
        if f not in J or m.value(i, 5) is False and "skinned" not in n["type"].lower():
            continue
        if any(q in mn for q in OUTSIDE) or "down" in mn and mn.replace("down", "up")[:-3] in names:
            continue
        t = [m.value(i, 9101), m.value(i, 9103), m.value(i, 9102), m.value(i, 9129) if "camo" in str(n.get("ShaderFile")) else None]
        found.append((i, mn, f, [x if isinstance(x, str) else None for x in t]))
    return found


def texture_file(n):
    return os.path.splitext(os.path.basename(n))[0] + ".webp"


def save_texture(J, n, mode, folder):
    """in folder, already in glTF order: d colour, m metal/roughness, n normal, q mask"""
    r = os.path.join(folder, texture_file(n))
    if os.path.exists(r):
        return
    import numpy as np

    im = J.image(n, TEXTURE_SIDE)
    im = im.convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    alpha = a[..., 3]
    if mode == "m":
        o = np.stack([np.full_like(alpha, 255), 255 - a[..., 1], a[..., 0]], -1)
        im = Image.fromarray(o.astype(np.uint8))
    elif mode == "n":
        x, y = a[..., 0] / 127.5 - 1, alpha / 127.5 - 1
        z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
        im = Image.fromarray(((np.stack([x, y, z], -1) + 1) * 127.5).astype(np.uint8))
    elif "decal" not in n:
        im = im.convert("RGB")
    q = r + ".%d" % os.getpid()
    im.save(q, "WEBP", quality=88, method=2)
    os.replace(q, r)  # several processes at once


def assembly(J, parts, folder, title):
    """assembled weapon -> folder/name.gltf + .bin, with the textures in folder/tex (shared by weapons and skins). parts = [(assembly.mgraphobject, socket or None)]; the first is the weapon.
    What an attachment brings removes the stock part of that socket. Returns the sockets with their place"""
    import numpy as np

    b = J.read(parts[0][0].lower())
    H = skeleton(J, b)
    weapon = Assembly(b, H)
    S = weapon.sockets()
    placed = {e for _, e in parts[1:]}

    def spot(e):
        """where an attachment goes: its locator or, without one, where the stock part was"""
        if e in S:
            return S[e]
        L = [i for i in weapon.meshes() if weapon.piece(i) == e]
        return weapon.matrix(L[0]) if L else np.eye(4)

    def spare(z, mn):
        return (
            z in placed
            or "TriggerGrip" in placed
            and ("maingrip" in mn or "_att_g_g_" in mn or "_att_gsm_g_" in mn or mn.endswith("_wrap_v0"))
            or "ButtStock" in placed
            and ("buttstock" in mn or "_stock" in mn and not found)
        )

    found = any("buttstock" in weapon.N[i]["MeshName"].lower() for i in weapon.meshes())
    X = bytearray()
    V = []
    A = []
    Mt = []
    Tx = []
    It = {}
    Im = []
    seen = set()
    os.makedirs(os.path.join(folder, "tex"), exist_ok=True)

    def view_of(d, usage):
        while len(X) % 4:
            X.append(0)
        V.append(dict(buffer=0, byteOffset=len(X), byteLength=len(d), target=usage))
        X.extend(d)
        return len(V) - 1

    def data_file(a, kind, partner, usage, mm=False):
        A.append(
            dict(
                bufferView=view_of(a.tobytes(), usage),
                componentType=partner,
                count=len(a) if kind != "SCALAR" else a.size,
                type=kind,
                **(dict(min=a.min(0).tolist(), max=a.max(0).tolist()) if mm else {}),
            )
        )
        return len(A) - 1

    def texture(n, mode):
        n = (n or "").lower()
        if n not in J:
            return None
        if n in It:
            return It[n]
        save_texture(J, n, mode, os.path.join(folder, "tex"))
        Im.append(dict(uri="tex/" + texture_file(n)))
        Tx.append(dict(source=len(Im) - 1, sampler=0))
        It[n] = len(Tx) - 1
        return It[n]

    valid = {}

    def material(d, m, n, more):
        c = (d, m, n, more)
        if c in valid:
            return valid[c]
        t = [texture(x, k) for x, k in zip(c, "dmn")]
        q = texture(more, "q") if more else None
        x = dict(pbrMetallicRoughness=dict(metallicFactor=1 if t[1] is not None else 0, roughnessFactor=1 if t[1] is not None else 0.6))
        if t[0] is not None:
            x["pbrMetallicRoughness"]["baseColorTexture"] = dict(index=t[0])
        if t[1] is not None:
            x["pbrMetallicRoughness"]["metallicRoughnessTexture"] = dict(index=t[1])
        if t[2] is not None:
            x["normalTexture"] = dict(index=t[2])
        if "decal" in (d or "").lower():
            x["alphaMode"] = "BLEND"
        if q is not None:
            x["extras"] = dict(mask=Im[Tx[q]["source"]]["uri"])  # where the drawing of the camouflages goes; the viewer paints it
        Mt.append(x)
        valid[c] = len(Mt) - 1
        return valid[c]

    Ns = []
    Ms = []
    for k, (g, e) in enumerate(parts):
        m = weapon if not k else Assembly(J.read(g.lower()))
        base = np.eye(4) if not k else spot(e)
        for i, mn, f, t in drawn(J, m):
            z = m.piece(i) if not k else ""
            if not k and spare(z, mn):
                continue
            M = m.matrix(i)
            if not k and not np.any(M[3, :3]) and ("_att_m_" in mn or z == "Magazine"):
                M = np.eye(4)
                M[3, :3] = H.get("W_Magazine_JNT", (0, 0, 0))
            M = M @ base
            c = (f, mn, M.round(4).tobytes())
            if c in seen:
                continue
            seen.add(c)
            try:
                _, R = read_mesh(J.read(f))
            except (ValueError, struct.error):
                continue
            ev = m.value(i, 10110)
            dv = m.value(i, 10111)
            for nm, Vx, N, W, F, *_ in [x for x in R if x[0].lower() == mn] or R:
                uv = W
                if isinstance(ev, tuple) and len(ev) == 2:
                    uv = uv * ev
                if isinstance(dv, tuple) and len(dv) == 2:
                    uv = uv + dv
                Vx = (np.c_[Vx, np.ones(len(Vx))] @ M)[:, :3]
                N = N @ M[:3, :3]
                N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-6)
                Vx[:, 0] *= -1
                N[:, 0] *= -1
                F = F[:, ::-1]  # the game is left-handed and glTF right-handed
                a = dict(
                    POSITION=data_file(Vx.astype("<f4"), "VEC3", 5126, 34962, True),
                    NORMAL=data_file(N.astype("<f4"), "VEC3", 5126, 34962),
                    TEXCOORD_0=data_file(uv.astype("<f4"), "VEC2", 5126, 34962),
                )
                Ms.append(
                    dict(
                        primitives=[
                            dict(
                                attributes=a,
                                indices=data_file(F.astype("<u4" if len(Vx) > 65535 else "<u2"), "SCALAR", 5125 if len(Vx) > 65535 else 5123, 34963),
                                material=material(*t),
                            )
                        ]
                    )
                )
                Ns.append(dict(name=nm, mesh=len(Ms) - 1))
    G = dict(
        asset=dict(version="2.0"),
        scene=0,
        scenes=[dict(nodes=list(range(len(Ns))))],
        nodes=Ns,
        meshes=Ms,
        materials=Mt,
        textures=Tx,
        images=Im,
        samplers=[dict(wrapS=10497, wrapT=10497, magFilter=9729, minFilter=9987)],
        accessors=A,
        bufferViews=V,
        buffers=[dict(uri=title + ".bin", byteLength=len(X))],
    )
    if not Tx:
        del G["textures"], G["images"]
    with open(os.path.join(folder, title + ".bin"), "wb") as f:
        f.write(X)
    with open(os.path.join(folder, title + ".gltf"), "w") as f:
        json.dump(G, f, separators=(",", ":"))
    return {k: M[3, :3].round(4).tolist() for k, M in S.items()}
