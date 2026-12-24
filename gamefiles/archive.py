"""Reader of the packed archives of the game (hunter/sdf/pc/data).

The index is a zlib stream with a tree of names. Node byte: 1-0x1f = piece of a name; A-Z = end of a name, with
(byte - 'A') & 7 chunks; anything else = fork, with the position of the second branch as u32.
Chunk flags: (f & 3) + 1 = bytes of the sizes, (f >> 2) & 7 = bytes of the offset, bit 5 = compressed,
bit 6 = first 256 bytes of every page scrambled. Pages are 64 KB."""

import functools
import glob
import os
import struct
import zlib
from typing import NamedTuple

import paths
from gamefiles import image
from gamefiles.oodle import Decompressor

INDEX_START = 0x71156
PAGE = 0x10000
TEXTURE_HEADER = 152


class Chunk(NamedTuple):
    size: int
    packed: int  # 0 = stored as is
    offset: int
    package: int
    pages: list
    flags: int


class Entry(NamedTuple):
    chunks: list
    texture: int | None  # number of its texture header, when the file goes without it


def _folder():
    return os.path.join(paths.game(), "hunter", "sdf", "pc", "data", "")


def _unscramble(block):
    import warnings

    warnings.simplefilter("ignore")
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    key, iv = image.archive_key()
    head = min(len(block), 0x100)
    return Cipher(algorithms.AES(key), modes.OFB(iv)).decryptor().update(block[:head]) + block[head:]


def _index():
    with open(os.path.join(paths.game(), paths.ARCHIVE_INDEX), "rb") as f:
        f.seek(INDEX_START)
        return zlib.decompressobj().decompress(_unscramble(f.read()))


def readable():
    """whether the key is already right: the beginning of the index can be read with it"""
    with open(os.path.join(paths.game(), paths.ARCHIVE_INDEX), "rb") as f:
        f.seek(INDEX_START)
        head = f.read(PAGE)
    try:
        return len(zlib.decompressobj().decompress(_unscramble(head))) > PAGE
    except zlib.error:
        return False


def entries(wanted=lambda name: True):
    """Yield (name, Entry) for every file whose name passes `wanted`."""
    data = _index()
    pending = [(0, "")]

    def number(at, size):
        return int.from_bytes(data[at : at + size], "little")

    while pending:
        p, name = pending.pop()
        while True:
            node = data[p]
            p += 1
            if node == 0:
                raise ValueError(f"broken archive index at {p:x}")
            if node < 0x20:
                name += data[p : p + node].decode("latin1")
                p += node
                continue
            if not 65 <= node <= 90:
                pending.append((number(p, 4), name))
                p += 4
                continue
            count, chunks, texture = (node - 65) & 7, [], None
            if count:
                p += 4
                width = data[p] & 3
                p += 1
                texture = number(p, width) if width else None
                p += width
                for _ in range(count):
                    flags = data[p]
                    p += 1
                    wide, far, packed = (flags & 3) + 1, (flags >> 2) & 7, 0
                    size = number(p, wide)
                    p += wide
                    if flags & 32:
                        packed = number(p, wide)
                        p += wide
                    offset = number(p, far)
                    p += far
                    package = number(p, 2)
                    p += 2
                    pages = []
                    if flags & 32 and size > PAGE:
                        total = (size + PAGE - 1) // PAGE
                        pages = [number(p + 2 * i, 2) for i in range(total)]
                        p += 2 * total
                    p += 4  # hash
                    chunks.append(Chunk(size, packed, offset, package, pages, flags))
            if wanted(name):
                yield name, Entry(chunks, texture)
            break


@functools.lru_cache(None)
def package_file(number):
    """Path of a package, or None: the ones with the largest textures are an optional download."""
    return next(iter(glob.glob(f"{_folder()}sdf-?-{number:04d}*.sdfdata")), None)


def texture_header(number):
    """DDS header number `number`, from the table at the end of the clear part of the index."""
    with open(os.path.join(paths.game(), paths.ARCHIVE_INDEX), "rb") as f:
        clear = f.read(INDEX_START)
    total = struct.unpack_from("<I", clear, 24)[0]
    record = clear[len(clear) - TEXTURE_HEADER * (total - number) :][:TEXTURE_HEADER]
    return record[4 : 4 + struct.unpack_from("<I", record)[0]]


_decompress = Decompressor()


def read_chunks(chunks):
    out = b""
    for c in chunks:
        with open(package_file(c.package), "rb") as f:
            f.seek(c.offset)
            raw = f.read(c.packed or c.size)
        clear = _unscramble if c.flags & 64 else bytes
        if not c.packed:
            out += clear(raw)
            continue
        p = 0
        for i, packed in enumerate(c.pages or [c.packed]):
            packed = packed or PAGE
            size = min(PAGE, c.size - PAGE * i)
            page = clear(raw[p : p + packed])
            p += packed
            out += page if len(page) == size else _decompress(page, size)
    return zlib.decompress(out[0x20:]) if out[:6] == b"MC_Bin" else out


class Archive:
    """The files that matter for a task, by name."""

    def __init__(self, wanted):
        self.files = dict(entries(wanted))

    def __contains__(self, name):
        return name in self.files

    def __iter__(self):
        return iter(self.files)

    def read(self, name):
        return read_chunks(self.files[name].chunks)
