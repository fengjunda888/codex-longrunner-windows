from __future__ import annotations

import ctypes
import datetime as _dt
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
import traceback
from pathlib import Path
from typing import Optional

from longrunner.appserver_runner import (
    _append_local_project_summary,
    _append_plan_blocked,
    _defer_plan_item,
    _append_plan_reopen_items,
    _build_continue_prompt,
    _build_completion_summary_prompt,
    _build_final_audit_prompt,
    _build_outside_scope_continue_prompt,
    _build_plan_only_recovery_prompt,
    _build_next_step_prompt,
    _build_step_prompt,
    _build_continue_prompt_policy,
    _build_no_interrupt_recovery_prompt,
    _build_next_step_prompt_policy,
    _build_step_prompt_policy,
    _conversation_path,
    _default_original_plan_path,
    _ensure_plan_path,
    _extract_completion_marker,
    _is_non_action_echo,
    _outside_pending_reason,
    _outside_write_completed,
    _build_outside_scope_block_reason,
    _is_plan_only_completion,
    _normalize_outside_scope_conflict,
    _extract_reopen_items,
    _event_is_set,
    _find_codex_app_server_exe,
    _find_next_plan_item,
    _fmt_session_title,
    _format_project_time_session_name,
    _normalize_session_name_mode,
    _interruptible_wait,
    _is_transient_runner_error,
    _mark_plan_done,
    _read_text,
    _sleep_for_reconnect,
    _write_log,
    _write_text,
    _write_conversation_event,
    _wait_if_paused,
    PlanReadError,
)


VK_CONTROL = 0x11
VK_RETURN = 0x0D
VK_N = 0x4E
VK_V = 0x56
KEYEVENTF_KEYUP = 0x0002
SW_RESTORE = 9
GMEM_MOVEABLE = 0x0002
CF_UNICODETEXT = 13

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = ctypes.c_bool
user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p


class DesktopUiError(RuntimeError):
    pass


_WARN_THROTTLE: dict[str, float] = {}


def _warn_throttled(log_path: Path, key: str, message: str, *, interval_seconds: float = 30.0) -> None:
    now = time.monotonic()
    last = _WARN_THROTTLE.get(key, 0.0)
    if now - last >= interval_seconds:
        _WARN_THROTTLE[key] = now
        _write_log(log_path, message)


def _ui_wait(seconds: float) -> None:
    threading.Event().wait(max(0.0, float(seconds or 0.0)))


def _now_ts() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _hidden_creationflags() -> int:
    try:
        if os.name == "nt":
            return subprocess.CREATE_NO_WINDOW
    except Exception:
        return 0
    return 0


def _open_codex_desktop(project_root: Path, log_path: Path) -> None:
    exe = _find_codex_app_server_exe()
    subprocess.Popen(
        [exe, "app", str(project_root)],
        cwd=str(project_root),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=_hidden_creationflags(),
    )
    _write_log(log_path, f"UI_OPEN_DESKTOP: project={project_root}")


def _find_codex_window() -> int:
    windows: list[int] = []

    enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def enum_proc(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if "Codex" in title:
            windows.append(hwnd)
        return True

    user32.EnumWindows(enum_proc_type(enum_proc), 0)
    return windows[0] if windows else 0


def _focus_codex_window(log_path: Path) -> None:
    hwnd = 0
    deadline = time.time() + 20.0
    while time.time() < deadline:
        hwnd = _find_codex_window()
        if hwnd:
            break
        _ui_wait(0.5)
    if not hwnd:
        raise DesktopUiError("Cannot find a visible Codex Desktop window")
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    _ui_wait(0.7)
    _write_log(log_path, f"UI_FOCUS_WINDOW: hwnd={hwnd}")


def _set_clipboard_text(text: str) -> None:
    data = (text or "") + "\0"
    encoded = data.encode("utf-16-le")
    if not user32.OpenClipboard(None):
        raise DesktopUiError("Cannot open Windows clipboard")
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not handle:
            raise DesktopUiError("Cannot allocate clipboard memory")
        locked = kernel32.GlobalLock(handle)
        if not locked:
            raise DesktopUiError("Cannot lock clipboard memory")
        try:
            ctypes.memmove(locked, encoded, len(encoded))
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            raise DesktopUiError("Cannot set clipboard data")
    finally:
        user32.CloseClipboard()


def _press_key(vk: int) -> None:
    user32.keybd_event(vk, 0, 0, 0)
    _ui_wait(0.03)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def _press_combo(*keys: int) -> None:
    for vk in keys:
        user32.keybd_event(vk, 0, 0, 0)
        _ui_wait(0.03)
    for vk in reversed(keys):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        _ui_wait(0.03)


def _new_thread_via_ui(log_path: Path) -> None:
    _press_combo(VK_CONTROL, VK_N)
    _ui_wait(1.2)
    _write_log(log_path, "UI_NEW_THREAD_KEYS: Ctrl+N")


def _send_prompt_via_ui(prompt: str, log_path: Path) -> None:
    _set_clipboard_text(prompt)
    _press_combo(VK_CONTROL, VK_V)
    _ui_wait(0.4)
    _press_key(VK_RETURN)
    _write_log(log_path, f"UI_PROMPT_SENT: chars={len(prompt)}")


def _sessions_root() -> Path:
    return Path.home() / ".codex" / "sessions"


def _newest_rollout(log_path: Path | None = None) -> Optional[Path]:
    root = _sessions_root()
    if not root.exists():
        return None
    try:
        candidates = sorted(root.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    except Exception as exc:
        if log_path is not None:
            _warn_throttled(
                log_path,
                "newest_rollout_scan_failed",
                f"WARN: rollout scan failed: {type(exc).__name__}: {exc}",
                interval_seconds=60.0,
            )
        return None
    return candidates[0] if candidates else None


def _rollout_stamp(path: Optional[Path]) -> tuple[int, int]:
    if not path:
        return (0, 0)
    try:
        stat = path.stat()
        return (int(stat.st_mtime_ns), int(stat.st_size))
    except Exception:
        return (0, 0)


def _extract_agent_text(path: Path, start_size: int, log_path: Path | None = None) -> str:
    try:
        stat = path.stat()
        if stat.st_size <= start_size:
            return ""
        with path.open("rb") as handle:
            handle.seek(max(0, start_size))
            data = handle.read(4_000_000)
    except Exception as exc:
        if log_path is not None:
            _warn_throttled(
                log_path,
                "extract_agent_text_io_failed",
                f"WARN: rollout read failed: path={path} error={type(exc).__name__}: {exc}",
                interval_seconds=60.0,
            )
        return ""

    texts: list[str] = []

    def collect(value: object) -> None:
        if isinstance(value, dict):
            item_type = value.get("type")
            role = value.get("role")
            text = value.get("text")
            if item_type == "agentMessage" and isinstance(text, str) and text.strip():
                texts.append(text.strip())
            if role == "assistant":
                content = value.get("content")
                if isinstance(content, str) and content.strip():
                    texts.append(content.strip())
                elif isinstance(content, list):
                    for part in content:
                        collect(part)
            for child in value.values():
                if isinstance(child, (dict, list)):
                    collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    bad_json = 0
    for line in data.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            collect(json.loads(line))
        except Exception:
            bad_json += 1
            continue
    if bad_json and log_path is not None:
        _warn_throttled(
            log_path,
            "extract_agent_text_bad_json",
            f"WARN: rollout json parse errors: count={bad_json} path={path}",
            interval_seconds=120.0,
        )

    deduped: list[str] = []
    for text in texts:
        if text and text not in deduped:
            deduped.append(text)
    return "\n".join(deduped[-5:]).strip()


def _wait_for_ui_turn(
    before_path: Optional[Path],
    before_size: int,
    log_path: Path,
    step_text: str = "",
    timeout: float = 900.0,
    pause_event: "object | None" = None,
    stop_event: "object | None" = None,
) -> str:
    deadline = time.time() + timeout
    active_path = before_path
    start_size = before_size
    last_stamp = _rollout_stamp(active_path)
    last_activity_at = time.time()
    saw_output = False
    stable_seconds = 30.0

    while time.time() < deadline:
        if _event_is_set(stop_event):
            raise DesktopUiError("Stop requested while waiting for Codex Desktop UI turn")
        if _wait_if_paused(pause_event, stop_event, log_path):
            raise DesktopUiError("Stop requested while Codex Desktop UI turn was paused")
        newest = _newest_rollout(log_path)
        if newest and (active_path is None or newest.stat().st_mtime_ns >= _rollout_stamp(active_path)[0]):
            if active_path != newest:
                active_path = newest
                start_size = 0 if newest != before_path else before_size
                last_stamp = _rollout_stamp(active_path)
                last_activity_at = time.time()
                _write_log(log_path, f"UI_ACTIVE_ROLLOUT: {active_path}")

        stamp = _rollout_stamp(active_path)
        if stamp != last_stamp:
            last_stamp = stamp
            last_activity_at = time.time()
            text = _extract_agent_text(active_path, start_size, log_path) if active_path else ""
            saw_output = saw_output or bool(text)

        text = _extract_agent_text(active_path, start_size, log_path) if active_path else ""
        if text and not _is_non_action_echo(text, step_text):
            saw_output = True
        if saw_output and time.time() - last_activity_at >= stable_seconds:
            _write_log(log_path, f"UI_TURN_STABLE_DONE: chars={len(text)} stableSeconds={stable_seconds}")
            return text
        if not saw_output and time.time() - last_activity_at >= 60.0:
            _warn_throttled(
                log_path,
                "wait_for_ui_turn_no_output",
                f"WARN: no rollout output yet: active={active_path} startSize={start_size} stableSeconds={stable_seconds}",
                interval_seconds=60.0,
            )
        if _interruptible_wait(1.0, pause_event, stop_event, log_path):
            raise DesktopUiError("Stop requested while waiting for Codex Desktop UI turn")

    raise TimeoutError("Timed out waiting for Codex Desktop UI turn completion")


def _codex_state_db_path() -> Path:
    return Path.home() / ".codex" / "state_5.sqlite"


def _latest_tokens_for_project(project_root: Path) -> int:
    db_path = _codex_state_db_path()
    if not db_path.exists():
        return -1
    cwd = str(project_root.resolve())
    cwd_alt = cwd if cwd.startswith("\\\\?\\") else "\\\\?\\" + cwd
    try:
        con = sqlite3.connect(str(db_path), timeout=5)
        try:
            cur = con.cursor()
            cur.execute(
                """
                select tokens_used
                from threads
                where (cwd = ? or cwd = ?)
                  and archived = 0
                  and tokens_used is not null
                order by updated_at_ms desc
                limit 1
                """,
                (cwd, cwd_alt),
            )
            row = cur.fetchone()
            return int(row[0] or 0) if row else -1
        finally:
            con.close()
    except Exception:
        # Token lookup is best-effort; never fail the run. Leave breadcrumbs in project log.
        try:
            _warn_throttled(
                _default_log_path(project_root),
                "tokens_lookup_failed",
                f"WARN: token lookup failed: db={db_path}",
                interval_seconds=60.0,
            )
        except Exception:
            pass
        return -1


def _send_and_wait(
    project_root: Path,
    prompt: str,
    log_path: Path,
    *,
    new_thread: bool = False,
    step_text: str = "",
    pause_event: "object | None" = None,
    stop_event: "object | None" = None,
) -> str:
    attempt = 0
    while True:
        if _event_is_set(stop_event):
            raise DesktopUiError("Stop requested before Codex Desktop UI turn")
        try:
            before = _newest_rollout(log_path)
            before_size = _rollout_stamp(before)[1]
            _focus_codex_window(log_path)
            if new_thread:
                _new_thread_via_ui(log_path)
            _send_prompt_via_ui(prompt, log_path)
            return _wait_for_ui_turn(
                before,
                before_size,
                log_path,
                step_text=step_text,
                pause_event=pause_event,
                stop_event=stop_event,
            )
        except BaseException as exc:
            if _event_is_set(stop_event):
                raise
            if not (isinstance(exc, DesktopUiError) or _is_transient_runner_error(exc)):
                raise
            attempt += 1
            _write_log(log_path, f"UI_TRANSIENT_RETRY[{_ui_error_category(exc)}]: attempt={attempt} error={exc}")
            if not _sleep_for_reconnect(log_path, pause_event, stop_event, "desktop_ui", attempt):
                raise
            _open_codex_desktop(project_root, log_path)
            if _interruptible_wait(3.0, pause_event, stop_event, log_path):
                raise DesktopUiError("Stop requested during Codex Desktop reconnect wait")


def _safe_read_plan_text(path: Path) -> str:
    try:
        return _read_text(path)
    except Exception as exc:
        raise PlanReadError(f"Failed to read plan file {path}: {exc}") from exc


def _ui_error_category(exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}".lower()
    if isinstance(exc, PermissionError) or (
        "permission denied" in text and any(term in text for term in ("run.log", ".log", "conversation.md"))
    ):
        return "日志写入失败"
    if isinstance(exc, PlanReadError) or any(term in text for term in ("plan", "decode", "unicode", "utf-8")):
        return "读取计划失败"
    if isinstance(exc, DesktopUiError):
        return "UI 线程异常"
    if "429" in text or "rate limit" in text:
        return "API 429"
    if "524" in text:
        return "API 524"
    if any(term in text for term in ("network", "connection", "connect", "reconnect", "timeout", "timed out")):
        return "网络断开"
    return "运行异常"


def _session_title_for_mode(
    base_name: str,
    number: int,
    session_name_mode: str,
    project_root: Path,
) -> str:
    if _normalize_session_name_mode(session_name_mode) == "project_time":
        return _format_project_time_session_name(str(project_root))
    return _fmt_session_title(base_name, number)


def run_ui_loop(
    *,
    project_root: Path,
    plan_path: Path,
    threshold_pct: int,
    poll_seconds: float,
    log_path: Path,
    stop_event: "object | None" = None,
    pause_event: "object | None" = None,
    session_base_name: str = "",
    session_start_number: int = 1,
    session_name_mode: str = "manual",
    preflight_summary: bool = True,
    model: str = "",
    effort: str = "medium",
    fast_mode: bool = False,
    confirm_policy: str = "auto_continue",
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
    outside_scope_conflict: str = "pause",
    original_plan_path: Path | None = None,
    **unexpected_kwargs: object,
) -> int:
    if unexpected_kwargs:
        keys = ", ".join(sorted(map(str, unexpected_kwargs.keys())))
        _write_log(log_path, f"FATAL: run_ui_loop() received unexpected kwargs: {keys}")
        _write_conversation_event(
            log_path,
            "status",
            f"启动失败：run_ui_loop() 收到不支持的参数：{keys}。这通常是 GUI/runner 版本不匹配，请更新 EXE 或重新打包。",
            marker="NEEDS_USER",
        )
        return 2
    try:
        project_root = project_root.resolve()
        plan_path = _ensure_plan_path(project_root, plan_path)
        if original_plan_path is None:
            original_plan_path = _default_original_plan_path(plan_path)
            if not original_plan_path.exists():
                original_plan_path = plan_path
        else:
            original_plan_path = _ensure_plan_path(project_root, original_plan_path)
        if not (session_base_name or "").strip():
            session_base_name = project_root.name
        session_name_mode = _normalize_session_name_mode(session_name_mode)

        agents_path = project_root / "AGENTS.md"
        if not agents_path.exists():
            _write_log(log_path, f"FATAL: missing AGENTS.md at {agents_path}")
            return 2
        if not plan_path.exists():
            _write_log(log_path, f"FATAL: missing plan at {plan_path}")
            return 2
        if not original_plan_path.exists():
            _write_log(log_path, f"FATAL: missing original plan at {original_plan_path}")
            return 2
    except BaseException as exc:
        category = _ui_error_category(exc)
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
        _write_log(log_path, f"FATAL: unhandled exception in run_ui_loop preflight: {type(exc).__name__}: {exc}\n{tb}")
        _write_conversation_event(
            log_path,
            "status",
            f"运行异常（{category}）：{type(exc).__name__}: {exc}",
            marker="NEEDS_USER",
        )
        return 3

    stop_at = int(258000 * (threshold_pct / 100.0))
    confirm_policy = confirm_policy if confirm_policy in {"auto_continue", "pause", "no_interrupt"} else "auto_continue"
    project_scope = project_scope if project_scope in {"outside_readonly", "outside_readwrite", "project_only"} else "outside_readonly"
    network_access = network_access if network_access in {"network_disabled", "network_enabled"} else "network_disabled"
    outside_scope_conflict = _normalize_outside_scope_conflict(outside_scope_conflict)
    effort = effort if effort in {"low", "medium", "high", "xhigh"} else "medium"
    session_number = int(session_start_number or 1)
    first_prompt_in_thread = True
    last_rotation_at = 0.0
    last_rotation_tokens = -1
    _write_log(log_path, f"UI_START: project={project_root} plan={plan_path} originalPlan={original_plan_path} stopAt={stop_at} model={model or '-'} effort={effort} fastMode={bool(fast_mode)} outsideScopeConflict={outside_scope_conflict} networkAccess={network_access}")
    _open_codex_desktop(project_root, log_path)
    if _interruptible_wait(3.0, pause_event, stop_event, log_path):
        return 4

    if preflight_summary:
        _append_local_project_summary(project_root, log_path)
        title = _session_title_for_mode(session_base_name, session_number, session_name_mode, project_root)
        _write_log(log_path, f"UI_PREFLIGHT_LOCAL_SUMMARY_DONE: title={title}")
        _write_conversation_event(log_path, "thread", f"新对话：{title}", title=title, marker="THREAD_START")
        first_prompt_in_thread = True

    while True:
        if _event_is_set(stop_event):
            _write_log(log_path, "UI_STOP: stop requested; exiting loop")
            return 4
        if _wait_if_paused(pause_event, stop_event, log_path):
            return 4

        plan_text = _safe_read_plan_text(plan_path)
        step = _find_next_plan_item(plan_text)
        if not step:
            audit_prompt = _build_final_audit_prompt(
                project_root,
                plan_path,
                original_plan_path,
                confirm_policy,
                project_scope,
                network_access,
            )
            _write_log(log_path, "UI_FINAL_AUDIT: checklist complete; verifying against original plan and repository state")
            _write_conversation_event(log_path, "prompt", audit_prompt, step="", marker="FINAL_AUDIT")
            audit_out = _send_and_wait(project_root, audit_prompt, log_path, pause_event=pause_event, stop_event=stop_event)
            audit_marker = _extract_completion_marker(audit_out)
            _write_conversation_event(log_path, "assistant", audit_out, step="", marker=audit_marker or "FINAL_AUDIT")
            if audit_marker == "PLAN_AUDIT_DONE":
                _write_log(log_path, "UI_DONE: final audit passed")
                done_prompt = _build_completion_summary_prompt(project_root)
                _write_conversation_event(log_path, "prompt", done_prompt, step="")
                done_out = _send_and_wait(project_root, done_prompt, log_path, pause_event=pause_event, stop_event=stop_event)
                _write_conversation_event(log_path, "assistant", done_out, step="", marker="DONE")
                return 0
            reopen_items = _extract_reopen_items(audit_out)
            _write_text(plan_path, _append_plan_reopen_items(plan_text, reopen_items, audit_out))
            _write_log(log_path, f"UI_FINAL_AUDIT_REOPEN: items={len(reopen_items) or 1}")
            _write_conversation_event(log_path, "status", "最终审计发现未完成问题，已追加回计划继续执行。", marker="PLAN_AUDIT_INCOMPLETE")
            if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                return 4
            continue

        tokens_used = _latest_tokens_for_project(project_root)
        _write_log(log_path, f"UI_CHECK: tokensUsed={tokens_used} stopAt={stop_at}")
        if tokens_used >= 0:
            pct = round((tokens_used / 258000) * 100, 2)
            _write_conversation_event(
                log_path,
                "context",
                f"上下文占用：{pct}% ({tokens_used}/258000，UI 模式估算)",
                percent=pct,
                context_tokens=tokens_used,
                context_window=258000,
                threshold_pct=threshold_pct,
                marker="CONTEXT_USAGE",
            )
        if tokens_used >= stop_at > 0 and (time.monotonic() - last_rotation_at >= 30.0 or tokens_used != last_rotation_tokens):
            _append_local_project_summary(project_root, log_path)
            session_number += 1
            first_prompt_in_thread = True
            title = _session_title_for_mode(session_base_name, session_number, session_name_mode, project_root)
            _write_log(log_path, f"UI_ROTATE: context >= threshold; nextTitle={title}")
            _write_conversation_event(log_path, "thread", f"新对话：{title}", title=title, marker="THREAD_ROTATE")
            last_rotation_at = time.monotonic()
            last_rotation_tokens = tokens_used

        prompt = (
            _build_step_prompt_policy(step, confirm_policy, project_root, project_scope, network_access, plan_path, original_plan_path)
            if first_prompt_in_thread
            else _build_next_step_prompt_policy(confirm_policy, project_root, project_scope, network_access, plan_path, original_plan_path)
        )
        new_thread = first_prompt_in_thread
        first_prompt_in_thread = False
        continue_count = 0
        _write_log(log_path, f"UI_STEP: {step}")
        _write_conversation_event(log_path, "status", f"当前计划项：{step}", step=step, marker="CURRENT_STEP")

        while True:
            if _event_is_set(stop_event):
                _write_log(log_path, "UI_STOP: stop requested before turn")
                return 4
            if _wait_if_paused(pause_event, stop_event, log_path):
                return 4

            _write_conversation_event(
                log_path,
                "prompt",
                prompt,
                step=step,
                continue_count=continue_count,
                new_thread=new_thread,
            )
            out = _send_and_wait(
                project_root,
                prompt,
                log_path,
                new_thread=new_thread,
                step_text=step,
                pause_event=pause_event,
                stop_event=stop_event,
            )
            marker = _extract_completion_marker(out)
            _write_conversation_event(
                log_path,
                "assistant",
                out,
                step=step,
                marker=marker,
                continue_count=continue_count,
            )
            new_thread = False
            _write_log(log_path, f"UI_TURN_DONE: chars={len(out)} continueCount={continue_count}")

            outside_pending_path = _outside_pending_reason(out, project_root)
            if outside_pending_path:
                if project_scope == "outside_readwrite":
                    if not _outside_write_completed(out, project_root):
                        _write_log(log_path, f"UI_OUTSIDE_SCOPE_CONTINUE: {step} path={outside_pending_path}")
                        _write_conversation_event(
                            log_path,
                            "status",
                            f"当前项仍依赖项目外真实落地，LongRunner 继续要求修改外部目标并复验：{outside_pending_path}",
                            step=step,
                            marker="OUTSIDE_SCOPE_CONTINUE",
                        )
                        continue_count += 1
                        prompt = _build_outside_scope_continue_prompt(step, outside_pending_path, project_scope)
                        if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                            return 4
                        continue
                else:
                    reason = _build_outside_scope_block_reason(step, outside_pending_path, project_scope)
                    if outside_scope_conflict == "defer":
                        _write_log(log_path, f"UI_OUTSIDE_SCOPE_DEFERRED: {step} path={outside_pending_path}")
                        _write_conversation_event(
                            log_path,
                            "status",
                            f"当前项需要项目外真实修改，已按设置跳过当前项并继续后续计划：{outside_pending_path}",
                            step=step,
                            marker="OUTSIDE_SCOPE_DEFER",
                        )
                        _write_text(plan_path, _defer_plan_item(plan_text, step, reason))
                        if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                            return 4
                        break
                    _write_log(log_path, f"UI_OUTSIDE_SCOPE_BLOCKED: {step} path={outside_pending_path}")
                    _write_conversation_event(
                        log_path,
                        "status",
                        f"当前项需要项目外真实修改，按项目边界已暂停：{outside_pending_path}",
                        step=step,
                        marker="NEEDS_USER",
                    )
                    _write_text(plan_path, _append_plan_blocked(plan_text, step, reason))
                    return 1

            if _is_non_action_echo(out, step):
                _write_log(log_path, f"UI_NON_ACTION_ECHO: {step}")
                _write_conversation_event(
                    log_path,
                    "status",
                    "Codex 只回显了当前计划项，没有开始实际执行；LongRunner 已暂停，避免重复发送。",
                    step=step,
                    marker="NEEDS_USER",
                )
                _write_text(plan_path, _append_plan_blocked(plan_text, step, "Codex echoed the current step without doing work"))
                return 1

            if marker == "NEEDS_USER":
                if confirm_policy == "no_interrupt":
                    _write_log(log_path, f"UI_DEFER_USER_UNTIL_END: {step}")
                    _write_conversation_event(
                        log_path,
                        "status",
                        f"当前项存在需要用户处理的阻塞，LongRunner 将先不打扰用户，继续推进其余可完成工作：{step}",
                        step=step,
                        marker="DEFER_USER",
                    )
                    continue_count += 1
                    prompt = _build_no_interrupt_recovery_prompt(
                        step,
                        project_root,
                        project_scope,
                        network_access,
                        plan_path,
                        original_plan_path,
                    )
                    if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                        return 4
                    continue
                _write_log(log_path, f"UI_BLOCKED: {step}")
                _write_conversation_event(log_path, "status", f"需要人工确认：{step}", step=step, marker="NEEDS_USER")
                _write_text(plan_path, _append_plan_blocked(plan_text, step, "needs user confirmation"))
                return 1
            if marker == "STEP_DONE":
                if _is_plan_only_completion(out, step):
                    _write_log(log_path, f"UI_PLAN_ONLY_STEP_DONE_IGNORED: {step}")
                    _write_conversation_event(
                        log_path,
                        "status",
                        f"Codex 只整理了计划或清单，不算完成当前项；LongRunner 继续要求实际执行：{step}",
                        step=step,
                        marker="PLAN_ONLY_STEP_DONE",
                    )
                    continue_count += 1
                    prompt = _build_plan_only_recovery_prompt(step, plan_path, project_root)
                    if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                        return 4
                    continue
                _write_text(plan_path, _mark_plan_done(plan_text, step))
                _write_log(log_path, f"UI_MARKED_DONE: {step}")
                _write_conversation_event(log_path, "status", f"已完成计划项：{step}", step=step, marker="STEP_DONE")
                if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                    return 4
                break

            continue_count += 1
            if continue_count >= 20:
                if confirm_policy == "no_interrupt" and continue_count < 40:
                    _write_log(log_path, f"UI_AMBIGUOUS_LIMIT_RECOVER: {step} count={continue_count}")
                    _write_conversation_event(
                        log_path,
                        "status",
                        f"当前项长时间没有明确结束标记，LongRunner 继续要求 Codex 在不打扰用户的前提下收尾并推进：{step}",
                        step=step,
                        marker="DEFER_USER",
                    )
                    prompt = _build_no_interrupt_recovery_prompt(
                        step,
                        project_root,
                        project_scope,
                        network_access,
                        plan_path,
                        original_plan_path,
                    )
                    if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                        return 4
                    continue
                _write_log(log_path, f"UI_AMBIGUOUS_LIMIT: {step} count={continue_count}")
                _write_conversation_event(
                    log_path,
                    "status",
                    "Codex 连续多轮没有输出 STEP_DONE 或 NEEDS_USER，LongRunner 已暂停，避免无限循环。",
                    step=step,
                    marker="NEEDS_USER",
                )
                _write_text(plan_path, _append_plan_blocked(plan_text, step, "too many turns without STEP_DONE/NEEDS_USER marker"))
                return 1

            _write_log(log_path, f"UI_CONTINUE: {step} count={continue_count}")
            prompt = _build_continue_prompt_policy(
                step,
                confirm_policy,
                project_root,
                project_scope,
                network_access,
                plan_path,
                original_plan_path,
            )
            if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                return 4
