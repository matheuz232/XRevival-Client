# Changes

## 0.1.1

**After updating, press Install again.** It takes a few minutes. To play together, everybody needs this version: it does not understand 0.1.0.

Playing:

- 26 more maps, 32 in all, for every mode they were made for. They have only been checked without the game: tell us about any that goes wrong. On going to a map of another part of the game, it closes and opens again by itself.
- The edge of the capture zones is drawn on the ground, also while nobody holds them.
- Zone Control on Midway uses its real order: two zones, then one, then two.
- After dying you come back near your team and away from the rivals, at the points each map has for that.
- The ultra charges with the rules of the game: kills, assists, breaking devices and playing for the objective, instead of filling on its own in a minute.
- The ultra of Echelon lasts its 10 seconds: the game cut it halfway.
- Bots no longer glide down from high places, stop in the middle of a jump or stay on top of things.

Installing:

- The installer no longer fails while reading the game on computers where Windows has Control Flow Guard on for Python (#1).
- The installer no longer writes a copy of the running program to disk. It reads from the open game only the 1.3 MB it needs, uses them in memory and closes the game, also if something fails. The copy that 0.1.0 left is deleted when installing.
- The library placed in the game folder only works with this game: any other program that tries to load it is refused.
- The pictures and 3D weapons of the launcher are now optional, and off until you ask for them in **Installation → Pictures of the game**. Without them it shows names. They are taken from your copy once (about four minutes and 1.2 GB) and the files of the game are not opened each time. Installing erases the ones 0.1.0 made, unless you ask for them first.
- The launcher no longer copies the fonts of the game: it uses those of Windows.

## 0.1.0

First version.

- Three modes on six maps, alone with bots or with others on a server that any of you runs.
- Launcher with installer, armory, factions and profile, and a window to run a server.
- In English, Spanish, French, German, Italian and Brazilian Portuguese.
- The launcher says when there is a new version and installs it.
