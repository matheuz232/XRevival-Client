# Hosting a server

The server does not open the game, but it needs the tables read from a copy of it. Install the project first with `Former Rebel.bat` on that computer.

1. Double-click `Former Rebel Server.bat`. If it asks, press **Prepare this computer**.
2. **Maps:** mode, map and rotation. **Settings:** name, password, seats, bots and who can join.
3. **Open server.** Windows may ask whether to let Python through the firewall.
4. Give the others the address shown in **Match**, and the password.

The **Match** page shows the score and everybody in it. Click a player to move, warn, remove or ban them. The server stays open when you close the window; open it again to close the server. Bans are by address, so they affect everybody in the same house.

To update, close the server and its window and open `Former Rebel.bat`: see [playing](PLAYING.md).

## From outside your home

- **Recommended:** a private network between you, such as Tailscale or WireGuard. Nothing is exposed to the internet.
- Otherwise, open TCP ports **11010** and **11020** on the router, always with a password. Read [SECURITY.md](../SECURITY.md) first.

Never forward 80, 443, 8080, 9443, 11000–11002 or 11030: they are only for the computer itself, and only listen there.

## Being fair to everybody

- Do not charge for playing, for seats or for advantages, nor use the names or logos of the game or of its makers to announce the server.
- Do not hand out copies of the game, nor links to them.
- Your server sees the name and the network address of those who join. Do not publish them.

Why, in [LEGAL.md](../LEGAL.md).

## Without the window

```
py -3.13 -m server.standalone [SETTINGS.json]
```

Without a file it uses `state/server.json`, created the first time:

| Setting | Meaning |
|---|---|
| `title`, `password` | Name and password (empty: none) |
| `listen` | Address it listens on: `127.0.0.2` only this computer, `0.0.0.0` the whole network |
| `mode`, `arena` | `domination`, `occupy` or `zonecontrol`; the short name of the map (below) |
| `rotation` | `[["domination", "zoo"], …]`; empty repeats the same map |
| `minutes`, `limit`, `warmup` | Duration and points (`null`: those of the mode); seconds of warm-up |
| `seats`, `teams` | Players at once (up to 12); `share_out` or `together` against the bots |
| `allies`, `rivals`, `level`, `rival_faction` | Bots: size of the teams, difficulty 1–3, faction or `-1` for any |
| `master` | Address of the master server to announce it on (empty: none) |

**Maps**, in three groups. Within a group the match changes map at once; to go to another group, everybody's game closes and opens again by itself, which takes about a minute.

- `midway`, `daytona`, `zoo`, `times`, `foundry`, `signal`, `jorvik`
- `arena`, `attica`, `dumbo`, `echelon`, `emporium`, `liberty`, `mayday`, `nudleplex`, `pueblito`, `showtime`, `clubhouse`, `rockefeller`, `waterfront`, `airspace`, `mykonos`, `barrio`
- `westend`, `forest`, `killstar`, `razia`, `skellcity`, `carlyle`, `skellcomplex`, `esperanza`, `himalaya`

Zone Control is only played on `midway`, `daytona`, `zoo`, `times`, `foundry`, `signal`, `jorvik`, `skellcomplex`, `esperanza` and `himalaya`.

## Master server

A list of open servers for a community. It does not see or touch the matches. Open it from **Settings**, with `Former Rebel Master.bat`, or with `py -3.13 -m server.master [ADDRESS] [PORT]`. It listens on port 11040. Whoever announces a server there publishes its address.
