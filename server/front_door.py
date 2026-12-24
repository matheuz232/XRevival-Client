"""Everything the game needs on the player's computer until the match starts. When the match is also here, that too.

  80, 443, 8080, 9443  web services (web_services.py)
  11000                public key store: the game only checks that it can connect
  11001                list of proxies
  11002                proxy (proxy.py): login and list of servers
  11010, 11020         the match (game_server.py) and the channel of the helper (bridge.py), unless FR_SERVER points somewhere else

The Keel channels (1100x and 11010) are TCP and the server speaks first: a frame with an address, an empty frame, and then the client
moves on to TLS. Frame = varint(length * 2) + category + contents."""

import datetime
import os
import socket
import ssl
import sys
import threading
import time

import paths
from server.proxy_messages import build_priv_update_connection, keel_str, leb128
from server.tables import services

LOG = paths.state("server.log")
PROXY = 11002
MATCH = 11010
TLS_HANDSHAKE = 0x16
_LOCK = threading.Lock()


def log(text):
    line = f"[{datetime.datetime.now():%H:%M:%S.%f}"[:-3] + f"] {text}\n"
    with _LOCK, open(LOG, "a", encoding="utf-8") as f:
        f.write(line)


def frame(category, contents):
    body = leb128(category) + contents
    return leb128(len(body) << 1) + body


GREETING = frame(1, leb128(1) + keel_str(f"127.0.0.1:{PROXY}")), frame(0, b"\0")


def proxy_list():
    servers = [dict(addr="127.0.0.1", A=PROXY, sel=kind) for kind in (0, 1)]
    return frame(0, build_priv_update_connection(session_id32=bytes(range(1, 33)), servers=servers))


def tls_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(paths.state("server_cert.pem"), paths.state("server_key.pem"))
    context.minimum_version = ssl.TLSVersion.TLSv1
    context.set_ciphers("ALL:@SECLEVEL=0")
    context.set_alpn_protocols([services()["protocol"], "http/1.1"])
    return context


def greet(conn):
    """The exchange in clear. True when the client is about to start TLS"""
    conn.settimeout(0.03)
    try:
        first = conn.recv(1, socket.MSG_PEEK)
    except TimeoutError:
        first = b""
    if first[:1] == bytes([TLS_HANDSHAKE]):
        return True
    for part in GREETING:
        conn.sendall(part)
    conn.settimeout(8)
    for _ in range(8):
        head = conn.recv(1, socket.MSG_PEEK)
        if not head or head[0] == TLS_HANDSHAKE:
            return bool(head)
        left = 1 + (head[0] >> 1) if head[0] < 0x80 else 1  # an answer frame: skip it
        while left:
            data = conn.recv(left)
            if not data:
                return False
            left -= len(data)
    return False


def attend(conn, address, port, context):
    def tell(text):
        log(f"{text} peer={address[1]}")

    try:
        with conn:
            tell(f"[KEEL] {port}: connected")
            if not greet(conn):
                return tell(f"[KEEL] {port}: the client left during the greeting")
            with context.wrap_socket(conn, server_side=True) as secure:
                if port == PROXY:
                    from server import proxy

                    tell(f"[PROXY] end of connection: {proxy.serve(secure, tell)}")
                elif port == MATCH:
                    from server import game_server

                    tell(f"[GAME] end of connection: {game_server.serve(secure, tell, address[0])}")
                else:
                    time.sleep(0.5)
                    secure.sendall(proxy_list())
                    secure.settimeout(70)
                    while secure.recv(4096):
                        pass
    except OSError as e:
        tell(f"[KEEL] {port}: {e!r}")


def hold(conn, *_):
    """accept and say nothing: this is how the game measures whether the address can be reached"""
    log("[KEEL] 11000: connected")
    with conn:
        conn.settimeout(60)
        try:
            conn.recv(1)
        except OSError:
            pass


def listen(port, attend, host="127.0.0.1", context=None):
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((host, port))
    server.listen(16)
    log(f"[KEEL] listening on {host}:{port}")

    def accept():
        while True:
            try:
                conn, address = server.accept()
            except OSError:
                continue
            threading.Thread(target=attend, args=(conn, address, port, context), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()


def open_match(host="127.0.0.1"):
    """The match itself and the channel through which each player's helper talks to it"""
    from server import bridge

    listen(MATCH, attend, host, tls_context())
    bridge.open_it(log, host)


def main():
    from server import web_services

    open(LOG, "w").close()
    if os.environ.get("FR_SERVER", "127.0.0.1") in ("", "127.0.0.1"):
        open_match()
    context = tls_context()
    listen(11001, attend, context=context)
    listen(PROXY, attend, context=context)
    listen(11000, hold)
    # Never collide with desktop software that happens to use 8080/9443.
    # Port 0 asks Windows to allocate free loopback ports atomically.
    http_port = web_services.serve(0, log)
    https_port = web_services.serve(0, log, secure=True)
    web_services.configure_local_ports(http_port, https_port)
    paths.save_json(paths.state("web_ports.json"), {"http": http_port, "https": https_port})
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    sys.exit(main())
