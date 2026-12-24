"""Bots driven by the server, rivals and teammates: other PLAYERS (op32) with clothes and weapon that go to the zones, fight for them and against each other and you.
Messages built by hand and checked byte by byte with the emulator (tests/test_bots.py):
  op32 = create player (op27 is only for non-players: with kind 1 it freezes the game)
  op153 category 2 = clothes (player_gear_*), category 0 = weapon in hand
  op3  = full state order (20/s): position, heading, health, walking
They move on the original meshes of the game (navigation.py): they respect walls and only see what is ahead in a clear straight line. They use the ability of their faction (ABLE; effects.py does the effect).
"""

import math
import os
import queue
import random
import struct
import threading
import time

from server import attachments, tables, weapons
from server.announcer import ASSIST, CAPTURED, DEFENDS, DEFENSIVE, KILL, OFFENSIVE, SAVIOUR, STREAK
from server.capture import NOBODY, inside
from server.scoreboard import DEAD, bot_account

FAC = tables.load("factions")
ANNOUNCER = "D45163A662BA18210002E450E3658540"
# characters of each faction in the order of the catalogue: name shown by the game and basic outfit
CHARACTERS = {int(f): [c for c in d["characters"] if c["outfit"]] for f, d in FAC.items()}
CLOTHING = {f: [c["outfit"] for c in L] for f, L in CHARACTERS.items() if L}
NAMES = {f: [tables.text(c["title"]) for c in L] for f, L in CHARACTERS.items() if L}
ABLE = {
    0: ("molotov", "incendiary"),
    1: ("spider",),
    2: ("landmine", "drone"),
    4: ("intel",),
    5: ("turret",),
    7: ("biovida", "remedy"),
    8: ("barrier",),
    9: ("smoke",),
    11: ("wire", "defence"),
}  # effects.py
USED_BY = os.environ.get("FR_BOT_ABILITIES", "1") == "1"
ABILITY_DELAY = (30, 50)  # seconds between two uses
OF_BOTS = [f for f in CLOTHING if f < 12]  # number 15 was left half done in the game
SELF = "5844454649414E540000000000000001"  # the player's character
CLOTHES = os.environ.get("FR_RIVAL_CLOTHES")  # UID of one outfit; without it, a random one of its faction
LEVEL = min(3, max(1, int(os.environ.get("FR_RIVAL", "2") or 2)))  # 1 easy, 2 normal, 3 hard
WEAPON = os.environ.get("FR_RIVAL_WEAPON")  # UID of one weapon for all; without it, one of weapons.BOTS
SPEED = float(os.environ.get("FR_RIVAL_SPEED", (3.8, 4.5, 5.5)[LEVEL - 1]))  # m/s walking (the player runs at ~6.5)
REACH = float(os.environ.get("FR_RIVAL_RANGE", "25"))  # metres at which they see you and stop to shoot
FIRE_RATE = float(os.environ.get("FR_RIVAL_FIRE_RATE", (0.8, 0.6, 0.4)[LEVEL - 1]))  # seconds between shots
AIM = float(os.environ.get("FR_RIVAL_AIM", (0.2, 0.35, 0.55)[LEVEL - 1]))  # chance of hitting each shot
DAMAGE = int(os.environ.get("FR_RIVAL_DAMAGE", "12"))  # average damage every FIRE_RATE: the weapon that hits harder shoots slower
RETURNS = float(os.environ.get("FR_RIVAL_RETURNS", "5"))  # seconds until respawn after dying
REACTION = float(os.environ.get("FR_RIVAL_REACTION", (1.2, 0.7, 0.4)[LEVEL - 1]))  # seconds from seeing you to the first shot
IN_GAME = 11


def difficulty(n):
    """change it during the match (admin.py)"""
    global LEVEL, SPEED, FIRE_RATE, AIM, REACTION
    LEVEL = n
    SPEED, FIRE_RATE, AIM, REACTION = ((3.8, 0.8, 0.2, 1.2), (4.5, 0.6, 0.35, 0.7), (5.5, 0.4, 0.55, 0.4))[n - 1]


def varint(v):
    o = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            o.append(b | 0x80)
        else:
            o.append(b)
            return bytes(o)


def zz(v):
    return varint(v << 1 if v >= 0 else (-v << 1) - 1)


def uid_bytes(u):
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16))


def op26(uids):
    return b"\0" + varint(len(uids)) + b"".join(map(uid_bytes, uids))


def op32(pos, yaw, i_agent, agent_no, health, team, faction, i_ability, i_character, i_loc, ident=b"\0\0", title=""):
    """create player. Indices = positions in the UID table"""
    n = title.encode()[:40]
    n = (
        (varint(i_agent) if n else b"\0") + varint(len(n)) + n + b"\0"
    )  # +0x30 and +0x148, with identifier (+0x20, +0x138): without it 0x627bb0 does not copy the text. The one shown on the scoreboard and death screen (agent+0x460)
    return (
        struct.pack("<4f", *pos, yaw)
        + n * 2
        + b"\2"
        + b"\0" * 36
        + varint(i_agent)
        + varint(agent_no)
        + b"\1\0\2"
        + zz(health)
        + b"\0" * 17
        + b"\3"
        + b"\0" * 17
        + ident
        + b"\0" * 16
        + b"\xff"
        + zz(team)
        + zz(faction)
        + varint(i_ability)
        + varint(i_character)
        + varint(i_loc)
        + b"\0" * 6
        + b"\2"
        + b"\0" * 17
    )


def op153(i_who, i_inst, i_def, category):
    """give an object to a character (operation 0: into the hand if it is a weapon)"""
    return b"\0" + varint(i_who) + varint(i_inst) + varint(i_def) + bytes.fromhex("0000000001000100002200") + zz(category) + bytes.fromhex("000000000000ff")


def op153_own(i_who, i_inst, i_def, slot_no=0, acc=()):
    """weapon into the hand. acc = [(index of the instance, index of the model, slot)].
    One-bit fields go in eights: every fourth attachment opens one more byte"""
    return (
        b"\0"
        + varint(i_who)
        + varint(i_inst)
        + varint(i_def)
        + bytes.fromhex("00000000010001000022")
        + zz(0)
        + zz(slot_no)
        + b"\0\0"
        + varint(len(acc))
        + b"".join(varint(a) + varint(b) + b"\0" * (11 if k % 4 == 3 else 10) + b"\2" + zz(h) + b"\0" for k, (a, b, h) in enumerate(acc))
        + b"\0\0\0\xff"
    )


def mounted_weapon(i_who, i, weapon, P, instance):
    """(op26, op153) of a weapon with its attachments P = [(attachment, slot)]. i = size of the UID table; instance_() gives new UIDs"""
    return (
        op26([weapon, instance()] + [u for m, _ in P for u in (m, instance())]),
        op153_own(i_who, i + 1, i, 0, [(i + 3 + 2 * k, i + 2 + 2 * k, h) for k, (_, h) in enumerate(P)]),
    )


def op437(i_who, i_inst, clip, reserve):
    """ammo of the weapon in hand (event 7, Correction)"""
    return varint(i_who) + varint(i_inst) + bytes.fromhex("0000010e01") + zz(clip) + zz(reserve) + b"\0\0\0"


MATERIAL = "84B8EF744FFE8DAC000000048239FD54"  # surface of the impact (seen in real shots of the player)


def shot(i_yo, i_inst, i_def, i_mat, k, origin, destination):
    """action 12 of an order (shot): shooter, weapon, counter k, origin of the bullet and point of impact. Copied from a real shot; the rest is fixed"""
    return (
        b"\x0c"
        + varint(0x40 + k)
        + varint(i_yo)
        + varint(i_inst)
        + varint(i_def)
        + b"\0\1\x0a"
        + bytes([k & 255])
        + b"\x36\1\x81\x32"
        + struct.pack("<3f", *origin)
        + b"\x9a\x03"
        + struct.pack("<3f", *destination)
        + b"\2\0"
        + varint(i_mat)
        + bytes.fromhex("03bce301f909f0d90100feff0300020002100000")
    )


def heading_bytes(degrees, walks):
    """input and heading of op3: movement (a tenth of the range when walking), aim direction and heading as 1/65536 of a turn"""
    a = math.radians(degrees)
    turn = struct.pack("<H", round(degrees * 65536 / 360) & 0xFFFF) + b"\0\xd7\4"
    if not walks:
        return bytes(4) + turn
    return b"".join(zz(round(f(a) * k)) for k in (3276.7, 32767) for f in (math.sin, math.cos)) + turn


def op3(i, n, ms, pos, heading, walks, health, actions=()):
    """full state order for agent i. heading in radians (0 = +z, pi/2 = +x)"""
    g = round(math.degrees(heading)) % 360
    return (
        varint(i)
        + b"\x6a\x01\xff"
        + varint(2 * n + 1)
        + b"\0"
        + zz(ms)
        + heading_bytes(g, walks)
        + struct.pack("<3f", *pos)
        + b"\0" * 12
        + zz(max(0, health))
        + bytes([2 if walks else 0])
        + b"\x7f"
        + bytes([len(actions)])
        + b"".join(actions)
        + bytes([0x81 if n else 0x80])
    )
    # last byte: 7 bits = how many orders back it depends on, high bit = confirmed. The queue (controller+0x6f0) only starts with order 0
    # without dependency; then each one depends on the previous. Otherwise they pile up unused and at ~1000 the game hangs up (DELTA-42)


def agent_health(i, v):
    return varint(i) + b"\2\x10\2" + zz(v) + zz(v)


class Human:
    """a real player, as bots, abilities and the others see them. wound(n) = takes health from them, returns True if they die"""

    def __init__(self, u=SELF, i=2, team=0, title="Player", pos=None, lives=None, wound=None, yaw=None, healing=None, extra=None):
        self.u, self.i, self.team, self.title = u, i, team, title
        self.pos, self.lives, self.wound = pos, lives, wound
        self.yaw = yaw or (lambda: 0)
        self.healing = healing or (lambda n: None)
        self.extra = extra or (lambda n: None)
        self.streak = 0
        self.guard = 0
        self.is_mine = (
            weapons.M4,
            False,
            None,
        )  # their kills in a row; next notice for defending; what the last hit was made with and whether it was in the head
        self.attacker = None
        self.touched = {}  # where whoever just hit them is; who hit them and when
        self.announcer = self.medals = self.ultra = None
        self.hidden = lambda bot: False
        self.health = 100


class Bot:
    """team 0 = yours, 1 = the rival. g = Bots (the group)"""

    def __init__(self, g, team, faction, order=0):
        self.g, self.team, self.fac, self.order_count = g, team, faction, order
        self.u = self.i = self.pos = None
        self.placed = False
        self.health = 0
        self.dead = 0
        self.stunned = 0
        self.n = -1
        self.heading = 0.0
        self.walks = False
        self.t0 = self.last = self.shot = self.think = 0
        self.clean()

    def arm_yourself(self):
        """a random weapon. The one that hits harder shoots slower, so that all kill equally fast"""
        self.weapon = WEAPON or random.choices(list(weapons.BOTS), weapons.BOTS.values())[0]
        f = weapons.sheet(self.weapon)
        self.attachments = attachments.official(self.weapon)
        self.damage = min(60, max(DAMAGE, round(weapons.damage(self.weapon) * weapons.pellets(self.weapon) * DAMAGE / 18)))
        self.rpm = FIRE_RATE * self.damage / DAMAGE
        self.ranges = REACH * {"Shotgun": 0.5, "SniperRifle": 1.6, "Rifle": 1.3, "SubMachinegun": 0.85}.get(f["group"], 1)

    def clean(self):
        self.route = []
        self.meta = None
        self.plan = 0
        self.seen = 0
        self.aim_at = None
        self.con = None
        self.bomb = time.time() + random.uniform(8, 35)
        self.hunt = self.patrol = self.step = self.zone = None
        self.burst = 4  # target = (key, position, blow); seen = since when they see it

    def alive(self):
        return self.placed and self.health > 0

    def spawn_point(self):
        x, y, w, g = self.g.zones.spawn_point(self.team, self.order_count + (not self.team))  # the first attack one is left free: it is usually yours
        nav = self.g.nav
        if nav and nav.ground([x, y, w])[0] in nav.traps:  # on top of an object: a person jumps off, a bot would stay there
            x, y, w = nav.nearest([x, y, w], lambda p: True) or (x, y, w)
        return [x, y + 0.1, w], math.radians(g)

    def create(self, pos=None, yaw=None):
        """on spawn and respawn. Keeps identity, faction and name: it is the same row of the scoreboard"""
        if pos is None:
            pos, yaw = self.spawn_point()
        self.take_off()
        g = self.g
        what = "teammate" if not self.team else "rival"
        fresh = self.u is None
        if fresh:
            self.arm_yourself()
        if fresh:
            self.who = self.fac if self.fac in CLOTHING else random.choice(OF_BOTS)
            used = [(b.who, b.clothes) for b in g.L if b.u]  # -1 = a random faction
            self.clothes = min(range(len(CLOTHING[self.who])), key=lambda r: (used.count((self.who, r)), random.random()))
            n = NAMES[self.who][self.clothes]  # the least repeated character
            k = used.count((self.who, self.clothes))
            self.title = n if not k else f"{n} {k + 1}"
            self.ability_id = random.choice(ABLE.get(self.who, (None,)))
            self.human_time = time.time() + random.uniform(8, 30)
            self.i = g.uid_table()
            self.u = "5844454649414E54%016X" % random.randrange(1 << 40, 1 << 48)
            self.account = bot_account(self.u, self.title)
            f = FAC[str(self.who)]
        i = self.i
        if fresh:
            g.send(26, op26([self.u, (f["skills"] or FAC["0"]["skills"])[0], f["characters"][0]["uid"], ANNOUNCER]), "op26 " + what)
        g.fresh(i)
        self.red = []
        place = lambda op, b, t: (self.red.append((op, b)), g.send(op, b, t))  # net = for whoever arrives later (room.py)
        place(
            32,
            op32(pos, yaw, i, random.randrange(1000, 30000), 100, self.team, self.who, i + 1, i + 2, i + 3, self.account, self.title),
            f"op32 {what} at {[round(v, 1) for v in pos]}",
        )
        self.placed = True
        self.health = 100
        self.touched = {}
        self.stunned = 0
        # without seeing, shooting or walking until that time (abilities)
        self.pos = list(pos)
        self.firm, self.air = None, False  # the last place where it stood on the ground; halfway up or down a jump
        self.heading = yaw
        self.n = -1
        self.t0 = time.time()
        self.clean()
        new_uid = lambda: "5844454649414E54%016X" % random.randrange(1 << 40, 1 << 48)
        j = g.uid_table()
        g.send(26, op26([CLOTHES or CLOTHING[self.who][self.clothes], new_uid()]), f"op26 clothes of {what}")
        place(153, op153(self.i, j + 1, j, 2), f"op153 clothes of {what}")
        j = g.uid_table()
        self.i_arma = (j + 1, j)
        a, b = mounted_weapon(self.i, j, self.weapon, self.attachments, new_uid)
        g.send(26, a, f"op26 weapon of {what}")
        place(153, b, f"op153 weapon of {what}")
        self.i_mat = g.uid_table()
        g.send(26, op26([MATERIAL]), "op26 material of the impact")
        self.k = 0
        if g.scoreboard:
            g.scoreboard.join_up(self.u, self.i, self.title, self.team, self.account)

    def take_off(self):
        if self.placed:
            self.g.send(79, b"\1" + varint(self.i), "op79 removes a bot")
        self.placed = False
        self.health = 0

    def blow(self, d, since=None, who=None):
        """they were hit from that point. Returns True if they die"""
        if not self.alive():
            return False
        if who is not None:
            self.touched[who] = time.time()
        self.health = max(0, self.health - d)
        self.g.send(17, agent_health(self.i, self.health), f"op17 bot {self.i} health {self.health}")
        if self.health:
            if since and not self.seen:
                self.hunt = (list(since), time.time() + 8)  # goes after whoever hit them
            return False
        self.dead = time.time()
        self.walks = False
        self.order()
        if self.g.scoreboard:
            self.g.scoreboard.stage(self.u, DEAD)
        if self.g.drop:
            self.g.drop(self.weapon, self.pos, self.attachments)
        return True

    def healing(self, n):
        self.health = min(100, self.health + n)
        self.g.send(17, agent_health(self.i, self.health), f"op17 heals the bot {self.i}: {self.health}")

    def goal(self):
        """where to go: where an enemy was last seen (or where the shot came from), a zone that is not theirs, or on patrol"""
        t = time.time()
        g = self.g
        if self.hunt and t < self.hunt[1] and math.dist(self.hunt[0], self.pos) > 2:
            return self.hunt[0]
        self.hunt = None
        Z = [z for z in g.zones.Z if not z.get("locked")]
        if not Z:
            return None
        F = [z for z in Z if z["owner"] != self.team]
        if F:  # the closest one, counting the teammates already on their way
            if not self.zone or not any(z is self.zone[0] for z in F):
                crowding = lambda z: sum(1 for b in g.L if b is not self and b.team == self.team and b.alive() and b.zone and b.zone[0] is z)
                z = min(F, key=lambda z: math.dist(z["pos"], self.pos) + 30 * crowding(z))
                self.zone = (z, self.spot(self.g.footing(z), 3.5))
            return self.zone[1]
        self.zone = None
        if not self.patrol or t > self.patrol[1]:
            self.patrol = (self.spot(self.g.footing(random.choice(Z)), 9), t + random.uniform(6, 14))
        return self.patrol[0]

    def spot(self, p, radius):
        """a walkable point near p reachable in a straight line from p, so that they do not pile up"""
        n = self.g.nav
        for _ in range(4):
            q = n and n.random_point(p, radius)
            if q and abs(q[1] - p[1]) < 1.5 and n.straight(p, q):
                return q
        return list(p)

    def order(self, point=None):
        """a state order; with a point, it also shoots there"""
        A = []
        if point:
            self.k += 1
            o = (self.pos[0] + math.sin(self.heading) * 0.6, self.pos[1] + 1.45, self.pos[2] + math.cos(self.heading) * 0.6)
            A = [shot(self.i, *self.i_arma, self.i_mat, self.k, o, point)]
        self.n += 1
        self.g.send(
            3,
            op3(self.i, self.n, int((time.time() - self.t0) * 1000), self.pos, self.heading, self.walks, self.health, A),
            f"op3 the bot shoots {self.i}" if A else None,
        )

    def sees(self, me):
        """sees it: near, ahead and in a straight line over walkable ground, or almost (a low obstacle is soon walked around)"""
        d = math.dist(me, self.pos)
        nav = self.g.nav
        if d > self.ranges or abs(me[1] - self.pos[1]) > 4:
            return False
        g = (math.atan2(me[0] - self.pos[0], me[2] - self.pos[2]) - self.heading + math.pi) % (2 * math.pi) - math.pi
        if not self.seen and d > 5 and abs(g) > math.radians(75) and not self.hunt:
            return False  # not from behind, unless already looking for it
        if d < 2.5 or not nav or nav.straight(self.pos, me):
            return True
        c = nav.route_to(self.pos, me, 1.1 * d + 2) if d < 12 else None
        return bool(c) and sum(map(math.dist, c, c[1:])) < 1.08 * d + 0.5

    def look(self, t):
        """four times per second: who they see. Stays with the same target while in sight"""
        E = sorted(self.g.enemies(self), key=lambda e: (not (self.aim_at and self.seen and e[0] == self.aim_at[0]), math.dist(e[1], self.pos)))
        if t < self.stunned:
            self.seen = 0
            return
        for e in E[:3]:
            if self.sees(e[1]) and not self.g.cover(self.pos, e[1]) and not self.g.hidden(self, e[0]):
                if not self.seen or e[0] != self.aim_at[0]:
                    self.seen = t
                self.aim_at = e
                self.hunt = (list(e[1]), t + 8)
                return
        self.seen = 0
        if self.hunt and not E:
            self.hunt = None

    def advance(self, dt, a=None):
        """a step towards the goal along the mesh, or in a straight line without one"""
        m = a or self.goal()
        t = time.time()
        nav = self.g.nav
        if m and (m != self.meta or not self.route and math.dist(m, self.pos) > 2 and t - self.plan > 3):
            self.meta, self.plan = m, t
            self.g.ask(self, m)  # until it arrives, it goes on with the route it had
        remains = SPEED * dt
        self.walks = False
        while self.route and remains > 1e-4:  # no > 0: the rest can end up as a tiny number and never finish
            q = self.route[0]
            dx, dy, dz = q[0] - self.pos[0], q[1] - self.pos[1], q[2] - self.pos[2]
            d = math.hypot(dx, dz)
            if d < (0.8 if len(self.route) == 1 else 0.3):
                self.route.pop(0)
                continue
            p = min(1, remains / d)
            self.pos = [self.pos[0] + dx * p, self.pos[1] + dy * p, self.pos[2] + dz * p]
            self.heading = math.atan2(dx, dz)
            self.walks = True
            remains -= d * p
        if self.walks and nav:  # feet on the ground: there can be a slope or stairs between two points
            i, q = nav.ground(self.pos, 0.6)
            self.air = i is None and bool(self.route)
            if i is not None:
                self.pos[1] = q[1]
                self.firm = list(self.pos)

    def ability(self, t):
        """uses the one of its faction when it helps"""
        g, q = self.g, self.ability_id
        d = math.dist(self.aim_at[1], self.pos) if self.seen else 0
        if q in ("molotov", "incendiary", "landmine", "drone", "spider", "turret"):
            going = self.seen and t - self.seen > 0.4 and 5 < d < 18
        elif q in ("biovida", "remedy"):
            going = any(b.team == self.team and b.alive() and b.health < 60 and math.dist(b.pos, self.pos) < 5 for b in g.L)
        elif q == "barrier":
            going = self.seen and d > 7 and self.health < 90
        elif q == "smoke":
            going = self.seen and d > 6 and self.health < 75
        else:
            going = not self.seen and any(inside(z, self.pos) for z in g.zones.Z)  # wire, defence and intelligence: inside a zone
        if not going:
            return
        self.human_time = t + random.uniform(*ABILITY_DELAY)
        self.shot = max(self.shot, t + 0.5)
        if self.seen:
            self.heading = math.atan2(self.aim_at[1][0] - self.pos[0], self.aim_at[1][2] - self.pos[2])
        g.used_ones = getattr(g, "used_ones", 0) + 1
        g.able(self, q, self.aim_at[1] if self.seen else None)

    def turn(self):
        t = time.time()
        if self.u is None:
            return
        if not self.health:
            if t - self.dead >= RETURNS:
                self.create()
            elif self.placed and t - self.dead >= RETURNS - 0.5:
                self.take_off()  # the body leaves first: it returns with the same identity
            return
        if t - self.last < 0.05:
            return
        dt = min(0.2, t - self.last)
        self.last = t
        if self.g.pvp and self.g.pvp.stage != IN_GAME:
            self.walks = False
            return self.order()  # doors close or match over
        if t < self.stunned:
            self.walks = False
            self.seen = 0
            return self.order()
        if t >= self.think:
            self.think = t + 0.25
            self.look(t)
            if USED_BY and self.ability_id and self.g.able and t >= self.human_time:
                self.ability(t)
        if self.air and self.route:
            self.advance(dt)  # it finishes the jump before anything else
        elif self.seen:  # strafes along a validated nav-mesh point while keeping aim on the target
            password, me, give = self.aim_at
            if self.step and t < self.step[1]:
                self.advance(dt, self.step[0])
            else:
                self.walks = False
            self.heading = math.atan2(me[0] - self.pos[0], me[2] - self.pos[2])
            if self.g.grenade and t > self.bomb and t - self.seen > 0.8 and 8 < math.dist(me, self.pos) < 20:
                self.bomb = t + random.uniform(25, 50)
                self.g.grenade(self, me)
                self.shot = t + 0.6  # with_ = weapon of the kill if it is not their own
            if t - self.seen > REACTION and t - self.shot >= self.rpm:
                self.shot = t
                grant = random.random() < AIM * max(0.3, 1 - math.dist(me, self.pos) / self.ranges)
                e = 0 if grant else random.choice((-0.6, 0.6))
                self.burst -= 1
                self.order((me[0] + math.cos(self.heading) * e, me[1] + (1.2 if grant else random.uniform(0.6, 2)), me[2] - math.sin(self.heading) * e))
                if grant:
                    give(self.damage, self)
                if self.burst <= 0:
                    self.burst = random.randint(3, 6)
                    q = self.g.nav and self.g.nav.random_point(self.pos, 6)
                    self.step = (q, t + random.uniform(0.7, 1.4)) if q and self.g.nav.straight(self.pos, q) and self.g.nav.straight(q, me) else None
                return
        else:
            self.advance(dt)
        self.order()


class Bots:
    """send(op, body, text or None); table() = size of the UID table; zones = Capture; where() = your position; you_live() = you are alive;
    damage(n) = takes n of your health (the server does it). Call turn() often."""

    grenade = drop = able = None  # Effects: a bot throws one at that point; the weapon of the dead falls to the ground

    def __init__(
        self,
        send,
        uid_table,
        zones,
        where,
        you_live,
        damage,
        pvp,
        nav,
        rivals=1,
        allies=0,
        rival_factor=-1,
        ally_factor=-1,
        thread=True,
        scoreboard=None,
        announcer=None,
        H=None,
    ):
        self.cover = lambda a, b: False  # effects.py changes it: something blocks the view
        self.H = [Human(pos=where, lives=you_live, wound=damage)] if H is None else H
        self.scoreboard = scoreboard  # H = the real players (the room passes its list)
        if announcer:
            self.H[0].announcer = announcer
        self.Q = queue.Queue() if thread else None  # long routes take tenths of a second: in their own thread
        if thread:
            threading.Thread(target=self.compute, daemon=True).start()
        self.send, self.uid_table, self.pvp = send, uid_table, pvp
        self.kind = {1: rival_factor, 0: ally_factor}
        self.L = [Bot(self, 1, rival_factor, i) for i in range(rivals)] + [Bot(self, 0, ally_factor, i) for i in range(allies)]
        self.waiting = []
        self.t = 0
        self.place(zones, nav)

    def place(self, zones, nav):
        self.zones, self.nav = zones, nav
        zones.on_taking = self.take
        zones.people = lambda e: [b.pos for b in self.L if b.team == e and b.alive()] + (
            [p for h in self.H if h.team == e and h.lives() for p in [h.pos()] if p] if self.room else []
        )

    def fresh(self, i):
        pass

    room = False  # with a room, capture.py counts the players through here; without it, through its where()
    medals = property(lambda s: s.H[0].medals, lambda s, v: setattr(s.H[0], "medals", v))  # the match of a single player
    announcer = property(lambda s: s.H[0].announcer)
    streak = property(lambda s: s.H[0].streak)
    attacker = property(lambda s: s.H[0].attacker)

    def human(self, u):
        return next((h for h in self.H if h.u == u), None)

    def hidden(self, bot, u):
        h = self.human(u)
        return bool(h) and h.hidden(bot)

    def adjust(self, n0, n1):
        """how many bots in each team: they leave their place to the players who come in and take it back when they go"""
        for e, n in ((0, n0), (1, n1)):
            L = [b for b in self.L if b.team == e]
            for b in L[max(0, n) :]:
                b.take_off()
                self.L.remove(b)
                self.waiting = [x for x in self.waiting if x is not b]
                if self.scoreboard and b.u:
                    self.scoreboard.outside(b.u)
            for k in range(len(L), n):
                b = Bot(self, e, self.kind[e], k)
                self.L.append(b)
                self.t and self.waiting.append(b)

    def create(self, delay=0):
        """all at their spawn, one by one so as not to flood the game. delay = seconds until the first"""
        for b in self.L:
            b.take_off()
        self.waiting = list(self.L)
        self.t = time.time() + delay
        for h in self.H:
            h.streak = 0
            h.touched = {}
            if h.announcer:
                h.announcer.zero()
            if h.medals:
                h.medals.zero()
            if h.ultra:
                h.ultra.zero()

    def footing(self, z):
        """a spot of the zone where one can stand: the middle of some is over an object"""
        if "footing" not in z:
            z["footing"] = z["pos"]
            if self.nav and self.nav.ground(z["pos"])[0] is None:
                z["footing"] = self.nav.nearest(z["pos"], lambda p: inside(z, p)) or z["pos"]
        return z["footing"]

    def ask(self, b, m):
        if not self.nav:
            b.route = [m]
        elif self.Q:
            self.Q.put((b, b.u, list(b.pos), m, self.nav))
        else:
            self.route(b, b.u, b.pos, m, self.nav)

    def route(self, b, u, pos, m, nav):
        if b.u != u or b.meta != m:
            return  # already going somewhere else
        c = nav.route_to(pos, m) or b.firm and nav.route_to(b.firm, m)  # stopped halfway up a jump, the closest ground can lead nowhere
        if not c and nav.ground(pos)[0] in nav.traps:  # on top of something without a way down in the mesh
            out = nav.nearest(pos, lambda p: True)
            c = out and [list(pos), out] + (nav.route_to(out, m) or [])[1:]
        if b.u == u and b.meta == m:
            while c and len(c) > 2 and nav.straight(b.pos, c[2], None, False):
                c.pop(1)  # it has kept walking meanwhile
            b.route = c[1:] if c else []

    def compute(self):
        while True:
            try:
                self.route(*self.Q.get())
            except Exception:
                pass  # a failed route is asked for again after 3 s

    def enemies(self, b):
        """[(key, position, blow(damage, who))]"""
        o = []
        for h in self.H:
            p = h.pos() if h.team != b.team and h.lives() else None
            if p:
                o.append((h.u, p, lambda d, q, h=h: (setattr(h, "attacker", q.pos), h.wound(d))[1] and self.note_down(q.u, h.u)))
        for x in self.L:
            if x.team != b.team and x.alive():
                o.append((x.u, x.pos, lambda d, q, x=x: x.blow(d, q.pos, q.u) and self.falls(x, q)))
        return o

    def note_down(self, killer, dies, x=None):
        """a kill. x = bot that dies, if it is a bot: whoever hit it recently gets the assist"""
        F = self.scoreboard
        p = 100
        k, v = self.human(killer), self.human(dies)  # k = player who kills, v = player who dies
        if v:
            v.streak = 0
        where = x.pos if x else v and v.pos()
        touched = x.touched if x else v.touched if v else {}
        title = x.title if x else v.title if v else ""
        for h in self.H:
            if h.medals:
                m = h is k
                h.medals.kill(m, math.dist(where, h.pos() or where) if m and where and not h.is_mine[2] else None, m and h.is_mine[1], h.streak + 1 if m else 0)
        if k:
            k.streak += 1
            z = next((z for z in self.zones.Z if inside(z, where)), None)
            B = []
            if x and x.seen and x.aim_at and x.aim_at[0] != k.u:
                B.append(SAVIOUR)  # was shooting at a teammate
            if z and z["owner"] != NOBODY:
                B.append(DEFENSIVE if z["owner"] == k.team else OFFENSIVE)
            if k.streak >= 3:
                B.append(STREAK)
            if k.announcer:
                p = k.announcer.grant(KILL, title, B)
            if k.ultra:
                k.ultra.add("Kill")
                for bonus, event in ((OFFENSIVE, "KillOffensiveBonus"), (DEFENSIVE, "KillDefensiveBonus")):
                    bonus in B and k.ultra.add(event)
        if F:
            F.kill(
                killer,
                dies,
                k.is_mine[0] if k else next((b.con or b.weapon for b in self.L if b.u == killer), weapons.M4),
                bool(k) and k.is_mine[1],
                where,
                k.is_mine[2] if k else None,
            )
            F.add_up(killer, kills=1, points=p)
            F.add_up(dies, deaths=1)
            for u, t in touched.items():
                if u == killer or time.time() - t >= 10:
                    continue
                h = self.human(u)
                if h and h.medals:
                    h.medals.assisted()
                if h and h.ultra:
                    h.ultra.add("DamageAssist")
                F.add_up(u, assists=1, points=h.announcer.grant(ASSIST, title) if h and h.announcer else 50)
        if v:
            v.touched = {}

    def falls(self, x, q):  # a bot kills another
        self.note_down(q.u, x.u, x)
        if self.pvp:
            self.pvp.kill() if x.team else self.pvp.dies()

    def take(self, team, inside):  # the team keeps a zone: it counts for those inside
        if not self.scoreboard:
            return
        for b in self.L:
            if b.team == team and b.alive() and inside(b.pos):
                self.scoreboard.add_up(b.u, zones=1, points=200)
        for h in self.H:
            p = h.pos() if h.team == team and h.lives() else None
            if not p or not inside(p):
                continue
            if h.medals:
                h.medals.zone()
            if h.ultra:
                h.ultra.add("Captured")
            self.scoreboard.add_up(h.u, zones=1, points=h.announcer.grant(CAPTURED) if h.announcer else 200)

    def yours(self, u, d, weapon=None, head=False, ability_id=None, who=None):
        """a player (who; the first one if not said) has hit agent u. None = it is neither a bot nor another player"""
        k = who or self.H[0]
        k.is_mine = (weapon or weapons.M4, head, ability_id)
        x = next((b for b in self.L if b.u == u), None)
        v = None if x else self.human(u)
        a = x or v
        if a is None:
            return None
        if a.team == k.team:
            return True  # no friendly fire
        if x:
            if x.blow(d, k.pos(), k.u):
                self.note_down(k.u, x.u, x)
                if self.pvp:
                    self.pvp.kill() if x.team else self.pvp.dies()
        elif v.lives():
            v.attacker = k.pos()
            v.touched[k.u] = time.time()
            if v.wound(d):
                self.note_down(k.u, v.u)
        return True

    def targets(self, team=0):
        """whom a player of that team can hit"""
        return {b.u: dict(i=b.i, health=b.health) for b in self.L if b.team != team and b.alive()} | {
            h.u: dict(i=h.i, health=h.health) for h in self.H if h.team != team and h.lives()
        }

    def turn(self):
        if self.waiting and time.time() - self.t > 0.25:
            self.t = time.time()
            self.waiting.pop(0).create()
        for b in self.L:
            b.turn()
        for h in self.H:
            if h.announcer:
                h.announcer.turn()
                self.defends(h)

    def defends(self, h):
        """every 5 s inside a zone of theirs"""
        t = time.time()
        p = h.pos() if h.lives() and self.pvp and self.pvp.stage == IN_GAME else None
        if not p or not any(z["owner"] == h.team and not z.get("locked") and inside(z, p) for z in self.zones.Z):
            h.guard = t + 5
        elif t >= h.guard:
            h.guard = t + 5
            n = h.announcer.grant(DEFENDS)
            if self.scoreboard:
                self.scoreboard.add_up(h.u, points=n)
