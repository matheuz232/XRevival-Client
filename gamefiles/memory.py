"""Reads from the open game the few parts of its program that the installer uses (1.3 MB of 239), and nothing else.

On disk the program is packed and has none of this. It is only read, never written, and only from the last version of the game."""

import ctypes as C
import struct
from ctypes import wintypes as W

from gamefiles import image

# The program this project knows, by what its header says and by the fingerprint of five bytes of its code, which are there once it has unpacked itself
DATE, SIZE = 0x6758CFCE, 0xE43B000
SIGN, SIGN_SIZE, SIGN_MARK = 0x4268C10, 5, 0x59F3CA96
# Descriptions of its own types that the game fills in while it opens, and that the messages use: read before that, they would come out wrong
FILLED = (0x706CEB8, 0x706D280, 0x706D400, 0x706CF30, 0x71D86B0)
PAGE = 0x1000
# What is read, in pages (first-last). First, what gamefiles/services.py, the names of the switches in gamefiles/messages.py and
# image.archive_key look for; second, the decompressor; third, what writes the seven messages of gamefiles/messages.py
PARTS = """
4268 4503 450a 4532 46b8 4883-4884 6947 7717
5c-5e 3ee9-3f2b 4375-437f 44f9 4524 4529 4593 45e0 5009 5784 57ba-57bc 59d5 59e8-59fa 5a69 6a1b 6a20 784e 7857 7ced
fc 100-101 13e 149 154 181-185 188 18e 198 1b8-1c3 3f8 418 447 45c 562 59d 5c6 612 627 e91 ebd f71 100e 118c 1191-1192 11bd 1664-1665 1847 1a73 1aaf
212e-212f 214a-214b 214e 2152 2177-2179 217d 2187-2188 21d1-21d2 21db-21de 21e1 21ed 21fc 2246-2249 2250 2256-2259 2274-2275 228a-228b 232b 2340 2345
2432 2458-2459 246d 247e 24cb 2534 25c6-25ca 25ce-25d0 25d4 25ec 25f9 2608 2624 266b-266d 2677 2689 2699 26b2 2cf7 2cfd 2d26 2d5b 2d76 2d7e 2d85 2e18
2e3b 2e40-2e42 2e7d 2e83-2e86 349d-349e 438c-4392 439c-43a0 43bb-43bd 4406 44df 44f0 44fe 46e1 46e7 4740 4786 490d 4922 4a3f 4a4a 4aaf 4cb6 4cb9 4cc0
4cc2-4cc3 4cca 4cf5 4d0d 4d53 4d65 5a6a-5a6b 5a72 693b-693d 706c-706e 71d8 75a2 771c 7858
"""


class OtherProgram(Exception):
    pass


def ranges():
    """[(offset, size)] of PARTS, in order and without repeating"""
    pages = set()
    for part in PARTS.split():
        first, _, last = part.partition("-")
        pages |= set(range(int(first, 16), int(last or first, 16) + 1))
    joined = []
    for page in sorted(pages):
        if joined and sum(joined[-1]) == page * PAGE:
            joined[-1][1] += PAGE
        else:
            joined.append([page * PAGE, PAGE])
    return [tuple(x) for x in joined]


class Process:
    """a program that this one has opened (subprocess.Popen)"""

    def __init__(self, opened):
        self.handle = W.HANDLE(int(opened._handle))
        self.kernel, status = C.WinDLL("kernel32"), C.WinDLL("psapi")
        self.kernel.ReadProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p]
        status.EnumProcessModules.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, C.c_void_p]
        first, size = (C.c_void_p * 1)(), W.DWORD()
        self.base = first[0] if status.EnumProcessModules(self.handle, first, C.sizeof(first), C.byref(size)) else None

    def read(self, at, size):
        """None when it is not there yet"""
        body, done = C.create_string_buffer(size), C.c_size_t()
        if self.base and self.kernel.ReadProcessMemory(self.handle, self.base + at, body, size, C.byref(done)) and done.value == size:
            return body.raw


def fingerprint(body):
    """FNV-1a, the same as in client/local_client.cpp"""
    mark = 2166136261
    for byte in body:
        mark = (mark ^ byte) * 16777619 & 0xFFFFFFFF
    return mark


def check(head):
    """head = the first bytes of a program, on disk or in memory"""
    at = struct.unpack_from("<I", head, 60)[0] if head[:2] == b"MZ" else PAGE
    if at > len(head) - 0x60 or (struct.unpack_from("<I", head, at + 8)[0], struct.unpack_from("<I", head, at + 0x50)[0]) != (DATE, SIZE):
        raise OtherProgram


def filled(process):
    """what there is in FILLED, or None while the game is still opening. Nothing is read from a program that is not that one"""
    head = process.read(0, PAGE)
    if not head:
        return None
    check(head)
    if fingerprint(process.read(SIGN, SIGN_SIZE) or b"") != SIGN_MARK:
        return None
    values = [process.read(at, 4) for at in FILLED]
    return values if all(values) and bytes(4) not in values else None


def take(process):
    """the parts, as an Image, or None while the game is still opening"""
    if not filled(process):
        return None
    parts = {at: process.read(at, size) for at, size in ranges()}
    return image.Image(process.base, parts) if all(parts.values()) else None
