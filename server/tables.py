"""The tables built from the player's own copy of the game (gamefiles/build_data.py), in the shape the server wants them."""

import functools

import paths

GROUPS = ("AssaultRifle", "SubMachinegun", "Shotgun", "LightMachinegun", "Rifle", "SniperRifle", "Pistol")  # the order of the editor of the game


@functools.lru_cache(None)
def load(name):
    value = paths.load_json(paths.data(name + ".json"))
    if value is None:
        raise SystemExit(f"data/{name}.json is missing: install the project first (it is built from your copy of the game).")
    return value


@functools.lru_cache(None)
def services():
    """gamefiles/services.py; made up while the project is not installed (tests)"""
    made_up = dict(web="public-web.example.com", domains=["example.com"], protocol="local.match.keel/", company="nobody", platform="none")
    return paths.load_json(paths.data("services.json"), made_up)


@functools.lru_cache(None)
def texts(language="en"):
    """{GUID: text} of one language of the game, with English for whatever is missing"""
    every = load("texts")
    return every["en"] if language == "en" else {**every["en"], **every.get(language, {})}


def text(guid, language="en"):
    return texts(language).get(guid, "") if guid else ""


@functools.lru_cache(None)
def weapon_groups():
    """{kind: [weapons that can be carried]}. The assault rifles are filed by the game under no kind at all"""
    found = {g: [] for g in GROUPS}
    for uid, weapon in load("weapons").items():
        group = "AssaultRifle" if weapon["group"] == "NotSet" else weapon["group"]
        if weapon["playable"] and group in found:
            found[group].append(uid)
    return found


@functools.lru_cache(None)
def entry_messages():
    return [(op, bytes.fromhex(body)) for op, body in load("entry_messages")]


@functools.lru_cache(None)
def abilities():
    """{faction: {abilities: [...], ultra: ...}} with the object, module and script of each one"""

    def parts(uid):
        weapon = load("weapons")[uid]
        return dict(object=uid, module=weapon["module"], definition=weapon["script"])

    return {f: dict(abilities=[parts(s) for s in d["skills"]], ultra=parts(d["ultra"])) for f, d in load("factions").items() if d["skills"] and d["ultra"]}


@functools.lru_cache(None)
def maps():
    M = {}
    for name, m in load("maps").items():
        zones = {k: dict(pos=z["position"], height=z["height"], contour=z["outline"], uid=z["uid"]) for k, z in m["zones"].items()}
        modes = ["domination", "occupy"] + ["zonecontrol"] * bool(m["phases"])
        M[name] = dict(m, zones=zones, modes=modes, title=text(m["title"]) or name.capitalize())
    return M
