"""Local launcher file routes must remain inside their configured roots."""

import os
import tempfile

from launcher.window import inside


def test_inside_accepts_normalized_paths_within_root():
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "web")
        os.mkdir(root)
        assert inside(root, "index.html") == os.path.join(root, "index.html")
        assert inside(root, "nested/../player.html") == os.path.join(root, "player.html")


def test_inside_rejects_parent_and_sibling_prefix_traversal():
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "web")
        sibling = os.path.join(folder, "web-private")
        os.mkdir(root)
        os.mkdir(sibling)
        assert inside(root, "../outside.txt") is None
        assert inside(root, sibling) is None
        assert inside(root, os.path.join(folder, "outside.txt")) is None


def test_inside_rejects_empty_root_and_invalid_routes():
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "web")
        os.mkdir(root)
        assert inside(root, "") is None
        assert inside(root, "\\0hidden") is None
        assert inside(root, None) is None


def test_inside_rejects_symlink_escape_when_supported():
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "web")
        outside = os.path.join(folder, "private")
        os.mkdir(root)
        os.mkdir(outside)
        try:
            os.symlink(outside, os.path.join(root, "shortcut"), target_is_directory=True)
        except OSError:
            return  # Symlink creation may be disabled by the Windows runner policy.
        assert inside(root, "shortcut/secret.txt") is None
