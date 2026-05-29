from __future__ import annotations

import ast
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _iter_python_files(root: Path) -> list[Path]:
    skip_dir_names = {
        ".git",
        ".venv",
        ".venv312",
        "__pycache__",
        "build",
        "dist",
        "dist_qt",
        "release",
        ".tmp-appserver-schema",
        ".longrunner",
    }
    files: list[Path] = []
    for path in root.rglob("*.py"):
        parts = set(path.parts)
        if parts & skip_dir_names:
            continue
        files.append(path)
    return sorted(files)


def main(argv: list[str]) -> int:
    target = ROOT
    if len(argv) >= 2 and argv[1].strip():
        target = Path(argv[1]).resolve()

    failures: list[str] = []
    for path in _iter_python_files(target):
        try:
            data = path.read_bytes()
            text = data.decode("utf-8-sig")
            ast.parse(text, filename=str(path))
        except BaseException as exc:
            failures.append(f"{path}: {type(exc).__name__}: {exc}")

    if failures:
        for line in failures:
            print(line)
        print(f"syntax_offline: FAIL ({len(failures)} files)")
        return 2

    print("syntax_offline: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

