"""Server side of the Keel proxy channel (11002, inside the nested TLS).

frame    = u16_LE(block length) + LZ4 block without size
message  = varint(len(body)<<1 | flag) + body ; body = opcode + payload
The dispatcher of the client (0x14045ee35) indexes its table with opcode-1.
"""

import time

import lz4.block as _lz4

from server.tables import services

OP_OPEN_REQ, OP_OPEN, OP_CLIENT_CLOSE, OP_DATA, OP_CLOSE, OP_SVC_ADD, OP_SVC_DEL, OP_CONFIG, OP_PING, OP_PONG = 0, 1, 2, 3, 4, 5, 6, 7, 9, 10
SERVICES = (
    (  # kinds of service announced
        "auth,profile_client,profile_cache_front,server_list,pvp_match,private_match,p2plist,money,reputation,blocklist,social_client_handler,"
        "push_message,user_logs,tracking2_client,leaderboard_clienthandler,gifting_service_{platform},multiexe,input_spoofing_handler,inspect,game_server"
    )
    .format(platform=services()["platform"])
    .split(",")
)


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def rd_varint(b, p):
    v = s = 0
    while True:
        c = b[p]
        p += 1
        v |= (c & 0x7F) << s
        if not c & 0x80:
            return v, p
        s += 7


def kstr(s):
    b = s.encode() if isinstance(s, str) else s
    return varint(len(b)) + b


def frame(opcode, payload=b"", flag=0):
    body = bytes([opcode]) + payload
    blk = _lz4.compress(varint(len(body) << 1 | flag) + body, store_size=False)
    return len(blk).to_bytes(2, "little") + blk


def config():
    return frame(OP_CONFIG, b"\x00")


def service(name, meta):
    return frame(OP_SVC_ADD, kstr(name) + varint(len(meta)) + b"".join(kstr(k) + kstr(v) for k, v in meta.items()))


def data(chan, blob):
    return frame(OP_DATA, varint(chan) + varint(len(blob)) + blob)


class Reader:
    """Puts frames and messages back together; tries independent LZ4 and, if it fails, with a dictionary."""

    def __init__(self):
        self.raw = b""
        self.plain = b""
        self.hist = b""

    def feed(self, d):
        self.raw += d
        out = []
        while len(self.raw) >= 2:
            n = int.from_bytes(self.raw[:2], "little")
            if len(self.raw) < 2 + n:
                break
            blk, self.raw = self.raw[2 : 2 + n], self.raw[2 + n :]
            try:
                p = _lz4.decompress(blk, uncompressed_size=1 << 20)
            except Exception:
                p = _lz4.decompress(blk, uncompressed_size=1 << 20, dict=self.hist[-65536:])
            self.hist = (self.hist + p)[-65536:]
            self.plain += p
            while self.plain:
                try:
                    h, q = rd_varint(self.plain, 0)
                except IndexError:
                    break
                if len(self.plain) < q + (h >> 1):
                    break
                out.append((h & 1, self.plain[q : q + (h >> 1)]))
                self.plain = self.plain[q + (h >> 1) :]
        return out


def serve(conn, log):
    """Loop of the proxy. Returns the reason for the end."""
    rd = Reader()
    chans = {}

    def send(tag, f):
        conn.sendall(f)
        log(f"[PROXY] -> {tag} {f.hex()}")

    send("config(op7)", config())
    # process_guid is required: without it the service does not enter the hash ring by type (0x140425cc0)
    for s in SERVICES:
        send(f"service(op5) type={s}", service(f"{s}-1", {"type": s, "process_guid": f"{s}-guid-1"}))
    conn.settimeout(10.0)
    t0 = time.time()
    while True:
        try:
            d = conn.recv(65536)
        except TimeoutError:
            conn.sendall(frame(OP_PONG))
            continue
        except Exception as e:
            return f"recv-exc {e!r} after {time.time()-t0:.1f}s"
        if not d:
            return f"EOF after {time.time()-t0:.1f}s"
        try:
            msgs = rd.feed(d)
        except Exception as e:
            log(f"[PROXY] <- UNREADABLE {len(d)}B {d.hex()} ({e!r})")
            continue
        for flag, m in msgs:
            op = m[0]
            if op == OP_PING:
                conn.sendall(frame(OP_PONG))
                log("[PROXY] <- ping")
                continue
            log(f"[PROXY] <- op={op} flag={flag} {len(m)}B {m.hex()} | {''.join(chr(c) if 32 <= c < 127 else '.' for c in m)}")
            try:
                if op == OP_OPEN_REQ:
                    cid, p = rd_varint(m, 1)
                    n, p = rd_varint(m, p)
                    typ = m[p : p + n].decode()
                    if typ == "auth":
                        from server.service_auth import Auth

                        chans[cid] = Auth(log)
                    elif typ == "profile_client":
                        from server.service_profile import Profile

                        chans[cid] = Profile(log)
                    elif typ == "server_list":
                        from server.service_server_list import ServerList

                        chans[cid] = ServerList(log)
                    elif typ == "profile_cache_front":
                        from server.op_names import Names

                        chans[cid] = Names(log)
                    else:  # not implemented: only log its messages
                        from server.service_auth import Auth

                        chans[cid] = type("Stub", (Auth,), {"tag": typ, "handle": lambda self, op, body: []})(log)
                    log(f"[PROXY] OPEN channel={cid} kind={typ}")
                    send(f"opening accepted id={cid}", frame(OP_OPEN, varint(cid) + varint(cid) + b"\x01"))
                elif op == OP_DATA:
                    cid, p = rd_varint(m, 1)
                    n, p = rd_varint(m, p)
                    log(f"[PROXY] DATA channel={cid} len={n}")
                    if cid in chans:
                        for r in chans[cid].feed(m[p : p + n]):
                            send(f"data channel={cid}", data(cid, r))
            except Exception as e:
                log(f"[PROXY] error handling op={op}: {e!r}")
