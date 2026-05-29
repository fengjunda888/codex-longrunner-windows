from __future__ import annotations

import ast
import inspect
import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(path: pathlib.Path) -> str:
    # Some files may start with a UTF-8 BOM; tolerate it for AST parsing.
    return path.read_text(encoding="utf-8-sig")


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _callsite_kwargs(text: str, fn_name: str) -> set[str]:
    """Extracts keyword arg names passed to a function call in a single file.

    Conservative: only inspects direct calls with ast.Call where func is Name.
    """
    tree = ast.parse(text)
    keys: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == fn_name:
            for kw in node.keywords:
                if kw.arg:
                    keys.add(kw.arg)
    return keys


def test_runner_signatures() -> None:
    sys.path.insert(0, str(ROOT))
    from longrunner import appserver_runner, desktop_ui_runner  # noqa: E402

    sig = inspect.signature(appserver_runner.run_loop)
    params = list(sig.parameters.values())
    _assert(params[-1].kind == inspect.Parameter.VAR_KEYWORD, "run_loop() must accept **unexpected_kwargs as last param")
    _assert(params[-1].name == "unexpected_kwargs", "run_loop() var kw param should be named unexpected_kwargs")

    sig2 = inspect.signature(desktop_ui_runner.run_ui_loop)
    params2 = list(sig2.parameters.values())
    _assert(params2[-1].kind == inspect.Parameter.VAR_KEYWORD, "run_ui_loop() must accept **unexpected_kwargs as last param")
    _assert(params2[-1].name == "unexpected_kwargs", "run_ui_loop() var kw param should be named unexpected_kwargs")


def test_qt_entry_callsite() -> None:
    qt = _read(ROOT / "qt_entry.py")
    keys = _callsite_kwargs(qt, "run_loop")
    _assert("conversation_dir" not in keys, "qt_entry.py must not pass conversation_dir= to run_loop()")
    _assert("conversation_path" in keys, "qt_entry.py run_loop() call should include conversation_path kw")


def test_imports() -> None:
    """Sanity-check that core modules import without side-effects crashing.

    This catches common packaging/runtime issues like renamed functions, missing
    optional deps, or accidental top-level execution.
    """
    sys.path.insert(0, str(ROOT))
    import longrunner.appserver_runner  # noqa: F401,E402
    import longrunner.cli  # noqa: F401,E402
    import longrunner.desktop_ui_runner  # noqa: F401,E402
    import longrunner.gui  # noqa: F401,E402
    import longrunner.mobile_server  # noqa: F401,E402


def main() -> int:
    test_runner_signatures()
    test_qt_entry_callsite()
    test_imports()
    print("selftest_offline: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
