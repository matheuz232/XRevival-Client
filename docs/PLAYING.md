# Playing

## Installing

1. Double-click `Former Rebel.bat`.
2. If the game is not found by itself, press **Choose folder** and pick the one where it is installed.
3. Press **Install**. It downloads the Python components that are missing and a 100 MB compiler that is erased at the end, builds the local library and the certificates, copies five files into the game, opens and closes the game once to read it, and prepares the maps. It takes a few minutes.

The launcher shows names instead of pictures. If you want those of the game, with the weapons in 3D, choose **Installation → Pictures of the game → From my copy**: the game opens and closes once more, and they are taken from your own copy. It takes about four minutes and 1.2 GB in the folder `assets`. They are only for you: do not share that folder. **Without them** erases them.

To undo it: **Installation → Uninstall**, and then delete the folder of the project and `%LOCALAPPDATA%\FormerRebel`.

## Updating

When there is a new version, the launcher shows it at the top. Press it to see what changes and to install it: it takes a few seconds and the launcher opens again. Settings, loadouts and what was read from the game stay. If the new version needs to prepare something again, **Install** says so.

- Close the game and the server first.
- **Installation → Look for new versions** turns the check off.
- By hand: download the ZIP of the new release and unzip it over the folder of the project.
- The files of the previous version are kept in `state/previous_version`.

## The launcher

- **Play:** mode, map, bots, warm-up and duration. **PLAY** takes a little over a minute and goes straight into the match.
- **Armory:** weapons with their skins and attachments, in 3D if you have the pictures. The official loadouts only take changes of attachments and skin; your own ten are put together from scratch.
- **Factions:** character, outfit and ability.
- **Profile:** name, avatar and language.

With the match open, skins and outfits change at once; weapons, attachments and faction, when you respawn. **Change match** moves to another mode or map without restarting; for some maps the game closes and opens again by itself, and the launcher says so before.

## Joining somebody's server

In **Play → On another server**, type the address and the password they gave you. The mode, the map and the bots are set by that server. **Look for servers** shows the ones announced on a master server, if somebody gave you the address of one.

Only join servers of people you trust: see [SECURITY.md](../SECURITY.md).

To play on a server opened on your own computer, use the address shown in its **Match** page (`127.0.0.2` when it only admits this computer).

## Modes

| Mode | How to win | Time |
|---|---|---|
| Domination | Three zones, each one you hold gives points. First to 750 | 10 min |
| Occupy | One zone that moves every minute. First to 250 | 5 min |
| Zone Control | One side attacks five zones in order, the other defends them. Each zone taken adds time | 3 min |

## Keys

| Key | What it does |
|---|---|
| E | Ability |
| Q | Ultra, once charged |
| G | Grenade, or the second ability if you carry both |
| F | Pick up a weapon from the ground. When dead, respawn |
| Space | Jump. Running towards a high edge, climb |
| C, Z | When dead: change loadout, change faction |
| Tab | Scoreboard |

These are the default keys of the game.

## If something goes wrong

| What happens | What to do |
|---|---|
| The game closes while loading | Usually the graphics driver stopped responding; the launcher says so and tries again. Close other programs that use the graphics card, or lower the graphics settings |
| It stutters | The graphics memory is full. The launcher names the program that uses most of it |
| "Something is already using the ports…" | Another server or the game is still open. Ports: 80, 443, 8080, 9443, 11000–11002, 11010 and 11020 |
| "No server answers at…" | Wrong address, closed server, or a firewall on the other side |
| Windows does not allow writing | Close the launcher and open it with "Run as administrator" to install |
| Anything else | The folder `state` has the logs. Before sharing one, check that it has no names or addresses you do not want to publish. Never share the `.pem` files or `admin.token` |
