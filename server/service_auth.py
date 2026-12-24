"""Service 'auth' (nf_auth) over a channel of the Keel proxy.

Channel message = varint(len<<1|flag) + opcode + payload.
Request op0 login with a ticket : str ticket, 9 bool privileges, varint n + n*str, str language, str region
Answer op1 (parser 0x142fb4350, handler 0x141a58030; result 0 -> state 4 = logged in).
"""

import os

from server.proxy import kstr, rd_varint, varint

PROFILE = "00000000-0000-4000-8000-000000000001"
NAME = os.environ.get("FR_NAME", "Player")  # your name


def msg(op, payload=b"", flag=0):
    return varint((len(payload) + 1) << 1 | flag) + bytes([op]) + payload


def token(blob, secs=86400, a=1, b=1):  # 0x140418230; expires = now + secs
    return varint(len(blob)) + blob + varint(secs) + varint(a) + varint(b)


def ident(kind, s):  # 0x140418320; 2 = [a-z0-9-]
    return bytes([kind, len(s)]) + s.encode()


def login_response(privs=b"\x01\x01\x01\x01\x01\x01\x00\x01\x01"):
    p = b"\x00"  # result OK
    p += token(b"local-session-token-0000000000001")
    p += ident(2, PROFILE) + ident(2, PROFILE)
    p += kstr(NAME) + kstr(PROFILE) + kstr(PROFILE) + kstr(NAME) + kstr("ES")  # exact meaning not confirmed
    p += b"\x00" * 5  # 5 bool
    p += (b"\x00" + kstr("")) * 3  # 3 penalties {end, reason}: none
    p += privs + varint(0)  # privileges + empty list
    p += token(b"local-refresh-token-0000000000001")
    return msg(1, p)


class Auth:
    tag = "AUTH"

    def __init__(self, log):
        self.log = log
        self.buf = b""

    def feed(self, blob):
        self.buf += blob
        out = []
        while self.buf:
            try:
                h, q = rd_varint(self.buf, 0)
            except IndexError:
                break
            if len(self.buf) < q + (h >> 1):
                break
            m, self.buf = self.buf[q : q + (h >> 1)], self.buf[q + (h >> 1) :]
            self.log(f"[{self.tag}] <- op={m[0]} {m[1:].hex()}")
            for r in self.handle(m[0], m[1:]):
                self.log(f"[{self.tag}] -> {r.hex()}")
                out.append(r)
        return out

    def handle(self, op, body):
        if op != 0:
            return []
        n, p = rd_varint(body, 0)
        return [login_response(body[p + n : p + n + 9])]
