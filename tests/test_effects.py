"""What the abilities do (server/effects.py) against simulated bots, with its own clock; the game reads the messages."""

import math
import types

from gamefiles.emulator import Emulator
from server import bots as BT
from server import effects as E

e = Emulator()
e.uids = [bytes(16)] + [bytes([i % 255 + 1]) * 16 for i in range(1, 3000)]
T = [1000.0]
BT.time = types.SimpleNamespace(time=lambda: T[0])
E.time = BT.time
S = []
n = [10]
me = types.SimpleNamespace(v=40)
P = types.SimpleNamespace(stage=11, kill=lambda: 0, dies=lambda: 0)


def mount(*pos, ally=None):
    """bots at those positions, without a mesh"""
    S.clear()
    Z = types.SimpleNamespace(Z=[], arena=None)
    g = BT.Bots(
        lambda o, b, q=None: S.append((o, b)),
        lambda: n[0],
        Z,
        lambda: (0, 0, 0),
        lambda: True,
        lambda d: False,
        P,
        None,
        len(pos),
        1 if ally else 0,
        thread=False,
    )
    for b, p in zip(g.L, (*pos, ally)):
        b.create(p, 0)
    J = types.SimpleNamespace(
        pos=lambda: (0, 0, 0),
        yaw=lambda: 0.0,
        lives=lambda: True,
        healing=lambda k: setattr(me, "v", min(100, me.v + k)),
        extra=lambda k: setattr(me, "x", k),
    )
    k = [500]
    q = []

    def spawn(f, p, gi, by=None):
        k[0] += 1
        return k[0]

    ef = E.Effects(lambda o, b, x: S.append((o, b)), spawn, q.append, J, g, lambda: T[0])
    return g, ef, q


def run_for(ef, s, dt=0.05):
    for _ in range(int(s / dt)):
        T[0] += dt
        ef.turn()


D = {v: k for k, v in E.DEF.items()}
g, ef, q = mount((0, 0, 10))
assert ef.use(D["drone"]) == "drone"
run_for(ef, 1)
assert ef.C and ef.C[0].i == 501 and ef.C[0].pos[2] > 3
run_for(ef, 20)
assert g.L[0].health == 0 and q == [501] and not ef.C
g, ef, q = mount((6, 0, 6), (40, 0, 0))
ef.use(D["landmine"])
run_for(ef, 7)
assert g.L[0].health == 30 and g.L[1].health == 100 and q == [501], (g.L[0].health, q)
g, ef, q = mount((5, 0, 9))
ef.use(D["swarm"], "2705146762B0FA620002BD559797469A", ((0, 0, 0), 0))
run_for(ef, 6)
assert g.L[0].health == 0
run_for(ef, 12)
assert len(q) == 3
g, ef, q = mount((1, 0, 12), (20, 0, 12))
ef.use(D["incendiary"])
run_for(ef, 10)
assert g.L[0].health < 60 and g.L[1].health == 100 and len(q) == 1
g, ef, q = mount((0, 0, 8))
ef.use(D["barrier"])
run_for(ef, 1)
b = g.L[0]
assert g.cover(b.pos, (0, 0, 0)) and not g.cover((9, 0, 8), (9, 0, 0))
b.look(T[0])
assert not b.seen
run_for(ef, 10)
assert not g.cover(b.pos, (0, 0, 0))
b.heading = math.pi
b.look(T[0])
assert b.seen
g, ef, q = mount((0, 0, 12))
ef.use(D["smoke"])
run_for(ef, 1)
assert g.cover(g.L[0].pos, (0, 0, 0))
run_for(ef, 11)
assert not g.cover(g.L[0].pos, (0, 0, 0))
g, ef, q = mount((0, 0, 12))
b = g.L[0]
b.heading = math.pi
ef.use(D["camouflage"])
run_for(ef, 1)
b.look(T[0])
assert not b.seen
run_for(ef, 9)
b.look(T[0])
assert b.seen
g, ef, q = mount((0, 0, 30), ally=(2, 0, 0))
g.L[1].health = 20
me.v = 40
ef.use(D["biovida"])
run_for(ef, 7)
assert me.v == 100 and me.x == 20 and g.L[1].health == 100, (me.v, g.L[1].health)
g, ef, q = mount((0, 0, 12))
ef.use(D["lockup"])
run_for(ef, 1)
b = g.L[0]
assert b.stunned > T[0]
b.last = 0
b.turn()
assert not b.walks and not b.seen
g, ef, q = mount((0, 0, 8))
assert ef.use("x", "657B1595593EA9AC000034C46FE37752", ((0, 0, 0), 0.0)) == "turret"
run_for(ef, 29)
assert g.L[0].health == 0 and len(q) == 1
g, ef, q = mount((0, 0, 3))
ef.use(D["wire"])
ef.use(D["aegis"])
run_for(ef, 2)
assert g.L[0].health < 100 and ef.brake(12) == 3
ef.outside()
assert ef.brake(12) == 12 and not ef.C
assert ef.use("1D1DB086611309B6000323CACACCBA1B") is None
v = 0
for o, b in S:
    if o in (315, 17):
        r = e.parse(o, b)
        assert r[1] and r[3] == 0, (o, b.hex())
        v += 1
g, ef, q = mount((0, 0, 10))
ef.use(D["drone"])
run_for(ef, 2)
for o, b in S:
    if o in (315, 17):
        r = e.parse(o, b)
        assert r[1] and r[3] == 0, (o, b.hex())
        v += 1
print("good", v, "messages")
# grenades: they fly, explode with their original script and also hurt whoever throws them
from server import scripts

G = []
n0 = [700]
g, ef, q = mount((0, 0, 11), (9, 0, 30))
ef.paint = lambda a, p, d=None, o=None, r=None: G.append((a, p))
H = []
ef.me.wound = H.append
frag, adh, _, blind_until, landmine = E.GRENADE
ef.launch(frag, (0, 1.5, 0), (0, 0.25, 0.97))
run_for(ef, 1)
assert not G
run_for(ef, 1.5)
z = G[0][1][2]
print("frag lands at %.1f m" % z)
assert G[0][0] == scripts.EXPLOSION and 8 < z < 30 and not ef.C and not H
g, ef, q = mount((0, 0, z))
ef.launch(frag, (0, 1.5, 0), (0, 0.25, 0.97))
run_for(ef, 3)
assert g.L[0].health == 0
ef.me.wound = H.append
ef.launch(frag, (0, 1.5, 0), (0, -1, 0))
run_for(ef, 3)
assert H == [120], H
g, ef, q = mount((0, 0, 9))
ef.launch(landmine, (0, 1.5, 0), (0, 0.0, 1))
run_for(ef, 4)
p = ef.C and ef.C[0].pos
print("mine at", p)
g.L[0].pos = list(p or (0, 0, 0))
run_for(ef, 1)
assert g.L[0].health == 0 and not ef.C
g, ef, q = mount((0, 0, 14))
ef.launch(blind_until, (0, 1.5, 0), (0, 0.1, 1))
run_for(ef, 2)
assert g.L[0].health == 100 and g.L[0].stunned > T[0]
X = []
f = scripts.ScriptRunner(lambda o, b, t: (X.append((o, b)), o == 26 and n0.__setitem__(0, n0[0] + b[1])), lambda: n0[0], 2)
f(scripts.EXPLOSION, (1, 2, 3))
f(scripts.EXPLOSION, (1, 2, 3))
f("nothing", (0, 0, 0))
assert [o for o, _ in X] == [26, 40, 26, 40] and X[0][1][1] == 2 and X[2][1][1] == 1
assert X[1][1][:6] == b"\2" + E.varint(700) + b"\0" + E.varint(701)
print("scripts fine", len(f.G))
from server import game_server as NG

assert e.parse(17, NG.ammo_of(300, 1))[1]
g, ef, q = mount((0, 0, 12))
g.H[0].wound = lambda n: H.append(n)
H.clear()
b = g.L[0]
b.bomb = 0
b.heading = math.pi
assert g.grenade == ef.roll
ef.roll(b, (0, 0, 0))
run_for(ef, 3)
print("the bot's takes from you", H)
assert H and H[0] > 50 and b.health == 100 and b.con is None and len(q) == 1
g, ef, q = mount((0, 0, 12), ally=(3, 0, 0))
ef.roll(g.L[1], (0, 0, 12))
run_for(ef, 3)
print("the teammate's leaves the rival at", g.L[0].health)
assert g.L[0].health < 60
m385 = bytes.fromhex(
    "00000000d49c85cae4a891a200a5839e899acc00d4dda7d9d6a0a1bc93009290"
    + "00" * 50
    + "fedab2c464dce34023da3a44"
    + "00" * 104
    + "b083879caf81b401ce8e918196cd94bcd601"
)
r = NG.impact(m385)
print(r)
assert r[0] == E.M79
g, ef, q = mount((0, 0, 10))
ef.shoot([0, 1.5, 0])
ef.impact(E.M79, [0, 0, 9])
assert g.L[0].health == 0 and not ef.C
g, ef, q = mount((0, 0, 30))
ef.shoot([0, 1.5, 0])
run_for(ef, 2)
print("m79 leaves the rival at", g.L[0].health)
assert not ef.C
g, ef, q = mount((0, 0, 20), (0, 0, 80))
G.clear()
ef.paint = lambda a, p, d=None, o=None, r=None: G.append((a, d))
ef.use(D["intel"])
run_for(ef, 12)
print(len(G), "marks")
assert len(G) == 3 and G[0][0] == scripts.MARK and not ef.C
# original objects: well-formed op43, op37, and the dead player's weapon on the ground

X = []
tab = [200]
gu = scripts.ScriptRunner(lambda o, b, t=None: (X.append((o, b)), o == 26 and tab.__setitem__(0, tab[0] + b[1])), lambda: tab[0], 2)
h = gu.object_uid("player_weapon_gadget_smoke_impact", (1, 2, 3), 0)
gu.waiting = [(0, b, i) for _, b, i in gu.waiting]
gu.turn()
gu.ended(h)
print([o for o, _ in X], h)
assert [o for o, _ in X] == [26, 40, 43, 37, 401]
for o, b in X:
    if o in (43, 37, 401):
        r = e.parse(o, b)
        assert r[1] and r[2] == 1 and r[3] == 0, (o, r)
g, ef, q = mount((0, 0, 10))
C = []
ef.object_uid = lambda n, p, m, o=None, gi=0, owner=None: C.append((n, o)) or (2, len(C))
F = []
ef.ended = F.append
g.L[0].blow(200, (0, 0, 0), BT.SELF)
assert C == [(scripts.WEAPON, g.L[0].weapon)] and len(ef.ground) == 1
run_for(ef, 26)
assert F == [(2, 1)] and not ef.ground
g, ef, q = mount((0, 0, 14))
C.clear()
G.clear()
ef.object_uid = lambda n, p, m, o=None, gi=0, owner=None: C.append((n, round(m, 1))) or (2, 1)
ef.paint = lambda *a, **k: G.append(a)
ef.launch(frag, (0, 1.5, 0), (0, 0.1, 1))
run_for(ef, 3)
print(C)
assert C[0][0].endswith("frag_impact") and not G
print("objects fine")
# picking up: the weapon goes away from the ground
assert (
    BT.op153_own(2, 201, 200).hex() == "0002c901c801000000000100010000220000000000000000ff"
    and BT.op437(2, 201, 100, 200).hex() == "02c9010000010e01c8019003000000"
)
g, ef, q = mount((0, 0, 30))
C = []
ef.object_uid = lambda n, p, m, o=None, gi=0, owner=None: (2, 7)
F = []
ef.ended = F.append
ef.drop(E.__dict__.get("x", "DD5C99645E55979300030891AEDA3051"), (1, 0, 0))
run_for(ef, 0.3)
assert not ef.near
run_for(ef, 0.5)
assert ef.near
assert ef.pick_up() == ("DD5C99645E55979300030891AEDA3051", []) and F == [(2, 7)] and not ef.ground and ef.pick_up() is None
from server import weapons

print([weapons.title(u) for u in weapons.BOTS], weapons.title("DD5C99645E55979300030891AEDA3051"))
print("pickup fine")
g, ef, q = mount((0, 0, 14))
ef.use(D["defence"])
run_for(ef, 1)
H = []
g.H[0].wound = lambda n: H.append(n)
ef.roll(g.L[0], (0, 0, 1))
run_for(ef, 3)
assert not H and not [c for c in ef.C if c.what == "frag"]
print("defence fine")
g, ef, q = mount((0, 0, 30))
N = [0]
A = []


def ob(*a, **k):
    N[0] += 1
    A.append((N[0], a[0][-14:], k.get("steady")))
    return (2, N[0])


ef.object_uid = ob
F = []
ef.ended = F.append
P = [0, 0, 0]
ef.me.pos = lambda: tuple(P)
ef.latest = (2, 99)
ef.use(D["aegis"])
run_for(ef, 3)
P[0] = 5
run_for(ef, 13)
print(len(A), "bubbles", F)
assert F == [(2, 99), (2, 1)] and len(A) == 1 and ef.shield == 0
g, ef, q = mount((0, 0, 3))
ef.object_uid = ob
ef.ended = F.append
ef.use(D["wire"])
run_for(ef, 2)
assert g.L[0].health < 100
print("wire fine")
h = gu.object_uid("skill_ultimate_tankshield_deploy", (1, 2, 3), 0, stuck=True)
assert e.parse(43, gu.waiting[-1][1](None))[1:] == (True, 1, 0)
gu.ended(h)
assert not gu.waiting and X[-1][0] == 401
print("sphere fine")
X.clear()
gu("skill_player_skill015_deploy", (1, 2, 3), None, None, "skill_player_skill015_equip")
assert X[0][1][1] == 3
b = X[1][1]
i = tab[0] - 3
assert b.startswith(b"\2" + E.varint(i) + E.varint(i + 1) + E.varint(i + 2) + E.varint(i + 1) + b"\1"), b[:12].hex()
print("root fine")
g, ef, q = mount((0, 0, 12))
ef.use(D["plating"])
run_for(ef, 1)
g.H[0].attacker = (0, 0, 9)
assert ef.brake(20) == 0
g.H[0].attacker = (0, 0, -9)
assert ef.brake(20) == 20
run_for(ef, 10)
g.H[0].attacker = (0, 0, 9)
assert ef.brake(20) == 20
print("shield fine")


# abilities of the bots: against you and against teammates; their devices break
def attacking(what, rival=(0, 0, 10), ally=None, s=8):
    g, ef, q = mount(rival, ally=ally)
    H = []
    g.H[0].wound = lambda n: H.append(n)
    b = g.L[0]
    b.heading = math.pi
    g.able(b, what, (0, 0, 0))
    run_for(ef, s)
    return g, ef, H


for what in ("molotov", "incendiary", "landmine", "drone", "spider", "turret"):
    g, ef, H = attacking(what, (0, 0, 7) if what != "incendiary" else (0, 0, 8))
    print(what, "takes from you", sum(H))
    assert H and g.L[0].health == 100, what
g, ef, H = attacking("remedy", s=0.1)
g.L[0].health = 30
run_for(ef, 5)
assert g.L[0].health > 60 or math.dist(ef.C[0].pos, g.L[0].pos) < 5
g, ef, H = attacking("landmine", (0, 0, 13), s=0.2)
U = {ef.C[0].i: "X" * 32}
assert ef.targets(U) == {"X" * 32: dict(i=ef.C[0].i, health=40)}
assert not ef.touches("Y" * 32, 50, U)
assert [ef.touches("X" * 32, 25, U) for _ in range(3)] == [1, 2, 1]
run_for(ef, 1)
assert not H and not ef.C
g, ef, q = mount((0, 0, 12))
g.pvp = None
b = g.L[0]
b.who = 0
b.ability_id = "molotov"
b.human_time = 0
b.heading = math.pi
b.last = 0
b.think = 0
for _ in range(60):
    T[0] += 0.05
    b.turn()
assert any(c.what == "molotov" for c in ef.C) and b.human_time > T[0]
print("bot abilities fine")
