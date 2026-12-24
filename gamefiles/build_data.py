"""Builds data/*.json from the installed game: weapons, attachments, factions, maps, texts...

Nothing in data/ is distributed: every table comes from the copy of the game of whoever runs this.
The installer runs it."""

import csv
import io
import re

import paths
from gamefiles import bv2, image, juice, level, nav
from gamefiles.archive import Archive

WEAPONS = "hunter/game system data/fruit/weapon/weapon.fruit"
FACTIONS = "pegasus/game system data/fruit/class/faction_defines.fruit"
CHARACTERS = "battlecat/game system data/juice/faction/faction_characters.juice"
LOADOUTS = "pegasus/game system data/juice/class/player_default_loadouts.juice"
MAP_SHEETS = "hunter/game system data/juice/organizedpvp/"
MAP_LAYERS = "pegasus/game system data/juice/organizedpvp/pvpmapweather.juice"
ULTRAS = "battlecat/skillscript/skill_ultimate_"
PACKS = "hunter/localization/packages/"
LANGUAGES = {
    "en": "english", "es": "spanish", "es-419": "latam", "fr": "french", "de": "german", "it": "italian", "pt-BR": "brazilianportuguese", "pl": "polish", "ru": "russian",
    "uk": "ukrainian", "tr": "turkish", "ar": "arabic", "ja": "japanese", "ko": "korean", "zh-CN": "simplifiedchinese", "zh-TW": "traditionalchinese",
}  # fmt: skip
SCRIPT = re.compile(r"^\s*SkillScript\s+(\"[^\"]+\"|\S+)\s+<\s*uid=([0-9A-F]{32})", re.M)
STYLE = re.compile(r"<[^>]+>")


def _wanted(name):
    if name.endswith((".locpack", ".mskillscriptjuice", ".menvironment", ".mpvpmap")) or name in (WEAPONS, FACTIONS):
        return True
    if name.startswith(ULTRAS) and name.endswith(".mskillscriptgraph"):
        return True
    return "/juice/" in name or name.startswith(tuple(map(level.folder, level.WORLDS))) or nav.INDEX.fullmatch(name)


def _tags(sheet):
    return [x.value for x in (sheet.items if sheet is not None else [])]


class Builder:
    def __init__(self, archive):
        self.archive = archive
        self.lib = juice.Library(archive, [n for n in archive if "/juice/" in n], nested=("AttributeDefinition",))
        self.lib.defaults = juice.defaults(self._source(WEAPONS))
        self.groups = juice.enum(self._source(WEAPONS), "WeaponGroups")
        self.text_ids = set()
        self.models = {}  # uid of a character: facNNN_charNNN, the name of its file
        for n in archive:
            if n.endswith(".mcharacter"):
                model = re.sub(r".*/|\.\w+$", "", n).replace("fac10_", "fac010_")
                self.models.update({s.uid: model for s in juice.parse(self._source(n)) if s.uid})

    def _source(self, name):
        return self.archive.read(name).decode("utf-8", "replace")

    def _kind(self, kind):
        return [s for s in self.lib.by_kind.get(kind, []) if s.uid]

    def _titles(self, sheet, title="myUIName", about="myDescription"):
        found = {"title": self.lib.text(sheet, title), "about": self.lib.text(sheet, about)}
        self.text_ids.update(x for x in found.values() if x)
        return found

    def attachments(self):
        table = {}
        for s in self._kind("WeaponModifierItem"):
            tags = _tags(self.lib.get(s, "myModTags"))
            if not tags or s.name.startswith("s_mod"):
                continue
            effects = []
            for bonus in self.lib.items(s, "myAttributeBonuses"):
                attribute = self.lib.by_uid.get(self.lib.value(bonus, "myAttributeUID", ""))
                if attribute is None:
                    continue
                if bonus.kind == "BonusModifier":
                    how, value = "multiply", self.lib.number(bonus, "myModifier")
                else:
                    how, value = "percent" if self.lib.value(attribute, "myBonusType") == "Percentage" else "add", self.lib.number(bonus, "myValue")
                title = self.lib.text(attribute, "myUIName")
                self.text_ids.add(title)
                effects.append([attribute.name, how, value, title])
            icon = self.lib.value(s, "myIcon")
            table[s.uid] = {"id": s.name, **self._titles(s), "tags": tags, "effects": effects, "icon": icon, "model": self.lib.value(s, "myGraphObject")}
        return table

    def paint(self, s):
        """How a skin colours the weapon, for the viewer of the launcher: a picture that repeats, or one whose channels take three colours."""
        numbers = lambda field, axes: [self.lib.number(s, field + axis, 1.0) for axis in axes]
        picture, pattern = self.lib.value(s, "myTileableTexture"), self.lib.value(s, "myChannelPatternTexture")
        if picture:
            return {"picture": picture, "tint": numbers("myTileableTextureTint", "XYZ"), "scale": numbers("myTileableTextureScale", "XY")}
        if pattern and "default_black" not in pattern.lower():
            colors = [f"#{int(self.lib.value(s, f'myColor{n}') or '0', 16) & 0xFFFFFF:06x}" for n in (1, 2, 3)]
            return {"pattern": pattern, "colors": colors, "scale": numbers("myPatternScale", "XY")}
        return None

    def skins(self):
        table = {}
        for s in self._kind("WeaponSkinItem"):
            weapons = [x.target_uid for x in self.lib.items(s, "myApplicableWeapons") if x.target_uid]
            if weapons:
                look = {"icon": self.lib.value(s, "myIcon"), "model": self.lib.value(s, "myParentItemGraphObjectOverride")}
                table[s.uid] = {
                    "id": s.name,
                    **self._titles(s),
                    "weapon": weapons[0],
                    "rarity": self.lib.value(s, "myRarity"),
                    "playable": self.lib.value(s, "myIsPlayableSkin", "TRUE") == "TRUE",
                    **look,
                    "paint": self.paint(s),
                }
        return table

    def weapons(self, attachments):
        table = {}
        for s in self._kind("WeaponItem"):
            w = self.lib.target(s, "myWeapon")
            number = lambda field: self.lib.number(w, field)
            sockets = []
            for x in self.lib.items(s, "myItemSockets"):
                sockets.append([self.lib.value(x, "mySocketIO"), _tags(self.lib.get(x, "myModTags"))])
            fits = []
            for x in self.lib.items(self.lib.get(s, "myWeaponLevelingInfo"), "myAttachmentLevelRequirementList"):
                uid = self.lib.target_uid(x, "myChildItem")
                if uid in attachments:
                    tags = set(attachments[uid]["tags"])
                    socket = next((i for i, (_, accepted) in enumerate(sockets) if tags & set(accepted)), None)
                    fits.append([uid, socket, int(self.lib.number(x, "myRequiredLevel", 1))])
            group = self.lib.value(w, "myWeaponGroup", "NotSet")
            table[s.uid] = {
                "id": s.name, **self._titles(s), "group": group, "playable": self.lib.value(s, "myIsPlayableWeapon") == "TRUE",
                "damage": [number("myDamageShortRange"), number("myDamageMediumRange"), number("myDamageLongRange")], "ranges": [number("myShortRange"), number("myMediumRange")],
                "head": number("myDamageMultiplierHead"), "rpm": int(number("myRPM")), "clip": int(number("myClipSize")), "spare_clips": int(number("myReserveAmmoClipCount")),
                "sockets": sockets, "attachments": sorted(fits, key=lambda f: f[2]), "model": self.lib.value(w, "myGraphObject"),
                "script": self.lib.target_uid(s, "myUseSkillScript"), "module": self.lib.target_uid(s, "mySkillWeaponModifierItem"),
            }  # fmt: skip
        return table

    def loadouts(self):
        found = []
        for s in juice.parse(self._source(LOADOUTS)):
            if s.kind != "PlayerLoadout" or not s.uid:
                continue
            uid = lambda field: self.lib.target_uid(s, field)
            uids = lambda field: [x.target_uid for x in self.lib.items(s, field) if x.target_uid]
            found.append({
                "uid": s.uid, "id": s.name, **self._titles(s, "myName"), "primary": uid("myPrimaryWeapon"), "primary_attachments": uids("myPrimaryWeaponAttachments"),
                "secondary": uid("mySideArmWeapon"), "secondary_attachments": uids("mySideArmWeaponAttachments"), "skill": uid("myPrimarySkillItem"), "grenade": uid("myGrenadeItem"),
                "texts": [self.lib.original_text(s, field) for field in ("myName", "myDescription")],
                "textures": [self.lib.value(s, field) for field in ("myPrimaryWeaponTexture", "mySideArmWeaponTexture")],
            })  # fmt: skip
        return found

    def outfits(self):
        table = {}
        for s in self._kind("ArmorItem"):
            wearer = next((self.models[x.target_uid] for x in self.lib.items(s, "myApplicableCharacters") if x.target_uid in self.models), None)
            if wearer:
                look = {"icon": self.lib.value(s, "myUITexture"), "model": self.lib.value(s, "myMaleVisualGearName")}
                table[s.uid] = {"id": s.name, **self._titles(s), "character": wearer, "rarity": self.lib.value(s, "myRarity"), **look}
        return table

    def factions(self):
        """Factions by their number, with abilities and characters."""
        numbers = juice.enum(self._source(FACTIONS), "PlayerFactions")
        teams = {}
        for listed in juice.parse(self._source(CHARACTERS)):
            faction = listed.child("myFaction")
            teams[faction.value if faction is not None else numbers[0]] = [self.lib.by_uid.get(x.target_uid) for x in listed.child("myCharacters").items]
        table = {}
        for n in self.archive:
            if not n.endswith(".mfaction"):
                continue
            for s in juice.parse(self._source(n)):
                if s.kind != "PlayerFactionInfo":
                    continue
                number = numbers.index(self.lib.value(s, "myFaction", numbers[0]))
                skills = [self.lib.target_uid(self.lib.by_uid.get(x.target_uid), "mySkillItem") for x in self.lib.items(s, "mySkills")]
                team = []
                for c in filter(None, teams.get(numbers[number], [])):
                    path = self.lib.value(c, "myDefaultOutfit")  # the unfinished prototype has none
                    outfit = self.lib.named(re.sub(r".*/|\.\w+$", "", path), "ArmorItem") if path else None
                    team.append({"uid": c.uid, "id": self.models[c.uid], **self._titles(c), "outfit": outfit and outfit.uid})
                titles = {**self._titles(s, "myName"), "model": re.search(r"fac\d+", n)[0]}
                table[str(number)] = {
                    "id": s.name,
                    **titles,
                    "skills": [x for x in skills if x],
                    "ultra": self.lib.target_uid(s, "myUltimateSkillItem"),
                    "characters": team,
                }
        return dict(sorted(table.items(), key=lambda kv: int(kv[0])))

    def medals(self):
        def kind(s):
            found = re.search(r"ui_medal_(\w+)\.dds", self.lib.value(s, "myIconTexture") or "", re.I)
            return found[1].lower() if found else ""

        weapon = [[s.uid, kind(s), self.lib.target_uid(s, "myWeaponType")] for s in self._kind("WeaponMasteryMedal")]
        return {"match": [[s.uid, kind(s)] for s in self._kind("Medal")], "weapon": weapon}

    def scripts(self):
        table = {}
        for n in self.archive:
            if n.endswith(".mskillscriptjuice"):
                for name, uid in SCRIPT.findall(self._source(n)):
                    table[name.strip('"').lower()] = uid
        return table

    def environments(self):
        table = {}
        for n in self.archive:
            if n.endswith(".menvironment"):
                found = next((x for x in reversed(bv2.read(self.archive.read(n))) if isinstance(x, dict) and isinstance(x.get("uid"), tuple)), None)
                if found:
                    table[n] = bv2.uid(found["uid"])
        return table

    def layers(self):
        """{map, in lower case: (its layers with everything, its layers with less scenery)}"""
        uids = lambda sheet, field: [x.value.split()[-1] for x in sheet.child(field).items]
        table = {}
        for x in juice.parse(self._source(MAP_LAYERS))[0].items:
            if x.kind == "PvPMapWeatherData" and x.child("myWeather") is None:  # the others are for holidays
                always = uids(x, "myLayersToLoad")
                full, light = always + uids(x, "myLoadLayersHighEnvironmentQuality"), always + uids(x, "myLoadLayersLowEnvironmentQuality")
                table[x.child("myMap").target.lower()] = full, light
        return table

    def ultra(self):
        """What charges the Ultra: {most, always: {event: [points, least seconds between two]}, modes: {mode: the same}}"""
        rules = self.lib.by_kind["UltimateSettings"][0]
        charge = rules.child("myUltimateChargeSettings")

        def events(x):
            of = lambda e, field, default: float(self.lib.value(e, field, default))
            return {
                self.lib.value(e, "myEventType"): [of(e, "myChargeValue", 0), of(e, "myInterval", 1)] for e in self.lib.items(x, "myUltimateChargeDataList")
            }

        by_mode = {self.lib.value(x, "myPvPGameModeType"): events(x) for x in self.lib.items(charge, "myUltimateChargeDataForGameModeList")}
        return {"most": int(self.lib.value(rules, "myDefaultUltimateMaxCharge")), "always": events(charge), "modes": by_mode, "pulses": self.pulses()}

    def pulses(self):
        """{script of an Ultra: node of the script it runs that looks for rivals again and again, and waits for the server each time}"""

        def numbered(x):
            """the low numbers come in a list; the high ones, apart"""
            pairs = [(i, n) for i, n in enumerate(x) if n] if isinstance(x, list) else [(int(i), n) for i, n in x.items() if i != ""]
            return pairs + (numbered(x[""]) if isinstance(x, dict) and "" in x else [])

        def nodes(name):
            root = next(x for x in reversed(bv2.read(self.archive.read(name))) if isinstance(x, dict) and "nodesById" in x)
            return numbered(root["nodesById"])

        of = lambda name, kind: [(i, n) for i, n in nodes(name) if n["type"] == "SkillScript:" + kind]
        table = {}
        for name in self.archive:
            if not name.startswith(ULTRAS) or not name.endswith("_equip.mskillscriptgraph"):
                continue
            runs = [n["filename"].replace("juice", "graph").lower() for _, n in of(name, "RunSkillScript")]
            if len(runs) == 1 and runs[0] in self.archive:  # the server knows the name of the first script one runs, not of the others
                for i, _ in of(runs[0], "CreatePulse"):
                    table[SCRIPT.search(self._source(name.replace("graph", "juice")))[2]] = i
        return table

    def maps(self):
        """Uid, name, pictures and layers of the maps, and which navigation mesh is theirs."""
        table, layers, meshes = {}, self.layers(), {}
        for index in nav.indexes(self.archive).values():
            meshes |= nav.find_chunks(self.archive, index)[1]
        for short, sheet in level.MAPS.items():
            s = juice.parse(self._source(f"{MAP_SHEETS}{sheet}.mpvpmap"))[0]
            floors = [self.lib.value(x, "myTexture") for x in self.lib.items(s, "myMinimapFloorImages")]
            title, uid = self.lib.text(s, "myName"), self.lib.value(s, "myUID")
            self.text_ids.add(title)
            full, light = ([uid, *more] for more in layers[s.name.lower()])
            look = {"title": title, "picture": self.lib.value(s, "myBackgroundImage"), "floors": floors}
            table[short] = {"uid": uid, **look, "layers": full, "light_layers": light, "mesh": meshes[uid]}
        return table

    def texts(self):
        """The texts used by the other tables in every language the game has."""
        wanted, table = self.text_ids - {None}, {}
        for code, language in LANGUAGES.items():
            name = f"{PACKS}{language}/menus.locpack"
            if name in self.archive.files:
                rows = csv.reader(io.StringIO(self.archive.read(name).decode("utf-8-sig", "replace")))
                table[code] = {row[0]: STYLE.sub("", row[2]).strip() for row in rows if len(row) > 2 and row[0] in wanted}
        return table


def build(tell=print):
    archive = Archive(_wanted)
    b = Builder(archive)
    tell("items")
    attachments, maps = b.attachments(), b.maps()
    tables = {
        "attachments": attachments, "weapons": b.weapons(attachments), "skins": b.skins(), "outfits": b.outfits(), "loadouts": b.loadouts(), "factions": b.factions(),
        "medals": b.medals(), "scripts": b.scripts(), "environments": b.environments(), "ultra": b.ultra(), "texts": b.texts(),
    }  # fmt: skip
    tell("maps")
    tables["maps"], tables["doors"] = level.build(archive, maps)
    for name, table in tables.items():
        paths.save_json(paths.data(name + ".json"), table)
    return tables


if __name__ == "__main__":
    image.receive()
    for name, table in build().items():
        print(name, len(table))
