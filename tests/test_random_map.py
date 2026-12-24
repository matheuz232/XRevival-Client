"""The random map picker must only select maps supported by the current mode."""

import sys
import types
from unittest.mock import patch

from launcher import player


def test_random_map_excludes_current_and_unsupported_maps():
    fake_modes = types.SimpleNamespace(
        MAPS={"midway": {}, "arena-two": {}, "unsupported": {}},
        chosen=lambda: ("domination", "midway"),
        fits=lambda mode, arena: arena in ("midway", "arena-two"),
    )
    selected = []
    api = object.__new__(player.Api)
    api.do_map = lambda data: selected.append(data)
    with patch.dict(sys.modules, {"server.modes": fake_modes}), patch.object(player.random, "choice", lambda values: values[0]):
        result = player.Api.do_random_map(api, {})
    assert result == {"mode": "domination", "map": "arena-two"}
    assert selected == [{"mode": "domination", "map": "arena-two"}]


def test_random_map_handles_only_one_compatible_map():
    fake_modes = types.SimpleNamespace(
        MAPS={"midway": {}, "unsupported": {}},
        chosen=lambda: ("domination", "midway"),
        fits=lambda mode, arena: arena == "midway",
    )
    selected = []
    api = object.__new__(player.Api)
    api.do_map = lambda data: selected.append(data)
    with patch.dict(sys.modules, {"server.modes": fake_modes}), patch.object(player.random, "choice", lambda values: values[0]):
        result = player.Api.do_random_map(api, {})
    assert result == {"mode": "domination", "map": "midway"}
    assert selected == [{"mode": "domination", "map": "midway"}]
