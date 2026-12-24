"""launcher/i18n: every language has the same texts as the English one, with the same gaps, and the code asks for no text that does not exist."""

import glob
import os
import re

import paths
from launcher import i18n

GAP = re.compile(r"\{\w+\}")
english = i18n.strings("en")
languages = i18n.available()
assert "en" in languages and len(languages) >= 6, languages
for code, name in languages.items():
    texts = paths.load_json(os.path.join(i18n.FOLDER, code + ".json"))
    assert list(texts) == list(english), (code, set(texts) ^ set(english) or "same texts in another order")
    for key, text in texts.items():
        assert text.strip() and sorted(set(GAP.findall(text))) == sorted(set(GAP.findall(english[key]))), (code, key, text)
    print(code, name, len(texts))

asked = set()
for f in glob.glob(os.path.join(paths.ROOT, "launcher", "*.py")) + glob.glob(os.path.join(paths.ROOT, "launcher", "web", "*.js")):
    with open(f, encoding="utf-8") as h:
        code = h.read()
    asked |= set(re.findall(r"""\b(?:t|UserError|Failure)\(\s*["']([\w.-]+\.[\w-]+)["']""", code))
    asked |= {key + end for key in re.findall(r"""\bplural\(\s*["']([\w.]+)["']""", code) for end in (".one", ".many")}
assert len(asked) > 150 and asked <= set(english), asked - set(english)
assert i18n._closest("es-MX") == "es" and i18n._closest("pt-PT") == "pt-BR" and i18n._closest("xx") is None
print("all fine")
