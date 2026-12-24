# Translating

Each language is one file in `launcher/i18n`, named with its code: `pl.json`, `ja.json`, `zh-CN.json`…

1. Copy `en.json` with the new name and translate the texts on the right. Leave the keys on the left as they are.
2. `language.name` is the name of the language in the language itself.
3. Keep what is between braces: `{n}`, `{name}`… The words around them can go in any order.
4. Keys that end in `.one` and `.many` are singular and plural.
5. Check it with `py -3.13 -m tests i18n` and send a pull request.

The language appears by itself in both windows. What is missing comes out in English while you work.

Names of weapons, maps, skins and factions are not in these files: they come from the player's copy of the game, in the languages it brings.
