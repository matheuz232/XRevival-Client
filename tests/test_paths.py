"""Portable runtime selection must never silently use a system Python."""

import os
import sys
import tempfile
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
