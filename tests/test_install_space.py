"""Disk-space preflight fails before the installer changes any files."""

import os
import tempfile
from unittest.mock import patch

from launcher import install


def test_disk_space_preflight_accepts_sufficient_space():
    with tempfile.TemporaryDirectory() as folder:
        game = os.path.join(folder, "game")
        os.mkdir(game)
        usage = os.statvfs if hasattr(os, "statvfs") else None
        free = 3 * 1024**3
        disk = type("DiskUsage", (), {"free": free})()
        with (
            patch.object(install.paths, "ROOT", folder),
            patch.object(install.paths, "DATA", os.path.join(folder, "data")),
            patch.object(install.shutil, "disk_usage", return_value=disk),
        ):
            install.check_disk_space(game, pictures=False)
            install.check_disk_space(game, pictures=True)


def test_disk_space_preflight_rejects_low_space_for_pictures():
    with tempfile.TemporaryDirectory() as folder:
        game = os.path.join(folder, "game")
        os.mkdir(game)
        disk = type("DiskUsage", (), {"free": 1024**3})()
        with (
            patch.object(install.paths, "ROOT", folder),
            patch.object(install.paths, "DATA", os.path.join(folder, "data")),
            patch.object(install.shutil, "disk_usage", return_value=disk),
        ):
            try:
                install.check_disk_space(game, pictures=True)
            except install.Failure as error:
                assert "install.disk_space" in str(error) or "2048" in str(error)
            else:
                raise AssertionError("low disk space must block picture extraction")


def test_disk_space_preflight_uses_existing_parent_for_new_data_folder():
    with tempfile.TemporaryDirectory() as folder:
        nested = os.path.join(folder, "not-created", "yet")
        assert install._existing_directory(nested) == folder


if __name__ == "__main__":
    test_disk_space_preflight_accepts_sufficient_space()
    test_disk_space_preflight_rejects_low_space_for_pictures()
    test_disk_space_preflight_uses_existing_parent_for_new_data_folder()
    print("good")
