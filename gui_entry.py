from __future__ import annotations

import argparse
import faulthandler
import os
import sys
import traceback
from pathlib import Path


def _ensure_on_sys_path() -> None:
    # When PyInstaller runs a script entrypoint, relative imports inside a package
    # can fail because there's no known parent package. Add this repo-local root
    # so `import longrunner.*` works reliably.
    here = Path(__file__).resolve()
    tool_dir = here.parent
    if str(tool_dir) not in sys.path:
        sys.path.insert(0, str(tool_dir))


def _log_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "CodexLongRunner" / "gui_entry.log"


def _append_log(text: str) -> None:
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", errors="replace")
    except Exception:
        pass


def _install_exception_hooks() -> None:
    def _hook(exc_type, exc, tb):
        _append_log("".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__stderr__.write(f"Uncaught error; see log: {_log_path()}\n")

    sys.excepthook = _hook


def _enable_faulthandler() -> None:
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", errors="replace") as f:
            faulthandler.enable(file=f, all_threads=True)
    except Exception:
        return


def _selftest() -> int:
    try:
        import tkinter  # noqa: F401
        from longrunner import appserver_runner, desktop_ui_runner, gui, mobile_server  # noqa: F401

        _append_log("SELFTEST_OK\n")
        return 0
    except Exception:
        _append_log("".join(traceback.format_exception(*sys.exc_info())))
        return 2


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]

    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--selftest", action="store_true", help="Run import self-test and exit.")
    args = parser.parse_args(argv)

    _ensure_on_sys_path()
    _install_exception_hooks()
    _enable_faulthandler()

    if args.selftest:
        return _selftest()

    from longrunner.gui import main as gui_main

    gui_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
