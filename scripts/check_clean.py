"""Checks that what git would publish is only this project's own text: no game material, keys, binaries or personal data.  py scripts/check_clean.py"""

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = {".py", ".js", ".css", ".html", ".svg", ".webp", ".json", ".md", ".txt", ".c", ".cpp", ".def", ".bat", ".toml", ".yml"}
NO_KIND = {"VERSION", "LICENSE", ".gitignore", ".gitattributes", ".editorconfig", ".clang-format", ".prettierignore"}
PRIVATE = ("data/", "assets/", "state/")
LIBRARIES = "launcher/web/lib/"  # three.js, with its own licence
BINARY_ASSETS = {"launcher/web/xrevival-logo.webp"}  # reviewed project branding, not game content
LARGEST = 150_000
SIGNS = {
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    "a long run of raw data": re.compile(r"[0-9A-Fa-f]{160,}|[A-Za-z0-9+/]{240,}"),
    "a folder of somebody's computer": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+\w", re.I),
    "an e-mail address": re.compile(r"[\w.+-]+@[\w-]+\.(?:com|net|org|es|io|dev)\b"),
}


def published():
    r = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [f for f in r.stdout.splitlines() if os.path.exists(os.path.join(ROOT, f))]


def problems(name):
    if name.startswith(PRIVATE):
        yield "it belongs to one computer"
    base = os.path.basename(name)
    if os.path.splitext(name)[1] not in KINDS and base not in NO_KIND:
        yield "unexpected kind of file"
    with open(os.path.join(ROOT, name), "rb") as f:
        body = f.read()
    if name in BINARY_ASSETS:
        if len(body) > 2_000_000 or len(body) < 12 or body[:4] != b"RIFF" or body[8:12] != b"WEBP":
            yield "invalid or oversized WebP branding asset"
        return
    if b"\0" in body:
        yield "it is not text"
        return
    if name.startswith(LIBRARIES):
        return
    if len(body) > LARGEST:
        yield f"too large ({len(body)} bytes)"
    text = body.decode("utf-8", "replace")
    for what, sign in SIGNS.items():
        found = sign.search(text)
        if found:
            yield f"line {text.count(chr(10), 0, found.start()) + 1} has {what}"


def main():
    names = published()
    found = [f"{name}: {problem}" for name in names for problem in problems(name)]
    print("\n".join(found) or f"{len(names)} files, all clean")
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
