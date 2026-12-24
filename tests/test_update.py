"""launcher/update: which release is offered, what is accepted as one, and that placing it is all or nothing. Nothing goes over the network."""

import hashlib
import io
import json
import os
import tempfile
import zipfile

import paths
from launcher import update

REPOSITORY = "somebody/project"
order = update.order
assert order("0.9.0") < order("0.9.1") < order("0.10.0") < order("1.0.0")
assert not any(map(order, ("1.0", "v1.0.0", "1.0.0-beta.1", "1.0.0 ", "None")))


def fails(key, work, *a):
    try:
        work(*a)
    except update.Failure as e:
        assert e.key == key, e.key
    else:
        raise AssertionError(key)


def packed(version, files, listed=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name, body in files.items():
            z.writestr("Top/" + name, body)
        z.writestr("Top/release.json", json.dumps(dict(version=version, repository=REPOSITORY, files=listed or list(files))))
    return b.getvalue()


def release(version, repository=REPOSITORY, body=b"", **more):
    name = update.ASSET.format(version)
    asset = dict(name=name, browser_download_url=f"https://github.com/{repository}/releases/download/v{version}/{name}")
    return dict(tag_name="v" + version, body="notes", assets=[asset | dict(digest="sha256:" + hashlib.sha256(body).hexdigest())]) | more


def contents(folder):
    found = {}
    for place, _, names in os.walk(folder):
        for name in names:
            with open(os.path.join(place, name), "rb") as f:
                found[os.path.relpath(os.path.join(place, name), folder).replace(os.sep, "/")] = f.read()
    return found


with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as kept:
    update.PREVIOUS = os.path.join(kept, "previous")

    # --- which one is offered
    def offered(mine, *published):
        paths.save_json(os.path.join(root, "release.json"), dict(version=mine, repository=REPOSITORY, files=[]))
        update._get = lambda url, most: json.dumps(published).encode()
        found = update.look(root)
        return found and found["version"]

    assert update.look(root) is None  # the source code, without release.json
    assert offered("1.0.0", release("1.0.0"), release("0.9.0")) is None
    assert offered("1.0.0", release("1.2.0"), release("1.10.0"), release("1.9.0")) == "1.10.0"
    assert offered("1.0.0", release("1.1.0-beta.1")) is None
    assert offered("1.0.0", release("1.1.0", prerelease=True)) is None
    assert offered("1.0.0", release("1.1.0", draft=True)) is None
    assert offered("1.0.0", release("1.1.0", repository="another/project")) is None
    assert offered("1.0.0", release("1.1.0", assets=[])) is None

    # --- what is accepted
    good = packed("1.1.0", {"a.py": "new", "sub/c.py": "c"})
    newer = dict(version="1.1.0", url="", sha256=hashlib.sha256(good).hexdigest())
    update._get = lambda url, most: good
    files = update.download(newer)
    assert files.keys() == {"a.py", "sub/c.py", "release.json"}

    # A release must have one top-level folder and unique relative paths.
    mixed_roots = io.BytesIO()
    with zipfile.ZipFile(mixed_roots, "w") as z:
        z.writestr("Top/a.py", "a")
        z.writestr("Other/b.py", "b")
    fails("update.damaged", update.unpack, mixed_roots.getvalue(), "1.1.0")

    duplicate_paths = io.BytesIO()
    with zipfile.ZipFile(duplicate_paths, "w") as z:
        z.writestr("Top/a.py", "first")
        z.writestr("Top/a.py", "second")
    fails("update.damaged", update.unpack, duplicate_paths.getvalue(), "1.1.0")

    # Windows paths are case-insensitive and reserve device names and trailing dots/spaces.
    for names in (
        {"A.py": "first", "a.py": "second"},
        {"folder": "file", "folder/child.py": "child"},
        {"CON.txt": "device"},
        {"nested/NUL": "device"},
        {"trailing./file.py": "dot"},
        {"trailing /file.py": "space"},
    ):
        fails("update.damaged", update.unpack, packed("1.1.0", names), "1.1.0")
    fails("update.damaged", update.download, newer | dict(sha256="0" * 64))
    fails("update.damaged", update.unpack, good, "1.2.0")
    fails("update.damaged", update.unpack, good[:-30], "1.1.0")
    fails("update.damaged", update.unpack, packed("1.1.0", {"a.py": ""}, ["b.py"]), "1.1.0")
    for name in ("../out.py", "state/launcher.json", "Data/x", "c:/x", "sub/../../x", "a\\b", "CON", "nul.txt", "file. ", "bad\\x01name"):
        assert not update._allowed(name), name
        if "\\" not in name:
    assert not update._allowed("bad" + chr(1) + "name")
            fails("update.damaged", update.unpack, packed("1.1.0", {name: ""}), "1.1.0")

    # --- placing it
    def start():
        about = json.dumps(dict(version="1.0.0", repository=REPOSITORY, files=["a.py", "old.py"])).encode()
        for name, body in {"a.py": b"a", "old.py": b"old", "mine.txt": b"mine", "state/launcher.json": b"{}", "release.json": about}.items():
            update._write(root, name, body)
        return contents(root)

    start()
    update.place(files, root)
    after = contents(root)
    assert after == files | {"mine.txt": b"mine", "state/launcher.json": b"{}"}
    assert contents(update.PREVIOUS).keys() == {"a.py", "old.py", "release.json"}

    # whatever the step that fails, everything goes back
    write, erase = update._write, update._erase
    os.remove(os.path.join(root, "sub", "c.py"))
    for broken in ("a.py", "sub/c.py", "old.py", "release.json"):
        before, once = start(), [True]

        def break_once(work):
            def f(where, name, *body):
                if where == root and name == broken and once:
                    once.clear()
                    raise PermissionError(13, "denied")
                return work(where, name, *body)

            return f

        update._write, update._erase = break_once(write), break_once(erase)
        fails("update.not_placed", update.place, files, root)
        update._write, update._erase = write, erase
        assert not once and contents(root) == before, broken
