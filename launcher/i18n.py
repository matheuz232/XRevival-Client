"""The texts of the two windows. Each language is one file, i18n/CODE.json; whatever is missing there comes out in English.
The names of weapons, maps, skins... are not here: they come in every language from the player's own copy of the game."""

import ctypes
import functools
import glob
import locale
import os

import paths

FOLDER = os.path.join(paths.ROOT, "launcher", "i18n")
SETTING = paths.state("language.json")


@functools.lru_cache(None)
def _file(code):
    return paths.load_json(os.path.join(FOLDER, code + ".json"), {})


@functools.lru_cache(1)
def available():
    """{code: its own name}"""
    codes = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(FOLDER, "*.json")))
    return {c: _file(c).get("language.name", c) for c in codes}


def _closest(code):
    """es-MX -> es-419 or es; None when there is nothing similar"""
    code = code.replace("_", "-")
    base = code.split("-")[0]
    return next((c for c in (code, base) if c in available()), next((c for c in available() if c.split("-")[0] == base), None))


@functools.lru_cache(1)
def of_windows():
    try:
        return _closest(locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "en")) or "en"
    except AttributeError:  # not on Windows
        return "en"


def chosen():
    """what was picked by hand, or "" to follow Windows"""
    code = paths.load_json(SETTING, {}).get("language", "")
    return code if code in available() else ""


def language():
    return chosen() or of_windows()


def choose(code):
    paths.save_json(SETTING, {"language": code if code in available() else ""})


def strings(code=None):
    return {**_file("en"), **_file(code or language())}


def t(key, **values):
    """the text of that key in the language of the window"""
    text = strings().get(key, key)
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text
