# XRevival improvement backlog

This is the agreed scope of **240 planned improvements**. Items are proposals, not claims that the functionality already exists. They must be implemented incrementally, tested, and reviewed against the original Former Rebel behavior. Preserve existing features, upstream attribution, and third-party licenses. Do not expand this list with generated or duplicate tasks.

**Status:** all items start as planned. A task may be marked complete only after implementation and relevant tests pass. Windows-only and game-data-dependent behavior also requires real-world validation before release.

## 1. Launcher and user experience

- [ ] XR-LCH-000001 — Optimize application startup
- [ ] XR-LCH-000002 — Add a customizable home screen
- [ ] XR-LCH-000003 — Smooth Player/Host navigation
- [ ] XR-LCH-000004 — Add internal tabs
- [ ] XR-LCH-000005 — Add a global status bar
- [ ] XR-LCH-000006 — Show background activity
- [ ] XR-LCH-000007 — Add an in-app notification center
- [ ] XR-LCH-000008 — Keep notification history
- [ ] XR-LCH-000009 — Add configurable keyboard shortcuts
- [ ] XR-LCH-000010 — Add global feature search
- [ ] XR-LCH-000011 — Organize settings by category
- [ ] XR-LCH-000012 — Support minimizing to the system tray
- [ ] XR-LCH-000013 — Restore the last open screen
- [ ] XR-LCH-000014 — Remember window size and position
- [ ] XR-LCH-000015 — Support different display resolutions
- [ ] XR-LCH-000016 — Add configurable UI scaling
- [ ] XR-LCH-000017 — Add light, dark, and automatic themes
- [ ] XR-LCH-000018 — Make animations configurable
- [ ] XR-LCH-000019 — Show useful startup progress
- [ ] XR-LCH-000020 — Add a compact interface mode

## 2. Portability and independence

- [ ] XR-PRT-000021 — Distribute as a portable ZIP
- [ ] XR-PRT-000022 — Support running from removable drives
- [ ] XR-PRT-000023 — Support paths with spaces and Unicode
- [ ] XR-PRT-000024 — Bundle private runtimes
- [ ] XR-PRT-000025 — Bundle required native libraries
- [ ] XR-PRT-000026 — Bundle WebView2 Fixed Version
- [ ] XR-PRT-000027 — Validate bundled components at startup
- [ ] XR-PRT-000028 — Avoid administrator privileges when possible
- [ ] XR-PRT-000029 — Store portable settings beside the app
- [ ] XR-PRT-000030 — Support per-user settings when selected
- [ ] XR-PRT-000031 — Separate launcher files from game files
- [ ] XR-PRT-000032 — Manage internal dependencies
- [ ] XR-PRT-000033 — Detect incompatible components
- [ ] XR-PRT-000034 — Validate Windows x64 architecture
- [ ] XR-PRT-000035 — Document supported Windows versions
- [ ] XR-PRT-000036 — Support offline operation where possible
- [ ] XR-PRT-000037 — Export and import settings
- [ ] XR-PRT-000038 — Migrate data between computers
- [ ] XR-PRT-000039 — Check available disk space
- [ ] XR-PRT-000040 — Safely clean temporary files

## 3. Game installation and management

- [ ] XR-INS-000041 — Detect existing game installations
- [ ] XR-INS-000042 — Allow manual game-folder selection
- [ ] XR-INS-000043 — Support multiple game installations
- [ ] XR-INS-000044 — Identify the installed game version
- [ ] XR-INS-000045 — Verify game-file integrity
- [ ] XR-INS-000046 — Detect missing files
- [ ] XR-INS-000047 — Repair selected files
- [ ] XR-INS-000048 — Back up files before changes
- [ ] XR-INS-000049 — Restore original files
- [ ] XR-INS-000050 — Keep an operation history
- [ ] XR-INS-000051 — Show detailed progress
- [ ] XR-INS-000052 — Show live download speed
- [ ] XR-INS-000053 — Estimate completion time
- [ ] XR-INS-000054 — Resume interrupted downloads
- [ ] XR-INS-000055 — Check disk space before installation
- [ ] XR-INS-000056 — Validate folder permissions
- [ ] XR-INS-000057 — Detect incomplete installations
- [ ] XR-INS-000058 — Identify incompatible files
- [ ] XR-INS-000059 — Prepare the game environment automatically
- [ ] XR-INS-000060 — Add a first-run setup assistant

## 4. Updater and version management

- [ ] XR-UPD-000061 — Support incremental updates where practical
- [ ] XR-UPD-000062 — Support full updates
- [ ] XR-UPD-000063 — Verify package hashes
- [ ] XR-UPD-000064 — Support signed manifests
- [ ] XR-UPD-000065 — Use controlled parallel downloads
- [ ] XR-UPD-000066 — Resume interrupted downloads
- [ ] XR-UPD-000067 — Cache downloaded updates
- [ ] XR-UPD-000068 — Keep version history
- [ ] XR-UPD-000069 — Provide a stable channel
- [ ] XR-UPD-000070 — Provide a beta channel
- [ ] XR-UPD-000071 — Provide an experimental channel
- [ ] XR-UPD-000072 — Allow selecting available versions
- [ ] XR-UPD-000073 — Roll back failed updates
- [ ] XR-UPD-000074 — Back up files transactionally
- [ ] XR-UPD-000075 — Verify files after updating
- [ ] XR-UPD-000076 — Recover interrupted updates
- [ ] XR-UPD-000077 — Detect duplicate update operations
- [ ] XR-UPD-000078 — Update independent components safely
- [ ] XR-UPD-000079 — Notify about available updates
- [ ] XR-UPD-000080 — Check compatibility between versions

## 5. Player and match experience

- [ ] XR-PLY-000081 — Improve match startup
- [ ] XR-PLY-000082 — Show connection status
- [ ] XR-PLY-000083 — Keep recently visited servers
- [ ] XR-PLY-000084 — Support server favorites
- [ ] XR-PLY-000085 — Add advanced server filters
- [ ] XR-PLY-000086 — Search servers by name
- [ ] XR-PLY-000087 — Show detailed match information
- [ ] XR-PLY-000088 — Show connected players
- [ ] XR-PLY-000089 — Show latency indicators
- [ ] XR-PLY-000090 — Reconnect when the server supports it
- [ ] XR-PLY-000091 — Handle disconnections more clearly
- [ ] XR-PLY-000092 — Diagnose join failures
- [ ] XR-PLY-000093 — Preserve settings between sessions
- [ ] XR-PLY-000094 — Improve loadout management
- [ ] XR-PLY-000095 — Validate selected equipment
- [ ] XR-PLY-000096 — Improve weapon previews
- [ ] XR-PLY-000097 — Keep match history
- [ ] XR-PLY-000098 — Show session information
- [ ] XR-PLY-000099 — Detect version mismatches
- [ ] XR-PLY-000100 — Control game startup and shutdown

## 6. Hosting and server administration

- [ ] XR-HST-000101 — Improve the server control panel
- [ ] XR-HST-000102 — Guide server initialization
- [ ] XR-HST-000103 — Shut servers down safely
- [ ] XR-HST-000104 — Support controlled restarts
- [ ] XR-HST-000105 — Monitor connected players
- [ ] XR-HST-000106 — Monitor connection health
- [ ] XR-HST-000107 — Configure player limits
- [ ] XR-HST-000108 — Configure match rules
- [ ] XR-HST-000109 — Manage maps
- [ ] XR-HST-000110 — Rotate maps
- [ ] XR-HST-000111 — Configure match duration
- [ ] XR-HST-000112 — Manage teams
- [ ] XR-HST-000113 — Improve moderation tools
- [ ] XR-HST-000114 — Keep administrative action history
- [ ] XR-HST-000115 — Manage permissions
- [ ] XR-HST-000116 — Show server events
- [ ] XR-HST-000117 — Export server logs
- [ ] XR-HST-000118 — Detect server failures
- [ ] XR-HST-000119 — Recover interrupted server processes
- [ ] XR-HST-000120 — Save server configuration profiles

## 7. Networking and multiplayer

- [ ] XR-NET-000121 — Diagnose connectivity automatically
- [ ] XR-NET-000122 — Check required ports
- [ ] XR-NET-000123 — Detect port conflicts
- [ ] XR-NET-000124 — Improve NAT diagnostics
- [ ] XR-NET-000125 — Configure connection addresses
- [ ] XR-NET-000126 — Show latency metrics
- [ ] XR-NET-000127 — Monitor packet loss
- [ ] XR-NET-000128 — Diagnose DNS problems
- [ ] XR-NET-000129 — Handle disconnects consistently
- [ ] XR-NET-000130 — Support controlled reconnection
- [ ] XR-NET-000131 — Improve session management
- [ ] XR-NET-000132 — Validate network messages
- [ ] XR-NET-000133 — Limit abusive requests
- [ ] XR-NET-000134 — Reject invalid connections
- [ ] XR-NET-000135 — Improve timeout handling
- [ ] XR-NET-000136 — Monitor network traffic
- [ ] XR-NET-000137 — Diagnose firewall issues
- [ ] XR-NET-000138 — Support proxy settings where applicable
- [ ] XR-NET-000139 — Test communication between modules
- [ ] XR-NET-000140 — Keep network event logs

## 8. Server gameplay and content

- [ ] XR-GAM-000141 — Improve bot management
- [ ] XR-GAM-000142 — Configure bot difficulty
- [ ] XR-GAM-000143 — Balance team assignment
- [ ] XR-GAM-000144 — Improve score tracking
- [ ] XR-GAM-000145 — Keep match result history
- [ ] XR-GAM-000146 — Validate match objectives
- [ ] XR-GAM-000147 — Improve map management
- [ ] XR-GAM-000148 — Validate map resources
- [ ] XR-GAM-000149 — Manage weapons consistently
- [ ] XR-GAM-000150 — Manage equipment consistently
- [ ] XR-GAM-000151 — Manage loadouts consistently
- [ ] XR-GAM-000152 — Improve door systems
- [ ] XR-GAM-000153 — Improve navigation systems
- [ ] XR-GAM-000154 — Improve capture systems
- [ ] XR-GAM-000155 — Improve match-state transitions
- [ ] XR-GAM-000156 — Improve zone management
- [ ] XR-GAM-000157 — Configure match rules
- [ ] XR-GAM-000158 — Prepare architecture for additional modes
- [ ] XR-GAM-000159 — Implement FFA only with full protocol support
- [ ] XR-GAM-000160 — Test compatibility across game modes

## 9. Catalogue, viewer, and customization

- [ ] XR-CAT-000161 — Improve catalogue navigation
- [ ] XR-CAT-000162 — Search catalogue items
- [ ] XR-CAT-000163 — Filter by category
- [ ] XR-CAT-000164 — Sort catalogue items
- [ ] XR-CAT-000165 — Improve weapon model previews
- [ ] XR-CAT-000166 — Improve the 3D viewer
- [ ] XR-CAT-000167 — Allow model rotation
- [ ] XR-CAT-000168 — Allow zoom control
- [ ] XR-CAT-000169 — Configure viewer lighting
- [ ] XR-CAT-000170 — Load models on demand
- [ ] XR-CAT-000171 — Cache 3D resources
- [ ] XR-CAT-000172 — Show unavailable-resource indicators
- [ ] XR-CAT-000173 — Improve equipment previews
- [ ] XR-CAT-000174 — Compare loadouts
- [ ] XR-CAT-000175 — Save loadout presets
- [ ] XR-CAT-000176 — Export loadouts
- [ ] XR-CAT-000177 — Import loadouts
- [ ] XR-CAT-000178 — Validate imported configurations
- [ ] XR-CAT-000179 — Organize favorite items
- [ ] XR-CAT-000180 — Improve rendering performance

## 10. Security and protection

- [ ] XR-SEC-000181 — Verify executable integrity
- [ ] XR-SEC-000182 — Verify library integrity
- [ ] XR-SEC-000183 — Prevent archive path traversal
- [ ] XR-SEC-000184 — Reject malformed ZIP archives
- [ ] XR-SEC-000185 — Validate update manifests
- [ ] XR-SEC-000186 — Protect credentials
- [ ] XR-SEC-000187 — Store tokens securely
- [ ] XR-SEC-000188 — Redact secrets from logs
- [ ] XR-SEC-000189 — Validate interface inputs
- [ ] XR-SEC-000190 — Validate configuration data
- [ ] XR-SEC-000191 — Restrict local services
- [ ] XR-SEC-000192 — Control API permissions
- [ ] XR-SEC-000193 — Rate-limit requests
- [ ] XR-SEC-000194 — Prevent duplicate update paths
- [ ] XR-SEC-000195 — Verify signatures when available
- [ ] XR-SEC-000196 — Audit administrative operations
- [ ] XR-SEC-000197 — Detect tampered components
- [ ] XR-SEC-000198 — Prevent accidental execution of unknown files
- [ ] XR-SEC-000199 — Isolate temporary files
- [ ] XR-SEC-000200 — Recover safely from security failures

## 11. Diagnostics, performance, and maintenance

- [ ] XR-DIA-000201 — Add a diagnostic center
- [ ] XR-DIA-000202 — Separate logs by subsystem
- [ ] XR-DIA-000203 — Export error reports
- [ ] XR-DIA-000204 — Monitor memory usage
- [ ] XR-DIA-000205 — Monitor CPU usage
- [ ] XR-DIA-000206 — Monitor child processes
- [ ] XR-DIA-000207 — Detect orphaned processes
- [ ] XR-DIA-000208 — Clean caches safely
- [ ] XR-DIA-000209 — Optimize startup
- [ ] XR-DIA-000210 — Load modules on demand
- [ ] XR-DIA-000211 — Reduce repeated work
- [ ] XR-DIA-000212 — Detect resource leaks
- [ ] XR-DIA-000213 — Add automated regression tests
- [ ] XR-DIA-000214 — Add integration tests
- [ ] XR-DIA-000215 — Test startup in a clean environment
- [ ] XR-DIA-000216 — Test update and rollback failures
- [ ] XR-DIA-000217 — Test portability
- [ ] XR-DIA-000218 — Audit dependencies
- [ ] XR-DIA-000219 — Check module compatibility
- [ ] XR-DIA-000220 — Publish build quality reports

## 12. Distribution, development, and extensibility

- [ ] XR-DST-000221 — Automate Windows x64 builds
- [ ] XR-DST-000222 — Make builds reproducible where dependencies allow
- [ ] XR-DST-000223 — Automate release publishing
- [ ] XR-DST-000224 — Generate package manifests
- [ ] XR-DST-000225 — Verify final ZIP archives
- [ ] XR-DST-000226 — Test packages in clean Windows environments
- [ ] XR-DST-000227 — Sign binaries when certificates are available
- [ ] XR-DST-000228 — Show version information in the launcher
- [ ] XR-DST-000229 — Integrate a changelog
- [ ] XR-DST-000230 — Provide feedback and diagnostic reporting
- [ ] XR-DST-000231 — Integrate documentation
- [ ] XR-DST-000232 — Add developer diagnostics
- [ ] XR-DST-000233 — Keep a separate test environment
- [ ] XR-DST-000234 — Design a permissioned internal extension system
- [ ] XR-DST-000235 — Document internal APIs
- [ ] XR-DST-000236 — Version internal APIs
- [ ] XR-DST-000237 — Provide configuration import and export
- [ ] XR-DST-000238 — Support configuration profiles
- [ ] XR-DST-000239 — Validate extension compatibility
- [ ] XR-DST-000240 — Prepare architecture for future expansion

## Implementation rules

- Preserve the original Former Rebel modules, screens, and workflows; refactor only when required and covered by regression tests.
- Keep the launcher portable and avoid requiring developer tools or a system Python installation on player machines.
- Treat security, accessibility, diagnostics, and recovery as cross-cutting requirements.
- Do not claim FFA or any other mode works until protocol, client, bots, scoreboard, objectives, and match tests support it.
- Keep experimental features separate from stable behavior.
- Do not mark a task complete from code inspection alone; require automated tests and, where applicable, Windows/game validation.
