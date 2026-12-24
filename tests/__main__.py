"""py -m tests [NAME ...]: runs the tests. Most tests need local game-derived tables.
Without those tables, only the tests in WITHOUT_TABLES run. Tests that parse the game's own
messages also need FR_IMAGE. Tests in NETWORK open sockets and only run when named.
"""

import glob
import os
import subprocess
import sys

import paths

NETWORK = {"admin", "bridge", "master"}
WITHOUT_TABLES = {
    "bootstrap",
    "front_door",
    "guard",
    "i18n",
    "install_space",
    "memory",
    "paths",
    "player_profile",
    "portable_package",
    "proxy",
    "random_map",
    "session",
    "session_settings",
    "settings_transfer",
    "unified_host",
    "update",
    "web_ports",
    "window_http",
    "welcome",
    "window_paths",
}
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
