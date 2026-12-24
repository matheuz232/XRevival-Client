# XRevival Client

XRevival is an independent community project that brings the Former Rebel server and launcher capabilities together into one portable Windows client for people who already possess a legitimate copy of XDefiant.

> **Unofficial community project.** XRevival is not affiliated with, endorsed by, or supported by Ubisoft or the original game's developers. This repository does not include or redistribute XDefiant game files, game assets, accounts, or proprietary code. Each player must supply their own lawful game copy.

## Project base and attribution
The initial codebase is derived from **Former Rebel**, created by **Rucerdo**: https://github.com/Rucerdo/former-rebel
Imported upstream commit: `e854e47839d5449b1809699407ba5568929f7dc3`.

## Portable product goals
The target release is a folder-based portable package: extract `XRevival-Portable.zip`, open `XRevival.exe`, and use one window for playing, loadouts, factions, servers, hosting, administration, updates, and diagnostics. The package is intended to include its private Python runtime, prebuilt native DLL, dependencies, and embedded browser runtime. No system Python, pip, Zig, Node.js, Git, compiler, or separate browser should be required.

**Status:** initial source integration only. Portable packaging, unified host/player window, dynamic-port fix, first-run welcome, and release automation remain under implementation. No finished portable build exists yet.

## Legal and licensing notes
Former Rebel is distributed under **CC BY-NC-SA 4.0**. Its `THIRD_PARTY.md` identifies specific files under **GNU GPL v2 or later**, plus other third-party components. These terms must be preserved. Because CC BY-NC-SA has a non-commercial restriction, this combined project must **not** be described as OSI-approved Open Source while it includes those components. A different license or commercial use requires separate permission. See `LICENSE`, `THIRD_PARTY.md`, and `LEGAL.md`.

Generated folders containing data or assets extracted from a player's own copy, local keys, profiles, logs, and caches are not committed. Never submit game files, extracted proprietary assets, certificates, private keys, or personal state directories.


## Current implementation branch

The active integration work is in `xrevival/integrate-former-rebel`. It includes the imported base, the initial Steam/8080 port correction, portable runtime scaffolding, and the first unified hosting/welcome implementation. This work is not yet a tested release and no ready-to-download portable ZIP is published.


### Portable WebView2 requirements

The Portable Edition ships its own WebView2 Fixed Version runtime. Microsoft documents that Fixed Version files exceed 250 MB, require the application to update the runtime along with releases, and do not run from network/UNC paths. Recent Fixed Version releases on Windows 10 also require read/execute ACL entries for the AppContainer package SIDs; the launcher prepares these permissions on first launch. See Microsoft's [distribution guide](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution) and [WebView2 runtime reference](https://learn.microsoft.com/en-us/microsoft-edge/webview2/reference/win32/webview2-idl).
