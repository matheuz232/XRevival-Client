"""The memory of the running game. Reading is what most scripts do; write() only touches data of the open process, never code or files."""

import ctypes
import os
import struct
import subprocess
import sys
from ctypes import wintypes as W

import paths

k = ctypes.WinDLL("kernel32", use_last_error=True)
ps = ctypes.WinDLL("psapi")
k.OpenProcess.restype = W.HANDLE
k.ReadProcessMemory.argtypes = [W.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
ps.EnumProcessModules.argtypes = [W.HANDLE, ctypes.c_void_p, W.DWORD, ctypes.c_void_p]


def _pid():
    name = os.path.basename(paths.program() or "")
    o = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + name, "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    r = [
        (int(l.split('","')[-1].split()[0].replace(".", "").replace(",", "").replace("\xa0", "")), int(l.split('","')[1]))
        for l in o.splitlines()
        if name and l.startswith('"' + name)
    ]
    if not r:
        sys.exit("the game is not open")
    return max(r)[1]


H = k.OpenProcess(0x410, False, _pid())
if not H:
    sys.exit("OpenProcess: error %d" % ctypes.get_last_error())
_a = (ctypes.c_void_p * 4)()
_n = W.DWORD()
if not ps.EnumProcessModules(H, _a, 32, ctypes.byref(_n)):
    sys.exit("EnumProcessModules: error %d" % ctypes.get_last_error())
B = _a[0]
_writer = None


def rd(a, n):
    u = ctypes.create_string_buffer(n)
    g = ctypes.c_size_t()
    if not k.ReadProcessMemory(H, a, u, n, ctypes.byref(g)):
        raise OSError("unreadable %x" % a)
    return u.raw


def q(a):
    return struct.unpack("<Q", rd(a, 8))[0]


def d(a):
    return struct.unpack("<I", rd(a, 4))[0]


def b1(a):
    return rd(a, 1)[0]


def write(a, data):
    global _writer
    if not _writer:
        k.WriteProcessMemory.argtypes = [W.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
        _writer = k.OpenProcess(0x38, False, _pid())
    if not k.WriteProcessMemory(_writer, a, data, len(data), None):
        raise OSError("could not write %x: error %d" % (a, ctypes.get_last_error()))


def allocate(size):
    """room of our own inside the process, readable and writable"""
    k.VirtualAllocEx.restype = ctypes.c_void_p
    k.VirtualAllocEx.argtypes = [W.HANDLE, ctypes.c_void_p, ctypes.c_size_t, W.DWORD, W.DWORD]
    return k.VirtualAllocEx(_writer or k.OpenProcess(0x38, False, _pid()), None, size, 0x3000, 4)


def alive():
    c = ctypes.c_ulong()
    k.GetExitCodeProcess(H, ctypes.byref(c))
    return c.value == 259


def ror(v, n):
    n &= 63
    return ((v >> n) | (v << (64 - n))) & M


def rva(p):
    return "%x" % (p - B) if B <= p < B + 0x7A00000 else "heap"


def cstr(a, n=120):
    s = rd(a, n).split(b"\0")[0]
    return s.decode("latin1")


def sso(a):
    return cstr(q(a) if b1(a + 0xF) else a)


M = 2**64 - 1


def client():
    """obfuscated pointer of the client (same calculation as 0x1ad8890)"""
    o = (q(B + 0x73B1738) - q(B + 0x73B1740)) & M
    o = (o >> 9 | o << 55) & M
    s = rd((o & M) + 0x6E0, 0x40)
    Q = struct.unpack("<8Q", s)
    v = Q[6]
    for i in range((s[0x28] & 3 or 1) - 1, -1, -1):
        t = s[(i + 1) * 16 - 7] & 3
        x = Q[(i + 1) * 2]
        if t == 0:
            v = (v - x + 0xBD61F535807348F0) & M
        elif t == 1:
            v = ((v - x) & M) ^ 0x4850B782369EA882
    return v


class _MBI(ctypes.Structure):
    _fields_ = [
        ("b", ctypes.c_uint64),
        ("ab", ctypes.c_uint64),
        ("ap", W.DWORD),
        ("pi", W.DWORD),
        ("sz", ctypes.c_uint64),
        ("st", W.DWORD),
        ("pr", W.DWORD),
        ("ty", W.DWORD),
        ("z", W.DWORD),
    ]


def regions(mx=1 << 28):
    k.VirtualQueryEx.argtypes = [W.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
    a = 0x10000
    r = _MBI()
    while a < 0x7FFF00000000 and k.VirtualQueryEx(H, a, ctypes.byref(r), 48):
        if r.st == 0x1000 and r.ty == 0x20000 and r.pr == 4:
            yield r.b, r.sz
        a = r.b + r.sz


def find(vals):
    """addresses of the heap (aligned to 8) that contain any of these u64"""
    import numpy as np

    V = np.array(sorted(vals), dtype=np.uint64)
    o = []
    for a, n in regions():
        for p in range(a, a + n, 1 << 26):
            try:
                x = np.frombuffer(rd(p, min(1 << 26, a + n - p)), dtype=np.uint64)
            except OSError:
                continue
            c = np.nonzero((x >= V[0]) & (x <= V[-1]))[0]
            if len(c):
                c = c[np.isin(x[c], V)]
                o += [(p + int(i) * 8, int(x[i])) for i in c]
    return o
