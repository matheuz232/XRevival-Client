# XRevival Client

**Versão em preparação: 0.1.0 (Windows x64 Portable).** Esta versão será distribuída como rascunho de release até a validação em Windows limpo e com jogo real.

<p align="center">
  <img src="launcher/web/xrevival-logo.webp" alt="XRevival" width="720" />
</p>

XRevival is an independent community project that brings the Former Rebel server and launcher capabilities together into one portable Windows client for people who already possess a legitimate copy of XDefiant.

> **Unofficial community project.** XRevival is not affiliated with, endorsed by, or supported by Ubisoft or the original game's developers. This repository does not include or redistribute XDefiant game files, game assets, accounts, or proprietary code. Each player must supply their own lawful game copy.

## Project base and attribution

The initial codebase is derived from **Former Rebel**, created by **Rucerdo**: https://github.com/Rucerdo/former-rebel

Imported upstream commit: `e854e47839d5449b1809699407ba5568929f7dc3`.

## Portable product goals

The target release is a folder-based portable package: extract `XRevival-Portable.zip`, open `XRevival.exe`, and use one window for playing, loadouts, factions, servers, hosting, administration, updates, and diagnostics.

The package builder is designed to include a private CPython runtime, pinned Python dependencies, a prebuilt native game DLL with a SHA-256 manifest, and the Microsoft WebView2 Fixed Version runtime. The final ZIP now receives a per-file SHA-256 manifest and is reopened for layout, runtime-presence, ZIP-integrity, and hash verification. Players should not need to install system Python, pip, Zig, Node.js, Git, a compiler, or a separate browser.

The agreed [240-item improvement backlog](docs/IMPROVEMENT_BACKLOG.md) tracks planned work; items are not considered implemented until their tests and applicable Windows/game validation pass.

## Current implementation status

The active integration work is in **`xrevival/integrate-former-rebel`**. The repository's `main` branch has not been changed or merged; the branch and [draft PR #1](https://github.com/matheuz232/XRevival-Client/pull/1) contain the integration work.

Implemented in that branch:

- Former Rebel source and attribution to Rucerdo, with third-party license notices retained.
- Player and Host APIs integrated into one launcher window, with hosting/administration presented in its own tab.
- A Portuguese first-launch welcome window that credits the original project and is persisted after dismissal.
- A local player profile is created on first launch with a stable UUID and timestamps. Existing Player settings, faction/character/ability, selected loadout, weapon skins, outfits and attachment selections are retained in the profile state folder; missing preference files receive safe defaults. The portable build keeps this data under `Data/State`, alongside the portable folder, so it works offline and survives application updates.
- Local game web services use dynamically assigned loopback ports rather than assuming that port 8080 is free.
- Portable runtime scaffolding: embedded Python, pinned dependencies, native DLL and hash manifest, bundled WebView2 Fixed Version runtime, and a native `XRevival.exe` bootstrap.
- Startup failures produce a Windows error dialog and a diagnostic log under `Data/State/startup.log`.
- Windows CI workflows for source checks, static analysis, and automated tests; a separate manual workflow is prepared to produce a portable preview after receiving an official Microsoft WebView2 CAB URL.

**This is not yet a release.** An earlier Windows CI preview successfully built the portable ZIP, ran the embedded-runtime smoke test, and uploaded the ZIP as 11 split preview artifacts ([preview run](https://github.com/matheuz232/XRevival-Client/actions/runs/51672370284)). Those temporary parts are not a consolidated public release. The current branch adds a package integrity manifest and verifies the completed ZIP before splitting; that updated build must finish successfully before its result is considered validated. The preview build runs on Windows x64 with the Microsoft WebView2 Fixed Version runtime. The pywebview EdgeChromium backend needs .NET Framework 4.6.2 or later. On supported Windows 10 releases (May 2019 and later) and Windows 11, the required .NET Framework 4.x runtime is included as a Windows component; Windows 10 includes 4.8 and Windows 11 includes 4.8/4.8.1 depending on release. Older Windows builds may need a Windows component update. The bundled WebView2 runtime is separate from .NET. See the [pywebview engine requirements](https://pywebview.idepy.com/en/guide/web_engine) and [Microsoft's Windows .NET Framework matrix](https://learn.microsoft.com/dotnet/framework/install/on-windows-and-server). This still needs first-launch verification on a clean target PC.

## Remaining validation before release

- Build and inspect the actual portable ZIP and executable on Windows x64.
- Test first startup on a clean Windows installation, including WebView2 initialization and the required .NET component.
- Test with a user's own legitimate XDefiant installation: DLL loading, local login, game startup, hooks, telemetry, bots, respawn, and clean process shutdown.
- Test hosting and joining over LAN/VPN, plus update/rollback behavior.
- Implement and validate Free-for-All (FFA). **FFA is not currently implemented**; the existing game protocol, bot assignment, scoreboard, and objectives are based on two teams. It must not be exposed as a working mode until that architecture has been changed and verified in-game.

Automated tests do not replace those real-game and clean-Windows tests. The absence of a build artifact or end-to-end validation should not be interpreted as a ready-to-play release.

## Legal and licensing notes

Former Rebel is distributed under **CC BY-NC-SA 4.0**. Its `THIRD_PARTY.md` identifies specific files under **GNU GPL v2 or later**, plus other third-party components. These terms must be preserved. Because CC BY-NC-SA has a non-commercial restriction, this combined project must **not** be described as OSI-approved Open Source while it includes those components. A different license or commercial use requires separate permission. See `LICENSE`, `THIRD_PARTY.md`, and `LEGAL.md`.

Generated folders containing data or assets extracted from a player's own copy, local keys, profiles, logs, and caches are not committed. Never submit game files, extracted proprietary assets, certificates, private keys, or personal state directories.

## Portable WebView2 requirements

The Portable Edition ships its own WebView2 Fixed Version runtime. Microsoft documents that Fixed Version files exceed 250 MB, require the application to update the runtime along with releases, and do not run from network/UNC paths. Recent Fixed Version releases on Windows 10 also require read/execute ACL entries for the AppContainer package SIDs; the launcher prepares these permissions on first launch. See Microsoft's [distribution guide](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution) and [WebView2 runtime reference](https://learn.microsoft.com/en-us/microsoft-edge/webview2/reference/win32/webview2-idl).
