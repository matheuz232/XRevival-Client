"""The parts of the game's program that the installer uses: offset == address relative to the module base.

launcher/install.py reads them from the open game (gamefiles/memory.py) and hands them to the modules of gamefiles through their input.
They are only in memory: nothing here writes them, and once installed nothing needs them again.

The tests of the messages need the whole program instead of these parts. FR_IMAGE says where the developer has it: the project does not make it."""

import functools
import os
import struct
import sys

FILE = "FR_IMAGE"
_used = None


class Image:
    def __init__(self, base, parts):
        self.base, self.parts = base, dict(sorted(parts.items()))  # address the module had, which changes every time; {offset: contents}

    def read(self, at, size):
        for start, part in self.parts.items():
            if start <= at and at + size <= start + len(part):
                return part[at - start : at - start + size]
        raise LookupError(f"{at:x} is not among the parts that were read")

    def u64(self, at):
        return struct.unpack("<Q", self.read(at, 8))[0]

    def everything(self):
        """to search in it"""
        return b"\0".join(self.parts.values())

    def pack(self):
        head = struct.pack("<QI", self.base, len(self.parts))
        return head + b"".join(struct.pack("<II", at, len(part)) + part for at, part in self.parts.items())

    @classmethod
    def unpack(cls, body):
        (base, count), p, parts = struct.unpack_from("<QI", body), 12, {}
        for _ in range(count):
            at, size = struct.unpack_from("<II", body, p)
            parts[at] = body[p + 8 : p + 8 + size]
            p += 8 + size
        return cls(base, parts)

    @classmethod
    def whole(cls, file):
        with open(file, "rb") as f:
            body = f.read()
        return cls(struct.unpack_from("<Q", body, struct.unpack_from("<I", body, 60)[0] + 48)[0], {0: body})


def use(image):
    global _used
    _used = image
    archive_key.cache_clear()


def receive():
    """for the modules the installer runs"""
    if not os.environ.get(FILE):
        use(Image.unpack(sys.stdin.buffer.read()))


def current():
    if _used is None:
        if not os.environ.get(FILE):
            raise LookupError("the game has not been read: this runs from the installer")
        use(Image.whole(os.environ[FILE]))
    return _used


@functools.lru_cache(1)
def archive_key():
    """(key, iv) of the archive blocks, worked out from the program. Never stored nor printed."""
    u64 = current().u64
    mask = u64(0x2EB7E22 + 0x3A8FC8E)
    key = ((0x2EB7E32, 0x485F65E), (0x2EB7E40, 0x485F658), (0x2EB7E4E, 0x485F652), (0x2EB7E5C, 0x485F64C))
    iv = ((0x2EB7EB0, 0x485F5C8), (0x2EB7EBE, 0x485F5C2))

    def join(pairs):
        return b"".join(struct.pack("<Q", mask ^ u64(a + d)) for a, d in pairs)

    return join(key)[:24], join(iv)
