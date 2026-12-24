# Former Rebel

Bring back a team shooter whose official servers were closed: on your own, with bots, or with friends on a server that any of you runs.

It was an online game, so when its servers went away the copies people had installed stopped working. This project is a new server, written from scratch, and a launcher that makes an installed copy talk to it.

> **Unofficial, free, fan project.** Not made, endorsed or supported by the makers of the game. The game and everything in it belong to their owners. If you paid for this, ask for your money back. [Legal notice and contact for rights holders](LEGAL.md).

## Thank you

To everybody who made this game: designers, programmers, artists, animators, musicians, testers, and those who looked after its servers and its players. You made something fast, bright and fun, and it left a mark on those of us who played it.

This project comes from that affection and from nothing else. It is not a protest or a business, and it does not try to take credit for your work: everything that makes the game worth coming back to is yours. We only want to be able to play one more match, and to keep it from being forgotten.

## What you need

- Windows 10 or 11, 64 bits.
- **Your own installed copy of the game**, in its last version. If you have it, the installer recognises it. It is tested with the one whose `version.txt` reads `main_D6126914_C6126671_S6126854_1963_S3_1_CM5`. This project does not include it, does not say where to get it and does nothing without it.
- About 1 GB free (2 GB if you want the pictures of the game in the launcher), and an internet connection the first time.

## Start

1. Download the ZIP of the [latest release](../../releases) and unzip it wherever you like.
2. Double-click **`Former Rebel.bat`**. If Python 3.13 is missing, it offers to install it.
3. Press **Install** and wait for the six lights to turn green, a few minutes the first time. Then, **PLAY**.

| File | What it opens |
|---|---|
| `Former Rebel.bat` | The player's launcher: match, weapons, skins, faction, profile |
| `Former Rebel Server.bat` | The server window: opens a match for others and runs it |
| `Former Rebel Master.bat` | Optional: a list of open servers for a community |

Guides: [playing](docs/PLAYING.md) · [hosting a server](docs/HOSTING.md) · [how it works](docs/HOW_IT_WORKS.md) · [translating](docs/TRANSLATING.md) · [contributing](CONTRIBUTING.md)

## What works

- Three modes (Domination, Occupy, Zone Control) on 32 maps, up to 12 players, with bots that fill the gaps.
- The 37 weapons with their attachments and skins, nine factions with their characters, outfits, abilities and ultras.
- The original menus for changing loadout and faction between lives, scoreboard, score notices, medals and end screens.
- Windows in English, Spanish, French, German, Italian and Brazilian Portuguese.

It is young software: so far everything has been tested on a single computer, not yet between two over a real network. Of the maps, only Midway, Daytona, Zoo, Times Square, Meltdown and Signal have been played; the other 26 are new and have only been checked without the game. [Reports](../../issues) are very welcome.

## What it changes on your computer

- **Five files in the game folder** are placed, keeping the originals next to them: the platform library, which is built on your computer from [client/local_client.cpp](client/local_client.cpp), and three certificates and a key, also made on your computer. **Uninstall**, in the launcher, puts the originals back.
- **While the game is open**, that library sends its connections to your computer instead of the closed servers and makes it accept your own certificates. The launcher also changes a few values in the memory of the running game, to do what the original server used to order. The program file of the game is not modified.
- **When installing, it opens the game once** to read from its memory about 1.3 MB of its 239 MB program: the names and tables it needs, the routine that opens the game's files, and the ones that write seven messages. On disk the program is packed and those parts cannot be read there. It first checks that it is exactly the version it knows, only reads, and closes the game as soon as it finishes, also if something fails. Those parts are used in memory while installing and are never written to disk.
- **What it reads from your copy** (names, statistics and maps) stays in the folder `data`, on your computer. There is no code of the game in it.
- **Pictures and 3D weapons are optional, and off until you ask for them.** The launcher works without them. If you turn them on, in **Installation**, the game opens once more and they are taken from your copy to the folder `assets`, about 1.2 GB, only for you; turning them off erases them.
- Once installed, the project does not read the game's files with its routine again.
- Nothing touches Windows' own settings, certificates or `hosts` file. There are no accounts or telemetry.
- **On opening, the launcher asks GitHub whether there is a new release**, without sending anything about you, and offers to install it. Nothing is downloaded until you say so, and it can be turned off in **Installation**.

## What is not here

No file, picture, text, sound or piece of code of the game; only the names and numbers needed to talk to it. Everything else is read, on each computer, from the copy its owner already has. It gives no access to any service in operation.

Please keep it that way: do not upload game files, or folders `data`, `assets` and `state`, to issues or pull requests. If you hold rights over something and believe this project affects them, see [LEGAL.md](LEGAL.md): the project will cooperate, and will be withdrawn if its owner asks.

## Licence

© 2026 the contributors of Former Rebel. [CC BY-NC-SA 4.0](LICENSE): use it, change it, share it and run your own community with it, as long as you

- say where it comes from and what you changed,
- do not make a business of it, and
- share your versions under this same licence.

What counts as a business is explained in [LEGAL.md](LEGAL.md#not-for-profit). Because of that limit it is not "open source" in the strict sense, although all its source is here. Third-party parts keep their own licences: [THIRD_PARTY.md](THIRD_PARTY.md). It comes without any warranty.
