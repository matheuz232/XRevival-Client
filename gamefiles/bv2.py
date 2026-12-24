"""Reader of BV2, the binary form of the game's structured data (levels, graphs, environments).

'ff BV2', then integers of 1, 2, 4 or 5 bytes according to their two low bits. A node is a tuple of 2-4 words or
[list length, key count, items, keys, values]. Low bits of a value: 0 integer, 2 text, 3 another node.
Nodes 0-2 are constants. A table with one type byte per node follows the body."""

import re
import struct

WORDS = {0x5C: 4, 8: 1, 0x0C: 1, 0x10: 2, 0x18: 1, 0x60: 4, 0x28: 4, 0x30: 4, 0x38: 3, 0x40: 3, 0x48: 2, 0x50: 2, 0x58: 4}
WHOLE = 1 << 23  # no useful decimal is written with a smaller number
TYPES = rb"[\x00\x08\x0c\x10\x18\x20\x28\x30\x38\x40\x48\x50\x58\x5c\x60]"


def read(data):
    """Every node of the file, the root last."""
    if data[:4] != b"\xffBV2":
        raise ValueError("not a BV2 file")
    p = 4

    def raw(signed):
        nonlocal p
        kind = data[p] & 3
        size = (1, 2, 4, 5)[kind]
        number = int.from_bytes(data[p : p + size], "little", signed=signed and kind < 3)
        p += size
        return number >> 2 if kind < 3 else number >> 8

    def integer():
        return raw(False)

    def word():
        """32 bits; the short forms carry a sign"""
        return raw(True) & 0xFFFFFFFF

    head = [integer() for _ in range(6)]
    lengths = [integer() for _ in range(head[1])]
    texts = []
    for n in lengths:
        texts.append(data[p : p + (n >> 1)].decode("utf-8", "replace"))
        p += (n >> 1) + 1
    body = p
    types = re.compile(TYPES + b"{%d}" % head[2])
    match = types.search(data, p)
    while match:  # the body has to end exactly where its table of types starts
        p = body
        nodes = [None, True, False]

        def value():
            x = integer()
            return nodes[x >> 2] if x & 3 == 3 else texts[x >> 3] if x & 3 == 2 else x >> 2

        try:
            for kind in match[0]:
                if kind in WORDS:
                    nodes.append(tuple(word() for _ in range(WORDS[kind])))
                else:
                    items, keys = integer(), integer()
                    listed = [value() for _ in range(items)]
                    names = [value() for _ in range(keys)]
                    named = dict(zip(names, [value() for _ in range(keys)]))
                    nodes.append(named if not items else listed if not keys else {"": listed, **named})
            if p == match.start():
                return nodes
        except (IndexError, TypeError):
            pass
        match = types.search(data, match.start() + 1)
    raise ValueError("no table of types")


def floats(words):
    """Decimals. The whole ones can come as integers: 12 is 12.0, and 0xffffffff is -1.0"""
    return [w if w < WHOLE else w - (1 << 32) if w > (1 << 32) - WHOLE else struct.unpack("<f", struct.pack("<I", w))[0] for w in map(int, words)]


def uid(words):
    return "%08X%08X%08X%08X" % (words[1], words[0], words[3], words[2])
