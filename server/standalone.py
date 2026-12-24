"""Standalone match server: only the match (11010) and the channel of the helper (11020), without login or game on this computer.
The settings are in state/server.json (created the first time). Each player joins with their launcher, which carries the login on their own computer.
usage: py -m server.standalone [SETTINGS_FILE]"""

import os
import sys
import time

import paths

FILE = paths.state("server.json")
SETTINGS = dict(
    title="My server",
    listen="127.0.0.2",
    password="",
    mode="domination",
    arena="midway",
    minutes=None,
    limit=None,
    warmup=20,
    rivals=4,
    allies=3,
    level=2,
    rival_faction=-1,
    seats=12,
    teams="share_out",
    rotation=[],
    master="",
)
# setting -> variable read by the modules of the server
VAR = dict(
    password="FR_PASSWORD",
    mode="FR_MODE",
    arena="FR_MAP",
    minutes="FR_MINUTES",
    limit="FR_LIMIT",
    warmup="FR_PREPARES",
    rivals="FR_RIVALS",
    allies="FR_ALLIES",
    level="FR_RIVAL",
    rival_faction="FR_RIVAL_FACTION",
    seats="FR_PLACES",
    teams="FR_TEAMS",
)


def fetch():
    v = paths.load_json(FILE, {})
    a = SETTINGS | {k: x for k, x in v.items() if k in SETTINGS}
    if set(v) != set(a):
        paths.save_json(FILE, a, indent=1)
    return a


if __name__ == "__main__":
    if len(sys.argv) > 1:
        FILE = os.path.abspath(sys.argv[1])
    a = fetch()
    for k, v in VAR.items():
        if a[k] is not None:
            os.environ[v] = str(a[k])
    from server import admin, front_door  # after setting the variables: the modules read them on import

    front_door.LOG = paths.state("match.log")
    open(front_door.LOG, "w").close()
    if not a["listen"].startswith("127.") and not a["password"]:
        print("WARNING: without a password anybody who reaches this address can join")
    front_door.log(f"[SERVER] {a['title']}: {a['mode']} on {a['arena']}")
    front_door.open_match(a["listen"])
    admin.ROTATION[:] = admin.rotation(a["rotation"])
    admin.open_it(front_door.log)
    if a["master"]:
        admin.announce(a, front_door.log)
    while True:
        time.sleep(3600)
