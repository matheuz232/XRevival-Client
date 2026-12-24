# How it works

```
 player's computer                                         server's computer (or the same one)
 ┌─────────────────────────────────────────────┐
 │ game ── client/ library ── server/front_door │
 │   │                          login, lists    │
 │   └──────────── match (11010) ───────────────┼──────►  server/game_server ─ server/room
 │ companion/helper ─ channel (11020) ──────────┼──────►  server/bridge
 └─────────────────────────────────────────────┘
```

| Folder | What it is |
|---|---|
| `launcher/` | Installer and the two windows (`player`, `host`): Python behind, a web page in `launcher/web`, texts in `launcher/i18n` |
| `server/` | The server. `front_door` is what runs on the player's computer; `standalone` only the match |
| `companion/` | What runs next to the open game: the helper of the server, skipping the logos, watching for lockups |
| `gamefiles/` | Readers of the installed copy, used when installing. They fill `data/`, and `launcher/prepare.py` fills `assets/` with them |
| `client/` | The local platform library, in C++ |
| `tests/` | `py -3.13 -m tests` |

Not in git, because they belong to each computer: `data/` and `assets/` (read from the game), `state/` (settings, keys and logs).

## Reading the installed copy

It happens once, when pressing **Install**. The program of the game is packed on disk, so a few parts of it can only be read while it is open:

1. `launcher/install.py` checks the header of the program on disk (its date and size must be those of the known version) and opens the game.
2. `gamefiles/memory.py` checks that header again in the open process and, once the game has unpacked itself, the fingerprint of five bytes of it. If they do not match, nothing else is read. Then it waits until the game has filled in some values that the messages use: read too early, they would come out wrong.
3. It reads a fixed list of pages, about 1.3 MB, with `ReadProcessMemory`, and checks that they are right by opening the beginning of the index of the game's files with them. The game is closed in a `finally`, whatever happens.
4. Those pages stay in memory. Each reader runs in a process of its own and receives them through its standard input: `services` and `messages` take names and messages from them, `archive` and `oodle` use them to open the files of the game for `build_data`, `nav` and, only if the player asked for the pictures, `launcher/prepare.py`.

What stays on disk is the result: tables in `data/` and, if asked for, pictures and pieces of the weapons in `assets/`. Neither the pages, nor the key of the files, nor the index are written, so the launcher and the server work only with what was prepared.

## Before the match

The game expects a platform library, web services and a login. The library in `client/` answers the platform calls with a made-up local player and leads the game's connections to `127.0.0.1`. There, `front_door` greets it, `web_services` answers the parameters and the update manifest (built from the installed files, so there is nothing to download), and `proxy` with the `service_*` modules answers the login, the profile and the list of servers, which always has one: the chosen one. The addresses and identifiers the game expects are not written in the code: `gamefiles/services.py` reads them from the installed copy.

## The match

Port 11010 is TCP. The server speaks first; then comes TLS, and inside it a continuous zstd stream in each direction. A message is `varint(length << 1 | flag) + opcode + contents`.

Objects are identified with 16-byte UIDs. Messages carry indices of a table that the server fills with op26. Every connection has the same table, so op26 goes out to everybody in the same order.

Some of the most used messages, from the server unless stated:

| Opcode | What it is |
|---|---|
| 0, 2 | The game asks to enter; accepted |
| 3 | Health |
| 6 | Notices on screen |
| 13, 33, 35 | Points of a player, of the teams, sheet of a player |
| 17 | Contents of the slots: weapons, grenade, abilities |
| 26 | New entries of the UID table, and the objects that use them |
| 27, 79, 315 | Create, remove and move something in the map |
| 32 | Another player: position, posture and what they are doing |
| 34 | Kill feed |
| 36 | Answer to a movement; also teleports |
| 40 | Script of an ability (both ways) |
| 43 | Capture zone |
| 147, 155 | Enter the match, respawn |
| 190 | Loadout chosen in the menus (both ways) |
| 272, 277, 278, 282 | State of the match, limit, winners, clock |

Each module explains at the top the messages it deals with. Numbers such as `0x142ce1700` or `+0x348` are addresses and offsets in the last version of the game, kept so that others can check the finding.

Complicated messages are not written by hand: `gamefiles/messages.py` asks the game's own code, run in an emulator on the player's computer, to write them once, and saves them in `data/`. The tests use the same emulator to check that the game would read what the server builds.

## The helper

The match does not carry everything the server needs, and the original server used to order some things that are easier to do on the spot. `companion/helper.py` runs on each player's computer and tells the server the position, the choices and the loadouts. From the server it only accepts a closed list of orders with whole numbers as arguments; it cannot be told to run anything else.

The channel is TLS. The password never travels: the server sends a challenge and the helper answers with an HMAC of the password, the challenge and the certificate it sees.

## Settings for development

Environment variables, all optional. The usual ones have a place in the windows.

| Variable | What it does |
|---|---|
| `FR_GAME` | Folder of the game |
| `FR_NAME` | Name of the player |
| `FR_MODE`, `FR_MAP`, `FR_MINUTES`, `FR_LIMIT`, `FR_PREPARES` | The match and its warm-up in seconds |
| `FR_RIVALS`, `FR_ALLIES`, `FR_RIVAL`, `FR_RIVAL_*` | Bots: how many, level and behaviour (`server/bots.py`) |
| `FR_COOLDOWN`, `FR_RESPAWN` | Seconds of the abilities and the respawn |
| `FR_ULTRA` | Seconds for the ultra to fill by just waiting (0 = always full). Without it, only as in the game: kills, assists and the objective |
| `FR_SCENERY=light` | Leaves out the scenery the game keeps for good graphics cards |
| `FR_IMAGE` | Only for the tests that run the game's own code: a file with its whole program as it is in memory. The project neither makes it nor needs it |
| `FR_WINDOW_TEST=1` | The launchers print their address instead of opening a window |
