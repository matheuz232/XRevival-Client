"""The channel with the helper (server/bridge.py, profiles.py): greeting, password, position, allowed orders and a clean foreign profile."""

import json
import os
import socket
import time

os.environ["FR_HELPER_PORT"] = "21020"
os.environ["FR_PASSWORD"] = "abc"
os.environ["FR_STRICT"] = "1"
from server import attachments
from server import bridge as P
from server import loadouts, profiles

P.open_it(lambda t: None)
from server import channel
from server import game_server as G


def con(password="abc", **h):
    c, p = channel.connect("127.0.0.1", 21020, password)
    c.settimeout(3)
    c.sendall((json.dumps(h | dict(proof=p) if "hello" in h else h) + "\n").encode())
    return c


def place(c, **d):
    c.sendall((json.dumps(d) + "\n").encode())
    time.sleep(0.1)


c = con(hello=1, password="bad")
assert b'"refused"' in c.recv(999) and c.recv(9) == b"" and P.wait_for("127.0.0.1", 0.1) is None
c = con(p=[1, 2, 3])
assert c.recv(9) == b""  # without greeting
M = loadouts.fetch()
M[3]["weapon"] = "DD5C99645E55979300030891AEDA3051"
M[3]["fittings"] = ["nothing", 5]
M[4] = {"weapon": "invented", "grenade": "x"}
c = con(
    hello=1,
    password="abc",
    title="Pete\n\x07 long " + "a" * 50,
    selection=dict(faction=99, loadout=13, ability="x", character=1, fittings={"a": 3}),
    loadouts=M,
)
assert b'"welcome"' in c.recv(999)
p = P.wait_for("127.0.0.1", 2)
assert p.profiles.title.startswith("Pete long") and len(p.profiles.title) <= 20, p.profiles.title
assert p.profiles.selection == dict(faction=2, loadout=13, ability=0, character=1, fittings={}, skins={}, outfits={}), p.profiles.selection
assert (
    p.profiles.loadouts[3]["weapon"] == M[3]["weapon"]
    and p.profiles.loadouts[3]["fittings"] == []
    and p.profiles.loadouts[4]["weapon"] == loadouts.factory()[4]["weapon"]
)
assert p() is None
place(c, p=[1, 2, 3.5], m=0.5)
assert p() == (1, 2, 3.5) and p.look == 0.5
place(c, p=[1, 2, "x"], m=0)
place(c, p=[1e9, 0, 0], m=0)
assert p() == (1, 2, 3.5)
for o in ("equip", "26 00", "mode domination zoo", "tp 1 2 3"):
    place(c, order=o)
assert list(p.orders) == ["equip"], p.orders
profiles.use(p.profiles)
assert attachments.selection()["loadout"] == 13 and attachments.weapons_of(13)[0] == M[3]["weapon"]
v = attachments.selection()
v["loadout"] = 1
attachments.store(v)
assert json.loads(c.recv(9999))["selection"]["loadout"] == 1 and attachments.selection()["loadout"] == 1
assert loadouts.change(3, 2, loadouts.factory()[2]["grenade"]) and json.loads(c.recv(99999))["loadouts"][3]["grenade"] == loadouts.factory()[2]["grenade"]
profiles.use(None)
P.IN_MATCH["127.0.0.1"] = p
c.close()
time.sleep(0.3)
assert not p.conn
c = con(hello=1, password="abc")
assert b'"welcome"' in c.recv(999) and P.wait_for("127.0.0.1", 1) is p and p.conn  # joining again
c.sendall(b"x" * 70000)
time.sleep(0.3)
assert P.wait_for("127.0.0.1", 0.1) is None
# no answer in clear text
s = socket.create_connection(("127.0.0.1", 21020))
s.settimeout(3)
s.sendall(b'{"hello": 1, "password": "abc"}\n')
try:
    d = s.recv(99)
    assert b"{" not in d
except OSError:
    pass
# the proof depends on the challenge and on the certificate
assert channel.proof("abc", "00" * 16, b"h") != channel.proof("abc", "11" * 16, b"h") != channel.proof("abc", "11" * 16, b"x")
# two players from the same IP: each game finds its helper by the ticket it shows
F = ["0a" * 7, "0b" * 7]
C = [con(hello=1, title=n, sheet=f) for n, f in zip(("One", "Two"), F)]
[c.recv(999) for c in C]
assert [P.wait_for(f, 2).profiles.title for f in F] == ["One", "Two"]
from server.zstd_stream import Encoder


class Game:
    def __init__(self, t, cut):
        m = b"\0!local-session-token-0000000000001\x01!" + t + b"\x01"
        d = Encoder().feed(G.varint(len(m) << 1) + m)
        self.L = [d[:cut], d[cut:], b"rest"]
        self.sendall = self.settimeout = lambda *a: None

    def recv(self, n):
        if not self.L:
            raise TimeoutError
        return self.L.pop(0)


for f, cut in zip(F, (7, 60)):
    j, g = G.greeting(Game(b"local-server-token-" + f.encode(), cut))
    everything = j.recv(99999)
    assert g == f and everything and j.recv(9) == b"rest", (g, f)
assert G.greeting(Game(b"local-server-token-00000000000001", 9))[1] is None and P.sheet("zz" * 7) is None
print("bridge fine")
