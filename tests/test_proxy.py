"""The proxy channel from end to end: every service opened and asked, with a made-up connection instead of a socket."""

from server import op_names, proxy, service_auth
from server.proxy import OP_CONFIG, OP_DATA, OP_OPEN, OP_OPEN_REQ, OP_PING, OP_PONG, OP_SVC_ADD, SERVICES, Reader, frame, kstr, rd_varint, varint


class Connection:
    def __init__(self, *received):
        self.received, self.sent = list(received), b""

    def settimeout(self, seconds):
        pass

    def sendall(self, data):
        self.sent += data

    def recv(self, size):
        return self.received.pop(0) if self.received else b""


def message(op, body):
    return varint(len(body) + 1 << 1) + bytes([op]) + body


def request(channel, op, body):
    m = message(op, body)
    return frame(OP_DATA, varint(channel) + varint(len(m)) + m)


token = service_auth.token(b"local")
op_names.NAMES["00000000-0000-4000-8000-000000000300"] = "Morgan"
opened = [frame(OP_OPEN_REQ, varint(i) + kstr(s) + kstr(s + "-1")) for i, s in enumerate(SERVICES)]
channel = {s: i for i, s in enumerate(SERVICES)}
asked = [
    request(channel["auth"], 0, kstr("ticket") + b"\1" * 9 + varint(0) + kstr("en") + kstr("")),
    request(channel["profile_client"], 5, varint(1)),
    request(channel["profile_client"], 1, varint(2)),
    request(channel["server_list"], 5, varint(3) + token),
    request(channel["profile_cache_front"], 1, b"\2" + kstr("00000000-0000-4000-8000-000000000300") + b"\1"),
    request(channel["money"], 0, token),
]
whole = b"".join([frame(OP_PING), *opened, *asked])
log = []
connection = Connection(*(whole[i : i + 700] for i in range(0, len(whole), 700)))
assert proxy.serve(connection, log.append).startswith("EOF")
assert not [x for x in log if "error" in x or "UNREADABLE" in x], [x for x in log if "error" in x]

answers = [m for _, m in Reader().feed(connection.sent)]
kinds = [m[0] for m in answers]
assert kinds[0] == OP_CONFIG and kinds.count(OP_SVC_ADD) == kinds.count(OP_OPEN) == len(SERVICES) and kinds.count(OP_PONG) == 1
got = {}
for m in answers:
    if m[0] == OP_DATA:
        number, p = rd_varint(m, 1)
        size, p = rd_varint(m, p)
        got.setdefault(SERVICES[number], []).append(m[p : p + size])
print({k: [len(x) for x in v] for k, v in got.items()})
assert set(got) == {"auth", "profile_client", "server_list", "profile_cache_front"} and len(got["profile_client"]) == 2
assert b"local-server-token-" in got["server_list"][0] and b"practice-1" in got["server_list"][0]
assert got["profile_cache_front"][0].count(b"Morgan") == 7
print("all fine")
