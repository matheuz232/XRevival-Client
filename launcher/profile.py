"""Persistent local launcher identity and first-run player preferences.

The portable build stores this data in Data/State. The development build stores it
in state/. Existing Former Rebel preference files remain authoritative so this
profile layer does not discard or rewrite the original selection formats.
"""

import os
import uuid
from datetime import datetime, timezone

import paths

PROFILE_FILE = paths.state("player_profile.json")
CHOICE_FILE = paths.state("choice.json")
MODE_FILE = paths.state("mode.json")
PROFILE_FORMAT = "xrevival-local-player"
PROFILE_VERSION = 1


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _identity(value):
    if not isinstance(value, dict) or value.get("format") != PROFILE_FORMAT:
        return False
    try:
        uuid.UUID(value.get("profile_id", ""))
    except (AttributeError, TypeError, ValueError):
        return False
    return True


def _ensure_preferences():
    from launcher import session

    current = session.settings()
    stored = paths.load_json(session.SETTINGS_FILE, None)
    if stored != current:
        session.save(current)

    choice = paths.load_json(CHOICE_FILE, None)
    if not isinstance(choice, dict):
        choice = {}
    defaults = {
        "faction": 2,
        "character": 0,
        "ability": 0,
        "loadout": 0,
        "fittings": {},
        "outfits": {},
        "skins": {},
    }
    changed = False
    for key, default in defaults.items():
        expected = dict if isinstance(default, dict) else int
        value = choice.get(key)
        if not isinstance(value, expected) or isinstance(value, bool):
            choice[key] = default.copy() if isinstance(default, dict) else default
            changed = True
    if changed or not os.path.isfile(CHOICE_FILE):
        paths.save_json(CHOICE_FILE, choice, indent=2)

    mode = paths.load_json(MODE_FILE, None)
    if not isinstance(mode, dict) or not isinstance(mode.get("mode"), str) or not isinstance(mode.get("arena"), str):
        paths.save_json(MODE_FILE, {"mode": "domination", "arena": "midway"})


def ensure():
    """Create a stable local player identity and initialize missing preferences."""
    _ensure_preferences()
    previous = paths.load_json(PROFILE_FILE, None)
    now = _now()
    if _identity(previous):
        created = previous.get("created_at")
        if not isinstance(created, str) or not created:
            created = now
        profile_id = previous["profile_id"]
    else:
        created = now
        profile_id = str(uuid.uuid4())

    from launcher import session

    value = {
        "format": PROFILE_FORMAT,
        "version": PROFILE_VERSION,
        "profile_id": profile_id,
        "created_at": created,
        "last_seen": now,
        "display_name": session.settings()["name"],
    }
    paths.save_json(PROFILE_FILE, value, indent=2)
    return value


def rename(display_name):
    """Keep the local profile label aligned with the Player name setting."""
    value = paths.load_json(PROFILE_FILE, None)
    if not _identity(value):
        value = ensure()
    value["display_name"] = str(display_name)[:20]
    value["last_seen"] = _now()
    paths.save_json(PROFILE_FILE, value, indent=2)
    return value


def summary():
    """Safe profile metadata for the launcher; never exposes filesystem paths."""
    value = paths.load_json(PROFILE_FILE, None)
    if not _identity(value):
        value = ensure()
    return {
        "id": value["profile_id"],
        "created_at": value["created_at"],
        "display_name": value["display_name"],
        "storage": "portable" if paths.PORTABLE else "local",
    }
