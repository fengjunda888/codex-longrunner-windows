from __future__ import annotations

import sys
from pathlib import Path


def _ensure_on_sys_path() -> None:
    # When PyInstaller runs a script entrypoint, relative imports inside a package
    # can fail because there's no known parent package. Add this repo-local root
    # so `import longrunner.*` works reliably.
    here = Path(__file__).resolve()
    tool_dir = here.parent
    if str(tool_dir) not in sys.path:
        sys.path.insert(0, str(tool_dir))


def main() -> None:
    _ensure_on_sys_path()
    from longrunner.gui import main as gui_main

    gui_main()


if __name__ == "__main__":
    main()

