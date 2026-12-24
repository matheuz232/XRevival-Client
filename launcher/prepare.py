"""The pictures of the launcher, only if the player asks for them: taken once out of their own game, at the sizes the pages ask for, with the pieces the
weapons are assembled from. They end in assets/, on this computer only, and from then on the launcher does not read the files of the game.

    img/                   what the pages load
    weapons/tex/           textures of the weapons
    models.zip             pieces: meshes and how they are put together
    pictures.json          {picture: [sizes]}, written the last: with it, everything is there"""

import functools
import os
import zipfile
from concurrent.futures import ProcessPoolExecutor

import paths
from launcher import assets, catalogue

CHEVRONS = catalogue.LOOSE + "frontend background/bc_ui_s2_bg_%s.dds"
PAGES = ("battlepass", "factions", "home", "loadout", "profile")
# longest side of each kind of picture, wherever it is shown in launcher/web. 0 = as it is
MAP, BACKDROP, EMBLEM, PERSON, OUTFIT = (200, 300, 400, 600, 900, 1920), (1920,), (128, 256, 512), (128, 192, 256, 512, 1024), (256, 1024)
ABILITY, PIECE, BADGE, CHEVRON, DRAWING = (256,), (200,), (192, 256, 512), (1600,), (0,)


def _wanted(name):
    return name.endswith((".dds", ".mmb", ".mgraphobject")) and any(x in name for x in ("/ui/", "/weapon", "/preview", "effect_textures", "sd_gn", "generic"))


def pictures(C, names):
    """[(picture, longest)] of the catalogue C. names = files of the game"""
    kinds = [(m["picture"], MAP) for m in C["maps"]] + [(g["picture"], PIECE) for g in C["grenades"]]
    for f in C["factions"]:
        kinds += [(f["emblem"], EMBLEM), (f["backdrop"], BACKDROP), *((a["picture"], ABILITY) for a in (*f["abilities"], f["ultra"]))]
        for person in f["people"]:
            kinds += [(person["picture"], PERSON), *((o["picture"], OUTFIT) for o in person["outfits"])]
    for uid, weapon in C["weapons"].items():
        kinds += [(a["picture"], PIECE) for slot in weapon["slots"] for a in slot["attachments"]] + [(s["picture"], PIECE) for s in C["skins"][uid]]
        paints = [d["paint"] for d in catalogue.skins_of(uid).values() if d["paint"]]
        kinds += [(p.get("pattern") or p.get("picture"), DRAWING) for p in paints]
    kinds += [(n, BADGE) for n in names if assets.badge(n)] + [(CHEVRONS % x, CHEVRON) for x in PAGES]
    return sorted({(name.lower(), longest) for name, sizes in kinds if name and name.lower() in names for longest in sizes})


def graphs(C):
    """the assemblies of every weapon, attachment and skin with its own model"""
    from server import tables

    W, A = tables.load("weapons"), tables.load("attachments")
    carried = [m for e in tables.load("loadouts") for m in e["primary_attachments"] + e["secondary_attachments"]]
    found = [W[uid]["model"] for uid in C["weapons"]]
    found += [(A.get(a["uid"]) or {}).get("model") for weapon in C["weapons"].values() for slot in weapon["slots"] for a in slot["attachments"]]
    found += [(A.get(m) or {}).get("model") for m in carried] + [d["model"] for uid in C["weapons"] for d in catalogue.skins_of(uid).values()]
    return list(dict.fromkeys(g.lower() for g in found if g))


def pieces(J, models):
    """(files of the meshes, {name of the finished texture: (texture, use)})"""
    from gamefiles import art

    meshes, textures = set(), {}
    for g in models:
        body = J.read(g)
        m = art.Assembly(body)
        skeletons = [n["MMAFile"].lower() for n in m.N.values() if n.get("type") == "prefab:Skeleton" and n.get("MMAFile")]
        meshes |= {f for f in skeletons if f in J}
        for _, _, f, used in art.drawn(J, m):
            meshes.add(f)
            for n, use in zip(used, "dmnq"):
                if n and n.lower() in J:
                    textures.setdefault(art.texture_file(n.lower()), (n.lower(), use))
    return meshes, textures


# --- in the processes that convert
@functools.lru_cache(1)
def _game():
    from gamefiles import art

    return art.Pictures(_wanted)


def _start(program):
    from gamefiles import image

    if program:
        image.use(image.Image.unpack(program))


def _convert(work):
    name, how = work
    if isinstance(how, str):
        from gamefiles import art

        return art.save_texture(_game(), name, how, assets.TEXTURES)
    f = assets.picture_file(name, how)
    if os.path.exists(f):
        return
    image = _game().image(name, how or None).convert("RGBA")
    if how and max(image.size) > how:
        image.thumbnail((how, how))
    if image.getextrema()[3][0] == 255:
        image = image.convert("RGB")
    temporary = f"{f}.{os.getpid()}"
    image.save(temporary, "WEBP", quality=90, method=3)
    os.replace(temporary, f)


def build(tell=print):
    from gamefiles import image

    J = _game()
    C = catalogue.everything(J.__contains__)
    for folder in (assets.TEXTURES, assets.IMAGES):
        os.makedirs(folder, exist_ok=True)
    models, wanted = [g for g in graphs(C) if g in J], pictures(C, J)
    meshes, textures = pieces(J, models)
    with zipfile.ZipFile(assets.MODELS + ".tmp", "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for n in [*models, *sorted(meshes)]:
            z.writestr(zipfile.ZipInfo(n), J.read(n), zipfile.ZIP_DEFLATED, 5)
    os.replace(assets.MODELS + ".tmp", assets.MODELS)
    work = [*wanted, *textures.values()]
    program = b"" if os.environ.get(image.FILE) else image.current().pack()
    with ProcessPoolExecutor(max(1, min(8, (os.cpu_count() or 2) // 2)), initializer=_start, initargs=(program,)) as pool:
        for i, _ in enumerate(pool.map(_convert, work, chunksize=8)):
            if i % 200 == 0:
                tell(f"{100 * i // len(work)}%")
    sizes = {}
    for name, longest in wanted:
        sizes.setdefault(name, []).append(longest)
    paths.save_json(assets.LIST, dict(pictures=sizes, textures=sorted(n for n, _ in textures.values())))


if __name__ == "__main__":
    from gamefiles import image

    image.receive()
    build(lambda text: print(text, flush=True))
