"""Match server (port 11010, Keel over TCP+TLS).
Continuous zstd stream; message = varint(len<<1|flag) + opcode + data.
  op0 game->server : session token, server token (the one of server_list op6), refresh token, ...
  op2 server->game : 16 bytes id + bool "full" (0 = connection completed, 1 = server is full). Parser 0x1401a8290."""

import json
import math
import os
import re
import struct
import time

from server import tables
from server.proxy import rd_varint, varint
from server.zstd_stream import Decoder, Encoder

CONNECTION_ID = bytes.fromhex("00112233445566778899aabbccddeeff")

from server import attachments, bridge, cosmetics, equipment, loadouts, modes, profiles, room, weapons
from server.announcer import Announcer, Medals
from server.bots import Human, mounted_weapon, op437
from server.doors import Doors
from server.effects import GRENADE, M79
from server.match_state import IN_GAME
from server.op_names import NAMES
from server.placement import Placement
from server.scoreboard import ALIVE, DEAD, I_AM
from server.ultra import Ultra


def msg(op, body=b""):
    o = varint(op)
    return varint((len(o) + len(body)) << 1) + o + body  # opcode varint (0x17b9d0)


AGENT = 2  # position of the UID of the character in the op26 table (gamefiles/messages.py)
PERSONAL, AGENT_LOW = 0x5844454649414E54, 1  # UID of the character inline


def zz(v):
    return varint(v << 1 if v >= 0 else (-v << 1) - 1)


def move_ack(m, tp=None):
    """op36: confirms the movement orders of an op2 (u64, n, [mask ff, zz(-1-id), 0, zz(tick), ...]).
    Fields: UID, last order, tick of that order, 0, tick difference of the server, 2 of flags (correct/teleport)"""
    _, p = rd_varint(m, 1)
    n, p = rd_varint(m, p)
    if not n or m[p] != 0xFF:
        return None
    i, p = rd_varint(m, p + 1)
    t, p = rd_varint(m, p + 1)
    return (
        varint(AGENT)
        + zz((i >> 1) + n - 1)
        + zz(t >> 1)
        + (b"\0\0" + bytes([int(tp[3]) if len(tp) > 3 else 5]) + struct.pack("<4f", *tp[:3], tp[4] if len(tp) > 4 else 0) if tp else b"\0\0\0")
    )  # 5 = correct + teleport


HEALTH = 100
LAYER = os.environ.get("FR_LAYER")  # layers of the level to switch on; without it, only those of the map (all together fill the graphics card)


def layer_of(arena):
    """the computer of the player knows which layers a map needs (companion/map_layer.py)"""
    return LAYER or modes.MAPS[arena]["uid"][:16]


OUTPUT = tuple(map(float, os.environ["FR_OUTPUT"].split())) if os.environ.get("FR_OUTPUT") else None  # without it, the original points of the map


def respawn(p):
    return varint(AGENT) + struct.pack("<3f", *p[:3]) + b"\0" * 9  # op155 phase 0: places the character (only if dead)


def clock(m):
    """time of an op2 with a single order: base + difference (both signed). After a teleport it counts again almost from zero"""
    u = lambda v: (v >> 1) ^ -(v & 1)
    b, p = rd_varint(m, 1)
    _, p = rd_varint(m, p)
    _, p = rd_varint(m, p + 1)
    return u(b) + u(rd_varint(m, p + 1)[0])


def heal(m, health=None, h=None):
    """op3: returns the order of an op2 as state of the server with the health set (order+0x50).
    Without this the character has health 0/100 and the game takes it for dead (agent+0x270=3)"""
    _, p = rd_varint(m, 1)
    if m[p : p + 2] != b"\1\xff" or m[-4:-1] != b"\0\x7f\0" or m[-5]:
        return None
    v = zz(HEALTH if health is None else health) + m[-4:]
    if h is None:
        return varint(AGENT) + b"\0" + m[p:-5] + v
    _, i = rd_varint(m, p + 2)
    _, f = rd_varint(m, i + 1)  # h = time to set: the game ignores the health unless it is later than the last one it kept (0x1179f2f)
    return varint(AGENT) + b"\0" + m[p : i + 1] + zz(h) + m[f:-5] + v


def confirm_ability(m, n, seen_uids):
    """op40: the client tells that an ability starts (4 inline UIDs: owner, definition x2, execution). Sending it back confirms it; otherwise it is
    undone after a few seconds. The UIDs have the same bytes as in op26, so it is enough to add the new ones to the table (size n) and use their indices.
    seen_uids: {uid: index} of the connection. Returns (op26 or None, op40, definition, execution)"""
    p = 1
    u = []
    for _ in range(4):
        q = p
        for _ in range(2):
            _, p = rd_varint(m, p)
        u.append(m[q:p])
    if len(m) != p + 8 or any(m[p:]):
        return None  # another variant: leave it alone
    fresh_ones = []
    for x in u[1:]:
        if x not in seen_uids:
            seen_uids[x] = n + len(fresh_ones)
            fresh_ones.append(x)
    return (
        b"\0" + varint(len(fresh_ones)) + b"".join(fresh_ones) if fresh_ones else None,
        varint(AGENT) + b"".join(varint(seen_uids[x]) for x in u[1:]) + b"\0" * 7,
        u[1],
        u[3],
    )


COOLDOWN = float(os.environ.get("FR_COOLDOWN", "15"))  # seconds between using an ability and having it again (0 = no recharge)


def cooldown(defraw, n, k):
    """The charge only fills when the object is created: returns (op26, op153) with a new copy of the ability used, or None if unknown.
    equipment.abilities leaves the cooldowns: {definition: op153}. Only the instances of the object (after 2 bytes) and of the module (after the list) change.
    """
    R = profiles.cooldowns()
    lo, p = rd_varint(defraw, 0)
    hi, _ = rd_varint(defraw, p)
    b = next((bytes.fromhex(h) for d, h in R.items() if d != "ultra" and int(d[16:], 16) == lo and int(d[:16], 16) == hi), None)
    if b is None:
        return None
    _, i = rd_varint(b, 2)
    _, j = rd_varint(b, i)
    j += 15  # instance, object, 14 fixed bytes and number of modules
    if b[j - 1] != 1:
        return None
    _, k2 = rd_varint(b, j)
    per = varint(int("5844454649414E54", 16))
    return (b"\0\2" + varint(0x3000 + 2 * k) + per + varint(0x3001 + 2 * k) + per, b[:2] + varint(n) + b[i:j] + varint(n + 1) + b[k2:])


def extra_health(n):
    """op17, property 15: health above 100, in blue"""
    return b"\2\2" + varint(1 << 15) + zz(n)


REINFORCED = 8
REINFORCE = 15  # the passive of that faction in the last version


def toughness(points=200):
    """op17, property 5: stamina for sprinting (200 at most). Without it the value is 0 and the character does not go over 5 m/s (with it, 7.6)"""
    return b"\2\2" + varint(1 << 5) + zz(points)


SIDE = "6994C4B6534699A600000015C6598B9A"  # team 1 of the base game


def side(i):
    """op17, property 9: team of the character (i = its UID in the table). Without it shooting closes the game"""
    return b"\2\2" + varint(1 << 9) + varint(i)


def ultra_script():
    """definition of the Ultra this player carries, as it goes in the messages, or None"""
    u = profiles.cooldowns().get("ultra")
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16)) if u else None


HEAD = varint(0x2FC88BF3E) + varint(0x84B8EF74504F4CAB)  # area of the body that comes with the impact (torso = ...0312743AFF)
RESPAWNS = float(os.environ.get("FR_RESPAWN", "2"))  # short minimum death time; F respawns at the first allowed moment (0 = only with F)
TERM = float(os.environ.get("FR_TERM", "60"))  # if F is not pressed, back on their own after this many seconds (leaves time to choose in the menus)
AMMO = float(os.environ.get("FR_AMMO", "0.7"))  # seconds between giving a weapon and setting its ammo
REGENERATES = float(os.environ.get("FR_REGENERATE", "5"))  # seconds without damage before healing starts (0 = never)


def impacts(m, shots, A):
    """Bullet impacts: they go inside the op2 order of the shot, which the game sends several times (shots = those already counted).
    After the player and the shot counter comes the list of agents crossed by the bullet; before the UID, 01 = only crosses its volume (or a corpse) and 03 = hits it; the area comes after.
    A = UIDs of the agents that can be hit. Returns [(uid, bytes of the area)]"""
    k = m.find(varint(AGENT_LOW) + varint(PERSONAL))
    if len(m) < 100 or k < 0 or m[k:-1] in shots:
        return []
    shots.add(m[k:-1])
    o = []
    for u in A:
        b = varint(int(u[16:], 16)) + varint(int(u[:16], 16))
        i = m.find(b)
        while i >= 0:
            z = m[i + len(b) : i + len(b) + 40]
            if i and m[i - 1] == 3:
                o.append((u, z))
            i = m.find(b, i + 1)
    return o


def weapon_of_shot(m):
    """model of the weapon in the order of a shot: after the shooter come instance and model, as inline UIDs"""
    b = varint(AGENT_LOW) + varint(PERSONAL)
    k = m.find(b)
    if k < 0:
        return None
    try:
        k += len(b)
        for _ in range(3):
            v, k = rd_varint(m, k)
        w, k = rd_varint(m, k)
    except (IndexError, TypeError, ValueError):
        return None
    return f"{w:016X}{v:016X}"


def op26(uids):
    """Adds UIDs (32 hex digits) to the table of the game"""
    return b"\0" + varint(len(uids)) + b"".join(varint(int(u[16:], 16)) + varint(int(u[:16], 16)) for u in uids)


EYES = 1.45  # the launch matrix is this high above the feet


def placing(m):
    """long op40: when a deployable ability is released the game sends a text 'SkillScriptDeployInfoDataType{...}' with the matrix and the object.
    Returns (object, position, heading) 2.2 m ahead, at the height of the feet"""
    k = m.find(b"SkillScriptDeployInfo")
    if k < 0:
        return None
    t = m[k:].decode("latin1")
    g = re.search(r", Transform = \{ ([^}]*)\}", t)
    o = re.search(r"WeaponItemTypeUID = #([0-9A-F]{32})", t)
    if not g or not o:
        return None
    f = [[float(x) for x in l.split()] for l in g[1].split(",")[:3]]
    dx, dz = f[0][2], f[2][2]
    n = (dx * dx + dz * dz) ** 0.5 or 1
    dx /= n
    dz /= n
    return o[1], (f[0][3] + 2.2 * dx, f[1][3] - EYES, f[2][3] + 2.2 * dz), math.atan2(dx, dz)


def launching(m):
    """long op40 of a grenade: (object, spot of the hand, direction) or None"""
    k = m.find(b"SkillScriptDeployInfo")
    if k < 0:
        return None
    t = m[k:].decode("latin1")
    g = re.search(r", Transform = \{ ([^}]*)\}", t)
    o = re.search(r"WeaponItemTypeUID = #([0-9A-F]{32})", t)
    d = re.search(r"TrajectoryDirectionOnEnd = (\S+) (\S+) ([^\s,]+)", t)
    if not g or not o or not d or o[1] not in GRENADE:
        return None
    return o[1], [float(l.split()[3]) for l in g[1].split(",")[:3]], [float(x) for x in d.groups()]


def impact(m):
    """op385: where the projectile of an ability hits. Kind, owner, execution (inline UID), node, switch and matrix of the impact; after the matrices, the object. Returns (object, spot)"""
    p = 3
    for _ in range(5):
        _, p = rd_varint(m, p)
    p += 1
    if len(m) < p + 168:
        return None
    lo, q = rd_varint(m, p + 164)
    hi, _ = rd_varint(m, q)
    return f"{hi:016X}{lo:016X}", struct.unpack_from("<3f", m, p + 48)


def ammo_of(i, n):
    """op17, property 22: n in the magazine of instance i of the table (grenade ready or spent)"""
    return b"\2\2" + varint(1 << 22) + b"\1" + varint(i) + zz(0) + b"\1" + varint(i) + zz(n) + b"\0"


WEAPON_DROPS = "1D1DB086611309B6000323CACACCBA1B"  # player_weapon_dropped_trajectory
GRENADE_COOLDOWN = float(os.environ.get("FR_GRENADE_COOLDOWN", "20"))  # own value: seconds until the next one

STATE = int(os.environ.get("FR_STATE", "11"))  # state the match starts with: 8 = choose faction and loadout, 11 = in game


def stage(n, *t):
    """op272: state of the match (u32) and three u64 times"""
    return zz(n) + b"".join(map(zz, t or (0, 0, 0))) + b"\0"


def start_msgs(mode="domination", arena="times", team=0):
    """Messages built by gamefiles/messages.py: 26 (UID table), 147 (load map)
    and, after op99: 438 (world ready), 152 (environment), 151 (time of day)"""
    L = tables.entry_messages()
    e = {"faction": 2, "loadout": 0} | attachments.selection()
    q = dict(L)
    q[26], q[147] = equipment.entry(q[26], q[147], e, team)
    L = [(o, q[o]) for o, _ in L]
    return [
        (
            o,
            stage(STATE) if o == 272 else modes.change_table(b, mode, arena) if o == 26 else modes.icon(mode, b) if o == 267 else b,
            f"match state {STATE}" if o == 272 else f"entry op{o}",
        )
        for o, b in L
    ]


class Repeater:
    """the connection of the game, giving back what was already read"""

    def __init__(self, conn, before):
        self.c, self.before = conn, before
        self.settimeout, self.sendall = conn.settimeout, conn.sendall

    def recv(self, n):
        if self.before:
            b, self.before = self.before, b""
            return b
        return self.c.recv(n)


def greeting(conn, t=20):
    """reads the first message of the game -> (connection, ticket). It brings the tokens given by the login of its own computer (service_server_list.py)"""
    d, raw_block, b, ended = Decoder(), b"", b"", time.time() + t
    conn.settimeout(1)
    while time.time() < ended and len(raw_block) < 65536:
        try:
            x = conn.recv(65536)
        except TimeoutError:
            continue
        except OSError:
            break
        if not x:
            break
        raw_block += x
        try:
            b += d.feed(x)
            n, q = rd_varint(b, 0)
        except IndexError:
            continue
        except Exception:
            break
        if len(b) >= q + (n >> 1):
            m = re.search(rb"local-server-token-([0-9a-f]{14})", b)
            return Repeater(conn, raw_block), bridge.sheet(m[1].decode()) if m else None
    return Repeater(conn, raw_block), None


def serve(conn, log, ip="127.0.0.1"):
    """one match: conn = TLS connection of the game"""
    conn, f = greeting(conn)
    pu = bridge.wait_for(f or ip) or bridge.Bridge(ip=ip)
    if bridge.PASSWORD and not pu.conn:
        return "without helper: it did not give the password"
    if len(bridge.IN_MATCH) >= room.PLACES and pu.who not in bridge.IN_MATCH:
        pu.send_to(refused="full")
        return "server full"
    if not pu.conn:
        log("[GAME] without helper: the position of the player is unknown")
    profiles.use(pu.profiles)
    bridge.IN_MATCH[pu.who] = pu
    try:
        pu.ended = play_session(conn, log, pu)
        return pu.ended
    finally:
        profiles.use(None)
        pu.send_to(ended=str(getattr(pu, "ended", "error"))[:200])
        if bridge.IN_MATCH.get(pu.who) is pu:
            del bridge.IN_MATCH[pu.who]


def play_session(conn, log, pu):
    """one player: receives what comes from their game and sends it theirs. What is common (scores, zones, bots...) belongs to the room; touch it with its lock"""
    h = Human(title=pu.profiles.title)
    h.leaves = []
    h.pu, h.ip, h.arrives, h.outside = pu, pu.ip, time.time(), None
    S = room.enter(h, log, attachments.selection().get("faction", -1))
    try:
        return _session(conn, log, pu, h, S)
    finally:
        with S.k:
            S.leaves(h)


def _session(conn, log, pu, h, S):
    memory = pu.script
    names = [0]
    started = False
    alive = ready = False
    delay = 0
    tp = None
    dec, enc, buf, t0, joined = Decoder(), Encoder(), b"", time.time(), False
    seen_uids = {}
    pending = []
    uses = 0
    uid_table = S.uid_table
    rv, pvp, scoreboard = S.rv, S.pvp, S.scoreboard
    h.send_out = lambda op, b: h.leaves.append((op, b))

    def dispatch():
        """sends whatever is in the queue, in order. Only from this thread"""
        with S.k:
            L, h.leaves = h.leaves, []
        if len(L) > room.MAX_QUEUE:
            raise OSError("too slow")
        if any(op in (32, 35) for op, _ in L) and len(NAMES) != names[0]:
            names[0] = len(NAMES)
            pu.send_to(names=dict(NAMES))  # before the game asks for them
        if L:
            conn.settimeout(10)
            conn.sendall(b"".join(enc.feed(msg(op, b)) for op, b in L))
            conn.settimeout(0.02)  # what comes from the others has to go out even if this game sends nothing

    def send(op, body, tag=None):
        """only for this player, except the UID table, which belongs to everybody"""
        if op == 26 and h.inside:
            return S.send(op, body, tag)
        h.send_out(op, body)
        tag and log(f"[GAME] -> {tag} {msg(op, body).hex()}")

    def place(uid):
        """puts a UID (as in op26) in the table and says where"""
        i = uid_table()
        send(26, b"\0\1" + uid, "op26 what the ability runs")
        return i

    shots = set()  # impacts already counted
    charge = h.ultra = Ultra(send, lambda: pending.insert(0, (0, ultra_script())), lambda: S.mode, lambda t: log(f"[GAME] {t}"))
    hand = [None]  # weapon in the hand
    reader = h.pos = pu
    phase = None
    gates = Doors(send, uid_table, S.arena, reader)
    store = Placement()  # hold them at the spawn while the floors load

    def spawn_point():
        """Where the player appears: at the original points of the map, or at FR_OUTPUT"""
        if OUTPUT:
            return OUTPUT
        x, y, z, g = S.zones.spawn_point(h.team)
        return x, y + 0.3, z, 13, math.radians(g)  # 13 = correct + teleport + force the heading

    def sustain():
        """if they have sunk, back to their spot, looking where they looked (the game always takes the heading of the op36)"""
        nonlocal tp
        p = h.pos()
        if not tp and store.look(p):
            log(f"[GAME] sinks at the spawn ({p[1]:.1f}, ground {spot[1]:.1f}): up, time {store.tries}, {time.time() - store.t0:.1f} s")
            tp = (*spot[:3], 5, h.yaw())

    def tick():
        """on entry the game loses the heading while it loads and stays looking at 0: it is given again unless the player has moved it"""
        nonlocal tp
        if not tp and store.active and store.near(h.pos()) and abs(h.yaw()) < 0.01 and len(spot) > 4 and abs(spot[4]) > 0.01:
            tp = spot

    def translate(arena=False):
        """new match (or new map): to the spawn"""
        nonlocal tp, spot, gates
        if arena:
            pu.send_to(layer=layer_of(S.arena))
            gates = Doors(send, uid_table, S.arena, reader)
        gates.close()
        tp = spot = spawn_point()
        store.places(spot)

    h.translate = translate
    spot = spawn_point()
    h.health = HEALTH
    player_order = [None]  # last order (op2) with a single simple order
    player_clock = [0]  # highest time seen or sent

    def order_health(v):
        if not player_order[0]:
            return None
        player_clock[0] += 1
        return heal(player_order[0], v, player_clock[0])

    death = [0]  # time at which the player returns (0 = not dead)
    fallen = [0]
    menus = equipment.Choice()
    waiting = []  # time of death, what was picked in the menus of the game and pending deliveries [(time, what to do)]
    extra_j = [0]
    player_faction = [-1]

    def put_extra(n):
        extra_j[0] = n
        send(17, extra_health(n), f"op17 extra health {n}")

    def faction():
        return attachments.selection().get("faction", -1)

    hurt = [0, 0]  # time of the last damage and next healing

    def damage(n):  # a rival hits you (or your own grenade)
        if not alive or death[0]:
            return
        n = ef.brake(n)
        hurt[0] = time.time()
        if extra_j[0]:
            q = min(extra_j[0], n)
            n -= q
            put_extra(extra_j[0] - q)
        if not n:
            return
        h.health = max(0, h.health - n)
        b = order_health(h.health)  # the health of the local player goes in its own confirmed order; op17 does not change it
        if b:
            send(3, b, f"op3 you are hit: health {h.health}")
        if not h.health:
            falls()
            return True

    def falls():  # the player has just died
        fallen[0] = time.time()
        death[0] = fallen[0] + (RESPAWNS + TERM if RESPAWNS else 1e9)
        h.health = 0
        pvp.falls(h.team)
        scoreboard.stage(h.u, DEAD)
        h.double.dies()
        if ready:
            memory("respawn_button", 0)
            enqueue(fallen[0] + 1.2, renew)  # the game first drops the weapon you had

    def healing(n):
        if not alive or death[0] or h.health >= HEALTH:
            return
        h.health = min(HEALTH, h.health + n)
        b = order_health(h.health)
        if b:
            send(3, b, f"op3 you heal: health {h.health}")

    h.lives = lambda: alive and not death[0]
    h.yaw = lambda: pu.look
    h.wound = damage
    h.healing = healing
    h.extra = lambda n: extra_j[0] < n and put_extra(n)
    h.announcer, h.medals = Announcer(send), Medals(send, uid_table)
    with S.k:
        ef = h.ef = S.effects(h, h)
        h.hidden = ef.hidden

    def blow(u, d, what, weapon=None):
        device = ef.touches(u, d, S.ap)
        device == 2 and charge.add("SkillDestroyed")
        if not device:
            rv.yours(u, d, weapon, what == "head", who=h)

    player_weapon = [None, 0, None, []]  # the one picked up from the ground; time and message of its ammo; its attachments

    def carries(weapon):
        """attachments of the player's weapon: those of the picked up one or those of the loadout"""
        if weapon and weapon == player_weapon[0]:
            return player_weapon[3]
        try:
            return attachments.fitted(weapon, attachments.selection().get("loadout"))
        except IndexError:
            return []

    def pick_up():
        """swaps the primary weapon for the one at the feet; the one you had stays on the ground"""
        u = ef.pick_up()
        p = h.pos()
        if not u:
            return
        u, P = u
        old_one = player_weapon[0]
        if not old_one:
            try:
                old_one = attachments.weapons_of(attachments.selection()["loadout"])[0]
            except (KeyError, IndexError):
                old_one = weapons.M4
        pv = carries(old_one)
        i = uid_table()
        n = [0]

        def instance():
            n[0] += 1
            return f"{PERSONAL:016X}{(int(time.time() * 1000) % 0x7fffffff << 16) + 0x300000000 + i + n[0]:016X}"

        a, b = mounted_weapon(AGENT, i, u, P, instance)
        send(26, a, "op26 weapon picked up")
        send(153, b, f"op153 you pick up {weapons.title(u)} with {len(P)} attachments")
        player_weapon[:] = [u, time.time() + 1.6, op437(AGENT, i + 1, attachments.clip(u, P), 3 * attachments.clip(u, P)), P]
        if p:
            ef.drop(old_one, p, pv)

    def enqueue(t, f):
        waiting[:] = sorted([x for x in waiting if x[1] is not f] + [(t, f)], key=lambda x: x[0])

    given = [None, 0]  # last delivery (to know what the launcher changed) and when it was checked
    spawned = [0]

    def instance():
        spawned[0] += 1
        return f"{PERSONAL:016X}{(int(time.time() * 1000) % 0x7fffffff << 16) + 0x500000000 + (spawned[0] & 0xffff):016X}"

    def carry_to(what, *a):
        def f():
            k = equipment.Kit(AGENT, uid_table(), instance)
            i = what(k, *a)
            send(26, k.op26(), "op26 team")
            for b in k.L:
                send(153, b, "op153 team")
            return i

        return f

    def give_weapon(e, u, slot_index):
        P = attachments.fitted(u, e["loadout"], e)
        i = carry_to(lambda k: k.weapon(u, slot_index, P))()
        waiting.append((time.time() + AMMO, lambda: send(437, op437(AGENT, i, attachments.clip(u, P), attachments.reserve(u, P)), "op437 ammo")))
        waiting.sort(key=lambda x: x[0])

    def dress():
        """skins and outfit changed in the launcher during the match: applied at once. The rest waits until you die"""
        given[1] = time.time() + 1
        a, e = given[0], attachments.selection()
        if not a or a == e or death[0] or waiting:
            return
        n = a | {k: e.get(k) or {} for k in ("skins", "outfits")}
        if equipment.clothes(n) != equipment.clothes(a):
            waiting.append((time.time(), carry_to(lambda k: k.place(equipment.clothes(n), 0, 0, 2))))
            log("[GAME] new outfit")
        try:
            L = list(zip(attachments.weapons_of(n["loadout"]), (0, 2)))
        except IndexError:
            L = []
        for u, slot_index in L:
            if cosmetics.skin(n, u) != cosmetics.skin(a, u) and not (player_weapon[0] and not slot_index):
                waiting.append((time.time() + slot_index / 2, lambda u=u, slot_index=slot_index: give_weapon(n, u, slot_index)))
                log(f"[GAME] new skin on {weapons.title(u)}")
        waiting.sort(key=lambda x: x[0])
        given[0] = json.loads(json.dumps(n))

    def deliver(before, e, everything=False):
        """The chosen equipment, over the network: secondary and primary with their ammo and, if they change, abilities, grenade, faction and outfit"""
        fac = everything or any(before.get(k) != e.get(k) for k in ("faction", "character"))
        ability_id = fac or before.get("ability") != e.get("ability")
        if fac:
            memory("faction", e["faction"], min(e.get("ability", 0), 1))
            player_faction[0] = e["faction"]
        given[0] = json.loads(json.dumps(e))
        weapon = lambda u, slot_index: give_weapon(e, u, slot_index)

        def rest():
            nonlocal grenade
            g = carry_to(equipment.abilities, e)()
            pending.clear()
            charge.delivered(bool(fac))
            if g:
                grenade = [g, 0]
                send(17, ammo_of(g, 1), "op17 grenade ready")

        t = time.time()
        u, sec = attachments.weapons_of(e["loadout"])
        player_weapon[:] = [None, 0, None, []]
        waiting[:] = [x for x in waiting if x[1] is tick] + [
            (t, lambda: weapon(sec, 2)),
            (t + AMMO + 0.1, lambda: weapon(u, 0)),
            (t + 0.5, lambda: memory("respawn_button", 0)),
        ]
        if ability_id or before.get("loadout") != e["loadout"]:
            waiting.append((t + 2 * AMMO + 0.3, rest))
        elif grenade[0]:
            grenade[1] = 0
            send(17, ammo_of(grenade[0], 1), "op17 grenade restocked")
        if fac and equipment.clothes(e):
            waiting.append((t + 0.05, carry_to(lambda k: k.place(equipment.clothes(e), 0, 0, 2))))
        waiting.sort(key=lambda x: x[0])
        log(f"[GAME] equipment: {e}" + (" with faction" if fac else " with abilities" if ability_id else ""))

    def back():
        """respawns with what was picked in the menus while dead"""
        nonlocal spot, alive, delay
        death[0] = 0
        spot = spawn_point()
        send(155, respawn(spot), "op155 respawn")
        alive = False
        hand[0] = None
        h.double.take_off()
        delay = 1
        if menus.fresh or menus.edited or given[0] and given[0] != attachments.selection():
            renew()

    def swap(e):
        """to the other team: appears again at its spawn"""
        h.team = scoreboard.J[h.u]["team"] = e
        scoreboard.send_to(h.u)
        S.share_out()
        back()
        memory("team", e)
        log(f"[ROOM] {h.title} moves to team {e}")

    h.swap = swap

    def renew():
        """the equipment is restocked while you are dead (on falling and with every pick of the menu): you respawn with it in hand"""
        if ready:
            ed = menus.edited
            menus.edited = False
            before, e = menus.apply()
            before = given[0] or before
            deliver(before | {"loadout": None} if ed else before, e)

    def show_own():
        """the sheets of the own loadouts and which one is equipped, for the C menu"""
        for n, e in enumerate(loadouts.fetch()):
            U, f = loadouts.sheet(e, uid_table())
            send(26, op26(U), "op26 own loadout")
            send(190, loadouts.message(loadouts.SHEET, n=n, own=True, sheet=f), f"op190 own loadout {n}")
        n = attachments.selection().get("loadout", 0)
        if n >= loadouts.BASE:
            send(26, op26([loadouts.uid(n - loadouts.BASE)]), "op26 team")
            send(190, loadouts.message(loadouts.MARK, uid_table() - 1, own=True), "op190 equipped")

    banner = [None]
    grenade = [0, 0]  # index of the instance in the table and time to restock it
    conn.settimeout(0.02)

    def turn():
        """what is due even if the game sends nothing"""
        nonlocal phase, uses
        if waiting and time.time() >= waiting[0][0] and not room.reserved():
            waiting.pop(0)[1]()
        if alive:
            if not room.reserved():
                ef.turn()
            n = weapons.title(ef.near[2]) if ef.near else None
            if n != banner[0]:  # time left until F works
                banner[0] = n
                pu.send_to(near=n or "")
            if player_weapon[1] and time.time() > player_weapon[1]:
                player_weapon[1] = 0
                send(437, player_weapon[2], "op437 ammo of the weapon picked up")
            if REGENERATES and h.health < HEALTH and time.time() - hurt[0] > REGENERATES and time.time() >= hurt[1]:
                hurt[1] = time.time() + 0.2
                healing(5)
            if REGENERATES and h.health >= HEALTH and extra_j[0] < REINFORCE and player_faction[0] == REINFORCED and time.time() - hurt[0] > REGENERATES + 2:
                put_extra(REINFORCE)
            if pvp.stage != phase:
                phase = pvp.stage
                for x in (0.5, 3):
                    waiting.append((time.time() + x, lambda: memory("respawn_button", 0)))  # the game puts it back when the phase changes
                waiting.sort(key=lambda x: x[0])
            if phase == IN_GAME:
                gates.open_it()
            if time.time() > given[1]:
                dress()
        if started and pu.orders:
            for l in [pu.orders.popleft() for _ in range(len(pu.orders))]:
                handle(l)
        if grenade[1] and time.time() > grenade[1]:
            grenade[1] = 0
            send(17, ammo_of(grenade[0], 1), "op17 grenade restocked")
        if alive and store.active:
            sustain()
        if pending and time.time() >= pending[0][0] and not pu.orders:
            r = cooldown(pending.pop(0)[1], uid_table(), uses)
            uses += 1
            if r:
                send(26, r[0], "op26 cooldown")
                send(153, r[1], "op153 recharge ability")
        if death[0] and time.time() >= death[0]:
            back()  # to its spawn; the op3 of receive() gives the health once its orders carry the new position
        own = tables.abilities().get(str(player_faction[0]))
        charge.turn(h.lives() and pvp.stage == IN_GAME, S.zones.Z, h.pos(), h.team, bool(own) and hand[0] == own["ultra"]["object"])

    def handle(l):
        """one order (admin window, companion, tests)"""
        nonlocal tp, spot, grenade
        a = l.split()
        if not a:
            return
        if a[0] == "tp":
            store.drop()
            tp = tuple(map(float, a[1:6]))  # tp x y z [flags, 5 by default; 13 forces the heading] [heading in radians]
        elif a[0] == "health":
            if player_order[0] and alive:
                h.health = v = int(a[1])
                send(3, order_health(v), f"op3 health of the player {v}")
                death[0] or v or falls()
        elif a[0] == "match_state":
            pvp.begins()  # start from zero
        elif a[0] == "script":  # script NAME [OBJECT] [rivals]: tests with the scripts of the game (data/scripts.json)
            p = h.pos()
            o = next((x for x in a if len(x) == 32 and x.isalnum() and x.isupper()), None)
            if a[-1] == "rivals":
                [ef.paint(a[1], b.pos, b.i, o) for b in ef.enemies(p or (0, 0, 0), 1e6)]
            elif p:
                g = h.yaw()
                ef.paint(a[1], (p[0] + 7 * math.sin(g), p[1], p[2] + 7 * math.cos(g)), None, o)
        elif a[0] == "limit":
            pvp.limit = int(a[1])
            S.send(277, zz(pvp.limit), f"op277 limit {pvp.limit}")  # points to win
        elif a[0] == "begin":
            tp = spot = spawn_point()
            store.places(spot)
        elif a[0] == "pick_up":
            pick_up()
        elif a[0] == "equip":  # all the equipment of choice.json, now
            if alive:
                menus.fresh.clear()
                deliver({}, menus.apply()[1], True)
        elif a[0] == "dead":  # test: stay dead N seconds
            if death[0]:
                death[0] = time.time() + float(a[1])
        elif a[0] == "killer":  # test: you kill the nearest rival
            b = next(iter(ef.enemies(h.pos(), 999)), None) if h.pos() else None
            b and rv.yours(b.u, 500, who=h)
        elif a[0] == "drop":
            h.pos() and ef.drop(a[1], h.pos(), attachments.official(a[1]))  # drop UID: a weapon at your feet
        elif a[0] == "grenade":
            grenade = [int(a[1]), 0]
            send(17, ammo_of(grenade[0], 1), "op17 grenade ready")  # just delivered
        elif a[0] == "mode":  # mode MODE MAP
            if len(a) != 3 or not modes.fits(a[1], a[2]):
                log(f"[GAME] unknown mode: {l}")
                return
            S.change(a[1], a[2])
        elif a[0] == "zone":
            S.zones.new_one(tuple(map(float, a[1:4])))  # zone X Y Z: new capture point
        elif a[0] == "zones":
            S.zones.outside()  # remove the zones
        elif a[0] == "kill":
            pvp.point(int(a[1]))  # kill TEAM: one point for that team
        elif a[0] == "ultra":
            charge.points = float(a[1])  # ultra POINTS: goes on from there
        elif a[0].isdigit():  # loose message: only to this game
            b = bytes.fromhex(a[1] if len(a) > 1 else "")
            send(int(a[0]), b, f"op{a[0]} INJECTED")
            if a[0] == "26":
                try:
                    os.remove(room.RESERVE)
                except OSError:
                    pass
            pvp.manual(int(a[0]), b)
        else:
            log(f"[GAME] unknown order: {l}")

    def receive(m):
        """one message of the game"""
        nonlocal joined, started, alive, ready, delay, tp
        if m and m[0] == 0 and not joined:  # only the request to enter; later op0 is match traffic
            joined = True
            send(2, CONNECTION_ID + b"\0", "op2 connection accepted")
        elif m and m[0] == 0 and not started:  # second op0: the game already listens to match messages
            started = True
            pu.orders.clear()
            pu.send_to(begins=1)  # leftover orders: they would cut the connection (DELTA-04)
            for o, b, t in start_msgs(S.mode, S.arena, h.team):
                if o == 147:
                    b = b[:144] + I_AM + b[144 + 38 :]  # your account identity (entry_messages.json carries a 36-letter one)
                if o == 26 and not S.n:
                    S.n = rd_varint(b, 1)[0]
                    S.note_count()  # the table of the entry: equally long for everybody
                if o in (26, 147):
                    send(o, b, f"op{o} {t}")
        elif started and m and m[0] == 2:  # movement orders: without confirmation the game stops at 300
            hand[0] = room.read_weapon(m) or hand[0]
            for u, zone in impacts(m, shots, rv.targets(h.team) | ef.targets(S.ap, h.team)):
                head_bytes = HEAD in zone
                con = weapon_of_shot(m)
                q = reader() if reader else None
                p = next((b.pos for b in rv.L if b.u == u), None) or next((b.pos() for b in S.H if b.u == u), None)
                blow(u, attachments.damage(con, carries(con), math.dist(p, q) if p and q else 0, head_bytes), "head" if head_bytes else "body", con)
            t = menus.faction(m)
            if t:
                log(f"[GAME] menu: {t}")
            if t and death[0]:
                enqueue(max(time.time(), fallen[0] + 1.2), renew)
            if heal(m):
                player_order[0] = m
                player_clock[0] = max(player_clock[0], clock(m))
            h.inside and h.double.move_it(m, carries)
            a = move_ack(m, tp)
            if a:
                send(36, a, f"op36 TP {tp}" if tp else "op36 ack")
                tp = None
            if not alive:
                delay += 1
            h3 = order_health(HEALTH) if heal(m) and not alive and delay > 30 else None  # with the new position already in the orders
            if h3:
                alive = True
                tp = spot
                store.places(spot)
                send(3, h3, f"op3 health {HEALTH}")
                pu.send_to(inside=1)
                send(17, toughness(), "op17 sprint stamina 200")
                h.health = HEALTH
                player_weapon[:] = [None, 0, None, []]
                player_faction[0] = faction()
                put_extra(REINFORCE if player_faction[0] == REINFORCED else 0)
                S.appears(h, spot, spot[4] if len(spot) > 4 else 0, attachments.selection())
                scoreboard.stage(h.u, ALIVE)
                if not ready:
                    show_own()
                    i = uid_table()
                    send(26, op26([SIDE]), "op26 side")
                    send(17, side(i), "op17 side")
                    waiting.extend((time.time() + x, tick) for x in (1, 2.5, 5, 8, 11))
                    waiting.sort(key=lambda x: x[0])
                    ready = True
                    os.environ.get("FR_PREPARE", "1") == "1" and pu.send_to(prepare=spot[:3], layer=layer_of(S.arena))
        elif started and m[0] == 40 and os.environ.get("FR_CONFIRM", "1") == "1":  # ability: confirm it
            k = confirm_ability(m, uid_table(), seen_uids)
            col = placing(m)
            if k and ef:  # index of the execution, to be able to end it (op37)
                q = 0
                for _ in range(4):
                    x, q = rd_varint(k[1], q)
                ef.latest = (AGENT, x)
            p = 1
            U = []
            for _ in range(3):
                lo, p = rd_varint(m, p)
                hi, p = rd_varint(m, p)
                U.append(f"{hi:016X}{lo:016X}")
            falling = U[1] == WEAPON_DROPS and re.search(rb"WeaponItemTypeUID = #([0-9A-F]{32})", m)  # on death the game asks to drop the weapon
            if falling and h.pos():
                ef.drop(falling[1].decode(), h.pos(), carries(falling[1].decode()))
                col = None
            shot = launching(m)
            if shot:
                ef.launch(*shot)
                grenade[1] = time.time() + GRENADE_COOLDOWN
                send(17, ammo_of(grenade[0], 0), "op17 grenade spent")
                col = None
            if col and col[0] == M79:
                ef.shoot([col[1][0], col[1][1] + EYES, col[1][2]])
                col = None
            what = (
                "grenade"
                if shot
                else next((q for q in (ef.use(d, col and col[0], col and col[1:]) for d in dict.fromkeys(U[1:])) if q), None) if (col or k) else None
            )  # second and third: definition and its parent
            log(f"[GAME] ability {U[1]} {U[2] if U[2] != U[1] else ''}: {what or 'no known effect'}")
            if col and not what:
                log(f"[GAME] deployable object without a known sheet: {col}")
            if not k and ultra_script() in [varint(int(d[16:], 16)) + varint(int(d[:16], 16)) for d in U[1:]]:
                charge.used()  # the Ultras that place something only send the long op40
            if k:
                if k[0]:
                    send(26, k[0], "op26 ability")
                send(40, k[1], "op40 confirms ability")
                if k[2] == ultra_script():
                    charge.used()
                    charge.runs(U[1], k[3], place)
                elif COOLDOWN:
                    pending.append((time.time() + COOLDOWN, k[2]))
                pending.sort()
        elif started and m[:2] == b"\x81\3" and ef:
            r = impact(m)
            if r:
                log(f"[GAME] impact of {r[0]} at {[round(x, 1) for x in r[1]]}")
                ef.impact(r[0], list(r[1]))
        elif started and m[:2] == b"\x9b\1":  # op155: the dead player asks to respawn (F)
            if alive and not death[0]:
                pvp.falls(h.team)
            if death[0] and time.time() < fallen[0] + RESPAWNS:
                death[0] = fallen[0] + RESPAWNS  # not yet: as soon as possible
            else:
                back()
        elif started and m[:2] == b"\xbe\1":  # op190: loadout picked in the menu of the game
            q = loadouts.read_request(m)
            if death[0] and RESPAWNS:
                death[0] = max(death[0], time.time() + 3 * TERM)  # in the menu: do not respawn halfway
            if q and q["kind"] in (loadouts.PUTS, loadouts.REMOVES):  # editing an own loadout: the menu waits for the confirmation
                R = loadouts.edit(q)
                log(f"[GAME] menu: edits {q['n']} cell {q['cell']}: {R}")
                for t, c, u in R or ():
                    send(26, op26([u]), "op26 object of the menu")
                    send(190, loadouts.message(t, n=q["n"], cell=c, i_object=uid_table() - 1, own=True), "op190 confirms")
                if R and q["n"] + loadouts.BASE == attachments.selection().get("loadout") and "loadout" not in menus.fresh:
                    menus.fresh["loadout"] = q["n"] + loadouts.BASE
                menus.edited = menus.edited or bool(R)
                if R and death[0]:
                    enqueue(max(time.time() + 1, fallen[0] + 1.2), renew)
                return
            t = menus.loadout(m)
            log(f"[GAME] menu: {t or 'default loadout'} {equipment.loadout(m)}")
            if t and death[0]:
                enqueue(max(time.time(), fallen[0] + 1.2), renew)
        elif m and m[0] == 99:  # the game has finished loading the map
            for o, b, t in start_msgs(S.mode, S.arena, h.team):
                if o not in (26, 147):
                    send(o, b, f"op{o} {t}")
            send(335, modes.op335(S.arena), f"op335 ledges to climb on {S.arena}")

    while True:
        try:
            with S.k:
                turn()
            dispatch()
        except OSError as e:
            return f"{e!r} after {time.time()-t0:.1f}s"
        if h.outside:
            return h.outside  # kicked by the host
        try:
            d = conn.recv(65536)
        except TimeoutError:
            continue
        except Exception as e:
            return f"{e!r} after {time.time()-t0:.1f}s"
        if not d:
            return f"EOF after {time.time()-t0:.1f}s"
        try:
            buf += dec.feed(d)
        except Exception as e:
            log(f"[GAME] <- UNREADABLE {len(d)}B {d.hex()} ({e!r})")
            continue
        while buf:
            try:
                n, q = rd_varint(buf, 0)
            except IndexError:
                break
            if len(buf) < q + (n >> 1):
                break
            m, buf = buf[q : q + (n >> 1)], buf[q + (n >> 1) :]
            log(f"[GAME] <- op={rd_varint(m, 0)[0] if m else None} flag={n & 1} {len(m)}B {m.hex()} | " + "".join(chr(c) if 32 <= c < 127 else "." for c in m))
            with S.k:
                receive(m)
