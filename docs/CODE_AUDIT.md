# XRevival code quality audit

**Scope:** source review of the integration branch at the time this audit was started. This is a prioritized engineering review, not a claim that every item is a confirmed runtime defect. The original Former Rebel features and their behavior remain the compatibility baseline.

## Confirmed issues addressed in this audit pass

### 1. Invalid-but-valid-JSON game settings could crash path resolution
- **Location:** `paths.py::game`
- **Evidence:** JSON parsing already falls back for malformed JSON, but a valid JSON scalar/list or a non-string `folder` value reached `.get()` or `os.path.normpath()` without type validation.
- **Risk:** startup, install checks, Player and Host initialization could fail because of a damaged or manually edited state file.
- **Change:** accept a saved folder only when the decoded value is a dictionary containing a non-empty string; otherwise use `FR_GAME` or the existing default.
- **Regression coverage:** tests for list/scalar-shaped settings, null/empty/non-string folder values and a valid path.

### 2. Malformed HTTP Content-Length escaped request validation
- **Location:** `launcher/window.py::_handler().Handler.do_POST`
- **Evidence:** `int(Content-Length)` ran before the request's guarded action block. A malformed header could raise before normal error handling; oversized requests were also reported as forbidden rather than too large.
- **Risk:** noisy handler exceptions and inconsistent responses at the local HTTP boundary.
- **Change:** parse the header through a small pure helper; distinguish invalid framing (400), oversized body (413), and failed local/key authentication (403).
- **Regression coverage:** zero/valid, missing, malformed, negative and non-integer values.

## Structural risks to address incrementally

### High priority — launcher orchestration is concentrated in a few classes
- **Locations:** `launcher/player.py::Api`, `launcher/host.py::Api`, `launcher/window.py::Window`.
- Player API currently coordinates installation, game selection, asset extraction, settings import/export, updates, session lifecycle, Host API construction, background tasks and UI state.
- Window module combines HTTP routing, static-file serving, event streaming, WebView2 setup/ACLs, process restart and native Windows file/folder dialogs.
- **Future risk:** changes in one concern can affect unrelated flows; lifecycle and threading bugs become harder to isolate.
- **Refactor direction:** extract small internal services around existing behavior (task/lifecycle coordination, local HTTP transport, Windows shell dialogs and runtime preparation). Keep current public API methods and frontend contracts as adapters until tests prove equivalence.

### High priority — background work has multiple owners and implicit lifecycle rules
- **Locations:** `launcher/player.py::_start`, `launcher/player.py::_read_game`, `launcher/host.py::Api.do_prepare`, asset-loading threads and session/host watchers.
- **Future risk:** overlapping operations, stale completion callbacks, UI updates after shutdown, and resource cleanup races.
- **Refactor direction:** document each worker's owner, cancellation/shutdown behavior and shared state; add deterministic tests for duplicate starts, failure cleanup and close-during-work before changing thread architecture.

### High priority — game process orchestration needs explicit failure contracts
- **Location:** `launcher/run_game.py::main/module/stop`.
- **Review points:** validate required game executable and service configuration before starting the local server; guarantee every successfully started child is stopped if a later startup step fails; retain process handles for watcher/helper children rather than relying only on parent-process termination.
- **Future risk:** partial startup can leave local services or companion processes running.
- **Status:** review finding / hardening work pending; not represented as fixed by this pass.

### Medium priority — configuration loading is inconsistent between subsystems
- **Locations:** `paths.py`, `launcher/session.py`, `launcher/host.py`, `launcher/run_game.py`.
- Session settings already have a normalization boundary, while game folder and Host/server configuration paths do not all share the same strict schema validation.
- **Future risk:** a partially written, outdated or hand-edited configuration can fail far from the point where it is loaded.
- **Refactor direction:** define small validators at each file boundary, preserve forward-compatible unknown fields only where intended, and test malformed types and missing keys.

### Medium priority — broad exception handling obscures failure ownership
- **Locations:** Player background task wrapper and HTTP/UI boundary handlers.
- **Future risk:** expected user errors, recoverable I/O failures and programming defects can collapse into the same generic state.
- **Refactor direction:** catch expected operational exceptions at subsystem boundaries, keep unexpected exceptions visible in local diagnostic logs, and avoid silently continuing after partially completed state changes.

### Medium priority — resource and cache lifecycle deserves explicit contracts
- **Locations:** `launcher/assets.py`, `launcher/prepare.py`, `launcher/catalogue.py`, WebView2 profile/runtime setup.
- **Review points:** cache invalidation, archive closure, worker-pool failure cleanup, temporary output cleanup and the validity of persisted runtime-permission markers.
- **Future risk:** stale data, file locks, incomplete extraction and hard-to-reproduce failures after interrupted operations.
- **Refactor direction:** make ownership and invalidation explicit; use temporary outputs plus atomic replacement for generated artifacts; add failure-injection tests.

## Refactoring guardrails

1. Preserve Player and Host features, frontend routes, API names and game protocol behavior.
2. Do not split modules merely to reduce line counts; extract only cohesive responsibilities with clear ownership.
3. Make one behavior-preserving change at a time and run focused tests plus the full available CI suite.
4. Keep Windows-only and game-copy-dependent behavior marked as requiring real Windows/game validation.
5. Add findings to this document with evidence, impact, proposed fix and verification status. Do not mark review items fixed until implementation and tests exist.


## Player profile persistence — implemented in the launcher

- A distinct `launcher/profile.py` creates a stable local UUID on first startup and records profile creation/last-seen timestamps and the display name.
- Existing Former Rebel data files remain the source of truth for settings and gameplay selections: `launcher.json`, `choice.json`, `loadouts.json`, and `mode.json`. This avoids duplicating the same selection state in competing stores.
- First startup creates missing Player settings, faction/character/ability/loadout defaults, cosmetic maps (skins/outfits), attachment selections, and the default mode/map.
- Existing selections are not overwritten on subsequent launches. Invalid profile metadata is regenerated without deleting valid gameplay preferences.
- Weapon loadouts and attachment changes now use the shared atomic JSON writer instead of predictable temporary filenames.
- The selected mode/map loader handles valid JSON with the wrong top-level type and writes selections atomically after validating compatibility.
- The Player API exposes only a safe profile summary (UUID, display name, creation date, storage mode); it does not expose filesystem paths or transmit profile data.
- Portable state remains in `Data/State`, so the profile stays with the extracted folder and works offline. Moving the whole portable folder moves the profile with it.
- Automated tests cover first-run creation, restart persistence, preservation of existing cosmetics, and recovery from malformed profile metadata.

The profile is local-only. No account registration, analytics upload, cloud sync, or machine fingerprint is introduced. Custom loadouts continue to use the existing `loadouts.json` format and are initialized when game data tables are available.
