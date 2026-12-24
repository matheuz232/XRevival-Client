"""Every location the project uses, in one place."""

import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")  # tables built from the player's own copy of the game
ASSETS = os.path.join(ROOT, "assets")  # pictures and 3D models for the launcher, same origin
STATE = os.environ.get("FR_STATE_FOLDER") or os.path.join(ROOT, "state")  # settings, keys, logs and everything else created at run time
CLIENT = os.path.join(ROOT, "client")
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
    except (OSError, ValueError):
        return default


def save_json(path, value, **options):
    """Write a JSON file in one step, so that nobody ever reads half of it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.{os.getpid()}.tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, **options)
    os.replace(temporary, path)


def game():
    """The game folder chosen in the launcher (or in FR_GAME)."""
    saved = load_json(GAME_SETTING, {})
    return os.path.normpath(saved.get("folder") or os.environ.get("FR_GAME") or os.path.join(ROOT, "..", "game"))


def program(folder=None):
    """The program of the game: the largest .exe of its folder. None when there is none"""
    try:
        found = [e for e in os.scandir(folder or game()) if e.name.lower().endswith(".exe") and e.is_file()]
    except OSError:
        return None
    return max(found, key=lambda e: e.stat().st_size).path if found else None


def set_game(folder):
    save_json(GAME_SETTING, {"folder": os.path.normpath(folder)})
