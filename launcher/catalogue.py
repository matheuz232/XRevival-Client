"""Everything there is to choose from, for the two windows: names in the language of the window (from the player's own copy of the game) and which picture shows each thing."""

import functools

from launcher import i18n
from server import attachments, cosmetics, loadouts, modes, tables, weapons

UI = "battlecat/baked/ui/"
LOOSE = UI + "loose images/"
PREVIEWS = LOOSE + "previews/"
# factions that can be played, in the order of the window: colour
FACTIONS = {0: "#ff7a1f", 1: "#9a6bff", 2: "#22d3c5", 7: "#ffc33d", 4: "#46e08a", 5: "#ff3fb4", 8: "#4cc9ff", 9: "#ff3b41", 11: "#ffd000"}
# how the item of an ability ends -> its picture; the names of the files do not match those of the items
ABILITY_PICTURES = {
    "skill_dronestrike": "ui_skill_cleaner_incinerator_drone",
    "skill015": "ui_skill_cleaner_immolation",
    "techhack": "ui_skill_fac006_skill01",
    "skill020": "ui_skill_fac006_skill020",
    "skill018_v2": "ui_skill_fac003_skill018",
    "skill019_v2": "ui_skill_fac003_skill019",
    "skill005": "ui_skill_fac008_skill_005",
    "skill_gas": "ui_skill_outcast_caustic_cure",
    "activecamo": "ui_skill_spy_active_camo",
    "skill011": "ui_skill_spy_pulse_dart",
    "turretdefault": "ui_skill_fac005_ballistic_turret",
    "missilerain": "ui_skill_fac005_grenade_launcher",
    "barriershield_cylinder": "ui_skill_mag_barrier",
    "skill008": "ui_skill_lmb_arc_shield",
    "skill022": "ui_skill_fac010_skill022",
    "skill021": "ui_skill_fac010_skill021",
    "skill016": "ui_skill_fac012_barbedwire",
    "skill017": "ui_fac012_ads",
}
GRENADES = ("frag", "sticky", "emp", "flashbang", "proximity_mine")
RARITIES = ("Legendary", "Epic", "Rare", "Common")
SUMS = ("Rate of Fire", "Short Range")  # what the attachments add, for the figures under the weapon


def name(guid):
    return tables.text(guid, i18n.language()).removeprefix("TEMP ")  # some texts were left marked as unfinished


def _best_first(row):
    return RARITIES.index(row["rarity"]) if row["rarity"] in RARITIES else len(RARITIES), row["name"]


def _picture(d):
    return (d.get("icon") or "").lower() or None


def _ability(uid):
    d = tables.load("weapons")[uid]
    drawing = next((v for k, v in ABILITY_PICTURES.items() if d["id"].lower().removesuffix("_item").endswith(k)), None)
    return dict(name=name(d["title"]) or d["id"], about=name(d["about"]), picture=drawing and f"{LOOSE}skill renders/{drawing}.dds")


@functools.lru_cache(1)
def grenades():
    """{object: picture}, the ones of the official loadouts"""
    W = tables.load("weapons")
    used = dict.fromkeys(e["grenade"] for e in tables.load("loadouts"))
    return {u: f"{LOOSE}grenade renders/ui_grenade_{next((g for g in GRENADES if g in W[u]['id'].lower()), 'frag')}.dds" for u in used}


def _finished(d):
    """the game also brings unfinished things, with no name or with one that starts with TEMP"""
    title = tables.text(d["title"])
    return bool(title) and not title.startswith("TEMP")


def skins_of(weapon):
    """the ones that can be shown"""
    return {u: d for u, d in cosmetics.SKINS.items() if d["weapon"] == weapon and (d["model"] or d["paint"]) and d["playable"] and _finished(d)}


def outfits_of(character):
    return {u: d for u, d in cosmetics.outfits_for(character).items() if _finished(d) and not d["id"].endswith("_pres")}


def _attachment(uid):
    d = tables.load("attachments").get(uid) or {}
    return dict(uid=uid, name=name(d.get("title")) or d.get("id"), picture=_picture(d), effects=attachments.summary(uid))


def _weapon(uid, group):
    d = weapons.sheet(uid)
    slots = []
    for kind in attachments.SLOTS:
        fit = attachments.fits(uid, kind)
        if fit:
            slots.append(dict(kind=kind, attachments=[_attachment(m) for m, *_ in fit]))
    return dict(name=name(d["title"]) or d["id"], group=group, range=d["ranges"][0], rpm=d["rpm"], slots=slots)


def _faction(number, has_picture):
    f = tables.load("factions")[str(number)]
    model = f["model"]
    backdrops = [f"{PREVIEWS}ui_preview_faction_{x}.dds" for x in (tables.text(f["title"]).lower(), model)]  # some go by their name, others by their number
    people = []
    for c in f["characters"]:
        outfits = [dict(uid=u, name=name(d["title"]), about=name(d["about"]), rarity=d["rarity"], picture=_picture(d)) for u, d in outfits_of(c["id"]).items()]
        busts = [f"{PREVIEWS}{model}/ui_preview_{c['id']}.dds"] + [f"{UI}characters/player_gear_icon_{c['id']}_{v}.dds" for v in ("var01", "v001")]
        people.append(dict(name=name(c["title"]), picture=next(filter(has_picture, busts), busts[0]), outfits=sorted(outfits, key=_best_first)))
    return dict(
        id=number,
        name=name(f["title"]),
        color=FACTIONS[number],
        emblem=f"{PREVIEWS}{model}/ui_preview_{model}.dds",
        backdrop=next(filter(has_picture, backdrops), backdrops[-1]),
        abilities=[_ability(u) for u in f["skills"]],
        ultra=_ability(f["ultra"]),
        people=people,
    )


def _map_picture(m):
    """its photo; the maps that were never finished have none: the drawing of its first floor"""
    floors = [f for f in m["floors"] if f and "placeholder" not in f]
    return (m["picture"] or next(iter(floors), "")).lower() or None


def maps():
    """world = which of the parts of the game it is in: going to another one closes the game and opens it again"""
    listed = tables.load("maps")
    worlds = list(dict.fromkeys(m["world"] for m in listed.values()))
    rows = [
        dict(id=k, name=name(m["title"]) or k.capitalize(), picture=_map_picture(m), modes=modes.MAPS[k]["modes"], world=worlds.index(m["world"]))
        for k, m in listed.items()
    ]
    return sorted(rows, key=lambda m: m["name"])


def play_modes():
    """their names and explanations are texts of the window: mode.ID and mode.ID.about"""
    return [dict(id=k, limit=v[3], minutes=v[4]) for k, v in modes.MODES.items()]


def everything(has_picture=lambda picture: True):
    """what does not change while the window is open. has_picture(name) tells whether the game brings that file"""
    listed = {u: group for group, uids in tables.weapon_groups().items() for u in uids}
    skins = {}
    for u in listed:
        rows = [dict(uid=k, name=name(d["title"]), about=name(d["about"]), rarity=d["rarity"], picture=_picture(d)) for k, d in skins_of(u).items()]
        skins[u] = sorted(rows, key=_best_first)
    return dict(
        weapons={u: _weapon(u, group) for u, group in listed.items()},
        groups=list(tables.weapon_groups()),
        grenades=[dict(uid=u, name=name(tables.load("weapons")[u]["title"]), picture=picture) for u, picture in grenades().items()],
        skins=skins,
        factions=[_faction(n, has_picture) for n in FACTIONS],
        modes=play_modes(),
        maps=maps(),
    )


def _carried(uid, number, choice):
    fitted = attachments.fitted(uid, number, choice)
    more = {effect: 1 + attachments.add_up(fitted, effect, "percent") for effect in SUMS}
    d = weapons.sheet(uid)
    return dict(
        uid=uid,
        attachments=[m for m, *_ in fitted if attachments.ATTACHMENTS[m]["kind"] != cosmetics.KIND],
        skin=(choice.get("skins") or {}).get(uid),
        bullets=attachments.clip(uid, fitted),
        reserve=attachments.reserve(uid, fitted),
        damage=attachments.damage(uid, fitted, 0),
        head=attachments.damage(uid, fitted, 0, True),
        rpm=round(d["rpm"] * more["Rate of Fire"]),
        range=round(d["ranges"][0] * more["Short Range"]),
    )


def carried_loadouts():
    """official loadouts (0-5) and the player's own (from loadouts.BASE), with what each weapon carries now"""
    choice, rows = attachments.selection(), []
    official = tables.load("loadouts")
    for n in [*range(len(official)), *range(loadouts.BASE, loadouts.BASE + loadouts.N)]:
        own = n >= loadouts.BASE
        title = loadouts.NAMES[n - loadouts.BASE] if own else name(official[n]["title"])
        guns = [_carried(u, n, choice) for u in attachments.weapons_of(n)]
        rows.append(dict(number=n, own=own, name=title, grenade=attachments.loadout(n)["grenade"], weapons=guns))
    return rows
