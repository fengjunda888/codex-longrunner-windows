from __future__ import annotations

import faulthandler
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

import weakref

from longrunner.paths import default_settings_path


def _qt_log_path() -> Path:
    """Dedicated Qt-side log so swallowed UI exceptions are observable."""
    try:
        base = default_settings_path().parent
        base.mkdir(parents=True, exist_ok=True)
        return base / "qt.log"
    except Exception:
        return Path.cwd() / "qt.log"


def _qt_log_path_str() -> str:
    try:
        return str(_qt_log_path())
    except Exception:
        return "qt.log"


def _qt_log(msg: str) -> None:
    try:
        path = _qt_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.open("a", encoding="utf-8").write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        return


def _install_exception_hooks() -> None:
    """Make uncaught exceptions observable (log + traceback)."""

    def _sys_excepthook(exc_type, exc, tb) -> None:
        try:
            _qt_log(f"UNCAUGHT: {getattr(exc_type, '__name__', str(exc_type))}: {exc}")
            _qt_log("".join(traceback.format_exception(exc_type, exc, tb)))
        except Exception:
            return

    try:
        sys.excepthook = _sys_excepthook
    except Exception:
        pass

    # Python 3.8+
    try:
        def _threading_excepthook(args) -> None:  # type: ignore[no-redef]
            try:
                _qt_log(
                    f"THREAD_UNCAUGHT: {getattr(args, 'thread', None)}: "
                    f"{getattr(getattr(args, 'exc_type', None), '__name__', args.exc_type)}: {args.exc_value}"
                )
                _qt_log("".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
            except Exception:
                return

        threading.excepthook = _threading_excepthook  # type: ignore[attr-defined]
    except Exception:
        pass


def _enable_faulthandler() -> None:
    try:
        path = _qt_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", errors="replace") as f:
            faulthandler.enable(file=f, all_threads=True)
    except Exception:
        return


_install_exception_hooks()
_enable_faulthandler()


try:
    from PySide6.QtCore import QTimer, Qt, Signal
    from PySide6.QtGui import QAction, QColor, QCloseEvent, QCursor, QFont, QFontDatabase, QIcon
    from PySide6.QtWidgets import (
        QApplication,
        QFileDialog,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QMenu,
        QSplitter,
        QMessageBox,
        QSizePolicy,
        QSystemTrayIcon,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )
except BaseException as exc:
    _qt_log(f"FATAL: PySide6 import failed: {type(exc).__name__}: {exc}")
    _qt_log(traceback.format_exc())
    sys.stderr.write(
        "CodexLongRunner (Qt) failed to start: missing or broken dependency PySide6.\n"
        f"See: {_qt_log_path_str()}\n"
    )
    raise SystemExit(2)


try:
    from qfluentwidgets import (
        BodyLabel,
        CaptionLabel,
        CardWidget,
        CheckBox,
        ComboBoxSettingCard,
        ComboBox,
        CommandBar,
        FlowLayout,
        FluentIcon as FIF,
        FluentWindow,
        MSFluentTitleBar,
        InfoBar,
        InfoBarPosition,
        isDarkTheme,
        LineEdit,
        NavigationItemPosition,
        PrimaryPushButton,
        PushButton,
        ScrollArea,
        SubtitleLabel,
        SwitchSettingCard,
        TabBar,
        TextEdit,
        Theme,
        ThemeColor,
        ToolButton,
        setThemeColor,
        setTheme,
    )
    from qfluentwidgets.common.config import OptionsConfigItem, OptionsValidator
except BaseException as exc:
    _qt_log(f"FATAL: qfluentwidgets import failed: {type(exc).__name__}: {exc}")
    _qt_log(traceback.format_exc())
    sys.stderr.write(
        "CodexLongRunner (Qt) failed to start: missing or broken dependency qfluentwidgets.\n"
        f"See: {_qt_log_path_str()}\n"
    )
    raise SystemExit(2)

from longrunner.appserver_runner import run_loop
from longrunner.mobile_server import MobileControlServer
from longrunner.power import SleepBlocker


def _default_settings_path() -> Path:
    return default_settings_path()


_QT_WARN_THROTTLE: dict[str, float] = {}


def _qt_warn_throttled(key: str, message: str, *, interval_seconds: float = 30.0) -> None:
    try:
        now = time.monotonic()
        last = _QT_WARN_THROTTLE.get(key, 0.0)
        if now - last >= interval_seconds:
            _QT_WARN_THROTTLE[key] = now
            _qt_log(message)
    except Exception:
        return


def _qt_warn_exc_throttled(key: str, label: str, exc: BaseException, *, interval_seconds: float = 30.0) -> None:
    _qt_warn_throttled(
        key,
        f"WARN: {label}: {type(exc).__name__}: {exc}",
        interval_seconds=interval_seconds,
    )


def _qt_log_exc(label: str, exc: BaseException) -> None:
    try:
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
        _qt_log(f"{label}: {type(exc).__name__}: {exc}\n{detail}")
    except Exception:
        try:
            _qt_log(f"{label}: {type(exc).__name__}: {exc}")
        except Exception:
            return


def _fmt_path_hint(path: Path | None) -> str:
    try:
        if path is None:
            return ""
        return str(path)
    except Exception:
        return ""


def _default_log_dir(project_root: Path) -> Path:
    return (project_root / "tools" / "codex-longrunner" / ".longrunner" / "logs").resolve()


def _default_run_log_path(project_root: Path) -> Path:
    return (_default_log_dir(project_root) / "run.log").resolve()


def _default_conversation_dir(project_root: Path) -> Path:
    return (project_root / "tools" / "codex-longrunner" / ".longrunner" / "conversations").resolve()


def _default_conversation_path(project_root: Path) -> Path:
    return (_default_conversation_dir(project_root) / "conversation.md").resolve()


def _ensure_dir_for_file(path: Path) -> Path:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        _qt_log_exc("ENSURE_DIR_FOR_FILE_FAILED", exc)
    return path


def _latest_conversation_file(conversation_dir: Path) -> Path | None:
    try:
        if not conversation_dir.exists():
            return None
        files = [p for p in conversation_dir.glob("conversation-*.md") if p.is_file()]
        if not files:
            legacy = conversation_dir / "conversation.md"
            return legacy if legacy.exists() else None
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return files[0]
    except Exception as exc:
        _qt_log_exc(f"LATEST_CONVERSATION_FILE_FAILED: dir={conversation_dir}", exc)
        return None


def _list_conversation_files(conversation_dir: Path) -> list[Path]:
    try:
        if not conversation_dir.exists():
            return []
        files = [p for p in conversation_dir.glob("conversation-*.md") if p.is_file()]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return files
    except Exception as exc:
        _qt_warn_throttled(
            "list_conversation_files_failed",
            f"WARN: list conversation files failed: dir={conversation_dir} err={type(exc).__name__}: {exc}",
            interval_seconds=60.0,
        )
        return []


def _short_conversation_label(path: Path) -> str:
    name = path.name
    # Make the tab label compact by removing noisy prefixes.
    name = re.sub(r"^conversation-", "", name)
    name = re.sub(r"\\.md$", "", name, flags=re.IGNORECASE)
    return name[:42] + ("…" if len(name) > 42 else "")


def _conversation_delete_buttons_qss() -> str:
    return (
        "QToolButton{"
        "border: 1px solid rgba(0,0,0,0.10);"
        "border-radius: 6px;"
        "padding: 2px 6px;"
        "min-width: 20px;"
        "}"
        "QToolButton:hover{"
        "background-color: rgba(0,0,0,0.04);"
        "}"
    )




DEFAULT_PROJECT = {
    "project_root": "",
    "plan_file": "plan.md",
    "session_name": "Project",
    "session_number": 1,
    "run_mode": "background",
    "model": "gpt-5.5",
    "effort": "medium",
    "confirm_policy": "no_interrupt",
    "project_scope": "outside_readonly",
    "network_access": "network_enabled",
    "threshold_pct": 75,
    "log_file": "",
    "conversation_file": "",
    "plan_inline": "",
    "session_name_mode": "manual",
    "outside_scope_conflict": "pause",
    "preflight_summary": True,
    "simple_mode": False,
    "fast_mode": False,
    "notify_on_plan_done": True,
    "notify_on_needs_user": True,
    "auto_git_backup_on_done": True,
    "prevent_sleep_while_running": True,
}


def make_button(button_cls: type[PushButton], icon: FIF, text: str, *, min_width: int = 132) -> PushButton:
    button = button_cls()
    button.setIcon(icon)
    button.setText(text)
    button.setMinimumWidth(min_width)
    return button


def make_tool_button(icon: FIF, tooltip: str) -> ToolButton:
    button = ToolButton()
    button.setIcon(icon)
    button.setToolTip(tooltip)
    return button


def add_field(layout: QVBoxLayout, label: str, widget: QWidget) -> None:
    layout.addWidget(BodyLabel(label))
    widget.setMinimumHeight(40)
    layout.addWidget(widget)


@dataclass
class SettingsStore:
    path: Path = field(default_factory=_default_settings_path)
    data: dict = field(default_factory=dict)

    def load(self) -> None:
        if not self.path.exists():
            self.data = {"language": "zh", "projects": [], "recycled_projects": []}
        else:
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8-sig"))
                self.data = loaded if isinstance(loaded, dict) else {}
            except Exception as exc:
                _qt_log_exc("SETTINGS_LOAD_FAILED", exc)
                self.data = {}
        self.data.setdefault("language", "zh")
        self.data.setdefault("projects", [])
        self.data.setdefault("recycled_projects", [])
        self.data.setdefault("global_completion_power_action", "none")
        self.data.setdefault("global_completion_power_delay_minutes", 0)
        self.data.setdefault("ui_theme_mode", "auto")  # auto | light | dark
        self.data.setdefault("ui_mica_enabled", True)
        self.data.setdefault("ui_accent_color", "")  # hex string like #0F6CBD
        self.data.setdefault("ui_titlebar_style", "ms")  # ms | fluent
        self.data.setdefault("tray_toast_startup", False)
        self.data.setdefault("tray_toast_copy_url", False)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.data, ensure_ascii=False, indent=2)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(self.path)
        except Exception as exc:
            _qt_log_exc(f"SETTINGS_SAVE_FAILED: path={self.path}", exc)

    @property
    def projects(self) -> list[dict]:
        value = self.data.setdefault("projects", [])
        return value if isinstance(value, list) else []

    @projects.setter
    def projects(self, value: list[dict]) -> None:
        self.data["projects"] = value

    @property
    def recycled_projects(self) -> list[dict]:
        value = self.data.setdefault("recycled_projects", [])
        return value if isinstance(value, list) else []

    @recycled_projects.setter
    def recycled_projects(self, value: list[dict]) -> None:
        self.data["recycled_projects"] = value


def apply_ui_prefs(*, store: SettingsStore, window: FluentWindow) -> None:
    # We intentionally **disable** theme switching here.
    # On some Windows setups, switching qfluentwidgets themes can leave the frameless
    # window in a broken state (missing caption buttons / not draggable).
    setTheme(Theme.LIGHT)

    mica_enabled = bool(store.data.get("ui_mica_enabled", True))
    try:
        window.setMicaEffectEnabled(mica_enabled)
    except Exception as exc:
        _qt_warn_exc_throttled("ui_prefs_mica_failed", "UI_PREFS_MICA_FAILED", exc, interval_seconds=60.0)

    accent = str(store.data.get("ui_accent_color") or "").strip()
    if accent:
        try:
            setThemeColor(QColor(accent))
        except Exception:
            _qt_log(f"UI_PREFS_ACCENT_FAILED: {accent}")

    refresh_tuned_widgets()


def app_icon() -> QIcon:
    icon_path = resource_path("installer/assets/CodexLongRunner.ico")
    if icon_path.exists():
        try:
            icon = QIcon(str(icon_path))
            if not icon.isNull():
                return icon
        except Exception:
            _qt_log(f"APP_ICON_LOAD_FAILED: {icon_path}")
    return QIcon()


def app_version() -> str:
    try:
        p = resource_path("VERSION")
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    except Exception as exc:
        _qt_log_exc("APP_VERSION_READ_FAILED", exc)
    return ""


def resource_path(rel: str) -> Path:
    """Return a path for both source and PyInstaller one-file mode."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / rel
    return Path(__file__).resolve().parent / rel

_TUNED_WIDGETS: list[weakref.ReferenceType[QWidget]] = []


def _card_qss(*, dark: bool) -> str:
    if dark:
        return (
            "QWidget{"
            # glassy dark card (closer to modern apps)
            "background-color: rgba(32, 36, 45, 165);"
            "border: 1px solid rgba(255, 255, 255, 26);"
            "border-radius: 10px;"
            "}"
        )
    return ""


def refresh_tuned_widgets() -> None:
    dark = bool(isDarkTheme())
    qss = _card_qss(dark=dark)
    alive: list[weakref.ReferenceType[QWidget]] = []
    for ref in _TUNED_WIDGETS:
        w = ref()
        if w is None:
            continue
        try:
            w.setStyleSheet(qss if dark else "")
        except Exception as exc:
            _qt_warn_exc_throttled("tuned_widget_style_failed", "TUNED_WIDGET_STYLE_FAILED", exc, interval_seconds=60.0)
        if not dark:
            try:
                w.setGraphicsEffect(None)
            except Exception as exc:
                _qt_warn_exc_throttled("tuned_widget_effect_clear_failed", "TUNED_WIDGET_EFFECT_CLEAR_FAILED", exc, interval_seconds=60.0)
        alive.append(ref)
    _TUNED_WIDGETS[:] = alive


def tune_card(card: QWidget) -> None:
    try:
        _TUNED_WIDGETS.append(weakref.ref(card))
    except Exception as exc:
        _qt_warn_exc_throttled("tune_card_track_failed", "TUNE_CARD_TRACK_FAILED", exc, interval_seconds=60.0)
    refresh_tuned_widgets()


def project_title(project: dict) -> str:
    name = str(project.get("session_name") or "").strip()
    root = str(project.get("project_root") or "").strip()
    if name:
        return name
    if root:
        return Path(root).name
    return "Untitled Project"


def _default_log_path(project_root: Path) -> Path:
    # Keep a stable default under the project root, but separate logs from conversations.
    return _default_run_log_path(project_root)


def _resolve_plan_path(project_root: Path, plan_file: str) -> Path:
    plan_name = (plan_file or "plan.md").strip() or "plan.md"
    plan_path = Path(plan_name)
    if plan_path.is_absolute():
        return plan_path
    return (project_root / plan_path).resolve()


def _tail_text(path: Path, max_chars: int) -> str:
    try:
        if not path.exists():
            return ""
        data = path.read_bytes()
        raw = data if len(data) <= max_chars else data[-max_chars:]
        for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "cp1252"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")
    except Exception as exc:
        _qt_warn_throttled(
            "tail_text_failed",
            f"WARN: tail text failed: path={path} err={type(exc).__name__}: {exc}",
            interval_seconds=60.0,
        )
        return ""


def _safe_tail_text(path: Path, max_chars: int) -> str:
    """Avoid long IO / UI stalls by short-circuiting on huge paths or slow errors."""
    try:
        return _tail_text(path, max_chars)
    except KeyboardInterrupt:
        raise
    except Exception as exc:
        _qt_warn_throttled(
            "safe_tail_text_failed",
            f"WARN: safe tail text failed: path={path} err={type(exc).__name__}: {exc}",
            interval_seconds=60.0,
        )
        return ""


def _read_json_best_effort(path: Path) -> dict:
    try:
        if not path.exists():
            return {}
        raw = path.read_text(encoding="utf-8", errors="replace")
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        _qt_warn_throttled(
            "read_json_best_effort_failed",
            f"WARN: read json failed: path={path} err={type(exc).__name__}: {exc}",
            interval_seconds=60.0,
        )
        return {}


def _plan_progress_text(plan_text: str) -> str:
    done = 0
    pending = 0
    for line in (plan_text or "").splitlines():
        if re.match(r"^\s*-\s*\[[xX]\]\s+", line):
            done += 1
        elif re.match(r"^\s*-\s*\[\s*\]\s+", line):
            pending += 1
    total = done + pending
    if total <= 0:
        return "0% (0/0)"
    pct = round((done / total) * 100, 1)
    return f"{pct}% ({done}/{total})"


def _format_reason_counts(counts: dict, *, max_items: int = 8) -> str:
    if not isinstance(counts, dict) or not counts:
        return "-"
    items: list[tuple[str, int]] = []
    for k, v in counts.items():
        key = str(k or "").strip() or "UNKNOWN"
        try:
            num = int(v)
        except Exception:
            continue
        items.append((key, num))
    items.sort(key=lambda kv: (-kv[1], kv[0]))
    shown = items[: max(0, int(max_items))]
    text = ", ".join(f"{k}={v}" for k, v in shown)
    if len(items) > len(shown):
        text += f", +{len(items) - len(shown)} more"
    return text or "-"


def _estimate_minutes_range(plan_text: str, effort: str, model: str) -> str:
    text = (plan_text or "").strip()
    if not text:
        return "unknown"
    step_count = len([line for line in text.splitlines() if line.strip().startswith("- [ ]")])
    step_count = max(1, min(24, step_count or 1))
    char_count = len(text)
    effort_factor = {"low": 0.75, "medium": 1.0, "high": 1.45, "xhigh": 2.0}.get((effort or "").strip().lower(), 1.0)
    m = (model or "").strip().lower()
    model_factor = 1.0
    if "mini" in m:
        model_factor = 0.65
    elif "5.5" in m:
        model_factor = 1.25
    elif "5.4" in m:
        model_factor = 1.1
    base_minutes = (step_count * 8.0 + char_count / 2500.0) * effort_factor * model_factor
    low = max(1, int(base_minutes * 0.7))
    high = max(low + 1, int(base_minutes * 1.5) + 1)
    if high < 60:
        return f"{low}-{high} min"
    return f"{low//60}h{low%60:02d}-{high//60}h{high%60:02d}"


def _decode_longrunner_event_line(line: str) -> dict | None:
    line = line.strip()
    if not line:
        return None
    try:
        if line.startswith("<!-- LONGRUNNER_EVENT ") and line.endswith(" -->"):
            line = line[len("<!-- LONGRUNNER_EVENT ") : -len(" -->")]
        if not line.startswith("{"):
            return None
        item = json.loads(line)
        return item if isinstance(item, dict) else None
    except Exception as exc:
        _qt_warn_throttled(
            "decode_longrunner_event_failed",
            f"WARN: decode event failed: err={type(exc).__name__}: {exc}",
            interval_seconds=60.0,
        )
        return None


def _read_longrunner_events_tail(path: Path, *, max_bytes: int = 180_000, max_events: int = 600) -> list[dict]:
    if not path.exists():
        return []
    raw = _tail_text(path, max_bytes)
    if not raw:
        _qt_warn_throttled(
            "read_events_tail_empty",
            f"WARN: conversation tail empty: path={path}",
            interval_seconds=60.0,
        )
        return []
    lines: list[str] = []
    for line in raw.splitlines():
        s = line.strip()
        if s.startswith("<!-- LONGRUNNER_EVENT ") or s.startswith("{"):
            lines.append(s)
    events: list[dict] = []
    dropped = 0
    for line in lines[-max_events:]:
        item = _decode_longrunner_event_line(line)
        if item:
            events.append(item)
        else:
            dropped += 1
    if dropped:
        _qt_warn_throttled(
            "read_events_tail_dropped",
            f"WARN: conversation events dropped: dropped={dropped} kept={len(events)} path={path}",
            interval_seconds=60.0,
        )
    return events


def _conversation_title_index(events: list[dict]) -> tuple[dict[str, str], dict[str, str]]:
    """Return (title_by_thread_id, active_title_by_thread_id) based on 'thread' events."""
    title_by_key: dict[str, str] = {"main": "Current conversation"}
    active_key = "main"
    for item in events:
        event = str(item.get("event") or "")
        if event != "thread":
            continue
        thread_id = str(item.get("thread_id") or "").strip()
        title = str(item.get("title") or item.get("text") or "").strip()
        active_key = thread_id or title or active_key
        if active_key and title:
            title_by_key[active_key] = title
    return title_by_key, {"active": active_key}


def _render_conversation_events(events: list[dict], *, recycled_titles: set[str]) -> str:
    try:
        title_by_key, _state = _conversation_title_index(events)
        blocks: list[str] = []
        active_key = "main"
        for item in events:
            ts = str(item.get("ts") or "")
            event = str(item.get("event") or "")
            marker = str(item.get("marker") or "").strip()
            thread_id = str(item.get("thread_id") or "").strip()
            if event == "thread":
                thread_id = thread_id or str(item.get("title") or item.get("text") or "").strip()
                active_key = thread_id or active_key
            key = thread_id or active_key
            title = title_by_key.get(key) or ("Current conversation" if key == "main" else key)
            if title and (title in recycled_titles or title[:24] in recycled_titles):
                continue

            text = str(item.get("text") or "").strip()
            step = str(item.get("step") or "").strip()
            if event == "context":
                continue
            label = {"prompt": "Prompt", "assistant": "Assistant", "status": "Status"}.get(event, event or "Event")
            suffix = f" [{marker}]" if marker else ""
            header = f"[{ts}] {label}{suffix}"
            if step and event != "status":
                header += f" | step: {step}"
            if event == "prompt" and step:
                text = "LongRunner sent a prompt to Codex."
            if title and event != "thread":
                header = f"{header} | thread: {title}"
            blocks.append(f"{header}\n{text}" if text else header)
        return "\n\n".join(blocks[-220:]).strip()
    except Exception as exc:
        _qt_warn_throttled(
            "render_conversation_events_failed",
            f"WARN: render conversation failed: err={type(exc).__name__}: {exc}",
            interval_seconds=60.0,
        )
        return ""


def _collect_plan_todos(plan_text: str) -> list[str]:
    items: list[str] = []
    for line in plan_text.splitlines():
        s = line.strip()
        if not s.startswith("-"):
            continue
        if s.startswith("- [ ] "):
            items.append(s[len("- [ ] ") :].strip())
        elif s.startswith("- [x] ") or s.startswith("- [X] "):
            items.append(s[6:].strip())
        elif s.startswith("- "):
            items.append(s[2:].strip())
    return [x for x in items if x]


def _parse_plan_deferred_and_blocked(plan_text: str) -> tuple[list[dict], list[dict]]:
    """Return (deferred, blocked) extracted from plan.md comments."""
    deferred: list[dict] = []
    blocked: list[dict] = []
    for line in plan_text.splitlines():
        s = line.strip()
        if "DEFERRED:" in s and s.startswith("<!--") and s.endswith("-->"):
            body = s.strip("<!-> ").strip()
            try:
                _ts_part, _sep, rest = body.partition("] ")
                ts = _ts_part.lstrip("[").strip()
                rest = rest.strip()
                if rest.startswith("DEFERRED:"):
                    rest = rest[len("DEFERRED:") :].strip()
                item, _sep2, reason = rest.partition(" | ")
                code = "UNKNOWN"
                details = reason
                if " | " in reason:
                    code, _sep3, details = reason.partition(" | ")
                deferred.append({"item": item.strip(), "code": code.strip() or "UNKNOWN", "details": details.strip(), "ts": ts})
            except Exception:
                continue
        if "BLOCKED:" in s and s.startswith("<!--") and s.endswith("-->"):
            body = s.strip("<!-> ").strip()
            try:
                _ts_part, _sep, rest = body.partition("] ")
                ts = _ts_part.lstrip("[").strip()
                rest = rest.strip()
                if rest.startswith("BLOCKED:"):
                    rest = rest[len("BLOCKED:") :].strip()
                item, _sep2, reason = rest.partition(" | ")
                code = "UNKNOWN"
                details = reason
                if " | " in reason:
                    code, _sep3, details = reason.partition(" | ")
                blocked.append({"item": item.strip(), "code": code.strip() or "UNKNOWN", "details": details.strip(), "ts": ts})
            except Exception:
                continue
    return deferred, blocked


def _unique_items(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        item = (item or "").strip()
        if not item:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _insert_items_to_plan_top(plan_text: str, items: list[str], *, title: str = "LongRunner follow-ups") -> str:
    items = _unique_items(items)
    if not items:
        return plan_text

    existing = set(x.lower() for x in _collect_plan_todos(plan_text))
    to_add = [x for x in items if x.lower() not in existing]
    if not to_add:
        return plan_text

    lines = plan_text.splitlines()
    insert_at = 0
    while insert_at < len(lines) and not lines[insert_at].strip():
        insert_at += 1
    if insert_at < len(lines) and lines[insert_at].lstrip().startswith("#"):
        insert_at += 1
        if insert_at < len(lines) and lines[insert_at].strip() == "":
            insert_at += 1

    block = [f"## {title}", ""]
    block.extend(f"- [ ] {x}" for x in to_add[:200])
    block.append("")

    new_lines = lines[:insert_at] + block + lines[insert_at:]
    return "\n".join(new_lines).strip("\n") + "\n"


def _markdown_checklist(items: list[str]) -> str:
    items = _unique_items(items)
    return "\n".join(f"- [ ] {x}" for x in items if x)


def _write_followups_file(plan_path: Path, *, deferred: list[dict], blocked: list[dict]) -> Path:
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    lines: list[str] = []
    lines.append("# LongRunner follow-ups")
    lines.append("")
    lines.append(f"Generated at: {ts}")
    lines.append(f"Plan: {plan_path.name}")
    lines.append("")

    def section(name: str, items: list[dict]) -> None:
        lines.append(f"## {name} ({len(items)})")
        lines.append("")
        by_code: dict[str, list[dict]] = {}
        for it in items:
            code = str(it.get("code") or "UNKNOWN").strip() or "UNKNOWN"
            by_code.setdefault(code, []).append(it)
        for code in sorted(by_code.keys()):
            lines.append(f"### {code}")
            lines.append("")
            for it in by_code[code][:500]:
                item_text = str(it.get("item") or "").strip()
                details = str(it.get("details") or "").strip()
                ts2 = str(it.get("ts") or "").strip()
                if not item_text:
                    continue
                if details:
                    lines.append(f"- [ ] {item_text}  ({ts2}) — {details}" if ts2 else f"- [ ] {item_text} — {details}")
                else:
                    lines.append(f"- [ ] {item_text}  ({ts2})" if ts2 else f"- [ ] {item_text}")
            lines.append("")

    section("Deferred", deferred)
    section("Blocked", blocked)

    out = plan_path.parent / "followups.md"
    out.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return out


def safe_icon(name: str, fallback):
    """Return a FluentIcon member if present; otherwise return the given fallback icon."""
    try:
        value = getattr(FIF, name, None)
        return value if value is not None else fallback
    except Exception:
        return fallback

def _open_path(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen([opener, str(path)])


def _read_text_best_effort(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


@dataclass
class QtRunnerState:
    running: bool = False
    paused: bool = False
    stopping: bool = False
    last_status: str = ""
    return_code: int | None = None
    thread: threading.Thread | None = None
    stop_event: threading.Event | None = None
    pause_event: threading.Event | None = None
    conversation_path: Path | None = None
    log_path: Path | None = None


class ProjectCard(CardWidget):
    selected = Signal(int)
    recycled = Signal(int)

    def __init__(self, index: int, project: dict) -> None:
        super().__init__()
        self.index = index
        self.setObjectName("ProjectCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(108)
        tune_card(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)

        top = QHBoxLayout()
        title = SubtitleLabel(project_title(project))
        title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        recycle_btn = make_tool_button(FIF.DELETE, "Move to recycle bin")
        recycle_btn.clicked.connect(lambda: self.recycled.emit(self.index))
        top.addWidget(title)
        top.addWidget(recycle_btn)
        layout.addLayout(top)

        root = str(project.get("project_root") or "No project root selected")
        plan = str(project.get("plan_file") or "plan.md")
        layout.addWidget(CaptionLabel(root))
        layout.addWidget(CaptionLabel(f"{project.get('run_mode', 'background')} / {project.get('model', 'gpt-5.5')} / {plan}"))

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self.selected.emit(self.index)
        super().mousePressEvent(event)


class ProjectsPage(QWidget):
    runner_finished = Signal(int, int)

    def __init__(self, store: SettingsStore) -> None:
        super().__init__()
        self.setObjectName("projects")
        self.store = store
        self.current_index = -1
        self.runners: dict[int, QtRunnerState] = {}
        self._sleep_blockers: dict[int, SleepBlocker] = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(0)

        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setChildrenCollapsible(False)
        root.addWidget(self._splitter, 1)

        left_widget = QWidget()
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(14)
        header = QHBoxLayout()
        title_block = QVBoxLayout()
        title_block.addWidget(SubtitleLabel("Projects"))
        title_block.addWidget(CaptionLabel("LongRunner workspaces and execution profiles"))
        header.addLayout(title_block)
        header.addStretch(1)
        self.add_btn = make_button(PrimaryPushButton, FIF.ADD, "Add", min_width=112)
        self.add_btn.clicked.connect(self.add_project)
        header.addWidget(self.add_btn)
        left.addLayout(header)

        self.search = LineEdit()
        self.search.setPlaceholderText("Search projects…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self.reload())
        left.addWidget(self.search)

        bar = CommandBar()
        bar.setContentsMargins(0, 0, 0, 0)

        act_refresh = QAction(safe_icon("SYNC", FIF.SYNC).icon(), "Refresh", self)
        act_refresh.triggered.connect(self.reload_from_disk)
        act_root = QAction(safe_icon("FOLDER", FIF.FOLDER).icon(), "Root", self)
        act_root.triggered.connect(self.pick_project_root)
        act_plan = QAction(safe_icon("DOCUMENT", FIF.DOCUMENT).icon(), "Plan", self)
        act_plan.triggered.connect(self.pick_plan_file)
        act_create_plan = QAction(safe_icon("FOLDER_ADD", FIF.FOLDER_ADD).icon(), "Create plan", self)
        act_create_plan.triggered.connect(self.create_plan_template)
        act_log = QAction(safe_icon("VIEW", FIF.VIEW).icon(), "Log", self)
        act_log.triggered.connect(self.open_log)
        act_conv = QAction(safe_icon("CHAT", FIF.CHAT).icon(), "Conversation", self)
        act_conv.triggered.connect(self.open_conversation)
        act_plan_editor = QAction(safe_icon("EDIT", FIF.EDIT).icon(), "Edit plan", self)
        act_plan_editor.triggered.connect(self.edit_plan_in_window)
        act_conv_editor = QAction(safe_icon("EDIT", FIF.EDIT).icon(), "Edit conversation", self)
        act_conv_editor.triggered.connect(self.edit_conversation_in_window)
        act_conv_bin = QAction(safe_icon("BROOM", FIF.BROOM).icon(), "Conversation bin", self)
        act_conv_bin.triggered.connect(self.open_conversation_bin)
        act_export_md = QAction(safe_icon("IMAGE_EXPORT", FIF.IMAGE_EXPORT).icon(), "Export MD", self)
        act_export_md.triggered.connect(lambda: self.export_conversation("md"))
        act_export_txt = QAction(safe_icon("IMAGE_EXPORT", FIF.IMAGE_EXPORT).icon(), "Export TXT", self)
        act_export_txt.triggered.connect(lambda: self.export_conversation("txt"))
        act_check = QAction(safe_icon("COMMAND_PROMPT", FIF.COMMAND_PROMPT).icon(), "Check codex", self)
        act_check.triggered.connect(self.check_codex)
        # Not all qfluentwidgets versions ship a BULLET_LIST icon; use a stable icon name.
        act_review = QAction(safe_icon("BULLET_LIST", FIF.CHECKBOX).icon(), "Review deferred", self)
        act_review.triggered.connect(self.open_review_queue)

        for act in (act_refresh, act_root, act_plan, act_create_plan, act_log, act_conv, act_review):
            bar.addAction(act)
        bar.addSeparator()
        for act in (act_plan_editor, act_conv_editor, act_conv_bin, act_export_md, act_export_txt, act_check):
            bar.addHiddenAction(act)
        left.addWidget(bar)

        self.scroll = ScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.list_widget = QWidget()
        self.list_layout = QVBoxLayout(self.list_widget)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(12)
        self.scroll.setWidget(self.list_widget)
        left.addWidget(self.scroll, 1)
        self._splitter.addWidget(left_widget)

        self.detail = CardWidget()
        self.detail.setMinimumWidth(520)
        tune_card(self.detail)
        detail_layout = QVBoxLayout(self.detail)
        detail_layout.setContentsMargins(22, 20, 22, 20)
        detail_layout.setSpacing(14)
        detail_layout.addWidget(SubtitleLabel("Project Details"))

        self.session_name = LineEdit()
        self.project_root = LineEdit()
        self.plan_file = LineEdit()
        self.session_number = LineEdit()
        self.threshold_pct = LineEdit()
        self.log_file = LineEdit()
        self.conversation_file = LineEdit()
        self.session_name_mode = ComboBox()
        self.session_name_mode.addItems(["manual", "project_time"])
        self.run_mode = ComboBox()
        self.run_mode.addItems(["background", "desktop", "ui"])
        self.model = ComboBox()
        self.model.addItems(["gpt-5.2", "gpt-5.4", "gpt-5.4-mini", "gpt-5.3-codex", "gpt-5.5"])
        self.effort = ComboBox()
        self.effort.addItems(["low", "medium", "high", "xhigh"])
        self.confirm_policy = ComboBox()
        self.confirm_policy.addItems(["auto_continue", "pause", "no_interrupt"])
        self.project_scope = ComboBox()
        self.project_scope.addItems(["outside_readonly", "outside_readwrite", "project_only"])
        self.outside_scope_conflict = ComboBox()
        self.outside_scope_conflict.addItems(["pause", "defer"])
        self.network_access = ComboBox()
        self.network_access.addItems(["network_disabled", "network_enabled"])
        self.preflight_summary = CheckBox("Summarize project before run")
        self.simple_mode = CheckBox("Simple mode")
        self.fast_mode = CheckBox("Fast mode")
        self.notify_on_plan_done = CheckBox("Notify on project completion")
        self.notify_on_needs_user = CheckBox("Notify when approval is needed")
        self.auto_git_backup_on_done = CheckBox("Auto commit and push when done")
        self.prevent_sleep_while_running = CheckBox("Prevent sleep while running")
        self.plan_inline = TextEdit()
        self.plan_inline.setMinimumHeight(260)
        # Keep conversation file override as an advanced option.

        detail_scroll = ScrollArea()
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setFrameShape(QFrame.NoFrame)
        detail_body = QWidget()
        form = QVBoxLayout(detail_body)
        form.setContentsMargins(2, 0, 14, 0)
        form.setSpacing(10)
        fields = [
            ("Name", self.session_name),
            ("Root", self.project_root),
            ("Plan file", self.plan_file),
            ("Session #", self.session_number),
            ("Threshold %", self.threshold_pct),
            ("Log file", self.log_file),
            ("Conversation (optional override)", self.conversation_file),
            ("Naming", self.session_name_mode),
            ("Run mode", self.run_mode),
            ("Model", self.model),
            ("Effort", self.effort),
            ("Confirm", self.confirm_policy),
            ("Boundary", self.project_scope),
            ("External block", self.outside_scope_conflict),
            ("Network", self.network_access),
            ("Plan", self.plan_inline),
        ]
        for label, widget in fields:
            add_field(form, label, widget)

        toggles = FlowLayout(needAni=False, isTight=True)
        toggles.setContentsMargins(0, 8, 0, 8)
        checks = [
            self.preflight_summary,
            self.simple_mode,
            self.fast_mode,
            self.notify_on_plan_done,
            self.notify_on_needs_user,
            self.auto_git_backup_on_done,
            self.prevent_sleep_while_running,
        ]
        for checkbox in checks:
            checkbox.setMinimumHeight(38)
            toggles.addWidget(checkbox)
        form.addLayout(toggles)
        form.addStretch(1)
        detail_scroll.setWidget(detail_body)
        self._detail_splitter = QSplitter(Qt.Vertical)
        self._detail_splitter.setChildrenCollapsible(False)
        self._detail_splitter.addWidget(detail_scroll)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.save_btn = make_button(PrimaryPushButton, FIF.SAVE, "Save", min_width=126)
        self.save_btn.clicked.connect(self.save_current)
        self.run_btn = make_button(PrimaryPushButton, FIF.PLAY, "Run", min_width=126)
        self.run_btn.clicked.connect(self.run_current)
        self.pause_btn = make_button(PushButton, FIF.PAUSE, "Pause", min_width=126)
        self.pause_btn.clicked.connect(self.pause_current)
        self.resume_btn = make_button(PushButton, FIF.PLAY_SOLID, "Resume", min_width=126)
        self.resume_btn.clicked.connect(self.resume_current)
        self.stop_btn = make_button(PushButton, FIF.SYNC, "Stop", min_width=126)
        self.stop_btn.clicked.connect(self.stop_current)
        actions.addWidget(self.save_btn)
        actions.addWidget(self.run_btn)
        actions.addWidget(self.pause_btn)
        actions.addWidget(self.resume_btn)
        actions.addWidget(self.stop_btn)
        actions.addStretch(1)
        detail_layout.addLayout(actions)

        bottom = QWidget()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(8)
        self.status_label = CaptionLabel("")
        bottom_layout.addWidget(self.status_label)
        self.plan_progress_label = CaptionLabel("Plan progress: 0% (0/0)")
        bottom_layout.addWidget(self.plan_progress_label)
        self.eta_label = CaptionLabel("Estimated completion: unknown")
        bottom_layout.addWidget(self.eta_label)
        self.reason_summary_label = CaptionLabel("Deferred/Blocked reasons: -")
        bottom_layout.addWidget(self.reason_summary_label)
        self.conv_tab = TabBar()
        self.conv_tab.setMovable(True)
        try:
            # Hide the built-in "+" add-tab button; users manage conversations via auto-rotation.
            self.conv_tab.setAddButtonVisible(False)
        except Exception as exc:
            _qt_warn_exc_throttled("tabbar_add_button_visible_failed", "TABBAR_SET_ADD_BUTTON_VISIBLE_FAILED", exc, interval_seconds=60.0)
        # TabBar API varies across qfluentwidgets versions; avoid calling non-portable methods.
        tab_row = QHBoxLayout()
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.addWidget(self.conv_tab, 1)
        self.conv_delete_btn = QToolButton()
        self.conv_delete_btn.setText("🗑")
        self.conv_delete_btn.setToolTip("Recycle selected conversation")
        self.conv_delete_btn.setStyleSheet(_conversation_delete_buttons_qss())
        self.conv_delete_btn.clicked.connect(self._recycle_selected_conversation_tab)
        tab_row.addWidget(self.conv_delete_btn, 0, Qt.AlignRight)
        bottom_layout.addLayout(tab_row)
        self.conv_tab.currentChanged.connect(lambda _i: self._refresh_runtime_view())
        self.log_view = TextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(200)
        bottom_layout.addWidget(self.log_view, 1)
        self._detail_splitter.addWidget(bottom)
        detail_layout.addWidget(self._detail_splitter, 1)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(1800)
        self._refresh_timer.timeout.connect(self._refresh_runtime_view)
        self._refresh_timer.start()
        self._splitter.addWidget(self.detail)

        # Restore splitter sizes (best effort).
        try:
            sizes = store.data.get("ui_splitter_projects_h_sizes")
            if isinstance(sizes, list) and all(isinstance(x, int) for x in sizes) and len(sizes) == 2:
                self._splitter.setSizes([int(sizes[0]), int(sizes[1])])
            else:
                self._splitter.setSizes([860, 740])
        except Exception:
            self._splitter.setSizes([860, 740])
        try:
            sizes2 = store.data.get("ui_splitter_project_details_v_sizes")
            if isinstance(sizes2, list) and all(isinstance(x, int) for x in sizes2) and len(sizes2) == 2:
                self._detail_splitter.setSizes([int(sizes2[0]), int(sizes2[1])])
            else:
                self._detail_splitter.setSizes([620, 340])
        except Exception:
            self._detail_splitter.setSizes([620, 340])

        def _persist_splitter_sizes() -> None:
            try:
                store.data["ui_splitter_projects_h_sizes"] = list(map(int, self._splitter.sizes()))
                store.data["ui_splitter_project_details_v_sizes"] = list(map(int, self._detail_splitter.sizes()))
                store.save()
            except Exception as exc:
                _qt_warn_exc_throttled("splitter_sizes_save_failed", "SPLITTER_SIZES_SAVE_FAILED", exc, interval_seconds=60.0)

        self._splitter.splitterMoved.connect(lambda _p, _i: _persist_splitter_sizes())
        self._detail_splitter.splitterMoved.connect(lambda _p, _i: _persist_splitter_sizes())

        self.plan_inline.textChanged.connect(self._refresh_plan_meta_labels)
        self.model.currentTextChanged.connect(lambda _v: self._refresh_plan_meta_labels())
        self.effort.currentTextChanged.connect(lambda _v: self._refresh_plan_meta_labels())
        # Conversation file picker is derived from project root + default conversations dir.
        # Conversation file override affects runtime view.
        self.conversation_file.textChanged.connect(lambda _v: self._refresh_runtime_view())

        self.reload()

    def reload(self) -> None:
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        projects = self.store.projects
        query = self.search.text().strip().lower() if hasattr(self, "search") else ""
        if not projects:
            self.list_layout.addWidget(CaptionLabel("No projects yet"))
            self.current_index = -1
            self.load_detail(None)
        else:
            shown = 0
            for index, project in enumerate(projects):
                if query:
                    hay = " ".join(
                        [
                            project_title(project),
                            str(project.get("project_root") or ""),
                            str(project.get("plan_file") or ""),
                            str(project.get("model") or ""),
                            str(project.get("run_mode") or ""),
                        ]
                    ).lower()
                    if query not in hay:
                        continue
                card = ProjectCard(index, project)
                card.selected.connect(self.select_project)
                card.recycled.connect(self.recycle_project)
                self.list_layout.addWidget(card)
                shown += 1
            if query and shown == 0:
                self.list_layout.addWidget(CaptionLabel("No matches"))
            self.list_layout.addStretch(1)
            self.select_project(0 if self.current_index < 0 else min(self.current_index, len(projects) - 1))

    def reload_from_disk(self) -> None:
        self.store.load()
        self.reload()
        self.toast("Reloaded")

    def select_project(self, index: int) -> None:
        self.current_index = index
        projects = self.store.projects
        self.load_detail(projects[index] if 0 <= index < len(projects) else None)
        self._refresh_runtime_view()

    def load_detail(self, project: dict | None) -> None:
        project = project or {}
        self.session_name.setText(str(project.get("session_name") or ""))
        self.project_root.setText(str(project.get("project_root") or ""))
        self.plan_file.setText(str(project.get("plan_file") or "plan.md"))
        self.session_number.setText(str(project.get("session_number") or 1))
        self.threshold_pct.setText(str(project.get("threshold_pct") or 75))
        self.log_file.setText(str(project.get("log_file") or ""))
        self.conversation_file.setText(str(project.get("conversation_file") or ""))
        self.session_name_mode.setCurrentText(str(project.get("session_name_mode") or "manual"))
        self.run_mode.setCurrentText(str(project.get("run_mode") or "background"))
        self.model.setCurrentText(str(project.get("model") or "gpt-5.5"))
        self.effort.setCurrentText(str(project.get("effort") or "medium"))
        self.confirm_policy.setCurrentText(str(project.get("confirm_policy") or "no_interrupt"))
        self.project_scope.setCurrentText(str(project.get("project_scope") or "outside_readonly"))
        self.outside_scope_conflict.setCurrentText(str(project.get("outside_scope_conflict") or "pause"))
        self.network_access.setCurrentText(str(project.get("network_access") or "network_enabled"))
        self.preflight_summary.setChecked(bool(project.get("preflight_summary", True)))
        self.simple_mode.setChecked(bool(project.get("simple_mode", False)))
        self.fast_mode.setChecked(bool(project.get("fast_mode", False)))
        self.notify_on_plan_done.setChecked(bool(project.get("notify_on_plan_done", True)))
        self.notify_on_needs_user.setChecked(bool(project.get("notify_on_needs_user", True)))
        self.auto_git_backup_on_done.setChecked(bool(project.get("auto_git_backup_on_done", True)))
        self.prevent_sleep_while_running.setChecked(bool(project.get("prevent_sleep_while_running", True)))
        self.plan_inline.setPlainText(str(project.get("plan_inline") or ""))
        self._refresh_controls()
        self._refresh_runtime_view()
        self._refresh_plan_meta_labels()

    def _refresh_plan_meta_labels(self) -> None:
        current = self._current_project()
        plan_text = self.plan_inline.toPlainText()
        if not plan_text.strip() and current is not None:
            _index, project = current
            root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
            try:
                if root_text:
                    plan_path = _resolve_plan_path(Path(root_text).resolve(strict=False), str(project.get("plan_file") or self.plan_file.text() or "plan.md"))
                    if plan_path.exists():
                        plan_text = _read_text_best_effort(plan_path)
            except Exception as exc:
                _qt_warn_exc_throttled("plan_meta_read_failed", "PLAN_META_READ_FAILED", exc, interval_seconds=60.0)
        progress = _plan_progress_text(plan_text)
        eta = _estimate_minutes_range(plan_text, self.effort.currentText(), self.model.currentText())
        self.plan_progress_label.setText(f"Plan progress: {progress}")
        self.eta_label.setText(f"Estimated completion: {eta}")
        # Also surface deferred/blocked reason summary from run_summary.json if available.
        try:
            if current is not None:
                _index, project = current
                root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
                log_text = str(project.get("log_file") or self.log_file.text()).strip()
                if root_text:
                    project_root = Path(root_text).resolve(strict=False)
                    log_path = Path(log_text) if log_text else _default_log_path(project_root)
                    summary = _read_json_best_effort(log_path.parent / "run_summary.json")
                    if summary:
                        d = summary.get("deferred_by_code") if isinstance(summary.get("deferred_by_code"), dict) else {}
                        b = summary.get("blocked_by_code") if isinstance(summary.get("blocked_by_code"), dict) else {}
                        self.reason_summary_label.setText(
                            "Deferred/Blocked reasons: "
                            + _format_reason_counts(d)
                            + " | "
                            + _format_reason_counts(b)
                        )
                        return
        except Exception as exc:
            _qt_warn_exc_throttled("reason_summary_read_failed", "REASON_SUMMARY_READ_FAILED", exc, interval_seconds=60.0)
        self.reason_summary_label.setText("Deferred/Blocked reasons: -")

    def add_project(self) -> None:
        self.store.projects = [*self.store.projects, dict(DEFAULT_PROJECT)]
        self.current_index = len(self.store.projects) - 1
        self.store.save()
        self.reload()
        self.toast("Project added")

    def recycle_project(self, index: int) -> None:
        projects = self.store.projects
        if not (0 <= index < len(projects)):
            return
        project = projects.pop(index)
        self.store.projects = projects
        self.store.recycled_projects = [*self.store.recycled_projects, project]
        self.store.save()
        self.current_index = min(index, len(projects) - 1)
        self.reload()
        self.toast("Project moved to recycle bin")

    def save_current(self) -> None:
        projects = self.store.projects
        if not (0 <= self.current_index < len(projects)):
            return
        project = {**DEFAULT_PROJECT, **projects[self.current_index]}
        project.update(
            {
                "session_name": self.session_name.text().strip(),
                "project_root": self.project_root.text().strip(),
                "plan_file": self.plan_file.text().strip() or "plan.md",
                "session_number": self._int_value(self.session_number.text(), 1, 1, 9999),
                "threshold_pct": self._int_value(self.threshold_pct.text(), 75, 10, 95),
                "log_file": self.log_file.text().strip(),
                "conversation_file": self.conversation_file.text().strip(),
                "session_name_mode": self.session_name_mode.currentText(),
                "run_mode": self.run_mode.currentText(),
                "model": self.model.currentText(),
                "effort": self.effort.currentText(),
                "confirm_policy": self.confirm_policy.currentText(),
                "project_scope": self.project_scope.currentText(),
                "outside_scope_conflict": self.outside_scope_conflict.currentText(),
                "network_access": self.network_access.currentText(),
                "preflight_summary": self.preflight_summary.isChecked(),
                "simple_mode": self.simple_mode.isChecked(),
                "fast_mode": self.fast_mode.isChecked(),
                "notify_on_plan_done": self.notify_on_plan_done.isChecked(),
                "notify_on_needs_user": self.notify_on_needs_user.isChecked(),
                "auto_git_backup_on_done": self.auto_git_backup_on_done.isChecked(),
                "prevent_sleep_while_running": self.prevent_sleep_while_running.isChecked(),
                "plan_inline": self.plan_inline.toPlainText().strip().replace("\r\n", "\n"),
            }
        )
        projects[self.current_index] = project
        self.store.projects = projects
        self.store.save()
        self.reload()
        self.toast("Settings saved")

    def pick_project_root(self) -> None:
        current = self._current_project()
        start = self.project_root.text().strip() if current else ""
        path = QFileDialog.getExistingDirectory(self, "Select project root", start or str(Path.home()))
        if path:
            self.project_root.setText(path)
            if not self.session_name.text().strip():
                self.session_name.setText(Path(path).name)

    def pick_plan_file(self) -> None:
        current = self._current_project()
        project_root = self.project_root.text().strip() if current else ""
        start = project_root or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "Select plan file", start, "Markdown/Text (*.md *.txt);;All files (*.*)")
        if path:
            if project_root:
                try:
                    plan = Path(path).resolve()
                    root = Path(project_root).resolve()
                    self.plan_file.setText(str(plan.relative_to(root)))
                    return
                except Exception as exc:
                    _qt_warn_exc_throttled("plan_relative_to_root_failed", "PLAN_RELATIVE_TO_ROOT_FAILED", exc, interval_seconds=60.0)
            self.plan_file.setText(path)

    def create_plan_template(self) -> None:
        root_text = self.project_root.text().strip()
        if not root_text:
            InfoBar.error("Error", "Project root is required", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
            return
        plan_path = _resolve_plan_path(Path(root_text).resolve(), self.plan_file.text().strip() or "plan.md")
        if not plan_path.exists():
            plan_path.parent.mkdir(parents=True, exist_ok=True)
            plan_path.write_text("- [ ] Write the first thing to do\n- [ ] Write the second thing\n", encoding="utf-8")
        _open_path(plan_path)

    def open_log(self) -> None:
        current = self._current_project()
        if current is None:
            return
        _index, project = current
        root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
        if not root_text:
            return
        log_path = Path(str(project.get("log_file") or self.log_file.text()).strip()) if str(project.get("log_file") or self.log_file.text()).strip() else _default_log_path(Path(root_text).resolve())
        if log_path.exists():
            _open_path(log_path)
        else:
            InfoBar.warning("Missing", f"Log not found: {log_path}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)

    def open_conversation(self) -> None:
        path = self._conversation_path_for_current()
        if path and path.exists():
            _open_path(path)
        elif path:
            current = self._current_project()
            if current is not None:
                _index, project = current
                root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
                if root_text:
                    project_root = Path(root_text).resolve(strict=False)
        conv_dir = _default_conversation_dir(project_root)
        latest = _latest_conversation_file(conv_dir)
        if latest and latest.exists():
            _open_path(latest)
            return
            InfoBar.warning("Missing", f"Conversation not found: {path}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)

    def edit_plan_in_window(self) -> None:
        current = self._current_project()
        if current is None:
            return
        _index, project = current
        root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
        if not root_text:
            InfoBar.warning("Missing", "Project root is required", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
            return
        plan_path = _resolve_plan_path(Path(root_text).resolve(strict=False), str(project.get("plan_file") or self.plan_file.text() or "plan.md").strip())
        EditorWindow.open_for_file("Plan editor", plan_path)

    def open_review_queue(self) -> None:
        current = self._current_project()
        if current is None:
            return
        _index, project = current
        root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
        if not root_text:
            InfoBar.warning("Missing", "Project root is required", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
            return
        plan_path = _resolve_plan_path(Path(root_text).resolve(strict=False), str(project.get("plan_file") or self.plan_file.text() or "plan.md").strip())
        try:
            raw = _read_text_best_effort(plan_path) if plan_path.exists() else ""
        except Exception as exc:
            InfoBar.error("Error", str(exc), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)
            return
        deferred, blocked = _parse_plan_deferred_and_blocked(raw)
        todo = _collect_plan_todos(raw)
        win = ReviewQueueWindow(plan_path=plan_path, deferred=deferred, blocked=blocked, todo_count=len(todo))
        win.show()

    def edit_conversation_in_window(self) -> None:
        path = self._conversation_path_for_current()
        if path and path.exists():
            EditorWindow.open_for_file("Conversation editor", path)
            return
        current = self._current_project()
        if current is None:
            return
        _index, project = current
        root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
        if not root_text:
            return
        project_root = Path(root_text).resolve(strict=False)
        conv_dir = _default_conversation_dir(project_root)
        latest = _latest_conversation_file(conv_dir)
        if latest and latest.exists():
            EditorWindow.open_for_file("Conversation editor", latest)
            return
        if path:
            InfoBar.warning("Missing", f"Conversation not found: {path}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)

    def open_conversation_bin(self) -> None:
        current = self._current_project()
        if current is None:
            return
        index, project = current
        path = self._conversation_path_for_current()
        if not path:
            return
        if not path.exists():
            InfoBar.warning("Missing", f"Conversation not found: {path}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
            return

        events = _read_longrunner_events_tail(path)
        title_by_key, _state = _conversation_title_index(events)
        titles = sorted({t for t in title_by_key.values() if t})

        recycled_list = project.get("conversation_recycled_titles")
        recycled: set[str] = set(recycled_list if isinstance(recycled_list, list) else [])

        win = QWidget()
        win.setWindowTitle("Conversation recycle bin")
        win.resize(560, 420)
        layout = QVBoxLayout(win)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        layout.addWidget(SubtitleLabel("Recycle / restore conversation threads"))

        picker_row = QHBoxLayout()
        picker = ComboBox()
        picker.addItems(titles or ["(no threads found)"])
        picker_row.addWidget(picker, 1)
        add_btn = make_button(PrimaryPushButton, FIF.DELETE, "Recycle selected", min_width=170)

        recycled_view = TextEdit()
        recycled_view.setReadOnly(True)
        recycled_view.setPlainText("\n".join(sorted(recycled)) if recycled else "(empty)")

        restore_picker = ComboBox()
        restore_picker.addItems(sorted(recycled) if recycled else ["(empty)"])

        def sync_views() -> None:
            recycled_view.setPlainText("\n".join(sorted(recycled)) if recycled else "(empty)")
            restore_picker.clear()
            restore_picker.addItems(sorted(recycled) if recycled else ["(empty)"])

        def add_selected() -> None:
            title = picker.currentText().strip()
            if not title or title.startswith("("):
                return
            recycled.add(title)
            project["conversation_recycled_titles"] = sorted(recycled)
            self.store.projects[index] = project
            self.store.save()
            sync_views()
            self._refresh_runtime_view()

        add_btn.clicked.connect(add_selected)
        picker_row.addWidget(add_btn)
        layout.addLayout(picker_row)

        layout.addWidget(BodyLabel("Recycled titles"))
        layout.addWidget(recycled_view, 1)

        restore_row = QHBoxLayout()
        restore_row.addWidget(restore_picker, 1)
        restore_btn = make_button(PushButton, FIF.ACCEPT, "Restore selected", min_width=170)

        def restore_selected() -> None:
            title = restore_picker.currentText().strip()
            if not title or title.startswith("("):
                return
            recycled.discard(title)
            project["conversation_recycled_titles"] = sorted(recycled)
            self.store.projects[index] = project
            self.store.save()
            sync_views()
            self._refresh_runtime_view()

        restore_btn.clicked.connect(restore_selected)
        restore_row.addWidget(restore_btn)
        layout.addLayout(restore_row)

        close_btn = make_button(PushButton, FIF.CLOSE, "Close", min_width=120)
        close_btn.clicked.connect(win.close)
        layout.addWidget(close_btn, 0, Qt.AlignRight)
        win.show()

    def recycle_current_conversation_file(self) -> None:
        current = self._current_project()
        if current is None:
            return
        _index, project = current
        root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
        if not root_text:
            return
        project_root = Path(root_text).resolve(strict=False)
        conv_dir = _default_conversation_dir(project_root)
        target = _latest_conversation_file(conv_dir) or self._conversation_path_for_current()
        if not target or not target.exists():
            InfoBar.warning("Missing", "No conversation file to recycle", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
            return
        resp = QMessageBox.question(self, "Recycle conversation file", f"Send to Recycle Bin?\n\n{target}")
        if resp != QMessageBox.StandardButton.Yes:
            return
        if _send_to_recycle_bin(target):
            InfoBar.success("Recycled", f"Moved to Recycle Bin: {target.name}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2600)
            self._refresh_runtime_view()
        else:
            InfoBar.error("Failed", f"Could not recycle: {target}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)

    def _recycle_selected_conversation_tab(self) -> None:
        try:
            idx = self.conv_tab.currentIndex()
            data = str(self.conv_tab.tabData(idx) or "").strip() if idx >= 0 else ""
            if not data:
                return
            p = Path(data)
            if not p.exists():
                return
            resp = QMessageBox.question(self, "Recycle conversation file", f"Send to Recycle Bin?\n\n{p}")
            if resp != QMessageBox.StandardButton.Yes:
                return
            if _send_to_recycle_bin(p):
                InfoBar.success("Recycled", f"Moved to Recycle Bin: {p.name}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2000)
                self._refresh_runtime_view()
            else:
                InfoBar.error("Failed", f"Could not recycle: {p}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3000)
        except Exception as exc:
            _qt_log_exc("RECYCLE_SELECTED_CONVERSATION_FAILED", exc)

    def export_conversation(self, suffix: str) -> None:
        src = self._conversation_path_for_current()
        if not src or not src.exists():
            InfoBar.warning("Missing", "No conversation record yet", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
            return
        default_name = src.with_suffix(f".export.{suffix}").name
        path, _ = QFileDialog.getSaveFileName(self, f"Export {suffix.upper()}", str(src.with_name(default_name)), f"{suffix.upper()} (*.{suffix});;All files (*.*)")
        if not path:
            return
        target = Path(path)
        if suffix.lower() == "txt":
            target.write_text(_read_text_best_effort(src), encoding="utf-8")
        else:
            shutil.copyfile(src, target)
        InfoBar.success("Exported", str(target), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2600)

    def check_codex(self) -> None:
        try:
            result = subprocess.run(["codex", "--version"], capture_output=True, text=True, timeout=12)
            text = (result.stdout or result.stderr or "").strip()
            if result.returncode == 0:
                InfoBar.success("codex CLI OK", text or "codex --version succeeded", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2600)
            else:
                InfoBar.error("codex failed", text or f"exit {result.returncode}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)
        except Exception as exc:
            InfoBar.error("codex failed", str(exc), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)

    def _conversation_path_for_current(self) -> Path | None:
        current = self._current_project()
        if current is None:
            return None
        _index, project = current
        root_text = str(project.get("project_root") or self.project_root.text() or "").strip()
        if not root_text:
            return None
        project_root = Path(root_text).resolve()
        log_path = Path(str(project.get("log_file") or self.log_file.text()).strip()) if str(project.get("log_file") or self.log_file.text()).strip() else _default_log_path(project_root)
        conversation_text = str(project.get("conversation_file") or self.conversation_file.text()).strip()
        if conversation_text:
            return Path(conversation_text)
        conv_dir = _default_conversation_dir(project_root)
        return _latest_conversation_file(conv_dir) or _default_conversation_path(project_root)

    def _int_value(self, text: str, default: int, minimum: int, maximum: int) -> int:
        try:
            value = int(str(text).strip())
        except Exception:
            value = default
        return max(minimum, min(maximum, value))

    def _current_project(self) -> tuple[int, dict] | None:
        projects = self.store.projects
        if not (0 <= self.current_index < len(projects)):
            return None
        return self.current_index, projects[self.current_index]

    def _refresh_controls(self) -> None:
        current = self._current_project()
        can_run = False
        state = None
        if current is not None:
            index, project = current
            project_root = str(project.get("project_root") or "").strip()
            can_run = bool(project_root)
            state = self.runners.get(index)
        if state is None:
            self.run_btn.setEnabled(can_run)
            self.pause_btn.setEnabled(False)
            self.resume_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)
            return
        self.run_btn.setEnabled(can_run and not state.running)
        self.pause_btn.setEnabled(state.running and not state.paused and not state.stopping)
        self.resume_btn.setEnabled(state.running and state.paused and not state.stopping)
        self.stop_btn.setEnabled(state.running and not state.stopping)

    def _refresh_runtime_view(self) -> None:
        start = time.time()
        current = self._current_project()
        if current is None:
            self.status_label.setText("")
            self.log_view.setPlainText("")
            self._refresh_controls()
            return
        index, project = current
        state = self.runners.get(index)
        if state is None:
            self.status_label.setText("Idle")
        else:
            if state.stopping:
                self.status_label.setText("Stopping after current turn...")
            elif state.paused:
                self.status_label.setText("Paused")
            elif state.running:
                self.status_label.setText(state.last_status or "Running...")
            else:
                done = f"Exit {state.return_code}" if state.return_code is not None else "Stopped"
                self.status_label.setText(state.last_status or done)

        project_root_text = str(project.get("project_root") or "").strip()
        try:
            project_root = Path(project_root_text).resolve(strict=False) if project_root_text else Path(".").resolve(strict=False)
        except Exception:
            project_root = Path(".")
        log_path = Path(str(project.get("log_file") or "").strip()) if str(project.get("log_file") or "").strip() else _default_log_path(project_root)
        conv_dir = _default_conversation_dir(project_root)
        conv_files = _list_conversation_files(conv_dir)

        # Sync tabs with available conversation files (best effort, keep current selection if possible).
        try:
            current_selected = ""
            if self.conv_tab.count() > 0:
                idx0 = self.conv_tab.currentIndex()
                if idx0 >= 0:
                    current_selected = str(self.conv_tab.tabData(idx0) or "")
            # Rebuild if mismatch.
            expected = [str(p) for p in conv_files[:20]]
            existing = [str(self.conv_tab.tabData(i) or "") for i in range(self.conv_tab.count())]
            if expected != existing:
                self.conv_tab.clear()
                for p in conv_files[:20]:
                    self.conv_tab.addTab(_short_conversation_label(p))
                    self.conv_tab.setTabData(self.conv_tab.count() - 1, str(p))
                # Restore selection if still present.
                if current_selected:
                    for i in range(self.conv_tab.count()):
                        if str(self.conv_tab.tabData(i) or "") == current_selected:
                            self.conv_tab.setCurrentIndex(i)
                            break
        except Exception as exc:
            _qt_warn_exc_throttled("conversation_tab_sync_failed", "CONVERSATION_TAB_SYNC_FAILED", exc, interval_seconds=60.0)

        conversation_path = None
        try:
            idx = self.conv_tab.currentIndex()
            data = str(self.conv_tab.tabData(idx) or "").strip() if idx >= 0 else ""
            if data:
                conversation_path = Path(data)
        except Exception:
            conversation_path = None
        if conversation_path is None:
            conversation_path = conv_files[0] if conv_files else (_latest_conversation_file(conv_dir) or _default_conversation_path(project_root))
        # Only refresh heavy text view when relevant (avoid UI stalls).
        state_key = ""
        if state is not None:
            state_key = f"{state.running}-{state.paused}-{state.stopping}-{state.return_code}-{state.last_status}"
        key = (index, str(log_path), str(conversation_path), state_key)
        should_refresh_text = getattr(self, "_last_view_key", None) != key
        # Refresh periodically even if nothing changes.
        now = time.time()
        last_ts = float(getattr(self, "_last_view_ts", 0.0) or 0.0)
        if not should_refresh_text and (now - last_ts) < 3.5:
            self._refresh_controls()
            return
        self._last_view_key = key
        self._last_view_ts = now

        # Conversation view: show only conversation records, no run.log tail.
        text = ""
        tail2 = _safe_tail_text(conversation_path, 14000)
        if tail2:
            recycled = set()
            rendered = ""
            try:
                events = _read_longrunner_events_tail(conversation_path)
                rendered = _render_conversation_events(events, recycled_titles=recycled)
            except Exception:
                rendered = ""
            text += (rendered.strip() if rendered else tail2.strip()) + "\n"
        self.log_view.setPlainText(text.strip())
        elapsed_ms = int((time.time() - start) * 1000)
        if elapsed_ms > 450:
            self.status_label.setText(f"{self.status_label.text()} (UI refresh {elapsed_ms}ms)".strip())
        self._refresh_controls()

    def run_current(self) -> None:
        current = self._current_project()
        if current is None:
            return
        index, project = current
        if self.runners.get(index) and self.runners[index].running:
            return
        project_root_text = str(project.get("project_root") or "").strip()
        if not project_root_text:
            InfoBar.error("Error", "Project root is required", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
            return
        project_root = Path(project_root_text).resolve()
        if not (project_root / "AGENTS.md").exists():
            InfoBar.error("Error", f"Missing AGENTS.md: {project_root}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)
            return

        plan_path = _resolve_plan_path(project_root, str(project.get("plan_file") or "plan.md"))
        plan_inline = str(project.get("plan_inline") or "").strip().replace("\r\n", "\n")
        if plan_inline:
            try:
                plan_path.parent.mkdir(parents=True, exist_ok=True)
                if not plan_path.exists():
                    plan_path.write_text(plan_inline + "\n", encoding="utf-8")
            except Exception as exc:
                InfoBar.error("Error", f"Failed to write plan: {exc}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)
                return
        if not plan_path.exists():
            InfoBar.error("Error", f"Missing plan: {plan_path}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)
            return

        log_path = Path(str(project.get("log_file") or "").strip()) if str(project.get("log_file") or "").strip() else _default_log_path(project_root)
        log_path = _ensure_dir_for_file(log_path)
        conversation_path_text = str(project.get("conversation_file") or "").strip()
        conversation_path = Path(conversation_path_text) if conversation_path_text else _default_conversation_path(project_root)
        conversation_path = _ensure_dir_for_file(conversation_path)

        stop_event = threading.Event()
        pause_event = threading.Event()
        state = QtRunnerState(running=True, paused=False, stopping=False, last_status="Starting...", stop_event=stop_event, pause_event=pause_event)
        state.log_path = log_path
        state.conversation_path = conversation_path
        self.runners[index] = state
        self._refresh_controls()

        def worker() -> None:
            rc = 1
            try:
                blocker = None
                if bool(project.get("prevent_sleep_while_running", True)):
                    blocker = SleepBlocker()
                    blocker.start()
                    self._sleep_blockers[index] = blocker
                rc = run_loop(
                    project_root=project_root,
                    plan_path=plan_path,
                    threshold_pct=int(project.get("threshold_pct") or 75),
                    poll_seconds=30.0,
                    log_path=log_path,
                    stop_event=stop_event,
                    pause_event=pause_event,
                    session_base_name=str(project.get("session_name") or "").strip(),
                    session_start_number=int(project.get("session_number") or 1),
                    session_name_mode=str(project.get("session_name_mode") or "manual"),
                    preflight_summary=bool(project.get("preflight_summary", True)),
                    run_mode=str(project.get("run_mode") or "background"),
                    model=str(project.get("model") or ""),
                    effort=str(project.get("effort") or "medium"),
                    fast_mode=bool(project.get("fast_mode", False)),
                    confirm_policy=str(project.get("confirm_policy") or "no_interrupt"),
                    project_scope=str(project.get("project_scope") or "outside_readonly"),
                    network_access=str(project.get("network_access") or "network_enabled"),
                    outside_scope_conflict=str(project.get("outside_scope_conflict") or "pause"),
                    conversation_path=conversation_path if conversation_path_text else None,
                )
                rc_int = int(rc) if rc is not None else 1
                if rc_int == 0:
                    state.last_status = "Finished"
                else:
                    state.last_status = f"Exited {rc_int} (qt.log: {_qt_log_path_str()}; run.log: {_fmt_path_hint(log_path)})"
            except Exception as exc:
                _qt_log_exc("RUN_LOOP_CRASH", exc)
                state.last_status = f"Crash: {exc} (qt.log: {_qt_log_path_str()}; run.log: {_fmt_path_hint(log_path)})"
                rc = 1
            finally:
                try:
                    blocker2 = self._sleep_blockers.pop(index, None)
                    if blocker2 is not None:
                        blocker2.stop()
                except Exception as exc:
                    _qt_log_exc("SLEEP_BLOCKER_STOP_FAILED", exc)
                state.running = False
                state.stopping = False
                state.paused = False
                state.return_code = rc
                try:
                    self.runner_finished.emit(index, int(rc))
                except Exception as exc:
                    _qt_log_exc("RUNNER_FINISHED_SIGNAL_FAILED", exc)
                # Ensure the runner thread never silently dies without leaving a final breadcrumb.
                try:
                    _qt_log(f"RUNNER_THREAD_EXIT: index={index} rc={rc}")
                except Exception:
                    pass

        thread = threading.Thread(target=worker, daemon=True)
        state.thread = thread
        thread.start()
        InfoBar.success("Running", "Runner started", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=1600)

    def pause_current(self) -> None:
        current = self._current_project()
        if current is None:
            return
        index, _project = current
        state = self.runners.get(index)
        if not state or not state.running or not state.pause_event:
            return
        state.pause_event.set()
        state.paused = True
        state.last_status = "Paused"
        self._refresh_runtime_view()

    def resume_current(self) -> None:
        current = self._current_project()
        if current is None:
            return
        index, _project = current
        state = self.runners.get(index)
        if not state or not state.running or not state.pause_event:
            return
        state.pause_event.clear()
        state.paused = False
        state.last_status = "Running..."
        self._refresh_runtime_view()

    def stop_current(self) -> None:
        current = self._current_project()
        if current is None:
            return
        index, _project = current
        state = self.runners.get(index)
        if not state or not state.running or not state.stop_event:
            return
        state.stopping = True
        state.last_status = "Stopping..."
        state.stop_event.set()
        if state.pause_event:
            state.pause_event.clear()
        self._refresh_runtime_view()

    def toast(self, message: str) -> None:
        InfoBar.success("Saved", message, parent=self, position=InfoBarPosition.TOP_RIGHT, duration=1800)


class RecyclePage(QWidget):
    def __init__(self, store: SettingsStore, projects_page: ProjectsPage) -> None:
        super().__init__()
        self.setObjectName("recycle_bin")
        self.store = store
        self.projects_page = projects_page
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        header = QHBoxLayout()
        header.addWidget(SubtitleLabel("Recycle Bin"))
        header.addStretch(1)
        refresh = make_button(PushButton, FIF.SYNC, "Refresh", min_width=118)
        refresh.clicked.connect(self.reload)
        header.addWidget(refresh)
        layout.addLayout(header)
        self.scroll = ScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(12)
        self.scroll.setWidget(self.body)
        layout.addWidget(self.scroll, 1)
        self.reload()

    def reload(self) -> None:
        while self.body_layout.count():
            item = self.body_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        recycled = self.store.recycled_projects
        if not recycled:
            self.body_layout.addWidget(CaptionLabel("Recycle bin is empty"))
            self.body_layout.addStretch(1)
            return
        for index, project in enumerate(recycled):
            card = CardWidget()
            tune_card(card)
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 14, 18, 14)
            info = QVBoxLayout()
            info.addWidget(SubtitleLabel(project_title(project)))
            info.addWidget(CaptionLabel(str(project.get("project_root") or "")))
            row.addLayout(info, 1)
            restore = make_button(PrimaryPushButton, FIF.ACCEPT, "Restore", min_width=126)
            restore.clicked.connect(lambda _checked=False, i=index: self.restore_project(i))
            row.addWidget(restore)
            self.body_layout.addWidget(card)
        self.body_layout.addStretch(1)

    def restore_project(self, index: int) -> None:
        recycled = self.store.recycled_projects
        if not (0 <= index < len(recycled)):
            return
        project = recycled.pop(index)
        self.store.recycled_projects = recycled
        self.store.projects = [*self.store.projects, project]
        self.store.save()
        self.projects_page.reload_from_disk()
        self.reload()


class ProcessesPage(QWidget):
    def __init__(self, projects_page: ProjectsPage) -> None:
        super().__init__()
        self.setObjectName("processes")
        self.projects_page = projects_page
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        header = QHBoxLayout()
        header.addWidget(SubtitleLabel("Processes"))
        header.addStretch(1)
        self.pause_all = make_button(PushButton, FIF.PAUSE, "Pause all", min_width=136)
        self.pause_all.clicked.connect(self.pause_all_running)
        self.resume_all = make_button(PushButton, FIF.PLAY_SOLID, "Resume all", min_width=136)
        self.resume_all.clicked.connect(self.resume_all_running)
        self.stop_all = make_button(PushButton, FIF.SYNC, "Stop all", min_width=136)
        self.stop_all.clicked.connect(self.stop_all_running)
        header.addWidget(self.pause_all)
        header.addWidget(self.resume_all)
        header.addWidget(self.stop_all)
        layout.addLayout(header)
        self.status = TextEdit()
        self.status.setReadOnly(True)
        layout.addWidget(self.status, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self) -> None:
        lines = []
        projects = self.projects_page.store.projects
        for index, state in sorted(self.projects_page.runners.items()):
            name = project_title(projects[index]) if 0 <= index < len(projects) else f"Project {index + 1}"
            if state.stopping:
                status = "stopping"
            elif state.paused:
                status = "paused"
            elif state.running:
                status = "running"
            else:
                status = f"exit {state.return_code}"
            lines.append(f"{name}: {status} {state.last_status}".strip())
        self.status.setPlainText("\n".join(lines) if lines else "No projects are running.")

    def pause_all_running(self) -> None:
        for state in self.projects_page.runners.values():
            if state.running and state.pause_event:
                state.pause_event.set()
                state.paused = True

    def resume_all_running(self) -> None:
        for state in self.projects_page.runners.values():
            if state.running and state.pause_event:
                state.pause_event.clear()
                state.paused = False

    def stop_all_running(self) -> None:
        for state in self.projects_page.runners.values():
            if state.running and state.stop_event:
                state.stopping = True
                state.stop_event.set()
                if state.pause_event:
                    state.pause_event.clear()


def placeholder(title: str) -> QWidget:
    widget = QWidget()
    widget.setObjectName(title.lower().replace(" ", "_"))
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.addWidget(SubtitleLabel(title))
    layout.addWidget(CaptionLabel("This Qt page is ready for the next migration step."))
    layout.addStretch(1)
    return widget


class SettingsPage(QWidget):
    def __init__(self, store: SettingsStore, controller_getter) -> None:
        super().__init__()
        self.setObjectName("settings")
        self.store = store
        self._controller_getter = controller_getter

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(14)
        root.addWidget(SubtitleLabel("Settings"))
        ver = app_version()
        root.addWidget(CaptionLabel(f"Appearance, tray and power actions  •  v{ver}" if ver else "Appearance, tray and power actions"))

        scroll = ScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(2, 2, 18, 2)
        layout.setSpacing(18)

        appearance = CardWidget()
        tune_card(appearance)
        a_layout = QVBoxLayout(appearance)
        a_layout.setContentsMargins(18, 16, 18, 16)
        a_layout.setSpacing(12)
        a_layout.addWidget(SubtitleLabel("Appearance"))

        # Theme switching is intentionally removed for stability.
        # (Some Windows setups end up with an un-draggable frameless window after theme toggles.)

        mica_card = SwitchSettingCard(
            FIF.BRUSH,
            "Mica background",
            "Windows 11 style translucent background (falls back if unsupported)",
        )
        mica_card.switchButton.setChecked(bool(self.store.data.get("ui_mica_enabled", True)))
        mica_card.switchButton.checkedChanged.connect(self._on_mica_changed)
        a_layout.addWidget(mica_card)

        self._accent_item = OptionsConfigItem(
            "ui",
            "accent_color",
            "",
            OptionsValidator(
                [
                    "",
                    "#0F6CBD",
                    "#0078D4",
                    "#8764B8",
                    "#D83B01",
                    "#107C10",
                    "#E3008C",
                ]
            ),
        )
        accent_card = ComboBoxSettingCard(
            self._accent_item,
            FIF.PALETTE,
            "Accent color",
            "Applies to primary buttons and highlights",
            texts=[
                "",
                "#0F6CBD",
                "#0078D4",
                "#8764B8",
                "#D83B01",
                "#107C10",
                "#E3008C",
            ],
        )
        accent_card.comboBox.setCurrentText(str(self.store.data.get("ui_accent_color") or ""))
        accent_card.comboBox.currentTextChanged.connect(self._on_accent_changed)
        a_layout.addWidget(accent_card)

        layout.addWidget(appearance)

        tray = CardWidget()
        tune_card(tray)
        t_layout = QVBoxLayout(tray)
        t_layout.setContentsMargins(18, 16, 18, 16)
        t_layout.setSpacing(12)
        t_layout.addWidget(SubtitleLabel("Tray & Mobile"))
        self.tray_toast_startup = CheckBox("Show tray popup on startup")
        self.tray_toast_startup.setChecked(bool(self.store.data.get("tray_toast_startup", False)))
        self.tray_toast_startup.stateChanged.connect(lambda _v: self._save_tray_prefs())
        t_layout.addWidget(self.tray_toast_startup)
        self.tray_toast_copy = CheckBox("Show popup when copying mobile URL")
        self.tray_toast_copy.setChecked(bool(self.store.data.get("tray_toast_copy_url", False)))
        self.tray_toast_copy.stateChanged.connect(lambda _v: self._save_tray_prefs())
        t_layout.addWidget(self.tray_toast_copy)
        btn_install_tray = make_button(PushButton, FIF.PIN, "Reinstall tray", min_width=160)
        btn_install_tray.clicked.connect(self._reinstall_tray)
        t_layout.addWidget(btn_install_tray)
        btn_copy_mobile = make_button(PushButton, FIF.PHONE, "Copy mobile URL", min_width=180)
        btn_copy_mobile.clicked.connect(self._copy_mobile)
        t_layout.addWidget(btn_copy_mobile)
        layout.addWidget(tray)

        power = CardWidget()
        tune_card(power)
        p_layout = QVBoxLayout(power)
        p_layout.setContentsMargins(18, 16, 18, 16)
        p_layout.setSpacing(12)
        p_layout.addWidget(SubtitleLabel("On completion"))
        self.power_action = ComboBox()
        self.power_action.addItems(["none", "sleep", "shutdown"])
        self.power_action.setCurrentText(str(self.store.data.get("global_completion_power_action") or "none"))
        add_field(p_layout, "Power action", self.power_action)
        self.power_delay = LineEdit()
        self.power_delay.setText(str(self.store.data.get("global_completion_power_delay_minutes") or 0))
        add_field(p_layout, "Delay (minutes)", self.power_delay)
        btn_save_power = make_button(PrimaryPushButton, FIF.SAVE, "Save power settings", min_width=220)
        btn_save_power.clicked.connect(self._save_power)
        p_layout.addWidget(btn_save_power)
        layout.addWidget(power)

        layout.addStretch(1)
        root.addWidget(scroll, 1)

    def _controller(self):
        try:
            return self._controller_getter()
        except Exception:
            return None

    def _on_theme_changed(self, value: str) -> None:
        # Theme switching removed for stability; keep handler as no-op for backward compatibility.
        return

    def _on_mica_changed(self, checked: bool) -> None:
        self.store.data["ui_mica_enabled"] = bool(checked)
        self.store.save()
        c = self._controller()
        if c is not None:
            apply_ui_prefs(store=self.store, window=c.window)

    def _on_accent_changed(self, value: str) -> None:
        self.store.data["ui_accent_color"] = value
        self.store.save()
        c = self._controller()
        if c is not None:
            apply_ui_prefs(store=self.store, window=c.window)

    def _on_titlebar_changed(self, value: str) -> None:
        # Titlebar switching removed for stability; keep handler as no-op for backward compatibility.
        return

    def _save_power(self) -> None:
        self.store.data["global_completion_power_action"] = self.power_action.currentText()
        try:
            self.store.data["global_completion_power_delay_minutes"] = int(self.power_delay.text().strip() or "0")
        except Exception:
            self.store.data["global_completion_power_delay_minutes"] = 0
        self.store.save()
        InfoBar.success("Saved", "Power settings saved.", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2200)

    def _reinstall_tray(self) -> None:
        c = self._controller()
        if c is not None:
            c.install_tray_icon()
            InfoBar.success("Tray", "Tray icon installed.", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2200)

    def _copy_mobile(self) -> None:
        c = self._controller()
        if c is not None:
            c.copy_mobile_url()

    def _save_tray_prefs(self) -> None:
        self.store.data["tray_toast_startup"] = bool(self.tray_toast_startup.isChecked())
        self.store.data["tray_toast_copy_url"] = bool(self.tray_toast_copy.isChecked())
        self.store.save()


class HelpPage(QWidget):
    def __init__(self, store: SettingsStore) -> None:
        super().__init__()
        self.setObjectName("help")
        self.store = store
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(14)
        root.addWidget(SubtitleLabel("Help"))
        root.addWidget(CaptionLabel("Quick start and troubleshooting"))

        scroll = ScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(2, 2, 18, 2)
        layout.setSpacing(14)

        quick = CardWidget()
        tune_card(quick)
        ql = QVBoxLayout(quick)
        ql.setContentsMargins(18, 16, 18, 16)
        ql.setSpacing(8)
        ql.addWidget(SubtitleLabel("Usage"))
        help_text = TextEdit()
        help_text.setReadOnly(True)
        help_text.setMinimumHeight(360)
        help_text.setPlainText(self._help_text())
        ql.addWidget(help_text)
        copy_btn = make_button(PushButton, FIF.COPY, "Copy", min_width=120)
        copy_btn.clicked.connect(lambda: self._copy_text(help_text.toPlainText()))
        ql.addWidget(copy_btn)
        layout.addWidget(quick)

        tips = CardWidget()
        tune_card(tips)
        tl = QVBoxLayout(tips)
        tl.setContentsMargins(18, 16, 18, 16)
        tl.setSpacing(8)
        tl.addWidget(SubtitleLabel("Troubleshooting"))
        tl.addWidget(BodyLabel("Tray icon missing"))
        tl.addWidget(CaptionLabel("Open Settings → Reinstall tray"))
        tl.addWidget(BodyLabel("Mobile control can't connect"))
        tl.addWidget(CaptionLabel("Open Settings → Copy mobile URL; ensure firewall allows local network"))
        tl.addWidget(BodyLabel("Paths show乱码"))
        tl.addWidget(CaptionLabel("Check Windows terminal encoding; the app itself reads UTF-8 settings"))
        layout.addWidget(tips)

        layout.addStretch(1)
        root.addWidget(scroll, 1)

    def _help_text(self) -> str:
        lang = str(self.store.data.get("language") or "zh")
        if lang.startswith("zh"):
            return (
                "Codex LongRunner 用法\n\n"
                "1. 选择包含 AGENTS.md 的项目根目录。\n"
                "2. 首次使用前，建议在 PowerShell 执行 `codex --version`，能看到版本号说明本机 codex CLI 可用。\n"
                "3. 计划内容可直接粘贴到 Plan；`- [ ]` 语法可选。LongRunner 会同时保存“原始计划”和“执行清单”，并以原始计划为准。\n"
                "4. Background 模式不抢占 Windows 焦点；UI driver / Desktop visible 更像真人操作 Codex Desktop，但会占用焦点。\n"
                "5. 选择“计划范围/边界”时，Codex 只应在当前项目目录内工作；越界应暂停并进入 NEEDS_USER。\n"
                "6. 对话记录默认保存为 conversation.md，也可在设置里导出 MD/TXT。\n"
                "7. 如果设置了阈值/预摘要，LongRunner 会在新对话前补充项目上下文（AGENTS.md）。\n"
                "8. 执行清单全部完成即结束；若遇到问题，把反馈补到计划再继续。\n\n"
                "问题反馈：请附带截图与 run.log。\n"
                "邮箱：xiaojuner_2005@foxmail.com\n"
                "微信：F2280417825\n"
            )
        return (
            "How to use Codex LongRunner\n\n"
            "1. Select a project root that contains AGENTS.md.\n"
            "2. Before first use, run `codex --version` in PowerShell to ensure the local codex CLI is available.\n"
            "3. Paste a plan/spec/checklist. `- [ ]` syntax is optional. LongRunner saves both the original plan and an execution checklist; the original plan stays authoritative.\n"
            "4. Background mode doesn't occupy Windows focus. UI driver / Desktop visible behave more like a human operating Codex Desktop, but they occupy focus.\n"
            "5. With boundary settings, Codex should only work inside the current project scope; out-of-scope work should pause and become NEEDS_USER.\n"
            "6. Conversation output is saved to conversation.md by default; you can export MD/TXT.\n"
            "7. With threshold/preflight summary enabled, LongRunner injects project context before the conversation starts.\n"
            "8. When the checklist completes, the run finishes. If something fails, add feedback to the plan and continue.\n"
        )

    def _copy_text(self, text: str) -> None:
        try:
            QApplication.clipboard().setText(text)
            InfoBar.success("Copied", "Help text copied.", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=1600)
        except Exception as exc:
            _qt_log_exc("HELP_COPY_TEXT_FAILED", exc)


class ReviewQueueWindow(QWidget):
    def __init__(self, *, plan_path: Path, deferred: list[dict], blocked: list[dict], todo_count: int) -> None:
        super().__init__()
        self.setWindowTitle("Review queue (deferred/blocked)")
        self.resize(900, 680)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(SubtitleLabel(str(plan_path)))
        layout.addWidget(CaptionLabel(f"TODO items in plan: {todo_count}"))

        run_log = plan_path.parent / "run.log"
        run_summary = plan_path.parent / "run_summary.json"
        summary = _read_json_best_effort(run_summary)
        if summary:
            deferred_by = summary.get("deferred_by_code") if isinstance(summary.get("deferred_by_code"), dict) else {}
            blocked_by = summary.get("blocked_by_code") if isinstance(summary.get("blocked_by_code"), dict) else {}
            todo_cnt = summary.get("todo_count")
            done_cnt = summary.get("done_count")
            def_cnt = summary.get("deferred_count")
            blk_cnt = summary.get("blocked_count")
            lines: list[str] = []
            lines.append(f"done/todo: {done_cnt}/{todo_cnt}    deferred: {def_cnt}    blocked: {blk_cnt}")
            if deferred_by:
                lines.append("deferred_by_code: " + ", ".join(f"{k}={v}" for k, v in sorted(deferred_by.items())))
            if blocked_by:
                lines.append("blocked_by_code: " + ", ".join(f"{k}={v}" for k, v in sorted(blocked_by.items())))
            layout.addWidget(CaptionLabel(" | ".join([x for x in lines if x])))
        else:
            layout.addWidget(CaptionLabel("run_summary.json not found yet (it is generated after a completed run)."))

        # Global code filter applies to both deferred and blocked sections.
        all_codes = sorted(
            {
                str(it.get("code") or "UNKNOWN").strip() or "UNKNOWN"
                for it in (deferred + blocked)
                if isinstance(it, dict)
            }
        )
        global_filter_row = QHBoxLayout()
        global_filter_row.addWidget(BodyLabel("Reason code filter"))
        global_filter = ComboBox()
        global_filter.setMinimumWidth(240)
        global_filter.addItems(["(all)"] + all_codes)
        global_filter_row.addWidget(global_filter)
        global_filter_row.addStretch(1)
        layout.addLayout(global_filter_row)

        def _selected_items_by_code() -> list[str]:
            code = global_filter.currentText().strip()
            selected: list[str] = []
            for it in deferred + blocked:
                if not isinstance(it, dict):
                    continue
                c = str(it.get("code") or "UNKNOWN").strip() or "UNKNOWN"
                if code != "(all)" and c != code:
                    continue
                item_text = str(it.get("item") or "").strip()
                if item_text:
                    selected.append(item_text)
            return _unique_items(selected)

        def promote_items() -> None:
            try:
                raw = _read_text_best_effort(plan_path) if plan_path.exists() else ""
                merged = _selected_items_by_code()
                updated = _insert_items_to_plan_top(raw, merged)
                if updated != raw:
                    plan_path.parent.mkdir(parents=True, exist_ok=True)
                    plan_path.write_text(updated, encoding="utf-8")
                InfoBar.success("Updated", "Inserted deferred/blocked items to top of plan.", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2200)
            except Exception as exc:
                InfoBar.error("Error", str(exc), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3600)

        top_actions = QHBoxLayout()
        btn_promote = make_button(PrimaryPushButton, FIF.UP, "Insert to plan top", min_width=200)
        btn_promote.clicked.connect(promote_items)
        btn_export = make_button(PushButton, FIF.EDIT, "Export followups.md", min_width=190)

        def export_followups() -> None:
            try:
                code = global_filter.currentText().strip()
                if code == "(all)":
                    path = _write_followups_file(plan_path, deferred=deferred, blocked=blocked)
                else:
                    d = [it for it in deferred if str(it.get("code") or "UNKNOWN").strip() == code]
                    b = [it for it in blocked if str(it.get("code") or "UNKNOWN").strip() == code]
                    path = _write_followups_file(plan_path, deferred=d, blocked=b)
                _open_path(path)
                InfoBar.success("Exported", f"followups.md generated ({code}).", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2200)
            except Exception as exc:
                InfoBar.error("Error", str(exc), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3600)

        btn_export.clicked.connect(export_followups)
        btn_open_plan = make_button(PushButton, FIF.DOCUMENT, "Open plan", min_width=150)
        btn_open_plan.clicked.connect(lambda: _open_path(plan_path))
        btn_open_runlog = make_button(PushButton, FIF.VIEW, "Open run.log", min_width=150)
        btn_open_runlog.clicked.connect(
            lambda: _open_path(run_log)
            if run_log.exists()
            else InfoBar.warning("Missing", f"Log not found: {run_log}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
        )
        btn_open_summary = make_button(PushButton, FIF.DOCUMENT, "Open run_summary.json", min_width=190)
        btn_open_summary.clicked.connect(
            lambda: _open_path(run_summary)
            if run_summary.exists()
            else InfoBar.warning("Missing", f"Summary not found: {run_summary}", parent=self, position=InfoBarPosition.TOP_RIGHT, duration=2400)
        )
        btn_open_folder = make_button(PushButton, FIF.FOLDER, "Open plan folder", min_width=180)
        btn_open_folder.clicked.connect(lambda: _open_path(plan_path.parent))
        top_actions.addWidget(btn_promote)
        top_actions.addWidget(btn_export)
        top_actions.addWidget(btn_open_plan)
        top_actions.addWidget(btn_open_runlog)
        top_actions.addWidget(btn_open_summary)
        top_actions.addWidget(btn_open_folder)
        top_actions.addStretch(1)
        layout.addLayout(top_actions)

        def make_section(title: str, items: list[dict]) -> QWidget:
            box = CardWidget()
            tune_card(box)
            v = QVBoxLayout(box)
            v.setContentsMargins(16, 14, 16, 14)
            v.setSpacing(8)
            header_row = QHBoxLayout()
            header_row.addWidget(SubtitleLabel(f"{title} ({len(items)})"))
            header_row.addStretch(1)
            filter_box = ComboBox()
            filter_box.setMinimumWidth(210)
            filter_box.addItems(["(all)"])
            for code in sorted({str(it.get("code") or "UNKNOWN") for it in items}):
                filter_box.addItem(code)
            header_row.addWidget(filter_box)
            search = LineEdit()
            search.setPlaceholderText("Filter text…")
            search.setClearButtonEnabled(True)
            search.setMinimumWidth(220)
            header_row.addWidget(search)
            v.addLayout(header_row)

            text = TextEdit()
            text.setReadOnly(True)
            text.setMinimumHeight(220)
            filtered_items: list[str] = []

            def render() -> None:
                global_code = global_filter.currentText().strip()
                chosen = filter_box.currentText().strip()
                q = search.text().strip().lower()
                lines: list[str] = []
                by_code: dict[str, list[dict]] = {}
                nonlocal filtered_items
                filtered_items = []
                for it in items:
                    code = str(it.get("code") or "UNKNOWN").strip() or "UNKNOWN"
                    item_text = str(it.get("item") or "").strip()
                    details = str(it.get("details") or "").strip()
                    ts = str(it.get("ts") or "").strip()
                    if global_code != "(all)" and code != global_code:
                        continue
                    if chosen != "(all)" and code != chosen:
                        continue
                    hay = f"{item_text}\n{details}\n{ts}\n{code}".lower()
                    if q and q not in hay:
                        continue
                    by_code.setdefault(code, []).append({"item": item_text, "details": details, "ts": ts})
                    if item_text:
                        filtered_items.append(item_text)
                for code in sorted(by_code.keys()):
                    lines.append(f"[{code}]")
                    for row in by_code[code][:400]:
                        item_text = str(row.get("item") or "").strip()
                        details = str(row.get("details") or "").strip()
                        ts = str(row.get("ts") or "").strip()
                        if item_text:
                            suffix = f"  ({ts})" if ts else ""
                            if details:
                                lines.append(f"- {item_text}{suffix} — {details}")
                            else:
                                lines.append(f"- {item_text}{suffix}")
                    lines.append("")
                text.setPlainText("\n".join(lines).strip())

            filter_box.currentIndexChanged.connect(lambda _i: render())
            search.textChanged.connect(lambda _t: render())
            global_filter.currentIndexChanged.connect(lambda _i: render())
            render()
            v.addWidget(text, 1)
            btn_row = QHBoxLayout()
            btn_copy = make_button(PushButton, FIF.COPY, "Copy", min_width=120)
            btn_copy.clicked.connect(lambda: QApplication.clipboard().setText(text.toPlainText()))
            btn_copy_md = make_button(PushButton, FIF.COPY, "Copy MD", min_width=140)
            btn_copy_md.clicked.connect(lambda: QApplication.clipboard().setText(_markdown_checklist(filtered_items)))
            btn_open = make_button(PushButton, FIF.FOLDER, "Open plan folder", min_width=180)
            btn_open.clicked.connect(lambda: _open_path(plan_path.parent))
            btn_row.addWidget(btn_copy)
            btn_row.addWidget(btn_copy_md)
            btn_row.addWidget(btn_open)
            btn_row.addStretch(1)
            v.addLayout(btn_row)
            return box

        layout.addWidget(make_section("Deferred", deferred), 1)
        layout.addWidget(make_section("Blocked", blocked), 1)


class EditorWindow(QWidget):
    _open_windows: list["EditorWindow"] = []

    def __init__(self, title: str, path: Path) -> None:
        super().__init__()
        self.path = path
        self.setWindowTitle(f"{title} - {path.name}")
        self.resize(920, 720)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(SubtitleLabel(str(path)))

        self.editor = TextEdit()
        self.editor.setMinimumHeight(520)
        layout.addWidget(self.editor, 1)

        row = QHBoxLayout()
        self.save_btn = make_button(PrimaryPushButton, FIF.SAVE, "Save", min_width=126)
        self.reload_btn = make_button(PushButton, FIF.SYNC, "Reload", min_width=126)
        self.open_btn = make_button(PushButton, FIF.FOLDER, "Open folder", min_width=160)
        row.addWidget(self.save_btn)
        row.addWidget(self.reload_btn)
        row.addWidget(self.open_btn)
        row.addStretch(1)
        layout.addLayout(row)

        self.save_btn.clicked.connect(self.save)
        self.reload_btn.clicked.connect(self.reload)
        self.open_btn.clicked.connect(self.open_folder)

        self.reload()

    def reload(self) -> None:
        try:
            if self.path.exists():
                self.editor.setPlainText(_read_text_best_effort(self.path))
            else:
                self.editor.setPlainText("")
        except Exception as exc:
            InfoBar.error("Error", str(exc), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(self.editor.toPlainText().replace("\r\n", "\n") + "\n", encoding="utf-8")
            InfoBar.success("Saved", str(self.path), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=1800)
        except Exception as exc:
            InfoBar.error("Error", str(exc), parent=self, position=InfoBarPosition.TOP_RIGHT, duration=3200)

    def open_folder(self) -> None:
        try:
            _open_path(self.path.parent)
        except Exception as exc:
            _qt_log_exc("EDITOR_OPEN_FOLDER_FAILED", exc)

    @classmethod
    def open_for_file(cls, title: str, path: Path) -> None:
        win = cls(title, path)
        cls._open_windows.append(win)
        win.show()


def main() -> int:
    if "--selftest" in sys.argv:
        _qt_log("SELFTEST_START")
        try:
            import importlib

            # qfluentwidgets.common.image_utils imports numpy/scipy at module import time.
            importlib.import_module("qfluentwidgets.common.image_utils")

            # Core app modules should import cleanly (catches common refactor breakage).
            import longrunner.appserver_runner  # noqa: F401
            import longrunner.desktop_ui_runner  # noqa: F401
            import longrunner.gui  # noqa: F401
            import longrunner.mobile_server  # noqa: F401

            # Basic path sanity (should not raise).
            _ = default_settings_path()
            _qt_log("SELFTEST_OK")
            return 0
        except Exception as exc:
            _qt_log(f"SELFTEST_FAILED: {type(exc).__name__}: {exc}")
            _qt_log(traceback.format_exc())
            return 2

    app = QApplication(sys.argv)
    # Keep running when the window is hidden to tray.
    try:
        app.setQuitOnLastWindowClosed(False)
    except Exception as exc:
        _qt_log_exc("APP_SET_QUIT_ON_LAST_WINDOW_CLOSED_FAILED", exc)

    store = SettingsStore()
    store.load()

    # Global typography: prefer Segoe UI Variable on Windows 11.
    try:
        families = set(QFontDatabase.families())
        font_name = "Segoe UI Variable" if "Segoe UI Variable" in families else ("Segoe UI" if "Segoe UI" in families else "")
        if font_name:
            app.setFont(QFont(font_name, 10))
    except Exception as exc:
        _qt_log_exc("APP_FONT_SETUP_FAILED", exc)

    # Use FluentWindow. We have disabled theme switching for stability; MSFluentWindow
    # can be non-draggable on some setups due to titlebar layout/hit-test quirks.
    window = FluentWindow()
    ver = app_version()
    window.setWindowTitle(f"Codex LongRunner {ver}" if ver else "Codex LongRunner")
    window.resize(1280, 860)
    try:
        window.setResizeEnabled(True)
    except Exception as exc:
        _qt_log_exc("WINDOW_SET_RESIZE_ENABLED_FAILED", exc)
    apply_ui_prefs(store=store, window=window)
    icon = app_icon()
    if not icon.isNull():
        try:
            window.setWindowIcon(icon)
        except Exception as exc:
            _qt_log_exc("WINDOW_SET_ICON_FAILED", exc)

    projects_page = ProjectsPage(store)
    recycle_page = RecyclePage(store, projects_page)
    processes_page = ProcessesPage(projects_page)
    controller_holder: dict[str, QtAppController] = {}
    settings_page = SettingsPage(store, lambda: controller_holder.get("controller"))
    help_page = HelpPage(store)
    window.addSubInterface(projects_page, FIF.HOME, "Projects")
    window.addSubInterface(recycle_page, FIF.DELETE, "Project Bin")
    window.addSubInterface(processes_page, FIF.DEVELOPER_TOOLS, "Processes")
    window.addSubInterface(settings_page, FIF.SETTING, "Settings", position=NavigationItemPosition.BOTTOM)
    window.addSubInterface(help_page, FIF.HELP, "Help", position=NavigationItemPosition.BOTTOM)

    controller = QtAppController(app=app, window=window, store=store, projects_page=projects_page)
    controller_holder["controller"] = controller
    controller.start_mobile_server()
    controller.install_tray_icon()
    projects_page.runner_finished.connect(lambda _index, _rc: controller.maybe_schedule_global_completion_action())

    window.show()
    return app.exec()


class QtAppController:
    def __init__(self, *, app: QApplication, window: FluentWindow, store: SettingsStore, projects_page: ProjectsPage) -> None:
        self.app = app
        self.window = window
        self.store = store
        self.projects_page = projects_page
        self.tray: QSystemTrayIcon | None = None
        self.mobile_server: MobileControlServer | None = None
        self._global_action_scheduled = False
        self._global_action_lock = threading.Lock()
        self.projects_page.runner_finished.connect(self._on_runner_finished)

    # ---- tray ----
    def install_tray_icon(self) -> None:
        if self.tray is not None:
            return
        if not QSystemTrayIcon.isSystemTrayAvailable():
            # Surface the reason in a visible way.
            try:
                InfoBar.error(
                    "Tray unavailable",
                    "QSystemTrayIcon.isSystemTrayAvailable() returned False",
                    parent=self.window,
                    position=InfoBarPosition.TOP_RIGHT,
                    duration=6000,
                )
            except Exception as exc:
                _qt_log_exc("TRAY_UNAVAILABLE_INFOBAR_FAILED", exc)
            return
        icon = app_icon()
        if icon.isNull():
            icon = self.window.windowIcon()
        if icon.isNull():
            try:
                icon = self.app.style().standardIcon(self.app.style().SP_ComputerIcon)
            except Exception as exc:
                _qt_log_exc("TRAY_DEFAULT_ICON_FALLBACK_FAILED", exc)
        tray = QSystemTrayIcon(icon, self.window)
        tray.setToolTip("Codex LongRunner")

        menu = QMenu()
        restore = QAction("Restore", self.window)
        restore.triggered.connect(self.restore_window)
        hide = QAction("Hide to tray", self.window)
        hide.triggered.connect(self.hide_to_tray)
        copy_mobile = QAction("Copy mobile URL", self.window)
        copy_mobile.triggered.connect(self.copy_mobile_url)
        quit_action = QAction("Exit", self.window)
        quit_action.triggered.connect(self.exit_app)
        for act in (restore, hide, copy_mobile, quit_action):
            menu.addAction(act)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        tray.setVisible(True)
        self.tray = tray
        if bool(self.store.data.get("tray_toast_startup", False)):
            try:
                tray.showMessage("Codex LongRunner", "Tray icon ready.", QSystemTrayIcon.MessageIcon.Information, 1500)
            except Exception as exc:
                _qt_log_exc("TRAY_TOAST_STARTUP_FAILED", exc)

        # Replace close behavior: hide instead of exit.
        original_close_event = self.window.closeEvent

        def close_event(event: QCloseEvent) -> None:
            try:
                self.hide_to_tray()
                event.ignore()
            except Exception as exc:
                _qt_log_exc("CLOSE_EVENT_FAILED", exc)
                original_close_event(event)  # type: ignore[misc]

        self.window.closeEvent = close_event  # type: ignore[assignment]

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.restore_window()

    def hide_to_tray(self) -> None:
        self.window.hide()
        if self.tray is not None:
            if bool(self.store.data.get("tray_toast_startup", False)):
                self.tray.showMessage("Codex LongRunner", "Running in tray.", QSystemTrayIcon.MessageIcon.Information, 1600)

    def restore_window(self) -> None:
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()
        try:
            pos = QCursor.pos()
            self.window.move(pos.x() - 80, pos.y() - 40)
        except Exception as exc:
            _qt_log_exc("RESTORE_WINDOW_MOVE_FAILED", exc)

    def exit_app(self) -> None:
        try:
            if self.mobile_server is not None:
                self.mobile_server.stop()
        except Exception as exc:
            _qt_log_exc("MOBILE_SERVER_STOP_FAILED", exc)
        if self.tray is not None:
            try:
                self.tray.hide()
            except Exception as exc:
                _qt_log_exc("TRAY_HIDE_FAILED", exc)
        self.app.quit()

    def _on_runner_finished(self, index: int, rc: int) -> None:
        projects = self.store.projects
        project = projects[index] if 0 <= index < len(projects) else {}
        name = project_title(project)
        state = self.projects_page.runners.get(index)
        extra = ""
        try:
            if state and state.log_path:
                extra = f" (run.log: {state.log_path})"
        except Exception:
            extra = ""
        if rc == 0 and bool(project.get("notify_on_plan_done", True)):
            self._tray_notify("Project completed", f"{name} finished.{extra}")
        elif rc == 1 and bool(project.get("notify_on_needs_user", True)):
            self._tray_notify("Needs approval", f"{name} needs your input.{extra}")
        elif rc not in (0, 1):
            self._tray_notify("Project error", f"{name} exited with code {rc}.{extra}")

    def _tray_notify(self, title: str, message: str) -> None:
        if self.tray is None:
            return
        try:
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 2600)
        except Exception as exc:
            _qt_log_exc("TRAY_NOTIFY_FAILED", exc)

    # ---- mobile ----
    def start_mobile_server(self) -> None:
        def worker() -> None:
            try:
                server = MobileControlServer(self)
                server.start()
                self.mobile_server = server
                urls = getattr(server, "urls", [server.url])
                if self.tray is not None and bool(self.store.data.get("tray_toast_startup", False)):
                    self.tray.showMessage("Mobile control", "\n".join(urls[:2]), QSystemTrayIcon.MessageIcon.Information, 2400)
            except Exception as exc:
                _qt_log_exc("MOBILE_SERVER_START_FAILED", exc)
                self.mobile_server = None

        threading.Thread(target=worker, daemon=True).start()

    def copy_mobile_url(self) -> None:
        if self.mobile_server is None:
            return
        url = self.mobile_server.url
        clipboard = self.app.clipboard()
        clipboard.setText(url)
        if self.tray is not None and bool(self.store.data.get("tray_toast_copy_url", False)):
            self.tray.showMessage("Copied", url, QSystemTrayIcon.MessageIcon.Information, 1800)

    # MobileControlServer API
    def mobile_snapshot(self) -> dict:
        projects = self.store.projects
        payload = []
        running_count = 0
        for i, project in enumerate(projects):
            state = self.projects_page.runners.get(i)
            status = "idle"
            paused = False
            stopping = False
            needs_user = False
            status_label = "Idle"
            if state and state.running:
                running_count += 1
                if state.stopping:
                    status = "stopping"
                    stopping = True
                    status_label = "Stopping"
                elif state.paused:
                    status = "paused"
                    paused = True
                    needs_user = True
                    status_label = "Paused"
                else:
                    status = "running"
                    status_label = "Running"
            payload.append(
                {
                    "index": i,
                    "title": project_title(project),
                    "status": status,
                    "status_label": status_label,
                    "project_root": str(project.get("project_root") or ""),
                    "plan_file": str(project.get("plan_file") or ""),
                    "paused": paused,
                    "stopping": stopping,
                    "running": bool(state and state.running),
                    "needs_user": needs_user,
                    "context_usage": "-",
                    "has_detail": True,
                }
            )
        return {"projects": payload, "running_count": running_count}

    def mobile_project_detail(self, index: int) -> dict:
        projects = self.store.projects
        if not (0 <= index < len(projects)):
            return {"conversation_tail": ""}
        state = self.projects_page.runners.get(index)
        if state and state.conversation_path:
            events = _read_longrunner_events_tail(state.conversation_path)
            recycled_titles = set(map(str, self.store.data.get("conversation_recycled_titles", []) or []))
            rendered = _render_conversation_events(events, recycled_titles=recycled_titles) if events else ""
            return {"conversation_tail": rendered or _tail_text(state.conversation_path, 24000)}
        # fallback: try compute from settings
        root_text = str(projects[index].get("project_root") or "").strip()
        if not root_text:
            return {"conversation_tail": ""}
        project_root = Path(root_text).resolve()
        log_path = _default_log_path(project_root)
        conv_path = log_path.parent / "conversation.md"
        events = _read_longrunner_events_tail(conv_path)
        recycled_titles = set(map(str, self.store.data.get("conversation_recycled_titles", []) or []))
        rendered = _render_conversation_events(events, recycled_titles=recycled_titles) if events else ""
        return {"conversation_tail": rendered or _tail_text(conv_path, 24000)}

    def perf_snapshot(self) -> dict:
        return {}

    def mobile_control(self, index: int, action: str) -> dict:
        projects = self.store.projects
        if not (0 <= index < len(projects)):
            return {"ok": False}
        # Dispatch to runner state by index.
        self.projects_page.current_index = index
        if action == "run":
            self.projects_page.run_current()
        elif action == "pause":
            self.projects_page.pause_current()
        elif action == "resume":
            self.projects_page.resume_current()
        elif action == "stop":
            self.projects_page.stop_current()
        return {"ok": True}

    # ---- global completion action ----
    def _all_projects_stopped(self) -> bool:
        return all(not s.running and not s.stopping for s in self.projects_page.runners.values())

    def maybe_schedule_global_completion_action(self) -> None:
        action = str(self.store.data.get("global_completion_power_action") or "none").strip() or "none"
        if action == "none":
            return
        if not self._all_projects_stopped():
            return
        with self._global_action_lock:
            if self._global_action_scheduled:
                return
            self._global_action_scheduled = True
        delay_minutes = int(self.store.data.get("global_completion_power_delay_minutes") or 0)

        def worker() -> None:
            time.sleep(max(0, delay_minutes) * 60)
            try:
                if action == "sleep":
                    subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], check=False, creationflags=subprocess.CREATE_NO_WINDOW)
                elif action == "shutdown":
                    subprocess.run(["shutdown.exe", "/s", "/t", "0"], check=False, creationflags=subprocess.CREATE_NO_WINDOW)
            except Exception as exc:
                _qt_log_exc("GLOBAL_COMPLETION_ACTION_FAILED", exc)
            finally:
                with self._global_action_lock:
                    self._global_action_scheduled = False

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    raise SystemExit(main())
