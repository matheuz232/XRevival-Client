"""Small encodings shared by the message generator and the server."""

import struct


def varint(value):
    out = b""
    while value >= 0x80:
        out += bytes([value & 0x7F | 0x80])
        value >>= 7
    return out + bytes([value])


def uid_memory(text):
    """'%016X%016X' to the 16 bytes the game keeps in memory"""
    return struct.pack("<QQ", int(text[:16], 16), int(text[16:], 16))


def uid_wire(text):
    """The same identifier as two varints, the way op26 carries it"""
    return varint(int(text[16:], 16)) + varint(int(text[:16], 16))
