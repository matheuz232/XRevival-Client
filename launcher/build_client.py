"""Builds the DLL on this computer from client/local_client.cpp. The compiler (Zig) is downloaded to a temporary folder and erased at the end.
build(tell) -> path; up_to_date() -> the DLL exists and comes from this code.  py -m launcher.build_client"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

import paths
from launcher.i18n import t

HIDDEN = 0x08000000
SOURCE, EXPORTS = (os.path.join(paths.CLIENT, x) for x in ("local_client.cpp", "upc_r2_loader64.def"))
DEV_DLL = os.path.join(paths.CLIENT, "upc_r2_loader64.dll")
DLL = os.path.join(paths.ROOT, "Components", "upc_r2_loader64.dll") if paths.PORTABLE else DEV_DLL
STAMP = DLL + ".stamp"
PORTABLE_MANIFEST = os.path.join(paths.ROOT, "Components", "client-manifest.json")
ZIG = "ziglang==0.17.1"
# parts of the compiler that are not for Windows
SPARE = re.compile(
    r"ziglang/(doc/|lib/libc/(musl|glibc|wasi|darwin|freebsd|netbsd|openbsd)/|lib/(libcxx|libcxxabi|libtsan)/"
    r"|lib/libc/mingw/lib(32|arm32|arm64)/|lib/libc/include/(?!.*(windows|generic)))"
)
OPTIONS = "-shared -O2 -s -target x86_64-windows-gnu -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-sanitize=all -Wno-everything".split()


def _fingerprint():
    h = hashlib.sha256(ZIG.encode())
    for name in (SOURCE, EXPORTS, DLL):
        with open(name, "rb") as f:
            h.update(f.read() if name == DLL else f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def up_to_date():
    if paths.PORTABLE:
        manifest = paths.load_json(PORTABLE_MANIFEST, {})
        try:
            with open(DLL, "rb") as stream:
                digest = hashlib.sha256(stream.read()).hexdigest()
            with open(SOURCE, "rb") as stream:
                source_digest = hashlib.sha256(stream.read()).hexdigest()
            return digest == manifest.get("dll_sha256") and source_digest == manifest.get("source_sha256")
        except OSError:
            return False
    try:
        with open(STAMP) as f:
            return f.read() == _fingerprint()
    except OSError:
        return False


def _run(command, **options):
    return subprocess.run(command, capture_output=True, text=True, errors="replace", creationflags=HIDDEN, **options)


def _erase(folder):
    """the antivirus holds newly created files for a few seconds: insist for up to a minute"""
    for _ in range(30):
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.exists(folder):
            return
        time.sleep(2)


def _download(folder):
    """-> path of zig.exe"""
    options = ["--disable-pip-version-check", "--no-deps", "--no-cache-dir", "--only-binary=:all:"]
    r = _run([sys.executable.replace("pythonw", "python"), "-m", "pip", "download", *options, "-d", folder, ZIG])
    wheel = next((x for x in os.listdir(folder) if x.endswith(".whl")), None)
    if r.returncode or not wheel:
        raise RuntimeError(t("install.no_compiler") + " " + (r.stderr.strip().split("\n") or [""])[-1][:200])
    with zipfile.ZipFile(os.path.join(folder, wheel)) as z:  # unpacked here: pip --target fails when the antivirus holds a file
        z.extractall(folder, [n for n in z.namelist() if not SPARE.match(n)])
    return os.path.join(folder, "ziglang", "zig.exe")


def build(tell=lambda text: None, zig=None):
    """Build in developer mode; portable mode only validates its prebuilt DLL."""
    if paths.PORTABLE:
        if up_to_date():
            return DLL
        raise RuntimeError("The portable package is missing a valid prebuilt client DLL. Re-download or repair XRevival.")
    if up_to_date():
        return DLL
    folder = tempfile.mkdtemp(prefix="former_rebel_")
    try:
        if not zig:
            tell(t("install.downloading_compiler"))
            zig = _download(folder)
        tell(t("install.compiling"))
        result = os.path.join(folder, "upc_r2_loader64.dll")
        env = os.environ | {"ZIG_GLOBAL_CACHE_DIR": os.path.join(folder, "global"), "ZIG_LOCAL_CACHE_DIR": os.path.join(folder, "local")}
        r = _run([zig, "cc", *OPTIONS, SOURCE, EXPORTS, "-lws2_32", "-lcrypt32", "-lsecur32", "-o", result], env=env, cwd=folder)
        if r.returncode or not os.path.exists(result):
            raise RuntimeError(t("install.not_compiled") + " " + r.stderr.strip()[-300:])
        shutil.copyfile(result, DLL)
        with open(STAMP, "w") as f:
            f.write(_fingerprint())
        return DLL
    finally:
        _erase(folder)


if __name__ == "__main__":
    print(build(print))
