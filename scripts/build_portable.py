"""Build a self-contained Windows x64 XRevival portable folder and ZIP.

Run on a Windows x64 developer machine with CPython 3.13. The Fixed Version
WebView2 Runtime is supplied through WEBVIEW2_FIXED_RUNTIME_DIR; player machines
do not download or install Python packages or compiler tools.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Script execution puts scripts/ at sys.path[0]; always resolve imports from the checkout.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SOURCE_FOLDERS = ("client", "companion", "gamefiles", "launcher", "server", "docs")
ROOT_FILES = ("paths.py", "requirements.txt", "README.md", "LICENSE", "LEGAL.md", "THIRD_PARTY.md", "SECURITY.md")
PYTHON_VERSION = ".".join(map(str, sys.version_info[:3]))


def verify_gui_pe(path: Path) -> None:
    data = path.read_bytes()
    if data[:2] != b"MZ":
        raise RuntimeError(f"{path.name} is not a Windows PE executable.")
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_offset + 24 > len(data) or data[pe_offset : pe_offset + 4] != b"PE" + bytes(2):
        raise RuntimeError(f"{path.name} has an invalid PE signature.")
    machine = struct.unpack_from("<H", data, pe_offset + 4)[0]
    optional_size = struct.unpack_from("<H", data, pe_offset + 20)[0]
    optional_header = pe_offset + 24
    if machine != 0x8664 or optional_size < 70 or optional_header + optional_size > len(data):
        raise RuntimeError(f"{path.name} is not a complete Windows x64 PE executable.")
    magic = struct.unpack_from("<H", data, optional_header)[0]
    subsystem = struct.unpack_from("<H", data, optional_header + 68)[0]
    if magic != 0x20B:
        raise RuntimeError(f"{path.name} is not a 64-bit PE32+ executable.")
    if subsystem != 2:
        raise RuntimeError(f"{path.name} uses PE subsystem {subsystem}; Windows GUI subsystem 2 is required.")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str], **kwargs) -> None:
    subprocess.run(command, cwd=ROOT, check=True, **kwargs)


def write_package_manifest(stage: Path) -> None:
    """Record hashes for every packaged file except the manifest itself."""
    files = {
        path.relative_to(stage).as_posix(): sha256(path)
        for path in sorted(stage.rglob("*"))
        if path.is_file() and path.name != "portable-manifest.json"
    }
    manifest = {"format_version": 1, "architecture": "x86_64", "files": files}
    (stage / "portable-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def verify_archive(archive_path: Path) -> None:
    """Re-open the final ZIP and verify its layout, required runtimes, and file hashes."""
    prefix = "XRevival-Portable/"
    required = (
        "XRevival.exe",
        "xrevival.portable",
        "Runtime/Python/python.exe",
        "Runtime/Python/pythonw.exe",
        "Runtime/WebView2/msedgewebview2.exe",
        "Components/upc_r2_loader64.dll",
        "Components/client-manifest.json",
        "portable-manifest.json",
    )
    try:
        with zipfile.ZipFile(archive_path) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or archive.testzip() is not None:
                raise RuntimeError("Portable ZIP contains duplicate or corrupt entries.")
            if any("\\" in name or name.startswith("/") or ".." in name.split("/") for name in names):
                raise RuntimeError("Portable ZIP contains an unsafe entry path.")
            files = {name for name in names if not name.endswith("/")}
            if any(prefix + name not in files for name in required):
                raise RuntimeError("Portable ZIP is missing a required launcher or runtime component.")
            if any(not name.startswith(prefix) for name in names):
                raise RuntimeError("Portable ZIP must contain exactly one XRevival-Portable root folder.")
            manifest = json.loads(archive.read(prefix + "portable-manifest.json"))
            if not isinstance(manifest, dict):
                raise RuntimeError("Portable package manifest has an unsupported format.")
            listed = manifest.get("files")
            if manifest.get("format_version") != 1 or manifest.get("architecture") != "x86_64" or not isinstance(listed, dict):
                raise RuntimeError("Portable package manifest has an unsupported format.")
            actual = {name[len(prefix):] for name in files if name != prefix + "portable-manifest.json"}
            if set(listed) != actual:
                raise RuntimeError("Portable package manifest does not match the ZIP contents.")
            for name, digest in listed.items():
                if not isinstance(name, str) or not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
                    raise RuntimeError("Portable package manifest contains an invalid file record.")
                if hashlib.sha256(archive.read(prefix + name)).hexdigest() != digest:
                    raise RuntimeError(f"Portable package integrity check failed: {name}")
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise RuntimeError(f"Could not verify portable ZIP: {error}") from error

def copy_source(stage: Path) -> None:
    for name in SOURCE_FOLDERS:
        shutil.copytree(ROOT / name, stage / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    for name in ROOT_FILES:
        shutil.copy2(ROOT / name, stage / name)
    (stage / "xrevival.portable").write_text("XRevival portable package marker\n", encoding="utf-8")
    for folder in ("Data/GameData", "Data/Assets", "Data/State", "Components"):
        (stage / folder).mkdir(parents=True, exist_ok=True)


def install_python(stage: Path) -> None:
    if os.name != "nt" or sys.maxsize <= 2**32:
        raise RuntimeError("Build the portable package on Windows x64.")
    runtime = stage / "Runtime" / "Python"
    runtime.mkdir(parents=True)
    archive_name = f"python-{PYTHON_VERSION}-embed-amd64.zip"
    archive_path = stage / "Runtime" / archive_name
    url = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{archive_name}"
    urllib.request.urlretrieve(url, archive_path)
    with zipfile.ZipFile(archive_path) as archive:
        archive.extractall(runtime)
    archive_path.unlink()

    major_minor = f"{sys.version_info.major}{sys.version_info.minor}"
    pth = runtime / f"python{major_minor}._pth"
    if not pth.is_file():
        raise RuntimeError(f"Missing embedded Python path file: {pth}")
    entries = [line.strip() for line in pth.read_text(encoding="utf-8").splitlines() if line.strip()]
    for entry in ("Lib/site-packages", "import site"):
        if entry not in entries:
            entries.append(entry)
    pth.write_text("\n".join(entries) + "\n", encoding="utf-8")

    site_packages = runtime / "Lib" / "site-packages"
    site_packages.mkdir(parents=True, exist_ok=True)
    # Embedded Python does not add the process working directory to sys.path.
    # Add the package root relative to this file so the portable install can move.
    (site_packages / "sitecustomize.py").write_text(
        "import os\n"
        "import sys\n"
        "root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))\n"
        "if root not in sys.path:\n"
        "    sys.path.insert(0, root)\n",
        encoding="utf-8",
    )
    # Embedded Python ignores PYTHONPATH. A .pth entry keeps imports working after
    # the whole portable folder is moved to a different drive or directory.
    (site_packages / "xrevival.pth").write_text("../../../..\n", encoding="utf-8")
    run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "-r",
            str(ROOT / "requirements.txt"),
            "--target",
            str(site_packages),
        ]
    )


def include_webview2(stage: Path, runtime_source: Path) -> None:
    if not (runtime_source / "msedgewebview2.exe").is_file():
        raise RuntimeError("Fixed Version WebView2 directory must contain msedgewebview2.exe.")
    shutil.copytree(runtime_source, stage / "Runtime" / "WebView2", dirs_exist_ok=True)


def build_native(stage: Path, zig: str) -> None:
    from launcher import build_client

    built = build_client.build(print, zig=zig)
    target = stage / "Components" / "upc_r2_loader64.dll"
    shutil.copy2(built, target)
    source = ROOT / "client" / "local_client.cpp"
    manifest = {
        "architecture": "x86_64",
        "source_sha256": sha256(source),
        "dll_sha256": sha256(target),
        "compiler": build_client.ZIG,
    }
    (stage / "Components" / "client-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def build_bootstrap(stage: Path, zig: str) -> None:
    source = ROOT / "native" / "xrevival_bootstrap.c"
    output = stage / "XRevival.exe"
    run([zig, "cc", "-target", "x86_64-windows-gnu", "-municode", "-O2", "-s", "-Wl,--subsystem,windows", str(source), "-o", str(output)])
    verify_gui_pe(output)


def smoke_test(stage: Path) -> None:
    """Verify the staged private runtime, imports, and prebuilt native library."""
    python = stage / "Runtime" / "Python" / "python.exe"
    code = (
        "import os, sys; "
        "root = os.path.normcase(os.path.realpath(os.getcwd())); "
        "search = [os.path.normcase(os.path.realpath(path or os.getcwd())) for path in sys.path]; "
        "assert root in search, repr(sys.path); "
        "import paths; "
        "assert paths.PORTABLE; "
        "import capstone, cryptography, lz4, numpy, PIL, unicorn, zstandard, webview; "
        "import launcher.player, launcher.host, launcher.bootstrap; "
        "from launcher import build_client; "
        "assert build_client.up_to_date(); "
        "assert os.path.isfile(os.path.join(paths.ROOT, 'Runtime', 'WebView2', 'msedgewebview2.exe')); "
        "print('portable runtime smoke test passed')"
    )
    subprocess.run([str(python), "-c", code], cwd=stage, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--webview-runtime", default=os.environ.get("WEBVIEW2_FIXED_RUNTIME_DIR"))
    parser.add_argument("--output", default=str(ROOT / "dist"))
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 13):
        raise RuntimeError("Build the portable package with CPython 3.13 x64.")
    if not args.webview_runtime:
        raise RuntimeError("Set WEBVIEW2_FIXED_RUNTIME_DIR to the extracted WebView2 Fixed Version Runtime.")

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    from launcher import build_client

    with tempfile.TemporaryDirectory(prefix="xrevival-release-tools-") as tools_dir:
        zig = build_client._download(tools_dir)
        with tempfile.TemporaryDirectory(prefix="xrevival-portable-") as stage_dir:
            stage = Path(stage_dir) / "XRevival-Portable"
            stage.mkdir()
            print("Copying XRevival application files...", flush=True)
            copy_source(stage)
            print("Installing the private CPython runtime and pinned dependencies...", flush=True)
            install_python(stage)
            print("Bundling the Microsoft WebView2 Fixed Version runtime...", flush=True)
            include_webview2(stage, Path(args.webview_runtime).resolve())
            print("Compiling the native game client DLL...", flush=True)
            build_native(stage, zig)
            print("Compiling the native XRevival GUI bootstrap...", flush=True)
            build_bootstrap(stage, zig)
            print("Running the portable runtime smoke test...", flush=True)
            smoke_test(stage)
            print("Preparing the portable ZIP archive...", flush=True)
            (stage / "README-PORTABLE.txt").write_text(
                "XREVIVAL PORTABLE\n\n"
                "1. Extract this entire folder. Do not run XRevival.exe from inside the ZIP.\n"
                "2. Extract to a local NTFS drive and open XRevival.exe. Network/UNC folders are not supported by WebView2 Fixed Version.\n"
                "3. No Python, pip, compiler, Node.js, Git, or separate browser installation is required.\n"
                "4. In the launcher, select your own legitimate XDefiant game folder when prompted.\n"
                "5. Keep Data\\State, Data\\GameData, Data\\Assets, Runtime, and Components together with XRevival.exe.\n"
                "The EdgeChromium UI uses pywebview and requires .NET Framework 4.6.2 or later; supported Windows 10/11 releases include the required .NET component. The bundled WebView2 runtime is separate. XRevival prepares its sandbox ACLs on first launch.\n\n"
                "The game itself is not included. XRevival is independent and is not affiliated with Ubisoft.\n"
                "Project base: Former Rebel by Rucerdo — https://github.com/Rucerdo/former-rebel\n",
                encoding="utf-8",
            )
            write_package_manifest(stage)
            target = output / "XRevival-Portable.zip"
            packaged_files = [path for path in sorted(stage.rglob("*")) if path.is_file()]
            uncompressed_size = sum(path.stat().st_size for path in packaged_files)
            print(
                f"Packaging {len(packaged_files)} files ({uncompressed_size:,} uncompressed bytes) with ZIP Deflate level 1...",
                flush=True,
            )
            with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
                for path in sorted(stage.rglob("*")):
                    relative = path.relative_to(stage.parent)
                    if path.is_dir():
                        archive.writestr(str(relative).replace("\\", "/") + "/", b"")
                    else:
                        archive.write(path, relative)
            verify_archive(target)
            print(f"Created and verified {target} ({target.stat().st_size:,} bytes)", flush=True)


if __name__ == "__main__":
    main()
