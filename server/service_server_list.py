"""Service 'server_list' (sl_client, dispatcher 0x142ce19e0) over a channel of the Keel proxy.

op0 {token} ; op5 join_preferred {reqid, ..., profile TOKEN, ...} -> op6.
"""

import os
import struct

from server.proxy import kstr, rd_varint, varint
from server.service_auth import Auth, msg, token

SHEET = os.environ.get("FR_TICKET", "").encode()  # the same one the helper presents: that is how the match server knows which game belongs to whom
SHEET = SHEET if len(SHEET) == 14 else b"00000000000001"

GS_HOST, GS_PORT, PROXY_ID = os.environ.get("FR_SERVER") or "127.0.0.1", 11010, 1  # where the match is
INSTANCE = "practice-1"
TRANSPORT = 2  # 0x141e78c70: 1 = Keel/QUIC straight to GS_HOST:GS_PORT, 2 = Keel/TCP+TLS straight to GS_HOST:GS_PORT (in use)


def location(proxy_id, name, typ):  # 0x142c9a300: varint len + u32 + 2 x (u32 len + bytes)
    s = lambda t: struct.pack("<I", len(t)) + t.encode()
    b = struct.pack("<I", proxy_id) + s(name) + s(typ)
    return varint(len(b)) + b


def join_rsp(req):  # 0x1401ad000
    return msg(
        6,
        varint(req)
        + b"\x01"
        + varint(PROXY_ID)
        + kstr(INSTANCE)
        + token(b"local-server-token-" + SHEET)
        + location(PROXY_ID, INSTANCE, "practice")
        + kstr(GS_HOST)
        + varint(GS_PORT)
        + varint(TRANSPORT << 1),
    )  # last integer in zigzag


class ServerList(Auth):
    tag = "SERVER_LIST"

    def handle(self, op, body):
        return [join_rsp(rd_varint(body, 0)[0])] if op == 5 else []
