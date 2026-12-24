"""The update manifest the game asks for at start: it describes the player's own installation, so that there is nothing to download."""

import os
import re

import paths

LEFT_OUT = (".dll", ".exe", ".log", ".bak", ".manifest", ".sdfver")


def build(folder=None):
    folder = folder or paths.game()
    files = {}
    for place, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(place, name)
            if not name.lower().endswith(LEFT_OUT) and ".orig" not in name:
                files[os.path.relpath(path, folder).replace("\\", "/")] = dict(size=os.path.getsize(path), hash="0" * 16)
    archives = []
    with open(os.path.join(folder, "hunter", "sdf", "pc", "data", "sdf.sdfver")) as f:  # "NUMBER: files size hash ..."
        for line in f:
            row = re.match(r"(\d+): \d+ (\d+) (\d+)", line)
            if row:
                archives.append(dict(id=int(row[1]), size=int(row[2]), hash=row[3], chunks=[]))
    with open(os.path.join(folder, "version.txt")) as f:
        branch, *_, build_number = re.match(r"([a-z]+)_.*?_(\d{4})_", f.read()).groups()
    version = f"{branch}_{build_number}"
    return dict(
        version=version, manifestVersion=4, folder="", files=files, fileList=list(files), archives=archives, patches=[], minClientVersion=version, branch=branch
    )
