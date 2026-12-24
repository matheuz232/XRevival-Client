"""py -m tests [NAME ...]: runs the tests. None of them opens the game, but almost all need the tables that the installer reads from it (data/):
without them only those in WITHOUT_TABLES run. Those that check the messages with the game's own code also need FR_IMAGE (see gamefiles/image.py). Those in NETWORK open sockets on this computer and only run when named.
"""

import glob
import os
import subprocess
import sys

import paths

NETWORK = {"admin", "bridge", "master"}
WITHOUT_TABLES = {"front_door", "guard", "i18n", "memory", "proxy", "session", "update", "web_ports", "welcome", "unified_host", "random_map"}
HERE = os.path.dirname(os.path.abspath(__file__))

names = sys.argv[1:] or sorted({os.path.basename(f)[5:-3] for f in glob.glob(os.path.join(HERE, "test_*.py"))} - NETWORK)
if not sys.argv[1:] and not os.path.exists(paths.data("texts.json")):
    names = sorted(WITHOUT_TABLES)
    print("The tables of the game are missing: only the tests that do not need them")
if not os.environ.get("FR_IMAGE"):

    def uses_the_program(name):
        with open(os.path.join(HERE, f"test_{name}.py"), encoding="utf-8") as f:
            return "Emulator(" in f.read()

    without = [name for name in names if uses_the_program(name)]
    names = [name for name in names if name not in without]
    if without:
        print("Without FR_IMAGE these do not run:", ", ".join(without))
failed = []
for name in names:
    r = subprocess.run(
        [sys.executable, "-m", "tests.test_" + name],
        cwd=os.path.dirname(HERE),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
    )
    print(f"{name:16} {'ok' if not r.returncode else 'FAILED'}", flush=True)
    if r.returncode:
        failed.append(name)
        print("\n".join((r.stdout + r.stderr).splitlines()[-12:]))
sys.exit(bool(failed))
