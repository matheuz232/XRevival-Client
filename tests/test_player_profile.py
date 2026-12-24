"""The launcher creates and reuses a stable local player profile on first run."""

import json
import os
import tempfile
from unittest.mock import patch

from launcher import profile, session
import paths


def isolated(folder):
    return (
        patch.object(profile, "PROFILE_FILE", os.path.join(folder, "player_profile.json")),
        patch.object(profile, "CHOICE_FILE", os.path.join(folder, "choice.json")),
        patch.object(profile, "MODE_FILE", os.path.join(folder, "mode.json")),
        patch.object(session, "SETTINGS_FILE", os.path.join(folder, "launcher.json")),
    )


def test_first_run_creates_identity_and_default_preferences():
    with tempfile.TemporaryDirectory() as folder:
        patches = isolated(folder)
        for item in patches:
            item.start()
        try:
            created = profile.ensure()
            assert created["format"] == profile.PROFILE_FORMAT
            assert len(created["profile_id"]) == 36
            assert os.path.isfile(profile.PROFILE_FILE)
            assert os.path.isfile(session.SETTINGS_FILE)
            assert os.path.isfile(profile.CHOICE_FILE)
            assert os.path.isfile(profile.MODE_FILE)
            assert paths.load_json(profile.CHOICE_FILE) == {
                "faction": 2,
                "character": 0,
                "ability": 0,
                "loadout": 0,
                "fittings": {},
                "outfits": {},
                "skins": {},
            }
            assert paths.load_json(profile.MODE_FILE) == {"mode": "domination", "arena": "midway"}
            assert session.settings()["name"] == "Player"
        finally:
            for item in reversed(patches):
                item.stop()


def test_existing_identity_and_player_choices_survive_restart():
    with tempfile.TemporaryDirectory() as folder:
        patches = isolated(folder)
        for item in patches:
            item.start()
        try:
            first = profile.ensure()
            session.save({"name": "Ranger"})
            profile.rename("Ranger")
            choice = paths.load_json(profile.CHOICE_FILE)
            choice.update(faction=3, skins={"weapon-a": "skin-a"}, outfits={"3/1": "outfit-a"})
            paths.save_json(profile.CHOICE_FILE, choice)
            again = profile.ensure()
            assert again["profile_id"] == first["profile_id"]
            assert again["display_name"] == "Ranger"
            saved = paths.load_json(profile.CHOICE_FILE)
            assert saved["faction"] == 3
            assert saved["skins"] == {"weapon-a": "skin-a"}
            assert saved["outfits"] == {"3/1": "outfit-a"}
            assert profile.summary()["id"] == first["profile_id"]
        finally:
            for item in reversed(patches):
                item.stop()


def test_invalid_profile_metadata_is_replaced_without_losing_preferences():
    with tempfile.TemporaryDirectory() as folder:
        patches = isolated(folder)
        for item in patches:
            item.start()
        try:
            paths.save_json(profile.CHOICE_FILE, {"faction": 4, "skins": {"w": "s"}})
            paths.save_json(profile.PROFILE_FILE, {"format": "wrong", "profile_id": "not-a-uuid"})
            result = profile.ensure()
            assert result["profile_id"] != "not-a-uuid"
            saved = paths.load_json(profile.CHOICE_FILE)
            assert saved["faction"] == 4
            assert saved["skins"] == {"w": "s"}
            assert saved["loadout"] == 0
        finally:
            for item in reversed(patches):
                item.stop()


if __name__ == "__main__":
    test_first_run_creates_identity_and_default_preferences()
    test_existing_identity_and_player_choices_survive_restart()
    test_invalid_profile_metadata_is_replaced_without_losing_preferences()
    print("good")
