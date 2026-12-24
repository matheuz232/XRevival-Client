"""Encrypted channel of the helper (port 11020): TLS with the certificate of the match server itself.
The server password never travels: the server sends a challenge and the helper answers with HMAC(password, challenge + fingerprint of the certificate it sees). With the fingerprint inside, nobody in the middle can forward the answer.
"""

import hashlib
import hmac
import select
import socket
import ssl
import threading
import time

import paths

CERT, KEY = (paths.state(f) for f in ("server_cert.pem", "server_key.pem"))


def fingerprint(der):
    return hashlib.sha256(der).digest()


def proof(password, challenge, h):
    return hmac.new(password.encode(), bytes.fromhex(challenge) + h, hashlib.sha256).hexdigest()


def context():
    """(TLS context of the server, fingerprint of its certificate)"""
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.minimum_version = ssl.TLSVersion.TLSv1_2
    c.load_cert_chain(CERT, KEY)
    with open(CERT) as f:
        return c, fingerprint(ssl.PEM_cert_to_DER_cert(f.read()))


class Channel:
    """a TLS socket that one thread can read while others write (OpenSSL does not allow it without taking turns)"""

    def __init__(self, tls):
        self.s = tls
        tls.setblocking(False)
        self.k = threading.Lock()
        self.ke = threading.Lock()
        self.delay = None

    def settimeout(self, t):
        self.delay = t

    def _sleep(self, fetch):
        try:
            select.select([self.s] if fetch else [], [] if fetch else [self.s], [], 0.25)
        except ValueError:
            raise OSError("closed")

    def recv(self, n=65536):
        f = self.delay and time.time() + self.delay
        while True:
            with self.k:
                try:
                    return self.s.recv(n)
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                    pass
            if f and time.time() > f:
                raise TimeoutError
            self._sleep(True)

    def sendall(self, b):
        m = memoryview(bytes(b))
        f = time.time() + 10
        with self.ke:
            while m:
                with self.k:
                    try:
                        m = m[self.s.send(m) :]
                        continue
                    except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                        pass
                if time.time() > f:
                    raise TimeoutError
                self._sleep(False)

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()


def receive(c, ctx, t=10):
    """server side: the TLS handshake"""
    c.settimeout(t)
    c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return Channel(ctx.wrap_socket(c, server_side=True))


def connect(host, port, password, since=None):
    """helper side -> (channel, proof of knowing the password)"""
    x = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    x.check_hostname = False
    x.verify_mode = ssl.CERT_NONE  # self-signed certificate: the proof ties it
    s = socket.create_connection((host, port), 5, (since, 0) if since else None)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    try:
        t = x.wrap_socket(s)
        h = fingerprint(t.getpeercert(True))
        c = Channel(t)
        c.settimeout(5)
        b = b""
        while b"\n" not in b:
            d = c.recv(1)  # only the line of the challenge
            if not d:
                raise OSError("no challenge")
            b += d
            if len(b) > 200:
                raise OSError("odd challenge")
        import json

        r = json.loads(b)["challenge"]
        c.settimeout(None)
        return c, proof(password, r, h)
    except (ValueError, KeyError, TypeError) as e:
        s.close()
        raise OSError(repr(e))
    except OSError:
        s.close()
        raise
