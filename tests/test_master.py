"""Master server (server/master.py): clean heartbeats, expiry, limit per origin, only announces those that answer, and everything over real HTTP."""

import http.client
import threading

from server import master as M

B = dict(version=1, title="  One\n\x07 ", mode="domination", arena="midway", players=2, seats=12, bots=4, password=1)
t = [1000.0]
alive = [True]
L = M.Listing(lambda: t[0], lambda ip: alive[0])
assert L.pulse("1.1.1.1", B) == 200 and L.rows() == [
    dict(address="1.1.1.1", title="One", mode="domination", arena="midway", version=1, players=2, seats=12, bots=4, password=True)
]
assert L.pulse("1.1.1.1", B) == 429
t[0] += 5
assert L.pulse("1.1.1.1", B | dict(players=5, odd="x")) == 200 and L.rows()[0]["players"] == 5 and "odd" not in L.rows()[0]
for n, wrong in enumerate((None, [], {}, B | dict(players="3"), B | dict(seats=-1), B | dict(bots=True), B | dict(title=5))):
    assert L.pulse("2.2.2.%d" % n, wrong) == 400, wrong
alive[0] = False
assert L.pulse("3.3.3.3", B) == 409
alive[0] = True
assert len(L.rows()) == 1
assert L.pulse("4.4.4.4", B | dict(players=9)) == 200 and [x["address"] for x in L.rows()] == ["4.4.4.4", "1.1.1.1"]
t[0] += 89
assert L.pulse("4.4.4.4", B) == 200
t[0] += 2
assert [x["address"] for x in L.rows()] == ["4.4.4.4"]
assert L.pulse("4.4.4.4", dict(closed=1)) == 200 and L.rows() == []
h = M.make_server("127.0.0.1", 21040, M.Listing(answer=lambda ip: True), lambda *a: None)
threading.Thread(target=h.serve_forever, daemon=True).start()
m = "127.0.0.1:21040"
assert M.search(m) == []
o = []
l = M.Pulses(m, "127.0.0.7", lambda: dict(B), o.append)
__import__("time").sleep(0.5)
assert l.says == "announced" and [(x["address"], x["title"]) for x in M.search(m)] == [("127.0.0.7", "One")], (l.says, M.search(m))
l.stop()
assert M.search(m) == [] and M.ask(m, "GET", "/another")[0] == 404 and M.ask(m, "POST", "/pulse", {"x": "y" * 5000})[0] == 400
c = http.client.HTTPConnection("127.0.0.1", 21040)
c.request("POST", "/pulse", b"not json")
assert c.getresponse().status == 400
try:
    M.search("127.0.0.1:21041")
    assert 0
except OSError:
    pass
assert M.address_of("home") == ("home", 11040) and M.address_of("home:99") == ("home", 99)
print("master fine")
