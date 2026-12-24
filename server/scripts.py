"""Starts on the client any skill script of the game (data/scripts.json: name -> UID) at a point of the map.
It draws the original explosions, fire and dust: op26 (script and execution) + long op40 with the position.
The ..._impact scripts also ask the server for an object (node RequestSpawnSkillObject): it is answered with op43, list 13 (objeto()). With another object in
WeaponItemTypeUID the game draws its model: that is how weapons fall to the ground. op37 ends the script and removes the object without exploding it."""

import math
import random
import struct
import time

from server import tables
from server.scoreboard import stop, uid_bytes, varint, zz

EXPLOSION = "player_sig_grenadelauncher_explosion"
ROCKET = "skill_player_rocketlauncher_explosion"
DUST = "detonate_grenade"
CLOUD = "un_wall_explosion"
FIRE = "player_skill_clustergrenade_bomblet"
MARK = "skill_player_skill011_pulsed_entity"  # red diamond over its owner, visible through walls
KIND = b"SkillScriptDeployInfoDataType"
NULL = "#" + "0" * 32

# script -> (number of the definition of the object, node that asks for it)
OBJECTS = {
    "player_weapon_gadget_frag_impact": (0x935338A2, 7699),
    "player_weapon_gadget_sticky_impact": (0x935338A2, 7770),
    "player_weapon_gadget_emp_impact": (0x935338A2, 8248),
    "player_weapon_gadget_flashbang_impact": (0x935338A2, 8881),
    "player_weapon_gadget_smoke_impact": (0x895F06FA, 7887),
    "player_weapon_gadget_proximity_mine_impact": (0xB0DED603, 10007),
    "skill_ultimate_tankshield_deploy": (0x1247A0A2, 575),
    "skill_player_skill016_deploy": (0x5CF20668, 47252),
}  # plasma bubble (follows its owner) and electrified wire
WEAPON = "player_weapon_gadget_flashbang_impact"  # the only one that shows the model without a warning icon


def op401(i):
    """erases an ability object (the opposite of op43, same header and list)"""
    return b"\3" + varint(1 << 13) + b"\1" + varint(i) + b"\0"


def source_of(p, obj=None, yaw=0.0, fuse=0):
    c, n = math.cos(yaw), math.sin(yaw)
    m = "{ %.6g 0 %.6g %.6g, 0 1 0 %.6g, %.6g 0 %.6g %.6g, 0 0 0 1, }" % (c, n, p[0], p[1], -n, c, p[2])
    return (
        "{ BodyPartUID = %s, HitEntity = %s, HitEntityTransform = %s, HitSurfaceNormal = 0 1 0, ThrowId = 1, TimeLeftMS = %d, TrajectoryDirectionOnEnd = 0 0 1, Transform = %s, "
        'Type = "Ballistic", WeaponItemTypeUID = %s, myDeploymentTimestamp = l0, myFireEventIndex = 0, myInitialOrientation = 0 0 0, myOvercooked = false, myTimedOut = false, }'
        % (NULL, NULL, m, fuse, m, "#" + obj if obj else NULL)
    ).encode()


def op40(owner, script, execution, p, obj=None, yaw=0.0, fuse=0, root_dir=0):
    """root = index of the script that launches it (root and parent): without it some come out halfway"""
    t = source_of(p, obj, yaw, fuse)
    return (
        varint(owner)
        + varint(script)
        + varint(root_dir)
        + varint(execution)
        + varint(root_dir)
        + b"\1"
        + varint(len(KIND))
        + KIND
        + varint(len(t))
        + t
        + b"\1\0\0\0\0"
    )


class ScriptRunner:
    """n() = current size of the UID table"""

    def __init__(self, send, n, owner, h=None):
        """h = player they belong to (room.py): they see themselves with the owner index and the others with theirs"""
        self.h = h
        self.send, self.n, self.owner, self.seen, self.waiting = send, n, owner, {}, []
        self.G = tables.load("scripts")

    def owner_of(self, d, q):
        return self.h.i if self.h and q and q is not self.h and d == self.owner else d

    def object_uid(self, title, p, fuse, obj=None, yaw=0.0, owner=None, stuck=False):
        """script that leaves something on the map. stuck = moves with the owner (parent in the position field). fuse = seconds until it explodes. Returns what end() needs"""
        u = self.G.get(title)
        if not u:
            return None
        d = owner or self.owner
        i = self.n()
        e, o = (f"93BCD0A6{random.getrandbits(32):08X}{random.getrandbits(47) | 1 << 46:016X}" for _ in "eo")
        L = [e, o]
        if title not in self.seen:
            self.seen[title] = i
            L = [u, e, o]
        k = i + len(L) - 2
        n, node = OBJECTS[title]
        self.send(26, b"\0" + varint(len(L)) + b"".join(map(uid_bytes, L)), "op26 script and object")
        stop(
            self.send,
            40,
            lambda q: op40(self.owner_of(d, q), self.seen[title], k, p, obj, yaw, int(fuse * 1000)),
            f"op40 script {title} at {[round(v, 1) for v in p]}",
        )
        self.waiting.append(
            (
                time.time() + 0.3,
                lambda q: b"\3"
                + varint(1 << 13)
                + b"\1"
                + varint(k + 1)
                + b"\7"
                + varint(n)
                + varint(self.owner_of(d, q))
                + varint(k)
                + zz(node)
                + b"\0\0\0\0"
                + (b"\1" + bytes(12) + b"\0" + varint(self.owner_of(d, q)) if stuck else b"\0" + struct.pack("<6f", *p, 0, yaw, 0)),
                k + 1,
            )
        )
        return d, k, k + 1

    def ended(self, h):
        """ends the script: the object goes away without exploding"""
        if h:
            stop(self.send, 37, lambda q: b"\2" + varint(self.owner_of(h[0], q)) + varint(h[1]) + b"\0", "op37 end of script")
        if h and len(h) > 2:
            self.waiting = [x for x in self.waiting if x[2] != h[2]]
            self.send(401, op401(h[2]), "op401 removes the object")

    def turn(self):
        while self.waiting and self.waiting[0][0] <= time.time():
            stop(self.send, 43, self.waiting.pop(0)[1], "op43 ability object")

    def __call__(self, title, p, owner=None, obj=None, root_dir=None):
        """owner = index of another agent: the fire is painted on its owner, not on the point. obj = object (weapon that falls)"""
        u = self.G.get(title)
        if not u:
            return
        e = f"93BCD0A6{random.getrandbits(32):08X}{random.getrandbits(47) | 1 << 46:016X}"
        i = self.n()
        L = []
        for x in (title, root_dir):
            if x and x not in self.seen:
                self.seen[x] = i + len(L)
                L.append(self.G[x])
        L.append(e)
        self.send(26, b"\0" + varint(len(L)) + b"".join(map(uid_bytes, L)), "op26 script")
        d = owner or self.owner
        only = title == MARK and self.h
        j = i + len(L) - 1  # the marks, only for the team of whoever sets them
        stop(
            self.send,
            40,
            lambda q: (
                None if only and q and q.team != self.h.team else op40(self.owner_of(d, q), self.seen[title], j, p, obj, root_dir=self.seen.get(root_dir, 0))
            ),
            f"op40 script {title} at {[round(v, 1) for v in p]}",
        )
