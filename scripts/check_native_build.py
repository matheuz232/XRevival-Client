"""Build both native Windows binaries in CI without leaving generated files behind."""

from __future__ import annotations

import os
import struct
import subprocess
import tempfile
from pathlib import Path

import paths
from launcher import build_client

ROOT = Path(__file__).resolve().parents[1]


def verify_gui_pe(path: Path) -> None:
    data = path.read_bytes()
    if data[:2] != b"MZ":
        raise RuntimeError(f"{path.name} is not a Windows PE executable.")
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    if (
        pe_offset + 24 > len(data)
        or data[pe_offset : pe_offset + 4] != b"PE" + bytes(2)
    ):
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


def restore(path: Path, content: bytes | None) -> None:
    if content is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(content)


def main() -> None:
    if paths.PORTABLE:
        raise RuntimeError("Run this check from the source tree, not from a portable package.")
    if os.name != "nt":
        raise RuntimeError("Native Windows build checks require a Windows runner.")

    dll = Path(build_client.DEV_DLL)
    stamp = Path(build_client.STAMP)
    previous_dll = dll.read_bytes() if dll.is_file() else None
    previous_stamp = stamp.read_bytes() if stamp.is_file() else None
    dll.unlink(missing_ok=True)
    stamp.unlink(missing_ok=True)

    try:
        with tempfile.TemporaryDirectory(prefix="xrevival-zig-check-") as tools_dir:
            zig = build_client._download(tools_dir)
            built_dll = Path(build_client.build(print, zig=zig))
            if not built_dll.is_file() or built_dll.read_bytes()[:2] != b"MZ":
                raise RuntimeError("The client DLL was not produced as a valid Windows PE file.")
            if not build_client.up_to_date():
                raise RuntimeError("The generated client DLL does not match its SHA-256 build stamp.")

            with tempfile.TemporaryDirectory(prefix="xrevival-bootstrap-check-") as stage_dir:
                bootstrap = Path(stage_dir) / "XRevival.exe"
                source = ROOT / "native" / "xrevival_bootstrap.c"
                zig_cache = Path(tools_dir)
                zig_env = os.environ | {
                    "ZIG_GLOBAL_CACHE_DIR": str(zig_cache / "global"),
                    "ZIG_LOCAL_CACHE_DIR": str(zig_cache / "local"),
                }
                result = subprocess.run(
                    [
                        zig,
                        "cc",
                        "-target",
                        "x86_64-windows-gnu",
                        "-municode",
                        "-O2",
                        "-s",
                        "-Wl,--subsystem,windows",
                        str(source),
                        "-o",
                        str(bootstrap),
                    ],
                    cwd=ROOT,
                    env=zig_env,
                    capture_output=True,
                    text=True,
                )
                if result.returncode:
                    detail = (result.stderr or result.stdout or str(result.returncode)).strip()
                    raise RuntimeError("The native launcher bootstrap failed to compile: " + detail[-4000:])
                if not bootstrap.is_file():
                    raise RuntimeError("The native launcher bootstrap was not produced.")
                verify_gui_pe(bootstrap)

                print("Native Windows build passed: " f"client DLL={built_dll.stat().st_size:,} bytes; " f"XRevival.exe={bootstrap.stat().st_size:,} bytes.")
    finally:
        restore(dll, previous_dll)
        restore(stamp, previous_stamp)


if __name__ == "__main__":
    main()
