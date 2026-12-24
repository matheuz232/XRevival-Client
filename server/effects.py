"""What the abilities do. The game only plays the animation and tells (op40); the server has to provide the effect: it creates the device (op27, agent sheet),
moves it (op315), removes it (op79) and applies damage, healing, stun or stealth to the bots and the player.
Some numbers are known from the game; the rest are own values."""

import math
import random
import struct
import time

from server.bots import SELF
from server.scoreboard import varint
from server.scripts import DUST, EXPLOSION, FIRE, MARK, WEAPON

EYES = 1.45
# definition carried by the op40 -> effect
DEF = {
    "3AB3094D62F04F8800048D4D0F124C01": "drone",
    "2705146762F432330004978A6F9D5FFB": "landmine",
    "2705146762AFFDA80002FDDA0528629B": "swarm",
    "4EF8D9875E34C0520003372956A33A48": "biovida",
    "EBE060C25EFC5E6D00032D40CF1DB1B2": "medic",
    "271647AA623A95C7000487E68D68C042": "biovida",
    "4EF8D9875E34C06C0003380C9F2CE281": "remedy",
    "D67852696238F1C20002FAD8B67C85B3": "medic",
    "2736EF8C5DA4E63D00052F51B2BECA4A": "camouflage",
    "2736EF8C61C250C90002FF838CE72ABF": "intel",
    "2736EF8C5E73074C00032143CB197BCC": "barrier",
    "D68B02A45F6B22D70002F6FDAD75DEC1": "aegis",
    "08F4C1EE61D76A380003148BA67F3919": "plating",
    "271647AA62F459A10003200F9EFE97AB": "smoke",
    "D678526962E982150002FBF4E29A058C": "eagle",  # Assassins
    "2736EF8C5DA768DE00035688CB5639BF": "incendiary",
    "2736EF8C61FC6BC8000303437ABA0941": "molotov",
    "93D3086562A7592F0005FBD83458E4EB": "lockup",
    "93D3086562AAE0EB0002FC37E7FB1F74": "spider",
    "93D30865621F75E00002FBD38FAF6CDA": "wire",
    "93D30865621F87450002BACEBEB9F714": "defence",
}  # GS-Kommando
SHEET = {
    "drone": "3AB3094D62975CB40002FA9F4F311863",
    "landmine": "270514676297D98E0002F96CCF2396D5",
    "swarm": "2705146762B119B60002FBA5FF7C063C",
    "barrier": "08F17DF161551EBC00030C7F0201292F",
    "incendiary": "3AB3094D6285C9BC00526E29C24E3F0F",
    "defence": "93D30865622A242E000795BB18DCCC99",
    "spider": "93D3086562B5BAE10011BA0FC98E7234",
    "turret": "08F17DF164E7FCBF00031C952C43D227",
}
BURSTS = ("drone", "landmine", "incendiary", "spider", "swarm", "turret")  # the ones destroyed when they finish
PLACEABLE = {"657B1595593EA9AC000034C46FE37752": "turret"}  # object of the long op40 -> effect

# grenades: object -> (effect, seconds until it explodes, sticks). Reach, damage and times are own values
GRENADE = {
    "5C421F5C5FCDF4600002D876115C6466": "frag",
    "5C421F5C5FCDF9F80002D8BA5BA75C52": "sticky_grenade",
    "5C421F5C5FCDF5060002D8869C565466": "pem",
    "5C421F5C5FCDF5BA0002D89095A8DA37": "flash_grenade",
    "5C421F5C5FCDF9AD0002D8B470659181": "landmine_p",
}
MODEL = {v: k for k, v in GRENADE.items()}  # for the icon of the kill
FUSE = {"frag": 2.2, "sticky_grenade": 1.6, "pem": 1.4, "flash_grenade": 1.4, "landmine_p": 60, "m79": 4}
STICKS = ("sticky_grenade", "landmine_p", "m79")
IMPACT = {
    k: f"player_weapon_gadget_{v}_impact"
    for k, v in dict(frag="frag", sticky_grenade="sticky", pem="emp", flash_grenade="flashbang", landmine_p="proximity_mine").items()
}  # original script that leaves it on the ground and makes it explode
M79 = "D67852696024474E0002D00AF381C1B0"  # object carried by the op385 (the game reuses "missilerain")
SPEED = 19
GRAVITY = 14
RADIUS = 5.5


def crosses(a, b, p, width, yaw):
    """line a-b goes through the wall of that width placed at p facing heading"""
    fx, fz = math.sin(yaw), math.cos(yaw)
    grant = (a[0] - p[0]) * fx + (a[2] - p[2]) * fz
    db = (b[0] - p[0]) * fx + (b[2] - p[2]) * fz
    if grant * db >= 0:
        return False
    k = grant / (grant - db)
    x, z = a[0] + (b[0] - a[0]) * k - p[0], a[2] + (b[2] - a[2]) * k - p[2]
    return abs(x * fz - z * fx) < width / 2


def near(a, b, p, r):
    """line a-b passes closer than r to p (seen from above)"""
    dx, dz = b[0] - a[0], b[2] - a[2]
    n = dx * dx + dz * dz or 1
    k = max(0, min(1, ((p[0] - a[0]) * dx + (p[2] - a[2]) * dz) / n))
    return math.hypot(a[0] + dx * k - p[0], a[2] + dz * k - p[2]) < r


HOLD = {"drone": 70, "landmine": 40, "incendiary": 60, "spider": 40, "turret": 110}  # health of the rivals' devices: they can be shot down


class Prey:
    """whom a bot's device can hit: the player (bot = None) or another bot"""

    def __init__(self, password, pos, give, bot, i=None):
        self.u, self.pos, self.give, self.bot = password, pos, give, bot
        self.i = bot.i if bot else i


class Thing:
    """a device on the map, or an effect without a body (i = None)"""

    def __init__(self, what, i, pos, yaw, lasts, t, **k):
        self.what, self.i, self.pos, self.yaw, self.ended, self.t, self.t0, self.tic = what, i, list(pos), yaw, t + lasts, t, t, t
        self.obj = None
        self.by = None
        self.route = []
        self.plan = 0
        self.health = HOLD.get(what, 0)
        self.__dict__.update(k)  # of = bot that placed it (None = you)


class Effects:
    """spawn(sheet, pos, heading) -> index of the agent; take_off(i); player = object with pos(), heading(), alive, heal, extra; rv = Bots or None"""

    def __init__(self, send, spawn, take_off, player, rv, watch=time.time, paint=lambda title, p, owner=None, obj=None, root_dir=None: None):
        self.send, self.spawn, self.take_off, self.me, self.rv, self.watch = send, spawn, take_off, player, rv, watch
        self.paint = paint
        self.object_uid = getattr(paint, "object_uid", lambda *a, **k: None)
        self.ended = getattr(paint, "ended", lambda h: None)
        self.ground = []
        self.near = None
        self.latest = None
        self.C = []
        self.waiting = []
        self.leftovers = []
        self.invisible = 0
        self.shield = 0
        self.plating = 0
        self.ability_id = {}
        self.before = {}  # effect -> definition, for the icon of the kill
        self.active = [self]
        self.own_team = getattr(player, "team", 0)
        self.u = getattr(player, "u", SELF)  # group = those of all the players (room.py joins them: one per player and another for the bots)
        if rv:
            rv.cover, rv.hidden = self.cover, lambda bot, u: self.hidden(bot)
            rv.grenade, rv.drop, rv.able = self.roll, self.drop, self.bot_uses

    # --- what the bots ask
    def cover(self, a, b):
        """something blocks sight (and shots) from a to b"""
        return any(c.what == "barrier" and crosses(a, b, c.pos, 5, c.yaw) or c.what == "smoke" and near(a, b, c.pos, c.radius) for c in self.C)

    def hidden(self, bot):
        """camouflage: beyond 6 m they do not see you"""
        p = self.me.pos()
        return self.watch() < self.invisible and p and math.dist(p, bot.pos) > 6

    def attacker(self):
        return self.me.attacker if hasattr(self.me, "attacker") else self.rv.attacker

    def brake(self, n):
        """damage that really reaches you"""
        if self.watch() < self.plating and self.rv and self.attacker() and self.me.pos():  # tactical shield: nothing comes in from the front
            p, a = self.me.pos(), self.attacker()
            g = (math.atan2(a[0] - p[0], a[2] - p[2]) - self.me.yaw() + math.pi) % (2 * math.pi) - math.pi
            if abs(g) < math.radians(65):
                return 0
        return n // 4 if self.watch() < self.shield else n

    # --- use
    spot = None

    def use(self, script_uid, obj=None, spot=None):
        """obj, spot = from the long op40 (placed object, position, heading)"""
        what = PLACEABLE.get(obj) or DEF.get(script_uid)
        if what and self.watch() - self.before.get(what, -9) < 2:
            return what  # some send two op40: when readying and when releasing
        self.ability_id[what] = script_uid
        self.before[what] = self.watch()
        self.spot = spot
        if what == "turret":
            self.begins(what, spot[0], spot[1])
        elif what:
            self.waiting.append((self.watch() + 0.45, what))  # what the animation takes to release it
        return what

    def bot_uses(self, bot, what, meta=None):
        """a bot uses the ability of its faction; goal = where its target is"""
        self.begins(what, list(bot.pos), bot.heading, bot, meta)

    def begins(self, what, p=None, g=None, by=None, meta=None):
        p = p or self.me.pos()
        g = self.me.yaw() if g is None else g
        t = self.watch()
        if not p:
            return
        f = (math.sin(g), math.cos(g))
        a = lambda d, h=0: [p[0] + f[0] * d, p[1] + h, p[2] + f[1] * d]

        def place(q, lasts, **k):
            self.C.append(
                Thing(
                    what,
                    (self.spawn(SHEET[what], tuple(q), g, by) if by else self.spawn(SHEET[what], tuple(q), g)) if what in SHEET else None,
                    q,
                    g,
                    lasts,
                    t,
                    **{"by": by} | k,
                )
            )

        d_i = by and by.i
        if what == "turret":
            place(p if not by else a(1), 25 if not by else 15)
        elif what == "drone":
            place(a(1.5, 1.6), 14, dir=f)
        elif what == "incendiary":
            place(a(1.5, 1.2), 3, dir=f)
        elif what == "landmine":
            place(a(1.5, 0.3), 25)
        elif what == "spider":
            place(a(1.5, 0.1), 20)
        elif what == "swarm":
            for d in (-1.5, 0, 1.5):
                q = a(2.5, 1.5)
                q[0] += f[1] * d
                q[2] -= f[0] * d
                place(q, 12)
        elif what == "barrier":
            place(a(2.2), 10)
        elif what == "smoke":
            q = a(6 if not by else 2)
            place(q, 10, radius=5)
            self.C[-1].obj = self.object_uid("player_weapon_gadget_smoke_impact", q, 0, owner=d_i)
        elif what == "molotov":  # the original fire: 5 s, with its countdown on the E
            q = list(meta) if meta else a(9)
            n = self.rv and self.rv.nav
            q = n and n.ground(q, 6)[1] or q
            place(q, 5)
            self.paint(EXPLOSION, q)
            self.paint("skill_player_skill015_deploy", [q[0], q[1] + 0.1, q[2]], None, "2736EF8C61FC79A20002BA8DDD6A19EA", "skill_player_skill015_equip")
        elif what == "wire":
            q = a(3)
            place(q, 15)
            self.C[-1].obj = self.object_uid("skill_player_skill016_deploy", q, 0, yaw=g, owner=d_i)
        elif what == "defence":
            place(a(1.2), 15)
        elif what in ("biovida", "medic"):
            place(self.spot[0] if what == "medic" and self.spot else p, 5 if what == "biovida" else 10)
            by or self.me.extra(20 if what == "biovida" else 50)
        elif what == "remedy":
            place(a(3), 12)  # the game places the can
        elif what == "camouflage":
            self.invisible = t + 9
        elif what == "plating":
            self.plating = t + 9.5  # the game carries the shield, 10 s
        elif what in ("intel", "eagle"):
            place(p, 9 if what == "intel" else 7)
        elif what == "aegis":
            self.shield = t + 15
            place(p, 15)
            self.C[-1].execute = self.latest
            self.C[-1].obj = self.object_uid("skill_ultimate_tankshield_deploy", p, 0, stuck=True)
        elif what == "lockup":
            [self.stun(b, 10) for b in self.enemies(p, 25)]

    def launch(self, obj, p, d):
        """grenade that leaves the hand (p) in the direction d"""
        what = GRENADE.get(obj)
        t = self.watch()
        if not what or t - self.before.get("grenade", -9) < 0.5:
            return what
        self.before["grenade"] = t
        v = [x * SPEED for x in d]
        self.C.append(Thing(what, None, p, 0, FUSE[what], t, v=v, stop=False, far=0, by=None))
        return what  # the game draws the flight of yours

    def roll(self, bot, a):
        """a bot throws a frag so that it lands on a"""
        o = [bot.pos[0], bot.pos[1] + 1.5, bot.pos[2]]
        h = max(0.7, math.dist(o, a) / 14)
        v = [(a[0] - o[0]) * 0.9 / h, (a[1] - o[1]) / h + GRAVITY * h / 2, (a[2] - o[2]) * 0.9 / h]
        self.C.append(Thing("frag", self.spawn(SHEET["landmine"], tuple(o), 0), o, 0, FUSE["frag"] + 0.4, self.watch(), v=v, stop=False, far=0, by=bot))

    def flies(self, c, dt):
        before = list(c.pos)
        still = c.stop
        self.step(c, dt)
        if c.stop and not still and c.what in IMPACT:  # on the ground: the original script puts the model, the warning and the explosion
            if c.i is not None:
                self.take_off(c.i)
                c.i = None
            c.obj = self.object_uid(
                IMPACT[c.what], c.pos, max(0.1, c.ended - self.watch()), next(u for u, q in GRENADE.items() if q == c.what), owner=c.by and c.by.i
            )
        if c.pos != before and c.i is not None:
            self.move_it(c, c.pos)

    def step(self, c, dt):
        """parabolic throw: it bounces on the ground and walls of the mesh; sticky ones stay where they touch"""
        n = self.rv and self.rv.nav
        feet = (self.me.pos() or c.pos)[1]
        while dt > 0 and not c.stop:
            h = min(dt, 0.03)
            dt -= h
            c.v[1] -= GRAVITY * h
            q = [c.pos[k] + c.v[k] * h for k in range(3)]
            i = None
            y = None
            if n:
                i, y = n.ground(q, 1.2)
            ground = y[1] if i is not None else feet if not n else None
            if ground is None:
                ground = c.__dict__.get("newest", feet)
            else:
                c.newest = ground
            outside = n and (i is None or math.hypot(y[0] - q[0], y[2] - q[2]) > 0.15)
            if not outside:
                c.inside = (q[0], q[2])
                c.far = 0
            else:  # outside the mesh: at ground level it hits already; higher up it may pass over something less than 1.5 m deep
                c.far += math.hypot(c.v[0], c.v[2]) * h
                if q[1] < ground + 0.45 or c.far > 2:
                    c.v[0] *= -0.3
                    c.v[2] *= -0.3
                    q[0], q[2] = c.__dict__.get("inside", (c.pos[0], c.pos[2]))
                    c.far = 0
                    c.stop = c.what in STICKS
            if q[1] <= ground + 0.05:
                q[1] = ground + 0.05
                c.stop = True
            c.pos = q

    def explode(self, c):
        p = c.pos
        if c.what in MODEL:
            self.ability_id[c.what] = None
        if c.by:
            return self.explode_from(c)
        if c.what in ("frag", "sticky_grenade", "landmine_p", "m79"):
            if c.what == "landmine_p":
                self.ended(c.obj)
                c.obj = None  # it still had fuse left
            self.blow_up(p, c.what, c.obj)
        else:
            c.obj and c.what != "flash_grenade" or self.paint(DUST, p)
            [self.stun(b, 4 if c.what == "flash_grenade" else 3) for b in self.enemies(p, 8, c.what == "flash_grenade")]

    def shoot(self, p):
        """M79: the op40 does not carry the direction; it flies where you look in case the game does not report the impact (op385)"""
        self.ability_id["m79"] = "64F4C54964153C8A000635507C3B154C"
        g = self.me.yaw()
        self.C.append(Thing("m79", None, p, g, FUSE["m79"], self.watch(), v=[34 * math.sin(g), 1.5, 34 * math.cos(g)], stop=False, far=0, by=None))

    def impact(self, obj, p):
        """op385: the projectile of an ability hit there (the game works it out). M79 or saws of the saw launcher"""
        if obj == M79:
            for c in [c for c in self.C if c.what == "m79"][:1]:
                self.C.remove(c)
                self.blow_up(p, "m79")
        else:
            [self.blow(b, 70, "saw") for b in self.enemies(p, 2.5)]

    def blow_up(self, p, what, drawn=None):
        """drawn = the script of the grenade draws the explosion"""
        drawn or self.paint(EXPLOSION, p)
        for b in self.enemies(p, RADIUS):
            x = math.dist(b.pos, p)
            if x < 2 or not self.rv.nav or self.rv.nav.straight((p[0], b.pos[1], p[2]), b.pos):
                self.blow(b, self.shrapnel(x), what)
        q = self.me.pos()
        wound = getattr(self.me, "wound", None)
        if q and wound and math.dist(q, p) < RADIUS and wound(self.shrapnel(math.dist(q, p))) and getattr(self.rv, "scoreboard", None):
            self.rv.scoreboard.kill(self.u, self.u, MODEL.get(what), ability_id=self.ability_id.get(what))
            self.rv.scoreboard.add_up(self.u, deaths=1)  # you killed yourself

    def explode_from(self, c):
        """the one of a bot: to its enemies, and to the player if the bot is a rival"""
        b = c.by
        p = c.pos
        n = self.rv.nav
        b.con = MODEL[c.what]
        c.obj or self.paint(EXPLOSION, p)
        for _, q, blow in self.rv.enemies(b):
            x = math.dist(q, p)
            if x < RADIUS and (x < 2 or not n or n.straight((p[0], q[1], p[2]), q)):
                blow(self.shrapnel(x), b)
        b.con = None

    def shrapnel(self, x):
        return round(120 if x < 1.5 else 120 - 85 * (x - 1.5) / (RADIUS - 1.5))

    def outside(self):
        for c in self.C:
            c.i is not None and self.take_off(c.i)
            self.ended(c.obj)
        for x in self.ground:
            self.ended(x[1])
        self.ground.clear()
        for _, i in self.leftovers:
            self.take_off(i)
        self.C = []
        self.waiting = []
        self.leftovers = []
        self.invisible = self.shield = self.plating = 0

    # --- effects
    def enemies(self, p, r, sees=False, by=None):
        """those against you (or against the bot of) closer than r, the nearest first"""
        if not self.rv:
            return []
        n = self.rv.nav
        T = (
            [Prey(u, q, give, next((b for b in self.rv.L if b.u == u), None)) for u, q, give in self.rv.enemies(by)]
            if by
            else [b for b in self.rv.L if b.team != self.own_team and b.alive()]
            + [Prey(h.u, h.pos(), None, None, h.i) for h in self.rv.H if h.team != self.own_team and h.lives() and h.pos()]
        )
        L = [b for b in T if math.dist(b.pos, p) < r and (not sees or not n or n.straight((p[0], b.pos[1], p[2]), b.pos))]
        return sorted(L, key=lambda b: math.dist(b.pos, p))

    def blow(self, b, d, what, by=None):
        if by:
            by.con = MODEL.get(what)
            b.give(d if b.bot else max(1, round(d * 0.6)), by)
            by.con = None
            return  # you lose a bit less: no animation warns you
        self.rv.yours(b.u, d, MODEL.get(what), ability_id=self.ability_id.get(what), **({"who": self.me} if self.rv.room else {}))

    def stun(self, b, seconds):
        if isinstance(b, Prey):
            if not b.bot:
                return
            b = b.bot
        b.stunned = max(getattr(b, "stunned", 0), time.time() + seconds)

    def healing(self, p, r, n, by=None):
        e = by.team if by else self.own_team
        for h in (self.rv.H if self.rv and self.rv.room else [self.me]):
            q = h.pos()
            if q and getattr(h, "team", 0) == e and h.lives() and math.dist(p, q) < r:
                h.healing(n)
        for b in (self.rv.L if self.rv else []):
            if b.team == e and b.alive() and b.health < 100 and math.dist(b.pos, p) < r:
                b.healing(n)

    def move_it(self, c, q):
        c.pos = list(q)
        self.send(315, varint(c.i) + b"\0" + struct.pack("<3f", *q), None)

    def chase(self, c, b, v, dt, height):
        """towards rival b along the mesh (or in a straight line)"""
        n = self.rv.nav
        t = self.watch()
        if t - c.plan > 0.6:
            c.plan = t
            c.route = (n.route_to((c.pos[0], c.pos[1] - height, c.pos[2]), b.pos) or [])[1:] if n else [b.pos]
        remains = v * dt
        q = list(c.pos)
        while c.route and remains > 1e-4:
            x = c.route[0]
            dx, dy, dz = x[0] - q[0], x[1] + height - q[1], x[2] - q[2]
            d = math.sqrt(dx * dx + dy * dy + dz * dz)
            if d < 0.2:
                c.route.pop(0)
                continue
            k = min(1, remains / d)
            q = [q[0] + dx * k, q[1] + dy * k, q[2] + dz * k]
            remains -= d * k
        if q != c.pos:
            self.move_it(c, q)

    def drop(self, weapon, p, P=()):
        """the weapon of whoever dies stays on the ground 25 s with its attachments P; ten at most"""
        t = self.watch()
        h = self.object_uid(WEAPON, [p[0], p[1] + 0.15, p[2]], 600, weapon, random.uniform(0, 6.28))
        if h:
            self.ground.append((t + 25, h, weapon, tuple(p), t, list(P)))
        while len(self.ground) > 10:
            self.ended(self.ground.pop(0)[1])

    def pick_up(self):
        """you take the weapon at your feet: returns (UID, attachments) and removes it from the ground"""
        x = self.near
        if x not in self.ground:
            return None
        self.ground.remove(x)
        self.ended(x[1])
        self.near = None
        return x[2], x[5]

    # --- devices of the rivals, which can be broken
    def targets(self, uid, team=0):
        """the ones a player of that team can break"""
        return {
            uid[c.i]: dict(i=c.i, health=c.health)
            for e in self.active
            for c in e.C
            if c.i in uid and (c.by.team if c.by else e.own_team) != team and c.health > 0
        }

    def touches(self, u, d, uid):
        """you hit a device of a rival. 2 = and you break it"""
        c = next((c for e in self.active for c in e.C if c.i is not None and uid.get(c.i) == u), None)
        if not c:
            return False
        c.health -= d
        if c.health > 0:
            return 1
        c.ended, broken, c.broken = 0, getattr(c, "broken", False), True
        return 1 if broken else 2

    def turn(self):
        t = self.watch()
        getattr(self.paint, "turn", int)()
        p = self.me.pos() if self.ground and self.me.lives() else None
        self.near = min((x for x in self.ground if p and math.dist(x[3], p) < 1.8 and t - x[4] > 0.5), key=lambda x: math.dist(x[3], p), default=None)
        while self.ground and self.ground[0][0] <= t:
            self.ended(self.ground.pop(0)[1])
        while self.waiting and self.waiting[0][0] <= t:
            self.begins(self.waiting.pop(0)[1])
        for c in list(self.C):
            if c not in self.C:
                continue  # a defence has just intercepted it
            dt = t - c.t0
            c.t0 = t
            outside = t >= c.ended
            every = lambda x: t >= c.tic and (setattr(c, "tic", t + x) or True)
            dt = min(dt, 0.3)
            n = self.rv and self.rv.nav
            if c.what in ("drone", "incendiary") and c.dir:
                v = 6 if c.what == "drone" else 9
                q = [c.pos[0] + c.dir[0] * v * dt, c.pos[1], c.pos[2] + c.dir[1] * v * dt]
                h = 1.6 if c.what == "drone" else 1.2
                if n:  # follows the ground; a wall stops it
                    i, y = n.ground([q[0], q[1] - h, q[2]], 1.5)
                    if i is None or not n.straight([c.pos[0], y[1], c.pos[2]], y):
                        q = None
                    else:
                        q[1] = y[1] + h
                if q is None or c.what == "drone" and t > c.ended - 11:
                    c.dir = None
                    outside |= c.what == "incendiary"
                else:
                    self.move_it(c, q)
            if c.what in FUSE:
                self.flies(c, dt)
                if c.what == "landmine_p" and c.stop and t > c.t + 1.2 and self.enemies(c.pos, 2.5, by=c.by):
                    outside = True
                    self.explode(c)
                elif outside and c.what != "landmine_p" or c.what == "m79" and c.stop:
                    outside = True
                    self.explode(c)
            if c.what == "drone" and every(0.35):
                for b in self.enemies(c.pos, 16, True, c.by)[:1]:
                    self.blow(b, 9, c.what, c.by)
            elif c.what == "turret" and every(0.5):
                for b in self.enemies(c.pos, 15, True, c.by)[:1]:
                    self.blow(b, 10, c.what, c.by)
            elif c.what == "incendiary":
                if every(0.15):
                    [self.blow(b, 20, c.what, c.by) for b in self.enemies(c.pos, 3, by=c.by)]
                if outside and not getattr(c, "broken", 0):
                    [self.blow(b, 50, c.what, c.by) for b in self.enemies(c.pos, 4, by=c.by)]
                    self.paint(EXPLOSION, c.pos)
                    self.paint(FIRE, c.pos, c.i)
            elif c.what in ("landmine", "spider"):
                E = self.enemies(c.pos, 14 if c.what == "landmine" else 30, by=c.by)
                if E and math.dist(E[0].pos, c.pos) < 1.8:
                    outside = True
                    self.paint(EXPLOSION if c.what == "landmine" else DUST, c.pos)
                    for b in self.enemies(c.pos, 3.5, by=c.by):
                        self.blow(b, 70, c.what, c.by) if c.what == "landmine" else (self.stun(b, 5), c.by and self.blow(b, 25, c.what, c.by))
                elif E:
                    self.chase(c, E[0], 6.5, dt, 0.3 if c.what == "landmine" else 0.1)
            elif c.what == "swarm":
                E = self.enemies(c.pos, 40, by=c.by)
                if E:
                    self.chase(c, E[self.C.index(c) % len(E)], 7, dt, 1.4)
                if every(0.4):
                    [self.blow(b, 12, c.what, c.by) for b in self.enemies(c.pos, 2.5, by=c.by)]
            elif c.what == "molotov" and every(0.5):
                for b in self.enemies(c.pos, 5, by=c.by):
                    self.blow(b, 12, c.what, c.by)
            elif c.what == "intel" and c.by:  # the team of the bot knows where the others are
                if every(3):
                    for b in self.enemies(c.by.pos, 30, by=c.by)[:3]:
                        for x in self.rv.L:
                            if x.team == c.by.team and x.alive() and not x.seen and math.dist(x.pos, b.pos) < 40:
                                x.hunt = (list(b.pos), time.time() + 6)
            elif c.what in ("intel", "eagle") and every(3):  # diamond over the rivals, also behind walls
                for b in self.enemies(self.me.pos() or c.pos, 30 if c.what == "intel" else 45):
                    self.paint(MARK, b.pos, b.i)
            elif c.what in ("aegis", "wire"):
                if c.what == "wire" and every(0.5):
                    for b in self.enemies(c.pos, 2.5, by=c.by):
                        self.blow(b, 8, c.what, c.by)
                        self.stun(b, 0.6)
                if c.what == "aegis":  # goes with you
                    c.pos = list(self.me.pos() or c.pos)
                    outside |= not self.me.lives()
                if outside and c.what == "aegis":
                    self.shield = 0
                    c.execute and self.ended(c.execute)  # the game keeps the shotgun
            elif c.what == "defence":  # intercepts the grenades of the rivals
                for e, x in [
                    (e, x)
                    for e in self.active
                    for x in e.C
                    if x.what in FUSE and (x.by.team if x.by else e.own_team) != (c.by.team if c.by else self.own_team) and math.dist(x.pos, c.pos) < 7
                ]:
                    e.C.remove(x)
                    self.ended(x.obj)
                    x.i is not None and self.take_off(x.i)
                    self.paint(DUST, x.pos)
            elif c.what == "biovida" and every(0.5):
                self.healing(c.by.pos if c.by else self.me.pos() or c.pos, 5, 10, c.by)
            elif c.what == "medic" and every(0.5):
                self.healing(c.pos, 8, 20, c.by)
            elif c.what == "remedy" and every(0.5):
                self.healing(c.pos, 5, 8, c.by)
            if outside:
                self.C.remove(c)
                c.what in ("smoke", "wire", "aegis") and self.ended(c.obj)
                if c.i is not None and c.what in BURSTS:
                    self.send(17, varint(c.i) + b"\2\x10\2\0\0", f"op17 blows up the device {c.i}")
                    self.leftovers.append((t + (5 if c.what == "incendiary" else 2), c.i))  # health 0: the game plays its explosion
                elif c.i is not None:
                    self.take_off(c.i)
        self.leftovers.sort()
        while self.leftovers and self.leftovers[0][0] <= t:
            self.take_off(self.leftovers.pop(0)[1])
