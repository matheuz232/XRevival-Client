"""Build the self-contained Windows x64 XRevival Portable folder and ZIP.

Run on Windows x64 from a CPython 3.13 developer environment. The release job must
provide WEBVIEW2_FIXED_RUNTIME_DIR pointing at the extracted Fixed Version folder
containing msedgewebview2.exe. Python packages and Zig are downloaded only here,
never on the player's machine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_FOLDERS = ("client", "companion", "gamefiles", "launcher", "server", "docs")
ROOT_FILES = ("paths.py", "requirements.txt", "README.md", "LICENSE", "LEGAL.md", "THIRD_PARTY.md", "SECURITY.md")
PYTHON_VERSION = ".".join(map(str, sys.version_info[:3]))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run(command: list[str], **kwargs) -> None:
    subprocess.run(command, cwd=ROOT, check=True, **kwargs)


def copy_source(stage: Path) -> None:
    for name in SOURCE_FOLDERS:
        shutil.copytree(ROOT / name, stage / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    for name in ROOT_FILES:
        shutil.copy2(ROOT / name, stage / name)
    (stage / "xrevival.portable").write_text("XRevival portable package marker\n", encoding="utf-8")
    for relative in ("Data/GameData", "Data/Assets", "Data/State", "Components"):
        (stage / relative).mkdir(parents=True, exist_ok=True)


def install_private_python(stage: Path) -> None:
    if os.name != "nt" or sys.maxsize <= 2**32:
        raise RuntimeError("Portable packages must be built on Windows x64.")
    major_minor = f"{sys.version_info.major}{sys.version_info.minor}"
    runtime = stage / "Runtime" / "Python"
    runtime.mkdir(parents=True)
    archive = f"python-{PYTHON_VERSION}-embed-amd64.zip"
    url = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{archive}"
    download = stage / "Runtime" / archive
    urllib.request.urlretrieve(url, download)
    with zipfile.ZipFile(download) as package:
        package.extractall(runtime)
    download.unlink(missing_ok=True)

    pth = runtime / f"python{major_minor}._pth"
    if not pth.exists():
        raise RuntimeError(f"Embedded Python path file is missing: {pth.name}")
    lines = [line.strip() for line in pth.read_text(encoding="utf-8").splitlines() if line.strip()]
    if "Lib/site-packages" not in lines:
        lines.append("Lib/site-packages")
    if "import site" not in lines:
        lines.append("import site")
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")

    site_packages = runtime / "Lib" / "site-packages"
    site_packages.mkdir(parents=True, exist_ok=True)
    run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:", "--requirement", str(ROOT / "requirements.txt"), "--target", str(site_packages)])


def build_native_components(stage: Path) -> None:
    from launcher import build_client

    with tempfile.TemporaryDirectory(prefix="xrevival-release-tools-") as folder:
        zig = build_client._download(folder)
        dll = Path(build_client.build(print, zig=zig))
        target = stage / "Components" / "upc_r2_loader64.dll"
        shutil.copy2(dll, target)
    source = ROOT / "client" / "local_client.cpp"
    manifest = {
        "architecture": "x86_64",
        "source_sha256": sha256(source),
        "dll_sha256": sha256(target),
        "compiler": "Zig " + build_client.ZIG,
    }
    (stage / "Components" / "client-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def include_webview2(stage: Path, source: Path) -> None:
    runtime_exe = source / "msedgewebview2.exe"
    if not runtime_exe.is_file():
        raise RuntimeError(f"Fixed Version runtime folder must contain msedgewebview2.exe: {source}")
    destination = stage / "Runtime" / "WebView2"
    shutil.copytree(source, destination, dirs_exist_ok=True)


def build_bootstrap(stage: Path, zig: str) -> None:
    source = ROOT / "native" / "xrevival_bootstrap.c"
    output = stage / "XRevival.exe"
    run([zig, "cc", "-target", "x86_64-windows-gnu", "-municode", "-O2", "-s", "-Wl,-subsystem,windows", str(source), "-o", str(output)])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--webview-runtime", default=os.environ.get("WEBVIEW2_FIXED_RUNTIME_DIR"))
    parser.add_argument("--output", default=str(ROOT / "dist"))
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 13):
        raise RuntimeError("Build the portable runtime with CPython 3.13 x64.")
    if not args.webview_runtime:
        raise RuntimeError("Set WEBVIEW2_FIXED_RUNTIME_DIR or pass --webview-runtime.")

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xrevival-portable-") as folder:
        stage = Path(folder) / "XRevival-Portable"
        stage.mkdir()
        copy_source(stage)
        install_private_python(stage)
        build_native_components(stage)
        include_webview2(stage, Path(args.webview_runtime).resolve())
        with tempfile.TemporaryDirectory(prefix="xrevival-release-tools-") as tools_folder:
            from launcher import build_client
            zig = build_client._download(tools_folder)
            build_bootstrap(stage, zig)
        target = output / "XRevival-Portable.zip"
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as archive:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(stage.parent))
        print(f"Created {target} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
