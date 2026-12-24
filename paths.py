"""Every location the project uses, in one place."""

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PORTABLE = os.path.isfile(os.path.join(ROOT, "xrevival.portable"))
DATA = os.path.join(ROOT, "Data", "GameData") if PORTABLE else os.path.join(ROOT, "data")
ASSETS = os.path.join(ROOT, "Data", "Assets") if PORTABLE else os.path.join(ROOT, "assets")
STATE = os.environ.get("FR_STATE_FOLDER") or (os.path.join(ROOT, "Data", "State") if PORTABLE else os.path.join(ROOT, "state"))
CLIENT = os.path.join(ROOT, "client")
RUNTIME = os.path.join(ROOT, "Runtime", "Python")


def python_executable(console=False):
    """Use the portable runtime when present; never fall back to system Python in portable mode."""
    if PORTABLE:
        name = "python.exe" if console else "pythonw.exe"
        executable = os.path.join(RUNTIME, name)
        if not os.path.isfile(executable):
            raise FileNotFoundError(f"Bundled XRevival runtime is missing: {executable}")
        return executable
    executable = sys.executable
    if console and os.path.basename(executable).lower() == "pythonw.exe":
        executable = os.path.join(os.path.dirname(executable), "python.exe")
    return executable


GAME_SETTING = os.path.join(STATE, "game.json")
ARCHIVE_INDEX = os.path.join("hunter", "sdf", "pc", "data", "sdf.sdftoc")

os.makedirs(STATE, exist_ok=True)


def data(*parts):
    return os.path.join(DATA, *parts)


def state(*parts):
    return os.path.join(STATE, *parts)


def load_json(path, default=None):
    """The contents of a JSON file, or `default` when it is missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, UnicodeError, ValueError):
        return default


def save_json(path, value, **options):
    """Atomically replace a JSON file without sharing temporary names across writers."""
    path = os.fsdecode(os.fspath(path))
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.",
        suffix=".tmp",
        dir=directory,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, **options)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def game():
    """The game folder chosen in the launcher (or in FR_GAME)."""
    saved = load_json(GAME_SETTING, {})
    folder = saved.get("folder") if isinstance(saved, dict) else None
    if not isinstance(folder, str) or not folder.strip():
        folder = os.environ.get("FR_GAME") or os.path.join(ROOT, "..", "game")
    return os.path.normpath(folder)


def program(folder=None):
    """The program of the game: the largest .exe of its folder. None when there is none"""
    try:
        found = [e for e in os.scandir(folder or game()) if e.name.lower().endswith(".exe") and e.is_file()]
    except OSError:
        return None
    return max(found, key=lambda e: e.stat().st_size).path if found else None


def set_game(folder):
    save_json(GAME_SETTING, {"folder": os.path.normpath(folder)})
