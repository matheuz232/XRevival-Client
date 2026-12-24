"""Portable GUI entry point with a visible, persistent startup error report."""

from __future__ import annotations

import os
import traceback
from collections.abc import Callable


def _fallback_log_path() -> str:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    portable = os.path.isfile(os.path.join(root, "xrevival.portable"))
    state = os.path.join(root, "Data", "State") if portable else os.path.join(root, "state")
    return os.path.join(state, "startup.log")


def _write_failure(details: str) -> str:
    """Write startup failures into the portable data folder, even if paths.py cannot import."""
    try:
        import paths

        target = paths.state("startup.log")
    except Exception:
        target = _fallback_log_path()

    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "a", encoding="utf-8") as stream:
            stream.write("\n" + "=" * 72 + "\n")
            stream.write(details.rstrip() + "\n")
        return target
    except OSError as error:
        return f"{target} (could not write log: {error})"


def _show_failure(message: str) -> None:
    """Show a native Windows dialog; logging remains available if the dialog cannot be shown."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None,
            message[:3500],
            "XRevival — startup failed",
            0x10 | 0x0,  # MB_ICONERROR | MB_OK
        )
    except Exception:
        pass


def run(startup: Callable[[], object] | None = None, notifier: Callable[[str], None] | None = None) -> int:
    """Run the UI and turn otherwise-silent pythonw.exe crashes into actionable diagnostics."""
    try:
        if startup is None:
            from launcher import player, window

            startup = lambda: window.Window("player", player.Api()).open()
        startup()
        return 0
    except Exception as error:
        details = traceback.format_exc()
        log_path = _write_failure(details)
        message = (
            "XRevival could not start. No game files were changed.\n\n"
            f"Reason: {type(error).__name__}: {error}\n\n"
            f"Diagnostic log: {log_path}\n"
            "Attach this log when reporting the problem. Do not share private keys or game files."
        )
        (notifier or _show_failure)(message)
        return 1


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
