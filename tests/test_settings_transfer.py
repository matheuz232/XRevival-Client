"""Portable Player settings export/import never touches game or host files."""

import json
import os
import tempfile

from launcher import player, session
from launcher.window import UserError


def test_settings_round_trip():
    with tempfile.TemporaryDirectory() as folder:
        settings_file = os.path.join(folder, "launcher.json")
        exported = os.path.join(folder, "xrevival-settings.json")
        session.SETTINGS_FILE = settings_file
        session.save({"name": "Portable Player", "warmup": 45, "servers": ["one.example", "one.example"], "updates": False})
        player.export_settings(exported)
        with open(exported, encoding="utf-8") as stream:
            package = json.load(stream)
        assert package["format"] == player.SETTINGS_EXPORT_FORMAT
        assert package["version"] == player.SETTINGS_EXPORT_VERSION
        session.save({"name": "Changed"})
        session.save(player.import_settings(exported))
        restored = session.settings()
        assert restored["name"] == "Portable Player"
        assert restored["warmup"] == 45
        assert restored["servers"] == ["one.example"]
        assert restored["updates"] is False


def test_import_rejects_unknown_or_malformed_packages():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "invalid.json")
        for value in ([], {"format": "other", "version": 1, "settings": {}}):
            with open(path, "w", encoding="utf-8") as stream:
                json.dump(value, stream)
            try:
                player.import_settings(path)
            except UserError:
                pass
            else:
                raise AssertionError("invalid settings package was accepted")


def test_import_enforces_size_limit():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "large.json")
        with open(path, "wb") as stream:
            stream.write(b" " * (player.SETTINGS_EXPORT_LIMIT + 1))
        try:
            player.import_settings(path)
        except UserError as error:
            assert "too large" in str(error)
        else:
            raise AssertionError("oversized settings package was accepted")


if __name__ == "__main__":
    test_settings_round_trip()
    test_import_rejects_unknown_or_malformed_packages()
    test_import_enforces_size_limit()
    print("good")
