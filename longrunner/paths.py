from __future__ import annotations

import os
from pathlib import Path


def default_settings_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "CodexLongRunner" / "settings.json"

