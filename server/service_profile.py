"""Service 'profile_client' over a channel of the Keel proxy (dispatcher 0x142ce1700).

op1 ask for the list -> op2 ; op5 create -> op6 ; op7 ask for a token -> op8. (op3/op4: delete)
"""

import time

from server.proxy import kstr, rd_varint, varint
from server.service_auth import NAME, Auth, msg, token

PTOKEN = b"local-profile-token-0000000000001"
GPID = bytes.fromhex("11111111222233334444555555555555")


def profile():  # 0x1401abc20
    now = int(time.time())
    return (
        GPID
        + varint(1)
        + b"\x01"  # gpid, level, unidentified bool (+0x14)
        + varint(now)
        + varint(3600)  # last_used, time_played
        + kstr(NAME)
        + kstr("")  # instance_name, instance_type
        + b"\x01\x01"  # is_customized, is_joinable
        + b"\x01"
        + token(PTOKEN)
    )  # token attached: sl_client demands a valid one (0x141a27910)


def list_rsp(req):  # 0x1401ac0a0 ; an empty list until the game creates one
    tail = varint(1) + profile() if Profile.created else varint(0)
    return msg(2, varint(req) + b"\x01" + b"\x00" * 3 + varint(0) + kstr("") + tail)


def create_rsp(req):  # 0x1401abe30
    Profile.created = True
    return msg(6, varint(req) + b"\x01\x00" + kstr("") + varint(0) + varint(0) + GPID + varint(1) + profile())


def token_rsp(req):  # 0x1401ac2a0 ; result 4 = success
    return msg(8, varint(req) + varint(4) + token(PTOKEN) + kstr(NAME) + kstr("") + b"\x00")


class Profile(Auth):
    tag = "PROFILE"
    created = False

    def handle(self, op, body):
        f = {1: list_rsp, 5: create_rsp, 7: token_rsp}.get(op)
        return [f(rd_varint(body, 0)[0])] if f else []
