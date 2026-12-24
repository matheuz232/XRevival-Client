# Third-party parts

## Included

**three.js** (`launcher/web/lib`), MIT licence, Copyright © 2010-2024 three.js authors. Its licence is in [LICENSE_three.txt](launcher/web/lib/LICENSE_three.txt).

**upc_r2** by ServerEmus: the result codes of the platform interface in `client/local_client.cpp` follow this project.

> MIT License
>
> Copyright (c) 2025 Server emulators
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Portable window runtime

**pywebview** (BSD-3-Clause) hosts the launcher UI inside the application window. The portable build uses the Microsoft WebView2 Fixed Version Runtime from the application folder. **pythonnet** is a dependency of the Windows WebView2 backend and retains its own MIT licence and notices; its distribution metadata and licence files are included in the portable runtime.

## Downloaded by the installer

From PyPI, each under its own licence: capstone, cryptography, lz4, numpy, pillow, unicorn, zstandard, and the Zig compiler (`ziglang`), which is erased after building the library.

Unicorn is under the GNU GPL, version 2. So that it can be used with it, the files that run together with it can also be used under the [GNU GPL](https://www.gnu.org/licenses/), version 2 or any later one:

- `paths.py`, and in `gamefiles/`: `__init__.py`, `bv2.py`, `emulator.py`, `guard.py`, `image.py`, `level.py`, `memory.py`, `messages.py` and `wire.py`.
- In `tests/`: `test_announcer.py`, `test_bot_messages.py`, `test_capture.py`, `test_climbing.py`, `test_cosmetics.py`, `test_doors.py`, `test_effects.py`, `test_equipment.py`, `test_loadouts.py`, `test_match_state.py`, `test_room.py`, `test_ultra.py` and `test_zone_control.py`.

It only runs while installing, in a process of its own, and in those tests. The launcher, the server and the helper do not load it.
