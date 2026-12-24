"""unfreeze.py [PID]: undoes the engine lockup that leaves the game stuck.
Read/write lock (4 B): low 24 bits = readers (16) and writer inside (0x10000); high byte = writers waiting. With a writer waiting no new readers get in;
if one that is already reading asks again, they wait for each other for ever. Threads spinning at +0x2e4c520..53d (reader) and +0x2e4c6f4..71f (writer), lock in rbx.
Fix: stop the writers, clear their byte so that the readers go through, give it back and let them go. Without a lockup nothing is touched. Exit 0 = there was a lockup and it was undone.
"""

import ctypes as C
import ctypes.wintypes as W
import struct
import sys
import time

from companion import process
from companion.process import B, rd

k = C.WinDLL("kernel32", use_last_error=True)


class TE(C.Structure):
    _fields_ = [("s", W.DWORD), ("u", W.DWORD), ("tid", W.DWORD), ("pid", W.DWORD), ("b", C.c_long), ("d", C.c_long), ("f", W.DWORD)]


k.CreateToolhelp32Snapshot.restype = k.OpenThread.restype = k.OpenProcess.restype = W.HANDLE
k.Thread32First.argtypes = k.Thread32Next.argtypes = [W.HANDLE, C.POINTER(TE)]
k.GetThreadTimes.argtypes = [W.HANDLE] + [C.c_void_p] * 4
k.GetThreadContext.argtypes = [W.HANDLE, C.c_void_p]
k.SuspendThread.argtypes = k.ResumeThread.argtypes = k.CloseHandle.argtypes = [W.HANDLE]
k.WriteProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p]
READERS, WRITERS = (0x2E4C4B0, 0x2E4C53F), (0x2E4C6BC, 0x2E4C721)
_b = C.create_string_buffer(1232 + 16)
CTX = (C.addressof(_b) + 15) & ~15


def threads(pid):
    h = k.CreateToolhelp32Snapshot(4, 0)
    t = TE()
    t.s = C.sizeof(t)
    R = []
    ok = k.Thread32First(h, C.byref(t))
    while ok:
        if t.pid == pid:
            R.append(t.tid)
        ok = k.Thread32Next(h, C.byref(t))
    k.CloseHandle(h)
    return R


def cpu(x):
    a = [C.c_ulonglong() for _ in range(4)]
    k.GetThreadTimes(x, *[C.addressof(y) for y in a])
    return (a[2].value + a[3].value) / 1e7


def where(x):
    """(rva, rbx) of the thread; None if it is somewhere else (the spin yields to Windows from time to time)"""
    C.memset(CTX, 0, 1232)
    C.c_uint.from_address(CTX + 0x30).value = 0x100003
    k.SuspendThread(x)
    try:
        ok = k.GetThreadContext(x, CTX)
    finally:
        k.ResumeThread(x)
    return (C.c_ulonglong.from_address(CTX + 0xF8).value - B, C.c_ulonglong.from_address(CTX + 0x90).value) if ok else (0, 0)


def lockup(H, seconds=0.6):
    """{lock: ([readers],[writers])} of the threads that did not leave the spin in that time"""
    A = {i: cpu(x) for i, x in H.items()}
    time.sleep(seconds)
    L = {}
    for i, a in A.items():
        if cpu(H[i]) - a < seconds * 0.7:
            continue
        V = [where(H[i]) for _ in range(12) if not time.sleep(0.005)]
        for q, (p, f) in enumerate((READERS, WRITERS)):
            S = {b for r, b in V if p <= r < f}
            if len(S) == 1 and sum(p <= r < f for r, _ in V) >= 4:
                L.setdefault(S.pop(), ([], []))[q].append(i)
    return L


def unfreeze(pid):
    H = {i: x for i in threads(pid) if (x := k.OpenThread(0x5A, False, i))}
    w = k.OpenProcess(0x38, False, pid)
    done = 0

    def height(c, v):
        b = C.c_ubyte(v)
        return k.WriteProcessMemory(w, c + 3, C.byref(b), 1, None)  # only the byte of those waiting to write

    try:
        for c, (l, e) in lockup(H).items():
            (v,) = struct.unpack("<I", rd(c, 4))
            print("lock %x = %08x, readers %s, writers %s" % (c, v, l, e))
            if not l or not e or not v & 0xFFFF or v & 0xFF0000 or v >> 24 != len(e):
                continue
            for i in e:
                k.SuspendThread(H[i])
            try:
                height(c, 0)
                t = time.time()
                while struct.unpack("<I", rd(c, 4))[0] & 0xFFFFFF and time.time() - t < 1:
                    time.sleep(0.001)
                height(c, v >> 24)
            finally:
                for i in e:
                    k.ResumeThread(H[i])
            time.sleep(0.1)
            print("now %08x" % struct.unpack("<I", rd(c, 4)))
            done += 1
    finally:
        for x in H.values():
            k.CloseHandle(x)
        k.CloseHandle(w)
    return done


if __name__ == "__main__":
    sys.exit(0 if unfreeze(int(sys.argv[1]) if len(sys.argv) > 1 else process._pid()) else 1)
