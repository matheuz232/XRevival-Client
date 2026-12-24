"""Makes the ZIP of a release with only what is needed to play, in dist/.  py scripts/build_release.py VERSION OWNER/REPOSITORY
Also dist/notes.md, the part of CHANGELOG.md about that version. The workflow release.yml runs it when a tag vVERSION is pushed."""

import json
import os
import re
import subprocess
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from launcher import update  # noqa: E402

FOLDERS = ("client/", "companion/", "gamefiles/", "launcher/", "server/")
FILES = {
    "paths.py",
    "requirements.txt",
    "README.md",
    "LICENSE",
    "THIRD_PARTY.md",
    "LEGAL.md",
    "VERSION",
    "docs/PLAYING.md",
    "docs/HOSTING.md",
    "scripts/start.bat",
}


def git(*what):
    return subprocess.run(["git", *what], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def wanted(name):
    hidden = os.path.basename(name).startswith(".")
    return not hidden and (name.startswith(FOLDERS) or name in FILES or "/" not in name and name.endswith(".bat"))


def notes(version):
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        found = re.search(rf"^## {re.escape(version)}\b[^\n]*\n(.*?)(?=^## |\Z)", f.read(), re.S | re.M)
    if not found or not found[1].strip():
        sys.exit(f"CHANGELOG.md says nothing about {version}")
    return found[1].strip() + "\n"


def whole_links(text, name, names, repository):
    """the links to what is not in the ZIP lead to the repository"""

    def change(m):
        target = os.path.normpath(os.path.join(os.path.dirname(name), m[1])).replace("\\", "/")
        return m[0] if target.partition("#")[0] in names else f"](https://github.com/{repository}/blob/HEAD/{target})"

    text = re.sub(r"\]\(\.\./\.\./(issues|releases)([\w/]*)\)", rf"](https://github.com/{repository}/\1\2)", text)
    return re.sub(r"\]\((?!https?:|#)([^)\s]+)\)", change, text)


def main(version, repository):
    if not update.order(version):
        sys.exit("the version has to be like 1.2.0")
    names = sorted(filter(wanted, git("ls-files").splitlines()))
    date = time.gmtime(int(git("log", "-1", "--format=%ct")))[:6]  # the same commit, the same ZIP
    about = notes(version)
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    target = os.path.join(ROOT, "dist", update.ASSET.format(version))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:

        def add(name, body):
            z.writestr(zipfile.ZipInfo("Former Rebel/" + name, date), body, zipfile.ZIP_DEFLATED)

        for name in names:
            with open(os.path.join(ROOT, name), "rb") as f:
                body = f.read()
            if name.endswith(".md"):
                body = whole_links(body.decode("utf-8"), name, names, repository).encode("utf-8")
            add(name, body)
        add(update.RELEASE, json.dumps(dict(version=version, repository=repository, files=names), indent=1))
    with open(target, "rb") as f:
        update.unpack(f.read(), version)  # the launcher has to accept it
    with open(os.path.join(ROOT, "dist", "notes.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(about)
    print(f"{os.path.relpath(target, ROOT)}: {len(names)} files, {os.path.getsize(target) >> 10} KB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
