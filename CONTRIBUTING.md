# Contributing

Bug reports, translations and code are welcome.

## One rule above all

**Nothing of the game goes in this repository**: no files, pictures, sounds, texts, extracted tables, captures of the original servers' traffic, memory images or decompiled code. Describe what you found in your own words and write your own code. `py scripts/check_clean.py` looks for the obvious slips, and runs on every pull request.

Nor anything that comes from somebody who was not free to give it: leaked code or documents, or what you know from having worked for the makers of the game or under a confidentiality agreement. If that is your case, please do not write code for the parts that talk to the game.

Out of scope: anything meant for games in operation, for other people's accounts, for getting copies of the game, for cheating or for charging players. See [LEGAL.md](LEGAL.md).

## Reporting a problem

Say what you did, what happened and what you expected, with your Windows version and graphics card. The logs are in `state/`: check them before attaching them, and never attach `.pem` files or `admin.token`.

## Code

```
py -3.13 -m pip install -r requirements.txt black pyflakes
py -3.13 -m tests                 # most tests need the project installed with the launcher, and some also FR_IMAGE
py -3.13 -m black .
py scripts/check_clean.py
npx prettier --write launcher/web launcher/i18n
```

- English in code, comments and commit messages. No text for the user in the code: it goes in `launcher/i18n`, in every language (English is enough if you do not speak the others).
- Few lines and clear names. A comment says why, or where a finding comes from.
- If you change what goes over the network between launcher, helper and server, raise `VERSION` in `server/master.py`.
- If you change what `gamefiles/` writes in `data/`, or what `launcher/prepare.py` writes in `assets/`, raise `TABLES_VERSION` in `launcher/install.py`: those who update will have it built again.
- A new size of picture in `launcher/web` has to be added to `launcher/prepare.py`. A new message in `gamefiles/messages.py` needs its pages in `gamefiles/memory.py`.
- By sending a contribution you say that you wrote it, or have the right to give it, and that it can be distributed under the licence of the project (CC BY-NC-SA 4.0). What you write in the files that run together with Unicorn, also under the GPL: see [THIRD_PARTY.md](THIRD_PARTY.md).

## Publishing a version

1. Write what changes in `CHANGELOG.md`, under `## 1.2.0`.
2. Push the tag `v1.2.0`. The workflow `release.yml` runs the checks, makes the ZIP with only what is needed to play and leaves the release as a draft.
3. Try that ZIP and press **Publish**. From then on, the launchers offer it.

`py scripts/build_release.py 1.2.0 OWNER/REPOSITORY` makes the same ZIP in `dist/`.
