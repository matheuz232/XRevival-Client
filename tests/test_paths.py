"""Portable runtime selection must never silently use a system Python."""

import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import paths


def test_portable_runtime_selects_bundled_executables():
    with tempfile.TemporaryDirectory() as folder:
        runtime = os.path.join(folder, "Runtime", "Python")
        os.makedirs(runtime)
        gui = os.path.join(runtime, "pythonw.exe")
        console = os.path.join(runtime, "python.exe")
        for executable in (gui, console):
            with open(executable, "wb") as stream:
                stream.write(b"test")

        with patch.object(paths, "PORTABLE", True), patch.object(paths, "RUNTIME", runtime):
            assert paths.python_executable() == gui
            assert paths.python_executable(console=True) == console


def test_portable_runtime_never_falls_back_to_system_python():
    with tempfile.TemporaryDirectory() as folder:
        with patch.object(paths, "PORTABLE", True), patch.object(paths, "RUNTIME", folder):
            try:
                paths.python_executable()
            except FileNotFoundError as error:
                assert "Bundled XRevival runtime is missing" in str(error)
            else:
                raise AssertionError("portable mode must fail closed when its private runtime is missing")


def test_development_mode_uses_current_interpreter():
    with patch.object(paths, "PORTABLE", False):
        assert paths.python_executable() == sys.executable


def test_save_json_keeps_previous_file_when_serialization_fails():
    with tempfile.TemporaryDirectory() as folder:
        target = os.path.join(folder, "settings.json")
        paths.save_json(target, {"stable": True})
        try:
            paths.save_json(target, {"unsupported": object()})
        except TypeError:
            pass
        else:
            raise AssertionError("non-serializable values must fail")
        assert paths.load_json(target) == {"stable": True}
        assert os.listdir(folder) == ["settings.json"]


def test_save_json_concurrent_writers_never_share_temporary_files():
    with tempfile.TemporaryDirectory() as folder:
        target = os.path.join(folder, "settings.json")

        def write(sequence):
            value = {
                "writer": sequence % 7,
                "sequence": sequence,
                "payload": list(range(100)),
            }
            paths.save_json(target, value)

        with ThreadPoolExecutor(max_workers=8) as workers:
            list(workers.map(write, range(80)))

        with open(target, encoding="utf-8") as stream:
            final = json.load(stream)
        assert final["sequence"] in range(80)
        assert final["writer"] == final["sequence"] % 7
        assert final["payload"] == list(range(100))
        assert os.listdir(folder) == ["settings.json"]


def test_load_json_handles_invalid_utf8():
    with tempfile.TemporaryDirectory() as folder:
        target = os.path.join(folder, "broken.json")
        with open(target, "wb") as stream:
            stream.write(b"\xff\xfe")
        assert paths.load_json(target, {"fallback": True}) == {"fallback": True}


def test_game_folder_settings_recover_from_valid_but_malformed_json():
    with tempfile.TemporaryDirectory() as folder:
        setting = os.path.join(folder, "game.json")
        with patch.object(paths, "GAME_SETTING", setting), patch.dict(os.environ, {"FR_GAME": os.path.join(folder, "fallback")}):
            for value in ([1, 2], {"folder": 42}, {"folder": ""}, {"folder": None}):
                with open(setting, "w", encoding="utf-8") as stream:
                    json.dump(value, stream)
                assert paths.game() == os.path.normpath(os.path.join(folder, "fallback"))


def test_game_folder_settings_accept_valid_path():
    with tempfile.TemporaryDirectory() as folder:
        setting = os.path.join(folder, "game.json")
        selected = os.path.join(folder, "My Game")
        with patch.object(paths, "GAME_SETTING", setting), patch.dict(os.environ, {}, clear=False):
            with open(setting, "w", encoding="utf-8") as stream:
                json.dump({"folder": selected}, stream)
            assert paths.game() == os.path.normpath(selected)
