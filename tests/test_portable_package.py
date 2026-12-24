"""Portable package manifest and final ZIP verification tests."""

import tempfile
import zipfile
from pathlib import Path

from scripts import build_portable


REQUIRED = (
    "XRevival.exe",
    "xrevival.portable",
    "Runtime/Python/python.exe",
    "Runtime/Python/pythonw.exe",
    "Runtime/WebView2/msedgewebview2.exe",
    "Components/upc_r2_loader64.dll",
    "Components/client-manifest.json",
)


def make_stage(root, omit=None):
    stage = root / "XRevival-Portable"
    for name in REQUIRED:
        if name != omit:
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(("fixture:" + name).encode())
    build_portable.write_package_manifest(stage)
    return stage


def write_zip(stage, target, tamper=None):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(stage.rglob("*")):
            relative = path.relative_to(stage.parent).as_posix()
            if path.is_dir():
                archive.writestr(relative + "/", b"")
            else:
                body = path.read_bytes()
                if relative == tamper:
                    body += b"-changed"
                archive.writestr(relative, body)


def test_portable_archive_manifest_accepts_intact_package():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        stage = make_stage(root)
        target = root / "portable.zip"
        write_zip(stage, target)
        build_portable.verify_archive(target)


def test_portable_archive_rejects_modified_payload():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        stage = make_stage(root)
        target = root / "portable.zip"
        write_zip(stage, target, "XRevival-Portable/XRevival.exe")
        try:
            build_portable.verify_archive(target)
        except RuntimeError as error:
            assert "integrity check failed" in str(error)
        else:
            raise AssertionError("modified portable payload was accepted")


def test_portable_archive_rejects_missing_runtime():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        stage = make_stage(root, "Runtime/WebView2/msedgewebview2.exe")
        target = root / "portable.zip"
        write_zip(stage, target)
        try:
            build_portable.verify_archive(target)
        except RuntimeError as error:
            assert "missing a required" in str(error)
        else:
            raise AssertionError("portable package without WebView2 was accepted")
