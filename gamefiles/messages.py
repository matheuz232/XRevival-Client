"""Builds data/entry_messages.json: the messages that take a player into the match, written by the game's own code.

op26 and op147 go out when the player connects; the others when the game says it has loaded.
op26 always appends in the game, so one table carries the identifiers of all of them."""

import struct

import paths
from gamefiles import guard, image, level
from gamefiles.emulator import Emulator
from gamefiles.wire import uid_memory

WORLD = next(iter(level.WORLDS))
MODE = "32D246155A84B74C000081A5896DB545"  # Domination; the server changes world, mode and map afterwards
ENVIRONMENT = "bc_lighting_template_daytime"
NOON = 43200
AGENT = "5844454649414E540000000000000001"  # the player's own character; with zero the game ignores what is addressed to it
AGENT_INDEX = 2
OWN_LOADOUT = "5844454649414E54%016X"
FIRST_OWN_LOADOUT = 0x600000000
OWN_LOADOUTS = 10
ANNOUNCER = "D45163A662BA18210002E450E3658540"
ACCOUNT = b"00000000-0000-4000-8000-000000000001"
IN_GAME = 11
TRUE_SONS = 5

# Offsets in the module
FEATURE_NAMES, FEATURE_NAMES_SIZE = 0x4883F60, 0x1000
LOADOUT_TABLE = 0x44FE5F8
LOADOUT_SHEET_TABLE = 0x44FE5B0
LOADOUT, SHEET = 0x138, 0x118  # sizes
# what makes each of the messages used here; Emulator.factories() finds the same in the whole program
MAKERS = {
    26: ("function", 0x247E070),
    147: ("table", 0x4CC0868),
    151: ("table", 0x4CC03A8),
    152: ("table", 0x4CC03E8),
    267: ("table", 0x4CC31E8),
    272: ("table", 0x4CC3328),
    438: ("table", 0x4CC26A8),
}

ENABLED = 1
# Feature switches (op477) that stay off. The rest are on: without them the faction and loadout screens are empty.
SWITCHED_OFF = """anticheat antiwallhack bigHead bigLegs clientTelemetry debug deepScript detailedFactionFlow devChat displayFrontEnd
displayKillswitch earlyAccess forceEnable forceMapVoting forceRespawn forceStartMatch forceScoreboard ftue gameServerLobby hitReg inputSpoof
insiderSessions kick legacy loadFromSavedState UseTestData mainMenuIdle nda networkSim offlineSpawn ottHACK pcPerformance perfScaler
rankedDebug rankedPhone retailPerformance showDebug showPlayerRatings socialStateDump spawningManager spectator streakMode systemLock
itemLock attachmentLock factionSkillRestrictions trackedEntity servicesUnavailable validateStore watermark whisper zombie xpDouble
oneShotKills voteToSurrender customGameModeLogger limitedTimeEvents gameplayInputLocking homeScreen inGameFeedback dailyLogin mysteryBox""".split()


def features():
    """Names of the feature switches to turn on"""
    names = image.current().read(FEATURE_NAMES, FEATURE_NAMES_SIZE).split(b"\0")[0].decode().split(", ")
    return [n for n in names if not any(n.lower().startswith(x.lower()) or x in n for x in SWITCHED_OFF)]


def _write_features(e, at):
    names = features()
    table = e.allocate(32 * len(names))
    for i, name in enumerate(names):
        e.write_string(table + 24 * i, name)
        e.write_u64(table + 24 * i + 16, ENABLED)
    e.write_array(at, table, len(names))


def _sheet(e, at, loadout):
    """One loadout as the game keeps it in its catalogue"""
    e.write_u64(at, e.base + LOADOUT_SHEET_TABLE)
    e.write(at + 8, uid_memory(loadout["uid"]))
    for offset, key, (version, english) in zip((0x18, 0x48), ("title", "about"), loadout["texts"]):
        e.write(at + offset, uid_memory(loadout[key]))
        e.write_u32(at + offset + 0x10, version)
        e.write_string(at + offset + 0x18, english)
        e.write(at + offset + 0x28, b"\1")
    for offset, texture in zip((0xA8, 0xE8), loadout["textures"]):
        e.write_string(at + offset, texture)
    for offset, key in ((0x78, "primary"), (0xB8, "secondary"), (0xF8, "skill"), (0x108, "grenade")):
        e.write(at + offset, uid_memory(loadout[key]))
    for offset, key in ((0x88, "primary_attachments"), (0xC8, "secondary_attachments")):
        items = b"".join(map(uid_memory, loadout[key]))
        copy = e.allocate(len(items) + 16)
        e.write(copy, items)
        e.write_array(at + offset, copy, len(loadout[key]))


def _write_loadouts(e, message, loadouts):
    """The ten slots of the player (message+0xd78), filled with the official loadouts, and the one in use (message+0xdd0)"""
    slots = e.allocate(LOADOUT * OWN_LOADOUTS)
    for i in range(OWN_LOADOUTS):
        at = slots + LOADOUT * i
        e.write_u64(at, e.base + LOADOUT_TABLE)
        e.write_u32(at + 8, i)
        e.write_u32(at + 0xC, 0xFFFFFFFF)
        _sheet(e, at + 0x20, loadouts[i % len(loadouts)])
        e.write(at + 0x28, uid_memory(OWN_LOADOUT % (FIRST_OWN_LOADOUT + i)))
    e.write_array(message + 0xD78, slots, OWN_LOADOUTS)
    e.write(message + 0xDD0, uid_memory(loadouts[0]["uid"]))


def _write_factions(e, message, factions):
    """What each faction shows as chosen: ability, character and announcer"""
    for number, faction in factions.items():
        i = 16 * int(number)
        if faction["skills"]:
            e.write(message + 0x798 + i, uid_memory(faction["skills"][0]))
        if faction["characters"]:
            e.write(message + 0x988 + i, uid_memory(faction["characters"][0]["uid"]))
        e.write(message + 0xB78 + i, uid_memory(ANNOUNCER))


def build(first_map="times"):
    table = {name: paths.load_json(paths.data(name + ".json")) for name in ("maps", "loadouts", "factions", "environments")}
    light = next(uid for name, uid in table["environments"].items() if name.endswith(f"/{ENVIRONMENT}.menvironment"))
    e, built = Emulator(MAKERS), []

    def add(number, message, patch=None):
        data = e.serialize(message)
        data = patch(data) if patch else data
        _, ok, valid, left = e.parse(number, data)
        if not ok or valid != 1 or left:
            raise RuntimeError(f"the game would not accept op{number}: {ok} {valid} {left}")
        built.append([number, data.hex()])

    m = e.new(147)  # load the world
    e.write(m + 0x18, uid_memory(WORLD))
    e.write(m + 0x590, uid_memory(AGENT))
    _write_features(e, m + 0xFD0)
    _write_loadouts(e, m, table["loadouts"])
    _write_factions(e, m, table["factions"])
    e.write(m + 0x74B, b"\1")  # a match between players: without it the game ignores the player sheets of op29
    e.write_u32(m + 0x74C, 0)  # team
    e.write_u32(m + 0x790, TRUE_SONS)
    e.write(m + 0x5D0, bytes([1, len(ACCOUNT)]) + ACCOUNT)  # without an account the scoreboard cannot match names and numbers
    add(147, m)
    m = e.new(438)  # the world is ready
    built.append([438, e.serialize(m).hex()])
    m = e.new(152)
    e.write(m + 0x18, uid_memory(light) * 2)
    add(152, m)
    m = e.new(151)  # time of day, stopped
    e.write(m + 0x18, struct.pack("<IB", NOON, 1))
    add(151, m)
    m = e.new(267)
    e.write(m + 0x18, uid_memory(MODE) + uid_memory(table["maps"][first_map]["uid"]))
    add(267, m, lambda b: b[:16] + b[1:2] + b[17:])  # byte 16 repeats the map, for the minimap
    m = e.new(272)
    e.write_u32(m + 0x10, IN_GAME)
    add(272, m)
    data = e.uid_message()
    e.parse(26, data)
    built.insert(0, [26, data.hex()])
    if e.uids.index(uid_memory(AGENT)) != AGENT_INDEX:
        raise RuntimeError("the character of the player is not where the server expects it")
    paths.save_json(paths.data("entry_messages.json"), built, indent=1)
    return built


if __name__ == "__main__":
    guard.leave()
    image.receive()
    for number, data in build():
        print(number, len(data) // 2, "bytes")
