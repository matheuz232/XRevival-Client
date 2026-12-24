"""Pictures and 3D weapons for the windows, only for those who ask for them: without them everything works, with names instead.
launcher/prepare.py takes them out of the installed game and leaves them in assets/, on this computer only.
None of it is distributed: everybody takes it from their own copy."""

import functools
import hashlib
import json
import multiprocessing
import os
import re
import threading
import zipfile
from concurrent.futures import ProcessPoolExecutor

import paths
from launcher.i18n import t

VERSION = 1  # raise it when what is saved changes
LONGEST = 4096
# kind of attachment -> socket in the model of the weapon
SOCKETS = dict(
    UI_Optic="Optics",
    UI_Muzzle="Muzzle",
    UI_Barrel="Barrel",
    UI_Underbarrel="Underbarrel",
    UI_Magazine="Magazine",
    UI_TriggerGrip="TriggerGrip",
    UI_Buttstock="ButtStock",
)
IMAGES, WEAPONS = (os.path.join(paths.ASSETS, x) for x in ("img", "weapons"))
TEXTURES, MODELS, LIST = os.path.join(WEAPONS, "tex"), os.path.join(paths.ASSETS, "models.zip"), os.path.join(paths.ASSETS, "pictures.json")


def picture_file(name, longest):
    short = re.sub(r"[^a-z0-9_]", "_", name.rsplit("/", 1)[-1][:-4])[:70]
    return os.path.join(IMAGES, f"{short}_{hashlib.sha1(name.encode()).hexdigest()[:8]}_{longest}.webp")


def badge(name):
    """emblems the player can choose as their own"""
    return "/badges/" in name and not name.endswith("_000.dds")


class Prepared:
    """what launcher/prepare.py left, with the same manners as gamefiles.art.Pictures"""

    def __init__(self):
        with open(LIST, encoding="utf-8") as f:
            listed = json.load(f)
        self.sizes, self.textures = listed["pictures"], set(listed["textures"])
        self.models = None  # only open in the processes that assemble, so that the installer can replace it
        with zipfile.ZipFile(MODELS) as z:
            self.pieces = set(z.namelist())

    def __contains__(self, name):
        return name in self.sizes or name in self.pieces or name in self.textures

    def __iter__(self):
        return iter(self.sizes)

    def read(self, name):
        self.models = self.models or zipfile.ZipFile(MODELS)
        return self.models.read(name)

    def image(self, name, longest=None):
        raise FileNotFoundError(name)

    def file(self, name, longest):
        """the picture at that size or, if no page used it, at the next one. None if it is not there"""
        sizes = self.sizes.get(name)
        if not sizes:
            return None
        enough = [n for n in sizes if n == 0 or longest and n >= longest]
        return picture_file(name, longest if longest in sizes else min(filter(None, enough), default=0 if 0 in sizes else max(sizes)))


# --- in the processes that assemble weapons
@functools.lru_cache(1)
def _pictures():
    return Prepared()


def _end_with_the_launcher():
    """without this, they stay alive with the files open if the launcher is cut short"""

    def wait():
        multiprocessing.parent_process().join()
        os._exit(1)

    threading.Thread(target=wait, daemon=True).start()


def _assemble(parts, folder, name):
    from gamefiles import art

    paths.save_json(os.path.join(folder, name + ".json"), art.assembly(_pictures(), parts, folder, name))


class Assets:
    def __init__(self):
        self.lock = threading.RLock()
        self.pictures = None
        self.problem = ""
        self.tried = threading.Event()
        self.workers = None
        self.working = {}

    def open(self):
        with self.lock:
            try:
                self.pictures, self.problem = Prepared() if os.path.exists(LIST) else None, ""
            except Exception as e:
                self.pictures, self.problem = None, f"{type(e).__name__}: {e}"
            self.tried.set()

    def close(self):
        """lets go of the files, which are about to be made again"""
        with self.lock:
            self.pictures = None
            self.tried.clear()
            if self.workers:
                self.workers.shutdown(cancel_futures=True)
                self.workers = None

    def _ready(self):
        self.tried.wait(60)
        if not self.pictures:
            raise OSError(t("error.cannot_read_game", why=self.problem) if self.problem else t("error.no_pictures"))
        return self.pictures

    def serve(self, route, query):
        """what the page asks for: /img?n=NAME&l=LONGEST SIDE"""
        self.tried.wait(60)
        if route != "/img" or not self.pictures:
            return None
        longest = query.get("l", "")
        return self.pictures.file(query.get("n", "").lower(), min(LONGEST, int(longest)) if longest.isdigit() else 0)

    def weapon(self, uid, fitted=(), skin=None):
        """assembled weapon with those attachments and that skin: {gltf, key, sockets, paint}"""
        from server import attachments, cosmetics, tables

        W, A = tables.load("weapons"), tables.load("attachments")
        look = cosmetics.SKINS.get(skin)
        look = look if look and look["weapon"] == uid else None
        parts = [((look and look["model"]) or W[uid]["model"], None)]
        for m in fitted:
            model, socket = (A.get(m) or {}).get("model"), SOCKETS.get((attachments.ATTACHMENTS.get(m) or {}).get("kind"))
            if model and socket:
                parts.append((model, socket))
        short = re.sub(r"[^a-z0-9]", "", tables.text(W[uid]["title"]).lower())
        key = f"{short}_{hashlib.sha1(json.dumps([VERSION, parts]).encode()).hexdigest()[:10]}"
        folder = WEAPONS
        file = os.path.join(folder, key + ".json")
        if not os.path.exists(file):
            self._ready()  # if it cannot be read, say so
            with self.lock:
                if not self.pictures:  # closed while this one waited: do not open the files again
                    raise OSError(t("error.no_pictures"))
                if not self.workers:  # assembling a weapon takes a second or two: apart, so as not to stop the pictures
                    self.workers = ProcessPoolExecutor(3, initializer=_end_with_the_launcher)
                work = self.working.get(key) or self.working.setdefault(key, self.workers.submit(_assemble, parts, folder, key))
            try:
                work.result(90)
            finally:
                self.working.pop(key, None)
        paint = look["paint"] if look and not look["model"] else None
        return dict(gltf=f"/assets/weapons/{key}.gltf", key=key + ("_" + skin[-8:] if paint else ""), sockets=paths.load_json(file), paint=paint)
