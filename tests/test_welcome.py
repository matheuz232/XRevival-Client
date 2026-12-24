import json
import os
import tempfile
from unittest.mock import patch

from launcher import player


def test_welcome_is_pending_on_fresh_portable_state():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "xrevival.json")
        with patch.object(player, "WELCOME_FILE", path):
            assert player.welcome_pending() is True


def test_welcome_is_only_pending_until_acknowledged():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "xrevival.json")
        with patch.object(player, "WELCOME_FILE", path):
            player.mark_welcome_seen()
            assert player.welcome_pending() is False


def test_welcome_acknowledgement_preserves_other_state():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "xrevival.json")
        with open(path, "w", encoding="utf-8") as stream:
            json.dump({"existing": "preserved"}, stream)
        with patch.object(player, "WELCOME_FILE", path):
            player.mark_welcome_seen()
        with open(path, encoding="utf-8") as stream:
            assert json.load(stream) == {"existing": "preserved", "welcome_seen": True}
