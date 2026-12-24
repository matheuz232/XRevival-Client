"""Settings loaded from disk are normalized before they reach Player or Host logic."""

import json
import tempfile
from unittest.mock import patch

from launcher import session


def test_defaults_are_complete_and_independent():
    with tempfile.TemporaryDirectory() as folder:
        path = folder + "/settings.json"
        with patch.object(session, "SETTINGS_FILE", path):
            first = session.settings()
            first["servers"].append("example.test")
            assert session.settings()["servers"] == []
            assert session.settings()["name"] == "Player"


def test_malformed_values_are_replaced_safely():
    with tempfile.TemporaryDirectory() as folder:
        path = folder + "/settings.json"
        with open(path, "w", encoding="utf-8") as stream:
            json.dump(
                {
                    "warmup": True,
                    "rivals": 999,
                    "allies": "many",
                    "level": 2,
                    "minutes": 0,
                    "rival_faction": False,
                    "name": "  ",
                    "server": 42,
                    "master": " valid.example ",
                    "avatar": None,
                    "servers": ["one.example", 7, "one.example", "two.example"],
                    "updates": "yes",
                    "pictures": False,
                    "unknown": "ignored",
                },
                stream,
            )
        with patch.object(session, "SETTINGS_FILE", path):
            value = session.settings()
        assert value == {
            **session.DEFAULTS,
            "servers": ["one.example", "two.example"],
            "level": 2,
            "master": "valid.example",
            "pictures": False,
        }


def test_save_persists_only_normalized_values():
    with tempfile.TemporaryDirectory() as folder:
        path = folder + "/settings.json"
        with patch.object(session, "SETTINGS_FILE", path):
            session.save({"name": "  Matheus\n", "warmup": 20, "servers": ["a", "a", None], "updates": False})
            with open(path, encoding="utf-8") as stream:
                saved = json.load(stream)
        assert saved["name"] == "Matheus"
        assert saved["servers"] == ["a"]
        assert saved["updates"] is False
        assert saved["warmup"] == 20
        assert set(saved) == set(session.DEFAULTS)


if __name__ == "__main__":
    test_defaults_are_complete_and_independent()
    test_malformed_values_are_replaced_safely()
    test_save_persists_only_normalized_values()
    print("good")
