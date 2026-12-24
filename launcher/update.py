"""New versions of this project, from the releases of its repository on GitHub. It only looks and downloads; nothing about the player is sent.
Only the ZIP of a release has release.json (scripts/build_release.py writes it): version, repository and the list of its files.
Without it, as in a copy of the source code, there is nothing to look for."""

import hashlib
import http.client
import io
import json
import os
import re
import shutil
import urllib.request
import unicodedata
import zipfile

import paths
from launcher.i18n import t

RELEASE = "release.json"
API = "https://api.github.com/repos/{}/releases?per_page=20"
DOWNLOADS = "https://github.com/{}/releases/download/"
ASSET = "former-rebel-{}.zip"
NUMBER = re.compile(r"(\d{1,4})\.(\d{1,4})\.(\d{1,4})")
LARGEST = 60 << 20  # of the download and of what comes out of it
OWN = ("state", "data", "assets", ".git")  # of each computer: an update never touches them
PREVIOUS = paths.state("previous_version")


class Failure(Exception):
    def __init__(self, key, **values):
        super().__init__(t(key, **values))
        self.key = key


def order(version):
    """1.9.0 < 1.10.0. None when it is not a version"""
    m = NUMBER.fullmatch(version)
    return m and tuple(map(int, m.groups()))


def installed(root=paths.ROOT):
    """what release.json says, or None"""
    r = paths.load_json(os.path.join(root, RELEASE))
    good = (
        isinstance(r, dict) and order(str(r.get("version"))) and re.fullmatch(r"[\w.-]+/[\w.-]+", str(r.get("repository"))) and isinstance(r.get("files"), list)
    )
    return r if good else None


def _get(url, most):
    request = urllib.request.Request(url, headers={"User-Agent": "former-rebel", "Accept": "application/vnd.github+json, application/octet-stream"})
    try:
        with urllib.request.urlopen(request, timeout=15) as r:
            body = r.read(most + 1)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise Failure("update.no_answer") from e
    if len(body) > most:
        raise Failure("update.damaged")
    return body


def look(root=paths.ROOT):
    """the newest version later than this one: dict(version, notes, url, sha256), or None"""
    mine = installed(root)
    if not mine:
        return None
    try:
        listed = json.loads(_get(API.format(mine["repository"]), 4 << 20))
    except ValueError as e:
        raise Failure("update.no_answer") from e
    best, now = None, order(mine["version"])
    for r in listed if isinstance(listed, list) else []:
        version = str(r.get("tag_name", "")).removeprefix("v")
        place = order(version)
        if r.get("draft") or r.get("prerelease") or not place or place <= (order(best["version"]) if best else now):
            continue
        for a in r.get("assets", []):
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", str(a.get("digest")))
            if a.get("name") == ASSET.format(version) and digest and str(a.get("browser_download_url")).startswith(DOWNLOADS.format(mine["repository"])):
                best = dict(version=version, notes=str(r.get("body") or "")[:4000], url=a["browser_download_url"], sha256=digest[1])
    return best


def _allowed(name):
    """a file of the project, inside its folder"""
    parts = name.split("/")
    if not name or re.search(r'[\\:*?"<>|\x00-\x1f]', name) or {"", ".", ".."} & set(parts):
        return False
    for part in parts:
        # Windows silently aliases trailing dots/spaces and reserves device names,
        # even when an extension is present (for example CON.txt).
        if part.endswith((" ", ".")) or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\..*)?", part):
            return False
    return parts[0].casefold() not in OWN


def unpack(body, version):
    """{name: contents} of a release ZIP, after checking its layout and manifest."""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            entries = [i for i in z.infolist() if not i.is_dir()]
            if not entries or len(entries) > 2000 or sum(i.file_size for i in entries) > LARGEST:
                raise Failure("update.damaged")
            files, root, canonical = {}, None, set()
            for item in entries:
                parts = item.filename.split("/")
                if len(parts) < 2 or not parts[0] or len(item.filename) > 260:
                    raise Failure("update.damaged")
                if root is None:
                    root = parts[0]
                name = "/".join(parts[1:])
                key = unicodedata.normalize("NFC", name).casefold()
                if parts[0] != root or not _allowed(name) or key in canonical or item.flag_bits & 1:
                    raise Failure("update.damaged")
                canonical.add(key)
                files[name] = z.read(item)
            # A file cannot also be a parent directory of another archive entry.
            if any(
                unicodedata.normalize("NFC", "/".join(name.split("/")[:index])).casefold() in canonical
                for name in files
                for index in range(1, len(name.split("/")))
            ):
                raise Failure("update.damaged")
        about = json.loads(files[RELEASE])
        good = (
            isinstance(about, dict)
            and about.get("version") == version
            and isinstance(about.get("files"), list)
            and sorted(about["files"]) == sorted(files.keys() - {RELEASE})
            and all(map(_allowed, files))
        )
    except (zipfile.BadZipFile, KeyError, ValueError, TypeError, RuntimeError) as e:
        raise Failure("update.damaged") from e
    if not good:
        raise Failure("update.damaged")
    return files


def _write(root, name, body):
    path = os.path.join(root, *name.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "wb") as f:
        f.write(body)
    os.replace(path + ".new", path)


def _read(root, name):
    try:
        with open(os.path.join(root, *name.split("/")), "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _erase(root, name):
    path = os.path.join(root, *name.split("/"))
    if os.path.exists(path):
        os.remove(path)


def place(files, root=paths.ROOT):
    """puts them over the current version and removes those that are no longer in it. All or nothing: if one fails, everything goes back"""
    mine = installed(root) or {"files": []}
    gone = [n for n in mine["files"] if isinstance(n, str) and _allowed(n) and n not in files]
    names = [*sorted(files.keys() - {RELEASE}), *gone, RELEASE]  # release.json last: until then it is still the previous version
    shutil.rmtree(PREVIOUS, ignore_errors=True)
    before = {n: _read(root, n) for n in names}
    for n, body in before.items():
        if body is not None:
            _write(PREVIOUS, n, body)
    done = []
    try:
        for n in names:
            done.append(n)
            if n in files:
                _write(root, n, files[n])
            else:
                _erase(root, n)
    except OSError as e:
        try:
            for n in reversed(done):
                _erase(root, n + ".new")
                if before[n] is None:
                    _erase(root, n)
                elif before[n] != _read(root, n):
                    _write(root, n, before[n])
        except OSError:
            raise Failure("update.half_placed", folder=PREVIOUS) from e
        raise Failure("update.not_placed", why=e.strerror or e) from e


def download(release):
    body = _get(release["url"], LARGEST)
    if hashlib.sha256(body).hexdigest() != release["sha256"]:
        raise Failure("update.damaged")
    return unpack(body, release["version"])
