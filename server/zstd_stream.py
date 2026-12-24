"""The continuous zstd stream of the match channel (11010). What is sent goes in uncompressed blocks, which are valid zstd."""

import zstandard

HEADER = bytes.fromhex("28b52ffd0028")
LARGEST = 30000


class Decoder:
    def __init__(self):
        self.stream = zstandard.ZstdDecompressor().decompressobj()

    def feed(self, data):
        return self.stream.decompress(data)


class Encoder:
    def __init__(self):
        self.started = False

    def feed(self, data):
        out = b"" if self.started else HEADER
        self.started = True
        for k in range(0, len(data), LARGEST):
            block = data[k : k + LARGEST]
            out += (len(block) << 3).to_bytes(3, "little") + block  # not the last one, raw kind
        return out
