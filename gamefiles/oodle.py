"""Block decompression with the routine of the player's own game, only while installing.

It runs in a helper process, which receives that routine through its input and keeps it in memory: if anything goes wrong only the helper dies."""

import ctypes as C
import os
import struct
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
from gamefiles import image, memory

DECOMPRESS = 0x3EEB430
READY = b"ok"
SCRATCH = 1 << 20
RESERVE, COMMIT, NO_ACCESS, ALL_ACCESS = 0x2000, 0x1000, 1, 0x40


def _load(program):
    kernel = C.WinDLL("kernel32", use_last_error=True)
    kernel.VirtualAlloc.restype = C.c_void_p
    kernel.VirtualAlloc.argtypes = [C.c_void_p, C.c_size_t, C.c_uint32, C.c_uint32]
    base = program.base  # it only works at the address it had
    if kernel.VirtualAlloc(base, memory.SIZE, RESERVE, NO_ACCESS) != base:
        raise OSError("the address of the game module is taken")
    for at, part in program.parts.items():
        if kernel.VirtualAlloc(base + at, len(part), COMMIT, ALL_ACCESS) is None:
            raise OSError("no memory left")
        C.memmove(base + at, part, len(part))
    p, n, i = C.c_void_p, C.c_int64, C.c_int
    function = C.CFUNCTYPE(n, p, n, p, n, i, i, i, p, n, p, p, p, n, i)(base + DECOMPRESS)
    scratch = C.create_string_buffer(SCRATCH)

    def decompress(block, length):
        out = C.create_string_buffer(length + 64)
        done = function(block, len(block), out, length, 1, 0, 0, None, 0, None, None, scratch, SCRATCH, 3)
        return out.raw[:length] if done == length else b""

    return decompress


def _serve():
    source, sink = sys.stdin.buffer, sys.stdout.buffer
    decompress = _load(image.Image.unpack(source.read(struct.unpack("<I", source.read(4))[0])))
    sink.write(READY)
    sink.flush()
    while True:
        head = source.read(8)
        if len(head) < 8:
            return
        packed, length = struct.unpack("<2I", head)
        block = decompress(source.read(packed), length)
        sink.write(struct.pack("<I", len(block)) + block)
        sink.flush()


class Decompressor:
    def __init__(self):
        self.process = None

    def start(self):
        self.process = subprocess.Popen(
            [paths.python_executable(console=True), os.path.abspath(__file__)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=0x08000000,
        )
        program = image.current().pack()
        self.process.stdin.write(struct.pack("<I", len(program)) + program)
        self.process.stdin.flush()
        if self.process.stdout.read(len(READY)) != READY:
            raise OSError("the decompression helper does not start")

    def __call__(self, block, length):
        if self.process is None:
            self.start()
        pipe = self.process
        pipe.stdin.write(struct.pack("<2I", len(block), length) + block)
        pipe.stdin.flush()
        size = struct.unpack("<I", pipe.stdout.read(4))[0]
        out = pipe.stdout.read(size)
        if len(out) != length:
            raise ValueError(f"a block gave {len(out)} bytes instead of {length}")
        return out


if __name__ == "__main__":
    _serve()
