# Security

## What to know before playing with others

- The game is old software that no longer gets fixes. Join servers, and admit players, of people you trust.
- Prefer a private network (Tailscale, WireGuard) to opening ports on the router. Always set a password if others can reach the server.
- The launchers and the control of the server only listen on the computer itself and ask for a key that changes every time. The server only listens where you tell it to; by default, only on the computer itself.
- Keys and certificates are made on each computer and never leave it. They are not added to Windows. The only key placed in the game folder is one the game asks for and nothing else uses. Do not share the `.pem` files of the folder `state`.
- Passwords are kept as plain text in `state/`. Do not reuse one of yours.
- The launcher only looks for new releases in the repository it came from. It checks that the download is the file GitHub announces, and installs it only when you press the button. Whoever controls that repository controls what is installed: turn it off in **Installation** if you prefer to look by yourself.
- Download the project only from its repository. There are no binaries in it: the library is built on your computer from the source you can read, with a compiler downloaded from PyPI.

## What is kept about other people

The server keeps on the computer that runs it, in `state/`, the names and network addresses of those who join: in its logs, which start again each time, and in the list of bans, until they are lifted. A master server only keeps the addresses of the servers announced on it. None of it is sent to this project, which has no servers of its own.

## Reporting a vulnerability

Please do not open a public issue: use **Security → Report a vulnerability** in the repository. Things such as making the helper or the server run something they should not, reading files, or joining without the password are the most important.
