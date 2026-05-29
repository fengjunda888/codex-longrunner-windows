from __future__ import annotations

import ctypes
import faulthandler
import json
import msvcrt
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from ctypes import wintypes

from longrunner.appserver_runner import AppServerError, PlanReadError, ThreadUnavailableError, _default_original_plan_path, run_loop
from longrunner.desktop_ui_runner import DesktopUiError, run_ui_loop
from longrunner.mobile_server import MobileControlServer


LRESULT = ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long
HCURSOR = getattr(wintypes, "HCURSOR", wintypes.HANDLE)

APP_VERSION = "0.6.75"

_FAULT_LOG_FH = None


def _enable_faulthandler_tk() -> None:
    global _FAULT_LOG_FH
    if _FAULT_LOG_FH is not None:
        return
    try:
        # Keep a dedicated file so fatal errors are still observable under PyInstaller.
        log_path = _default_settings_path().parent / "tk.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        _FAULT_LOG_FH = log_path.open("a", encoding="utf-8", errors="replace")
        faulthandler.enable(file=_FAULT_LOG_FH, all_threads=True)
    except Exception:
        _FAULT_LOG_FH = None
        return

DEFAULT_THRESHOLD_PCT = 75
DEFAULT_MODEL = "gpt-5.5"
DEFAULT_RUN_MODE = "background"
DEFAULT_CONFIRM_POLICY = "no_interrupt"
DEFAULT_PROJECT_SCOPE = "outside_readonly"
DEFAULT_NETWORK_ACCESS = "network_enabled"
DEFAULT_SIMPLE_MODE = False
DEFAULT_COMPLETION_POWER_ACTION = "none"
DEFAULT_NOTIFY_ON_PLAN_DONE = True
DEFAULT_NOTIFY_ON_NEEDS_USER = True
DEFAULT_AUTO_GIT_BACKUP_ON_DONE = True
DEFAULT_FAST_MODE = False
DEFAULT_OUTSIDE_SCOPE_CONFLICT = "pause"
DEFAULT_SESSION_NAME_MODE = "manual"
CONVERSATION_EVENT_TAIL_BYTES = 24000
CONVERSATION_INCREMENTAL_MAX_READ_BYTES = 131072
CONVERSATION_RENDER_LIMIT_CHARS = 5000
CONVERSATION_RENDER_MAX_EVENTS = 18
CONVERSATION_POLL_MS = 30000
PLAN_PROGRESS_POLL_MS = 40000
MOBILE_SNAPSHOT_CACHE_SECONDS = 15.0
PROCESS_STATUS_POLL_MS = 15000
MOBILE_DETAIL_LIMIT_CHARS = 3000
UI_TASK_BUDGET_MS = 16.0
PROJECT_LOAD_BATCH_MS = 90

UI_BG = "#eef2f7"
UI_PANEL = "#f8fafc"
UI_CARD = "#ffffff"
UI_BORDER = "#d6dde8"
UI_FG_TEXT = "#182230"
UI_MUTED = "#667085"
UI_ACCENT = "#111827"
UI_ACCENT_ACTIVE = "#111827"
UI_ACCENT_SOFT = "#f1f5f9"

LANGUAGE_VALUES = ("zh", "zh-TW", "en", "ja", "ko", "fr", "de", "es", "pt", "ru")
LANGUAGE_LABELS = {
    "zh": "中文(简体)",
    "zh-TW": "中文(繁體)",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "pt": "Português",
    "ru": "Русский",
}
LANGUAGE_CODES_BY_LABEL = {label: code for code, label in LANGUAGE_LABELS.items()}

RUN_MODE_VALUES = ("background", "desktop", "ui")
CONFIRM_POLICY_VALUES = ("auto_continue", "pause", "no_interrupt")
PROJECT_SCOPE_VALUES = ("outside_readonly", "outside_readwrite", "project_only")
OUTSIDE_SCOPE_CONFLICT_VALUES = ("pause", "defer")
NETWORK_ACCESS_VALUES = ("network_disabled", "network_enabled")
MODEL_VALUES = ("gpt-5.2", "gpt-5.4", "gpt-5.4-mini", "gpt-5.3-codex", "gpt-5.5")
EFFORT_VALUES = ("low", "medium", "high", "xhigh")
SESSION_NAME_MODE_VALUES = ("manual", "project_time")
COMPLETION_POWER_ACTION_VALUES = ("none", "sleep", "shutdown")

FALLBACK_UI_TEXT = {
    "conversation_recycle_bin": {"en": "Conversation recycle bin", "zh": "对话回收站"},
    "recycle_conversation": {"en": "Recycle conversation", "zh": "放入对话回收站"},
    "restore_conversation": {"en": "Restore conversation", "zh": "恢复对话"},
    "conversation_recycled": {"en": "Conversation moved to recycle bin.", "zh": "已放入对话回收站。"},
    "save": {"en": "Save", "zh": "保存"},
    "saved": {"en": "Saved", "zh": "已保存"},
    "plan_progress": {"en": "Plan progress: {value}", "zh": "计划完成度：{value}"},
    "fast_mode": {"en": "Fast mode", "zh": "快速模式"},
    "refresh_all": {"en": "Refresh all", "zh": "全部刷新"},
    "save_settings": {"en": "Save settings", "zh": "保存设置"},
    "settings_saved": {"en": "Settings saved.", "zh": "设置已保存。"},
    "settings_unsaved": {"en": "Settings changed, not saved.", "zh": "设置已修改，未保存。"},
}


def _configure_text_widget(widget: tk.Text) -> None:
    try:
        widget.configure(
            background=UI_CARD,
            foreground=UI_FG_TEXT,
            insertbackground=UI_FG_TEXT,
            selectbackground=UI_ACCENT_SOFT,
            selectforeground=UI_FG_TEXT,
            relief="solid",
            borderwidth=1,
        )
    except Exception as exc:
        _append_app_log(f"WARN: configure text widget failed: {type(exc).__name__}: {exc}")


def _read_text_best_effort(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _resource_path(relative: str) -> str:
    """
    Resolve a repository-relative path to an absolute path.

    When packaged by PyInstaller, files are extracted under sys._MEIPASS.
    """
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return str((base / relative).resolve())


def _is_output_dir_name(name: str) -> bool:
    lowered = (name or "").strip().lower()
    return lowered in {"dist", "build", "__pycache__", ".venv", ".venv312"}


def _validate_project_root_path(project_root: Path) -> str | None:
    try:
        resolved = project_root.resolve()
    except Exception:
        resolved = project_root

    name = (resolved.name or "").strip()
    if _is_output_dir_name(name):
        parent = str(resolved.parent) if resolved.parent else ""
        return f"项目根目录不能选输出目录：{resolved}\n\n请改选源码项目根目录（一般是它的上一级）：\n{parent}"

    agents = resolved / "AGENTS.md"
    if not agents.exists():
        return f"缺少 AGENTS.md：{resolved}\n\n请选择包含 AGENTS.md 的源码项目根目录。"

    return None


def _autofix_project_root(project_root: Path) -> Path:
    """Best-effort fix for common misconfiguration: picking dist/ as project root."""
    try:
        resolved = project_root.resolve()
    except Exception:
        resolved = project_root
    if _is_output_dir_name(resolved.name):
        parent = resolved.parent
        if parent and (parent / "AGENTS.md").exists():
            return parent
    return project_root


def _error_category(exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}".lower()
    if isinstance(exc, PermissionError) or (
        "permission denied" in text and any(term in text for term in ("run.log", ".log", "conversation.md"))
    ):
        return "日志写入失败"
    if isinstance(exc, PlanReadError) or any(term in text for term in ("read plan", "failed to read plan", "decode", "unicode", "utf-8", "missing plan")):
        return "读取计划失败"
    if isinstance(exc, ThreadUnavailableError):
        return "网络断开"
    if isinstance(exc, DesktopUiError):
        return "UI 线程异常"
    if isinstance(exc, AppServerError):
        if "429" in text or "rate limit" in text:
            return "API 429"
        if "524" in text:
            return "API 524"
        if any(term in text for term in ("network", "connection", "connect", "reconnect", "timeout", "timed out", "app-server process is not running")):
            return "网络断开"
    if "429" in text or "rate limit" in text:
        return "API 429"
    if "524" in text:
        return "API 524"
    if any(term in text for term in ("network", "connection", "connect", "reconnect", "timeout", "timed out")):
        return "网络断开"
    if any(term in text for term in ("ui", "window", "clipboard", "focus")):
        return "UI 线程异常"
    if any(term in text for term in ("plan", "decode", "unicode", "utf-8")):
        return "读取计划失败"
    return "运行异常"

UI_TEXT = {
    "en": {
        "window_title": "Codex LongRunner",
        "language": "Language",
        "add_project": "Add project",
        "remove_project": "Move to recycle bin",
        "recycle_bin": "Recycle bin",
        "project_root": "Project root (contains AGENTS.md)",
        "plan_file": "Plan file (plan.md)",
        "plan_inline": "Plan content (type directly)",
        "preflight_summary": "Summarize project to AGENTS.md before run",
        "session_name": "Conversation name",
        "session_name_mode": "Conversation naming",
        "session_number": "Conversation number",
        "threshold": "Context threshold (%)",
        "run_mode": "Run mode",
        "model": "Model",
        "intelligence": "Intelligence",
        "confirm_policy": "Confirm policy",
        "project_scope": "Project boundary",
        "outside_scope_conflict": "When boundary blocks external changes",
        "network_access": "Network requests",
        "global_completion_power_action": "After all projects stop",
        "global_completion_power_delay": "Delay (minutes)",
        "notify_on_plan_done": "Desktop notify on project completion",
        "notify_on_needs_user": "Desktop notify when approval is needed",
        "auto_git_backup_on_done": "Auto commit and push when project completes",
        "simple_mode": "Simple mode",
        "log_file": "Log file",
        "conversation_save_path": "Conversation save path",
        "plan_size_hint": "Recommended: under 200,000 characters. Very large plans may slow startup and increase token use.",
        "estimated_time": "Estimated completion: {value}",
        "estimate_unknown": "depends on the plan",
        "copy_help": "Copy help",
        "help_copied": "Copied",
        "conversation_output": "Conversation output",
        "conversation_file": "Conversation record",
        "open_conversation": "Open conversation record",
        "view_plan": "View plan",
        "view_conversation": "View conversation",
        "export_md": "Export MD",
        "export_txt": "Export TXT",
        "export_done": "Exported: {path}",
        "refresh": "Refresh",
        "maximize": "Maximize",
        "restore": "Restore",
        "context_usage": "Context usage: {value}",
        "context_usage_missing": "not detected yet; run once to refresh",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "Browse...",
        "open_log": "Open log",
        "create_plan": "Create/open plan",
        "run": "Run",
        "pause_takeover": "Pause takeover",
        "resume_run": "Continue",
        "stop": "Stop run",
        "check_codex": "Check codex",
        "help": "Help",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "Running...",
        "paused": "Paused for takeover",
        "stopping": "Stopping after current turn...",
        "idle": "Idle",
        "running_count": "Running: {count}",
        "pause_all": "Pause all",
        "resume_all": "Continue all",
        "stop_all": "Stop all",
        "process_manager": "Processes",
        "mobile_control": "Mobile",
        "hide_to_tray": "Hide to tray",
        "tray_hidden": "LongRunner is running in the tray.",
        "tray_restore": "Restore window",
        "tray_exit": "Exit",
        "mobile_open": "Mobile control: {url}",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "Close",
        "no_running_projects": "No projects are running.",
        "select_projects_hint": "Select projects to control, or use all controls.",
        "status_running": "Running",
        "status_paused": "Paused",
        "status_stopping": "Stopping",
        "codex_ok": "codex CLI OK",
        "codex_failed": "codex failed",
        "error_title": "Error",
        "log_title": "Log",
        "codex_title": "codex",
        "stop_title": "Stop",
        "stop_message": "Stop requested. LongRunner will stop after the current Codex call returns.",
        "log_missing": "Log not found: {path}",
        "missing_agents": "Missing AGENTS.md in: {path}",
        "invalid_project_root": "Invalid project root:\n{message}",
        "missing_plan": "Missing plan file: {path}",
        "plan_created": "Created plan template: {path}",
        "plan_create_failed": "Failed to create plan: {err}",
        "remove_running": "Project is running; stop it before moving it to the recycle bin.",
        "duplicate_running": "This project already has LongRunner running (PID {pid}). Stop that run first.",
        "process_status": "Running panels: {panels} | CodexLongRunner.exe: {pids}",
        "current_conversation": "Current conversation",
        "conversation_n": "Conversation {n}",
        "event_prompt": "LongRunner sent",
        "event_assistant": "Codex replied",
        "event_status": "Status",
        "event_generic": "Event",
        "current_step": "Current step",
        "raw_rollout": "Raw rollout",
        "plan_template": "- [ ] Write the first thing to do (be specific)\n- [ ] Write the second thing\n- [ ] (Optional) Write the third thing\n",
        "app_already_open": "Codex LongRunner is already open. Keep only one window."
    },
    "zh": {},
    "zh-TW": {},
    "ja": {},
    "ko": {},
    "fr": {},
    "de": {},
    "es": {},
    "pt": {},
    "ru": {},
}
UI_TEXT["zh"].update({
    "window_title": "Codex LongRunner",
    "language": "语言",
    "add_project": "添加项目",
    "remove_project": "移入回收站",
    "recycle_bin": "回收站",
    "project_root": "项目根目录（包含 AGENTS.md）",
    "plan_file": "计划文件（plan.md）",
    "plan_inline": "计划内容（可直接输入）",
    "preflight_summary": "运行前把项目摘要追加到 AGENTS.md",
    "session_name": "对话名称",
    "session_name_mode": "对话命名",
    "session_number": "对话编号",
    "threshold": "上下文阈值（%）",
    "run_mode": "运行模式",
    "model": "模型",
    "intelligence": "智能度",
    "confirm_policy": "确认策略",
    "project_scope": "项目边界",
    "outside_scope_conflict": "项目边界阻塞外部修改时",
    "network_access": "联网请求",
    "global_completion_power_action": "所有项目停下后操作",
    "global_completion_power_delay": "延迟（分钟）",
    "notify_on_plan_done": "项目完成时桌面通知",
    "notify_on_needs_user": "需要批准时桌面通知",
    "auto_git_backup_on_done": "项目完成后自动提交并推送",
    "simple_mode": "简洁模式",
    "log_file": "日志文件",
    "conversation_save_path": "对话保存路径",
    "plan_size_hint": "建议少于 200,000 字；过大的计划会拖慢启动并增加 token 使用。",
    "estimated_time": "预计完成：{value}",
    "estimate_unknown": "取决于计划",
    "copy_help": "复制帮助",
    "help_copied": "已复制",
    "conversation_output": "对话输出",
    "conversation_file": "对话记录",
    "open_conversation": "打开对话记录",
    "view_plan": "查看计划",
    "view_conversation": "查看对话",
    "export_md": "导出 MD",
    "export_txt": "导出 TXT",
    "export_done": "已导出：{path}",
    "refresh": "刷新",
    "maximize": "最大化",
    "restore": "还原",
    "context_usage": "上下文占用：{value}",
    "context_usage_missing": "尚未检测；运行一次后刷新",
    "conversation_missing": "还没有对话记录：{path}",
    "browse": "浏览...",
    "open_log": "打开日志",
    "create_plan": "创建/打开计划",
    "run": "运行",
    "pause_takeover": "暂停接管",
    "resume_run": "继续",
    "stop": "停止运行",
    "check_codex": "检查 codex",
    "help": "帮助",
    "restore_project": "恢复项目",
    "empty_recycle_bin": "回收站为空。",
    "running": "运行中...",
    "paused": "已暂停接管",
    "stopping": "当前轮结束后停止...",
    "idle": "空闲",
    "running_count": "运行中：{count}",
    "pause_all": "全部暂停",
    "resume_all": "全部继续",
    "stop_all": "全部停止",
    "process_manager": "进程管理",
    "mobile_control": "手机控制",
    "hide_to_tray": "隐藏到托盘",
    "tray_hidden": "LongRunner 正在托盘运行。",
    "tray_restore": "恢复窗口",
    "tray_exit": "退出",
    "mobile_open": "手机控制：{url}",
    "pause_selected": "暂停所选",
    "resume_selected": "继续所选",
    "stop_selected": "停止所选",
    "close": "关闭",
    "no_running_projects": "当前没有正在运行的项目。",
    "select_projects_hint": "选择要控制的项目，或使用全部控制。",
    "status_running": "运行中",
    "status_paused": "已暂停",
    "status_stopping": "停止中",
    "codex_ok": "codex CLI 正常",
    "codex_failed": "codex 检查失败",
    "error_title": "错误",
    "log_title": "日志",
    "codex_title": "codex",
    "stop_title": "停止",
    "stop_message": "已请求停止。LongRunner 会在当前 Codex 调用返回后停止。",
    "log_missing": "找不到日志：{path}",
    "missing_agents": "缺少 AGENTS.md：{path}",
    "invalid_project_root": "项目根目录无效：\n{message}",
    "missing_plan": "缺少计划文件：{path}",
    "plan_created": "已创建计划模板：{path}",
    "plan_create_failed": "创建计划失败：{err}",
    "remove_running": "项目正在运行，请先停止再移入回收站。",
    "duplicate_running": "该项目已有 LongRunner 正在运行（PID {pid}）。请先停止该运行。",
    "process_status": "运行面板：{panels} | CodexLongRunner.exe：{pids}",
    "current_conversation": "当前对话",
    "conversation_n": "对话 {n}",
    "event_prompt": "LongRunner 已发送",
    "event_assistant": "Codex 已回复",
    "event_status": "状态",
    "event_generic": "事件",
    "current_step": "当前项",
    "raw_rollout": "原始 rollout",
    "plan_template": "- [ ] 写下第一件要做的事（具体一点）\n- [ ] 写下第二件事\n- [ ] （可选）写下第三件事\n",
    "app_already_open": "Codex LongRunner 已经打开，请只保留一个窗口。"
})
UI_TEXT["zh-TW"].update(UI_TEXT["zh"])
RUN_MODE_LABELS = {
    "background": {"en": "Background mode", "zh": "后台模式", "zh-TW": "後台模式"},
    "desktop": {"en": "Codex Desktop visible mode", "zh": "Codex Desktop 可视模式", "zh-TW": "Codex Desktop 可視模式"},
    "ui": {"en": "Windows UI driver mode", "zh": "Windows UI 驱动模式", "zh-TW": "Windows UI 驅動模式"},
}

CONFIRM_POLICY_LABELS = {
    "auto_continue": {"en": "Auto continue unless high risk", "zh": "一般不确认，高风险才暂停", "zh-TW": "一般不確認，高風險才暫停"},
    "pause": {"en": "Pause when confirmation is needed", "zh": "需要确认时暂停", "zh-TW": "需要確認時暫停"},
    "no_interrupt": {"en": "Do not interrupt; current project root only", "zh": "计划完成前完全不打扰", "zh-TW": "計劃完成前完全不打擾"},
}

PROJECT_SCOPE_LABELS = {
    "outside_readonly": {"en": "Outside projects: read only", "zh": "项目外：只读", "zh-TW": "項目外：只讀"},
    "outside_readwrite": {"en": "Outside projects: read and modify", "zh": "项目外：可读可改", "zh-TW": "項目外：可讀可改"},
    "project_only": {"en": "Outside projects: no read or modify", "zh": "项目外：禁止读改", "zh-TW": "項目外：禁止讀改"},
}

OUTSIDE_SCOPE_CONFLICT_LABELS = {
    "pause": {"en": "Pause and wait for approval", "zh": "暂停并等待我处理", "zh-TW": "暫停並等待我處理"},
    "defer": {"en": "Skip this item and continue later items", "zh": "跳过当前项，继续后续项", "zh-TW": "跳過當前項，繼續後續項"},
}

SESSION_NAME_MODE_LABELS = {
    "manual": {"en": "Use custom conversation name", "zh": "使用自定义对话名", "zh-TW": "使用自定義對話名"},
    "project_time": {"en": "Project folder + created time", "zh": "项目目录名 + 创建时间", "zh-TW": "項目目錄名 + 建立時間"},
}

NETWORK_ACCESS_LABELS = {
    "network_disabled": {"en": "Network disabled", "zh": "禁止联网请求", "zh-TW": "禁止聯網請求"},
    "network_enabled": {"en": "Network allowed", "zh": "允许联网请求", "zh-TW": "允許聯網請求"},
}

EFFORT_LABELS = {
    "low": {"en": "Low", "zh": "低", "zh-TW": "低"},
    "medium": {"en": "Medium", "zh": "中", "zh-TW": "中"},
    "high": {"en": "High", "zh": "高", "zh-TW": "高"},
    "xhigh": {"en": "Very high", "zh": "很高", "zh-TW": "很高"},
}

COMPLETION_POWER_ACTION_LABELS = {
    "none": {"en": "Do nothing", "zh": "不操作", "zh-TW": "不操作"},
    "sleep": {"en": "Sleep computer", "zh": "睡眠电脑", "zh-TW": "睡眠電腦"},
    "shutdown": {"en": "Shut down computer", "zh": "关闭电脑", "zh-TW": "關閉電腦"},
}


class _TrayMenuItem(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("fMask", wintypes.UINT),
        ("fType", wintypes.UINT),
        ("fState", wintypes.UINT),
        ("wID", wintypes.UINT),
        ("hSubMenu", wintypes.HMENU),
        ("hbmpChecked", wintypes.HBITMAP),
        ("hbmpUnchecked", wintypes.HBITMAP),
        ("dwItemData", ctypes.c_void_p),
        ("dwTypeData", wintypes.LPWSTR),
        ("cch", wintypes.UINT),
        ("hbmpItem", wintypes.HBITMAP),
    ]


class _NotifyIconData(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


class _NotifyIconDataBasic(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
    ]


class _WindowsTrayIcon:
    HWND_BROADCAST = 0xFFFF
    NIM_ADD = 0x00000000
    NIM_MODIFY = 0x00000001
    NIM_DELETE = 0x00000002
    NIF_MESSAGE = 0x00000001
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004
    NIF_INFO = 0x00000010
    WM_APP = 0x8000
    WM_TRAYICON = WM_APP + 1
    WM_COMMAND = 0x0111
    WM_DESTROY = 0x0002
    WM_LBUTTONUP = 0x0202
    WM_RBUTTONUP = 0x0205
    MIIM_ID = 0x00000002
    MIIM_STRING = 0x00000040
    MF_STRING = 0x0000
    MF_SEPARATOR = 0x0800
    TPM_LEFTALIGN = 0x0000
    TPM_BOTTOMALIGN = 0x0020
    TPM_RETURNCMD = 0x0100
    ID_RESTORE = 1001
    ID_EXIT = 1002
    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x0010
    LR_DEFAULTSIZE = 0x0040
    LR_SHARED = 0x8000
    NIIF_INFO = 0x00000001
    IDI_APPLICATION = 32512
    RESTORE_MESSAGE_NAME = "CodexLongRunner.RestoreWindow.v1"

    def __init__(self, app: "LongRunnerApp", icon_path: Path) -> None:
        self.app = app
        self.icon_path = str(icon_path)
        self.user32 = ctypes.windll.user32
        self.shell32 = ctypes.windll.shell32
        self.kernel32 = ctypes.windll.kernel32
        self.hwnd = wintypes.HWND()
        self.hicon = wintypes.HICON()
        self.restore_message = self.user32.RegisterWindowMessageW(self.RESTORE_MESSAGE_NAME)
        self.class_name = f"CodexLongRunnerTray_{os.getpid()}"
        self._running = False
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._error: str = ""
        self._wndproc_ref = None
        self._configure_win32_api()

    def _configure_win32_api(self) -> None:
        self.kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self.kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        self.user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
        self.user32.RegisterWindowMessageW.restype = wintypes.UINT
        self.user32.RegisterClassW.argtypes = [ctypes.c_void_p]
        self.user32.RegisterClassW.restype = wintypes.ATOM
        self.user32.CreateWindowExW.argtypes = [
            wintypes.DWORD,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.HMENU,
            wintypes.HINSTANCE,
            wintypes.LPVOID,
        ]
        self.user32.CreateWindowExW.restype = wintypes.HWND
        self.user32.DestroyWindow.argtypes = [wintypes.HWND]
        self.user32.DestroyWindow.restype = wintypes.BOOL
        self.user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.user32.PostMessageW.restype = wintypes.BOOL
        self.user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.user32.DefWindowProcW.restype = LRESULT
        self.user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE,
            wintypes.LPCWSTR,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        self.user32.LoadImageW.restype = wintypes.HANDLE
        self.user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
        self.user32.LoadIconW.restype = wintypes.HICON
        self.shell32.ExtractIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT]
        self.shell32.ExtractIconW.restype = wintypes.HICON
        self.shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
        self.shell32.Shell_NotifyIconW.restype = wintypes.BOOL
        self.user32.CreatePopupMenu.restype = wintypes.HMENU
        self.user32.InsertMenuItemW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.BOOL, ctypes.c_void_p]
        self.user32.InsertMenuItemW.restype = wintypes.BOOL
        self.user32.DestroyMenu.argtypes = [wintypes.HMENU]
        self.user32.DestroyMenu.restype = wintypes.BOOL
        self.user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self.user32.GetCursorPos.restype = wintypes.BOOL
        self.user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        self.user32.SetForegroundWindow.restype = wintypes.BOOL
        self.user32.TrackPopupMenu.restype = wintypes.UINT
        self.user32.TrackPopupMenu.argtypes = [
            wintypes.HMENU,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            ctypes.c_void_p,
        ]
        self.user32.PostQuitMessage.argtypes = [ctypes.c_int]
        self.user32.PostQuitMessage.restype = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5)
        if not self.hwnd or self._error:
            self._running = False
            raise RuntimeError(self._error or "Tray icon did not become ready")

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self.hwnd:
            self.user32.PostMessageW(self.hwnd, self.WM_DESTROY, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=2)

    def notify(self, title: str, message: str) -> None:
        if not self.hwnd:
            return
        nid = self._make_nid(flags=self.NIF_INFO)
        nid.szInfoTitle = (title or "Codex LongRunner")[:63]
        nid.szInfo = (message or "")[:255]
        nid.dwInfoFlags = self.NIIF_INFO
        self.shell32.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(nid))

    def _make_nid_basic(self, flags: int) -> _NotifyIconDataBasic:
        nid = _NotifyIconDataBasic()
        nid.cbSize = ctypes.sizeof(_NotifyIconDataBasic)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = flags | self.NIF_TIP
        nid.uCallbackMessage = self.WM_TRAYICON
        nid.hIcon = self.hicon
        nid.szTip = "Codex LongRunner"
        return nid

    def _make_nid(self, flags: int) -> _NotifyIconData:
        nid = _NotifyIconData()
        nid.cbSize = ctypes.sizeof(_NotifyIconData)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = flags | self.NIF_TIP
        nid.uCallbackMessage = self.WM_TRAYICON
        nid.hIcon = self.hicon
        nid.szTip = "Codex LongRunner"
        return nid

    def _thread_main(self) -> None:
        try:
            self._wndproc_ref = ctypes.WINFUNCTYPE(
                LRESULT,
                wintypes.HWND,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            )(self._wndproc)

            class _WndClass(ctypes.Structure):
                _fields_ = [
                    ("style", wintypes.UINT),
                    ("lpfnWndProc", ctypes.c_void_p),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", HCURSOR),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                ]

            instance = self.kernel32.GetModuleHandleW(None)
            self.hicon = self._load_tray_icon()
            wc = _WndClass()
            wc.lpfnWndProc = ctypes.cast(self._wndproc_ref, ctypes.c_void_p).value
            wc.hInstance = instance
            wc.lpszClassName = self.class_name
            if not self.user32.RegisterClassW(ctypes.byref(wc)):
                err = ctypes.get_last_error()
                if err != 1410:
                    raise ctypes.WinError(err)
            self.hwnd = self.user32.CreateWindowExW(
                0,
                self.class_name,
                self.class_name,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                instance,
                None,
            )
            if not self.hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            nid = self._make_nid_basic(flags=self.NIF_MESSAGE | self.NIF_ICON)
            if not self.shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid)):
                raise ctypes.WinError(ctypes.get_last_error())
            self._ready.set()

            msg = wintypes.MSG()
            while self._running and self.user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) != 0:
                self.user32.TranslateMessage(ctypes.byref(msg))
                self.user32.DispatchMessageW(ctypes.byref(msg))

            self.shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(self._make_nid_basic(flags=0)))
            if self.hwnd:
                self.user32.DestroyWindow(self.hwnd)
            self.user32.UnregisterClassW(self.class_name, instance)
        except BaseException as exc:
            self._error = str(exc)
            self._ready.set()

    def _load_tray_icon(self):
        if self.icon_path and Path(self.icon_path).exists():
            hicon = self.user32.LoadImageW(
                None,
                self.icon_path,
                self.IMAGE_ICON,
                0,
                0,
                self.LR_LOADFROMFILE | self.LR_DEFAULTSIZE,
            )
            if hicon:
                return hicon
        try:
            exe_path = str(Path(sys.executable).resolve())
            hicon = self.shell32.ExtractIconW(None, exe_path, 0)
            if hicon:
                return hicon
        except Exception as exc:
            _append_app_log(
                f"WARN: tray icon extract failed: {type(exc).__name__}: {exc}",
                key="tray_icon_extract",
                min_interval_seconds=60.0,
            )
        return self.user32.LoadIconW(None, ctypes.c_wchar_p(self.IDI_APPLICATION))

    def _show_menu(self) -> None:
        menu = self.user32.CreatePopupMenu()
        restore_text = self.app._t("tray_restore")
        exit_text = self.app._t("tray_exit")
        restore_buf = ctypes.create_unicode_buffer(restore_text)
        exit_buf = ctypes.create_unicode_buffer(exit_text)
        item = _TrayMenuItem()
        item.cbSize = ctypes.sizeof(_TrayMenuItem)
        item.fMask = self.MIIM_ID | self.MIIM_STRING
        item.wID = self.ID_RESTORE
        item.dwTypeData = ctypes.cast(restore_buf, wintypes.LPWSTR)
        item.cch = len(restore_text)
        self.user32.InsertMenuItemW(menu, 0, True, ctypes.byref(item))
        item2 = _TrayMenuItem()
        item2.cbSize = ctypes.sizeof(_TrayMenuItem)
        item2.fMask = self.MIIM_ID | self.MIIM_STRING
        item2.wID = self.ID_EXIT
        item2.dwTypeData = ctypes.cast(exit_buf, wintypes.LPWSTR)
        item2.cch = len(exit_text)
        self.user32.InsertMenuItemW(menu, 1, True, ctypes.byref(item2))
        point = wintypes.POINT()
        self.user32.GetCursorPos(ctypes.byref(point))
        self.user32.SetForegroundWindow(self.hwnd)
        cmd = self.user32.TrackPopupMenu(
            menu,
            self.TPM_LEFTALIGN | self.TPM_BOTTOMALIGN | self.TPM_RETURNCMD,
            point.x,
            point.y,
            0,
            self.hwnd,
            None,
        )
        self.user32.DestroyMenu(menu)
        if cmd == self.ID_RESTORE:
            self.app.enqueue_tray_action("restore")
        elif cmd == self.ID_EXIT:
            self.app.enqueue_tray_action("exit")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == self.restore_message:
            self.app.enqueue_tray_action("restore")
            return 0
        if msg == self.WM_TRAYICON:
            if lparam == self.WM_LBUTTONUP:
                self.app.enqueue_tray_action("restore")
                return 0
            if lparam == self.WM_RBUTTONUP:
                self._show_menu()
                return 0
        if msg == self.WM_DESTROY:
            self.user32.PostQuitMessage(0)
            return 0
        return self.user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _restore_existing_app_window() -> bool:
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        msg = user32.RegisterWindowMessageW(_WindowsTrayIcon.RESTORE_MESSAGE_NAME)
        if not msg:
            return False
        return bool(user32.PostMessageW(_WindowsTrayIcon.HWND_BROADCAST, msg, 0, 0))
    except Exception:
        return False


def _normalize_completion_power_action(value: object) -> str:
    action = str(value or "").strip()
    return action if action in COMPLETION_POWER_ACTION_VALUES else DEFAULT_COMPLETION_POWER_ACTION


def _normalize_session_name_mode(value: object) -> str:
    mode = str(value or "").strip()
    return mode if mode in SESSION_NAME_MODE_VALUES else DEFAULT_SESSION_NAME_MODE


def _normalize_run_mode(value: object) -> str:
    mode = str(value or "").strip()
    return mode if mode in RUN_MODE_VALUES else DEFAULT_RUN_MODE


def _normalize_confirm_policy(value: object) -> str:
    policy = str(value or "").strip()
    return policy if policy in CONFIRM_POLICY_VALUES else DEFAULT_CONFIRM_POLICY


def _normalize_project_scope(value: object) -> str:
    scope = str(value or "").strip()
    return scope if scope in PROJECT_SCOPE_VALUES else DEFAULT_PROJECT_SCOPE


def _normalize_outside_scope_conflict(value: object) -> str:
    mode = str(value or "").strip()
    return mode if mode in OUTSIDE_SCOPE_CONFLICT_VALUES else DEFAULT_OUTSIDE_SCOPE_CONFLICT


def _normalize_network_access(value: object) -> str:
    access = str(value or "").strip()
    return access if access in NETWORK_ACCESS_VALUES else DEFAULT_NETWORK_ACCESS


def _normalize_effort(value: object) -> str:
    effort = str(value or "").strip()
    return effort if effort in EFFORT_VALUES else "medium"


def _base_language(value: object) -> str:
    lang = str(value or "").strip()
    return lang if lang in UI_TEXT else "en"


def _is_chinese_language(value: object) -> bool:
    return str(value or "").strip() in {"zh", "zh-TW"}


def _is_traditional_language(value: object) -> bool:
    return str(value or "").strip() == "zh-TW"


@dataclass
class RunnerState:
    running: bool = False
    paused: bool = False
    stopping: bool = False
    needs_user: bool = False
    last_status: str = ""
    thread: threading.Thread | None = None
    stop_event: threading.Event | None = None
    pause_event: threading.Event | None = None
    lock_handle: object | None = None


def _hidden_creationflags() -> int:
    try:
        if os.name == "nt":
            return subprocess.CREATE_NO_WINDOW
    except Exception:
        return 0
    return 0


def _default_settings_path() -> Path:
    # Backward-compatible alias; Tk code historically imported this local name.
    from longrunner.paths import default_settings_path

    return default_settings_path()


def _settings_backup_path(settings_path: Path) -> Path:
    return settings_path.with_suffix(settings_path.suffix + ".bak")


def _pid_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    try:
        proc = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH", "/FI", f"PID eq {pid}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_hidden_creationflags(),
        )
    except Exception:
        return False
    out = proc.stdout or ""
    return str(pid) in out and "INFO:" not in out


def _read_lock_pid(lock_path: Path) -> int | None:
    try:
        if not lock_path.exists():
            return None
        data = json.loads(lock_path.read_text(encoding="utf-8"))
        if data.get("status") != "running":
            return None
        pid = int(data.get("pid") or 0)
    except Exception:
        return None
    return pid if _pid_is_running(pid) else None


def _write_run_lock(lock_path: Path, project: Path, status: str) -> None:
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "pid": os.getpid(),
            "project": str(project.resolve()),
            "status": status,
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        lock_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        _append_app_log(f"WARN: write run lock failed: path={lock_path} project={project} status={status} err={type(exc).__name__}: {exc}")


def _append_gui_log(log_path: Path, msg: str, *, include_traceback: bool = False) -> None:
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with log_path.open("a", encoding="utf-8") as handle:
            detail = msg.replace("\r", "\\r").replace("\n", "\\n")
            if include_traceback:
                detail_tb = traceback.format_exc().strip()
                if detail_tb and detail_tb != "NoneType: None":
                    detail += " | tb=" + detail_tb.replace("\r", "\\r").replace("\n", "\\n")
            handle.write(f"[{stamp}] GUI: {detail}\n")
    except Exception:
        return


_APP_LOG_THROTTLE: dict[str, float] = {}


def _append_app_log(
    msg: str,
    *,
    key: str | None = None,
    min_interval_seconds: float = 10.0,
    include_traceback: bool = False,
) -> None:
    """Best-effort logging for GUI-side warnings when per-project log_path is unavailable.

    Throttles by `key` to avoid log spam from high-frequency UI callbacks.
    """
    try:
        now = time.monotonic()
        if key:
            last = _APP_LOG_THROTTLE.get(key, 0.0)
            if now - last < float(min_interval_seconds):
                return
            _APP_LOG_THROTTLE[key] = now

        settings_path = _default_settings_path()
        log_path = settings_path.with_name("gui.log")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        detail = msg.replace("\r", "\\r").replace("\n", "\\n")
        if include_traceback:
            detail_tb = traceback.format_exc().strip()
            if detail_tb and detail_tb != "NoneType: None":
                detail += " | tb=" + detail_tb.replace("\r", "\\r").replace("\n", "\\n")
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] {detail}\n")
    except Exception:
        return


def _format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}小时{minutes}分{secs}秒"
    if minutes:
        return f"{minutes}分{secs}秒"
    return f"{secs}秒"


def _lock_payload(project: Path, status: str) -> bytes:
    payload = {
        "pid": os.getpid(),
        "project": str(project.resolve()),
        "status": status,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def _acquire_run_lock(lock_path: Path, project: Path) -> tuple[object | None, int | None]:
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        handle = lock_path.open("a+b")
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            pid = _read_lock_pid(lock_path) or -1
            handle.close()
            return None, pid
        handle.seek(0)
        handle.truncate()
        handle.write(_lock_payload(project, "running"))
        handle.flush()
        return handle, None
    except Exception:
        return None, -1


def _release_run_lock(handle: object | None, lock_path: Path, project: Path) -> None:
    if handle is None:
        return
    try:
        handle.seek(0)
        handle.truncate()
        handle.write(_lock_payload(project, "stopped"))
        handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    except Exception as exc:
        _append_app_log(f"WARN: release run lock failed: path={lock_path} project={project} err={type(exc).__name__}: {exc}")
    try:
        handle.close()
    except Exception as exc:
        _append_app_log(f"WARN: run lock handle close failed: path={lock_path} err={type(exc).__name__}: {exc}")


def _acquire_app_lock(settings_path: Path) -> object | None:
    lock_path = settings_path.parent / "app.lock"
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        handle = lock_path.open("a+b")
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            handle.close()
            return None
        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()).encode("ascii", errors="ignore") or b"0")
        handle.flush()
        return handle
    except Exception:
        return None


def _read_app_lock_pid(settings_path: Path) -> int | None:
    lock_path = settings_path.parent / "app.lock"
    try:
        text = lock_path.read_text(encoding="ascii", errors="ignore").strip()
        pid = int(text) if text else 0
        return pid if pid > 0 else None
    except Exception:
        return None


def _restore_request_path(settings_path: Path) -> Path:
    return settings_path.parent / "restore.request"


def _write_restore_request(settings_path: Path) -> None:
    try:
        path = _restore_request_path(settings_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(time.time()), encoding="utf-8")
    except Exception as exc:
        _append_app_log(f"WARN: write restore request failed: path={settings_path} err={type(exc).__name__}: {exc}")


def _format_project_time_session_name(project_root: str) -> str:
    try:
        base = Path(project_root).name.strip() or "Project"
    except Exception:
        base = "Project"
    ts = time.strftime("%Y %m-%d-%H:%M")
    return f"{base} {ts}"


def _checked_label(text: str, enabled: bool) -> str:
    return f"{'[x]' if enabled else '[ ]'} {text}"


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


def _file_signature(path: Path) -> str:
    try:
        stat = path.stat()
        return f"{path}|{stat.st_mtime_ns}|{stat.st_size}"
    except Exception:
        return f"{path}|missing"


def _read_tail_text_from_path(path: Path, max_bytes: int) -> str:
    try:
        size = path.stat().st_size
        with path.open("rb") as handle:
            handle.seek(max(0, size - max_bytes))
            return handle.read(max_bytes).decode("utf-8", errors="replace")
    except Exception:
        _append_app_log(
            f"WARN: read tail text failed: path={path}",
            key="read_tail_text_from_path_failed",
            min_interval_seconds=60.0,
        )
        return ""


def _conversation_event_title(lang: str, event: str) -> str:
    text = UI_TEXT.get(lang, UI_TEXT["en"])
    fallback = UI_TEXT["en"]
    return {
        "prompt": text.get("event_prompt") or fallback.get("event_prompt") or "Prompt",
        "assistant": text.get("event_assistant") or fallback.get("event_assistant") or "Assistant",
        "status": text.get("event_status") or fallback.get("event_status") or "Status",
    }.get(event, event or text.get("event_generic") or fallback.get("event_generic") or "Event")


def _parse_conversation_events_from_tail(path: Path) -> tuple[str, list[dict]]:
    signature = _file_signature(path)
    if "|missing" in signature:
        return signature, []
    raw = _read_tail_text_from_path(path, CONVERSATION_EVENT_TAIL_BYTES)
    if not raw:
        return signature, []
    event_lines: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("<!-- LONGRUNNER_EVENT ") or line.startswith("{"):
            event_lines.append(line)
    events: list[dict] = []
    dropped = 0
    for line in event_lines[-CONVERSATION_RENDER_MAX_EVENTS:]:
        try:
            if line.startswith("<!-- LONGRUNNER_EVENT ") and line.endswith(" -->"):
                line = line[len("<!-- LONGRUNNER_EVENT "):-len(" -->")]
            item = json.loads(line)
        except Exception:
            dropped += 1
            continue
        if isinstance(item, dict):
            events.append(item)
        else:
            dropped += 1
    if dropped:
        _append_app_log(
            f"WARN: parse conversation events dropped={dropped} kept={len(events)} path={path}",
            key="parse_conversation_events_from_tail_dropped",
            min_interval_seconds=60.0,
        )
    return signature, events


def _parse_conversation_event_lines(raw: str) -> list[dict]:
    event_lines: list[str] = []
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("<!-- LONGRUNNER_EVENT ") or line.startswith("{"):
            event_lines.append(line)
    events: list[dict] = []
    dropped = 0
    for line in event_lines:
        try:
            if line.startswith("<!-- LONGRUNNER_EVENT ") and line.endswith(" -->"):
                line = line[len("<!-- LONGRUNNER_EVENT "):-len(" -->")]
            item = json.loads(line)
        except Exception:
            dropped += 1
            continue
        if isinstance(item, dict):
            events.append(item)
        else:
            dropped += 1
    if dropped:
        _append_app_log(
            f"WARN: parse conversation event lines dropped={dropped} kept={len(events)}",
            key="parse_conversation_event_lines_dropped",
            min_interval_seconds=60.0,
        )
    return events


def _read_conversation_events_incremental(path: Path, state: dict[str, object]) -> tuple[str, list[dict], dict[str, object]]:
    signature = _file_signature(path)
    if "|missing" in signature:
        return signature, [], {"path": str(path), "offset": 0, "events": [], "partial": ""}
    try:
        stat = path.stat()
        size = int(stat.st_size)
    except Exception:
        _append_app_log(
            f"WARN: conversation stat failed: path={path}",
            key="conversation_incremental_stat_failed",
            min_interval_seconds=60.0,
        )
        return signature, [], {"path": str(path), "offset": 0, "events": [], "partial": ""}

    previous_path = str(state.get("path") or "")
    previous_offset = int(state.get("offset") or 0)
    previous_events = list(state.get("events") or [])
    previous_partial = str(state.get("partial") or "")
    reset = previous_path != str(path) or previous_offset <= 0 or size < previous_offset
    read_from = previous_offset
    max_bytes = CONVERSATION_INCREMENTAL_MAX_READ_BYTES
    if reset or (size - previous_offset) > max_bytes:
        read_from = max(0, size - CONVERSATION_EVENT_TAIL_BYTES)
        previous_events = []
        previous_partial = ""
    try:
        with path.open("rb") as handle:
            handle.seek(read_from)
            raw_bytes = handle.read(max_bytes)
    except Exception:
        _append_app_log(
            f"WARN: conversation incremental read failed: path={path} offset={read_from} maxBytes={max_bytes}",
            key="conversation_incremental_read_failed",
            min_interval_seconds=60.0,
        )
        return signature, previous_events[-CONVERSATION_RENDER_MAX_EVENTS:], dict(state)

    raw = raw_bytes.decode("utf-8", errors="replace")
    combined = previous_partial + raw
    if combined and not combined.endswith(("\n", "\r")):
        lines = combined.splitlines()
        parse_text = "\n".join(lines[:-1])
        partial = lines[-1] if lines else combined
    else:
        parse_text = combined
        partial = ""
    new_events = _parse_conversation_event_lines(parse_text)
    if not new_events and parse_text.strip():
        _append_app_log(
            f"WARN: conversation incremental parsed 0 events from non-empty text: path={path} bytes={len(raw_bytes)}",
            key="conversation_incremental_zero_events",
            min_interval_seconds=60.0,
        )
    events = (previous_events + new_events)[-CONVERSATION_RENDER_MAX_EVENTS:]
    next_state = {"path": str(path), "offset": size, "events": events, "partial": partial[-4096:]}
    return signature, events, next_state


def _normalize_context_usage_text_static(text: str) -> str:
    text = (text or "").strip()
    if ":" in text:
        return text.split(":", 1)[1].strip()
    return text


def _render_conversation_events_background(
    events: list[dict],
    *,
    lang: str,
    current_conversation: str,
    conversation_n_label: str,
    current_step_label: str,
    context_usage_label: str,
    recycled_titles: set[str],
) -> tuple[dict[str, str], dict[str, str], str]:
    blocks_by_key: dict[str, list[str]] = {}
    title_by_key: dict[str, str] = {"main": current_conversation}
    context_by_key: dict[str, str] = {}
    active_key = "main"
    tail_blocks: list[str] = []
    for item in events:
        ts = str(item.get("ts") or "")
        event = str(item.get("event") or "")
        marker = str(item.get("marker") or "").strip()
        if event == "context":
            text = str(item.get("text") or "").strip()
            key = str(item.get("thread_id") or "").strip() or active_key
            if not text:
                try:
                    tokens = int(item.get("context_tokens") or -1)
                    window = int(item.get("context_window") or -1)
                    if tokens >= 0 and window > 0:
                        pct = round((tokens / window) * 100, 2)
                        text = f"{pct}% ({tokens}/{window})"
                except Exception:
                    text = ""
            usage_text = _normalize_context_usage_text_static(text)
            if usage_text:
                context_by_key[key] = usage_text
            continue
        if event == "thread":
            thread_id = str(item.get("thread_id") or "").strip()
            title = str(item.get("title") or item.get("text") or "").strip()
            active_key = thread_id or title or f"thread-{len(title_by_key) + 1}"
            title_by_key[active_key] = title or active_key
            block = f"[{ts}] {item.get('text') or title_by_key[active_key]}"
            blocks_by_key.setdefault(active_key, []).append(block)
            tail_blocks.append(block)
            continue
        key = str(item.get("thread_id") or "").strip() or active_key
        title_by_key.setdefault(key, current_conversation if key == "main" else conversation_n_label.format(n=str(len(title_by_key))))
        event_title = _conversation_event_title(lang, event)
        suffix = f" [{marker}]" if marker else ""
        step = str(item.get("step") or "").strip()
        header = f"[{ts}] {event_title}{suffix}"
        if step and event != "status":
            header += f" | {current_step_label}: {step}"
        text = str(item.get("text") or "").strip()
        if event == "prompt" and step:
            text = "LongRunner 已发出继续指令。"
        block = f"{header}\n{text}" if text else header
        blocks_by_key.setdefault(key, []).append(block)
        tail_blocks.append(block)
    rendered: dict[str, str] = {}
    context_usage_by_tab: dict[str, str] = {}
    non_empty_keys = [key for key, blocks in blocks_by_key.items() if blocks]
    if "main" in blocks_by_key and len(non_empty_keys) == 1:
        title_by_key[non_empty_keys[0]] = current_conversation
    for key, blocks in blocks_by_key.items():
        title = title_by_key.get(key, key)
        if title[:24] in recycled_titles or title in recycled_titles:
            continue
        usage = context_by_key.get(key, "")
        if usage:
            context_usage_by_tab[title[:24]] = usage
            blocks = [context_usage_label.format(value=usage)] + blocks
        rendered[title] = "\n\n".join(blocks).strip()[-CONVERSATION_RENDER_LIMIT_CHARS:]
    tail = "\n\n".join(tail_blocks).strip()[-CONVERSATION_RENDER_LIMIT_CHARS:]
    return rendered, context_usage_by_tab, tail


def _text_append_delta(previous: str, current: str) -> str:
    if not current or current == previous:
        return ""
    if not previous:
        return current
    if current.startswith(previous):
        return current[len(previous):]
    max_overlap = min(len(previous), len(current))
    for size in range(max_overlap, 0, -1):
        if previous[-size:] == current[:size]:
            return current[size:]
    return ""


@dataclass
class PerfMetric:
    count: int = 0
    total_ms: float = 0.0
    max_ms: float = 0.0
    over_budget: int = 0
    last_ms: float = 0.0

    def add(self, elapsed_ms: float, budget_ms: float = UI_TASK_BUDGET_MS) -> None:
        self.count += 1
        self.total_ms += elapsed_ms
        self.max_ms = max(self.max_ms, elapsed_ms)
        self.last_ms = elapsed_ms
        if elapsed_ms > budget_ms:
            self.over_budget += 1

    def summary(self) -> dict[str, object]:
        average = self.total_ms / self.count if self.count else 0.0
        return {
            "count": self.count,
            "avg_ms": round(average, 2),
            "max_ms": round(self.max_ms, 2),
            "last_ms": round(self.last_ms, 2),
            "over_budget": self.over_budget,
        }


class ProjectPanel:
    def __init__(self, app: "LongRunnerApp", parent: ttk.Frame, initial: dict) -> None:
        self.app = app
        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self.frame, highlightthickness=0, borderwidth=0, background=UI_BG)
        self.v_scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.v_scroll.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=self.v_scroll.set)
        self.content = ttk.Frame(self.canvas, style="Panel.TFrame", padding=(18, 16))
        self._canvas_window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.state = RunnerState()

        self.project_var = tk.StringVar(value=str(initial.get("project_root") or Path.cwd()))
        self.plan_var = tk.StringVar(value=str(initial.get("plan_file") or "plan.md"))
        self.session_name_mode_var = tk.StringVar(value=_normalize_session_name_mode(initial.get("session_name_mode") or DEFAULT_SESSION_NAME_MODE))
        default_session_name = str(initial.get("session_name") or "").strip()
        if not default_session_name:
            if self.session_name_mode_var.get() == "project_time":
                default_session_name = _format_project_time_session_name(self.project_var.get())
            else:
                try:
                    default_session_name = Path(self.project_var.get()).name
                except Exception:
                    default_session_name = "Project"
        self.session_name_var = tk.StringVar(value=default_session_name)
        self.session_number_var = tk.IntVar(value=max(1, int(initial.get("session_number") or 1)))
        self.threshold_var = tk.IntVar(value=max(10, min(95, int(initial.get("threshold_pct") or DEFAULT_THRESHOLD_PCT))))
        self.log_var = tk.StringVar(value=str(initial.get("log_file") or ""))
        self.conversation_file_var = tk.StringVar(value=str(initial.get("conversation_file") or ""))
        self.preflight_summary_var = tk.BooleanVar(value=bool(initial.get("preflight_summary", True)))
        self.run_mode_var = tk.StringVar(value=_normalize_run_mode(initial.get("run_mode")))
        self.model_var = tk.StringVar(value=str(initial.get("model") or DEFAULT_MODEL).strip() or DEFAULT_MODEL)
        self.effort_var = tk.StringVar(value=_normalize_effort(initial.get("effort")))
        self.confirm_policy_var = tk.StringVar(value=_normalize_confirm_policy(initial.get("confirm_policy") or DEFAULT_CONFIRM_POLICY))
        self.project_scope_var = tk.StringVar(value=_normalize_project_scope(initial.get("project_scope")))
        self.outside_scope_conflict_var = tk.StringVar(value=_normalize_outside_scope_conflict(initial.get("outside_scope_conflict") or DEFAULT_OUTSIDE_SCOPE_CONFLICT))
        self.network_access_var = tk.StringVar(value=_normalize_network_access(initial.get("network_access") or DEFAULT_NETWORK_ACCESS))
        self.simple_mode_var = tk.BooleanVar(value=bool(initial.get("simple_mode", DEFAULT_SIMPLE_MODE)))
        self.notify_on_plan_done_var = tk.BooleanVar(value=bool(initial.get("notify_on_plan_done", DEFAULT_NOTIFY_ON_PLAN_DONE)))
        self.notify_on_needs_user_var = tk.BooleanVar(value=bool(initial.get("notify_on_needs_user", DEFAULT_NOTIFY_ON_NEEDS_USER)))
        self.auto_git_backup_on_done_var = tk.BooleanVar(value=bool(initial.get("auto_git_backup_on_done", DEFAULT_AUTO_GIT_BACKUP_ON_DONE)))
        self.fast_mode_var = tk.BooleanVar(value=bool(initial.get("fast_mode", DEFAULT_FAST_MODE)))
        self.plan_inline_default = str(initial.get("plan_inline") or "").replace("\r\n", "\n")
        self.context_usage_value_var = tk.StringVar(value="-")
        self.context_usage_var = tk.StringVar(value="")
        self.estimated_time_var = tk.StringVar(value="")
        self.conversation_path_var = tk.StringVar(value="")
        self.plan_progress_var = tk.StringVar(value="")
        self.context_usage_by_tab: dict[str, str] = {}
        recycled_titles = initial.get("conversation_recycled_titles")
        self.conversation_recycled_titles: set[str] = set(recycled_titles if isinstance(recycled_titles, list) else [])
        self._last_conversation_signature = ""
        self._conversation_events_cache_signature = ""
        self._conversation_events_cache: list[dict] = []
        self._conversation_render_cache_signature = ""
        self._conversation_render_cache: dict[str, str] = {}
        self._conversation_file_text_cache_signature = ""
        self._conversation_file_text_cache = ""
        self._conversation_widget_signatures: dict[str, str] = {}
        self._conversation_widget_text_cache: dict[str, str] = {}
        self._conversation_reader_state: dict[str, object] = {}
        self._conversation_reader_lock = threading.Lock()
        self._last_plan_progress_signature = ""
        self._last_plan_progress_at = 0.0
        self._plan_progress_refresh_pending = False
        self._conversation_refresh_pending = False
        self._conversation_refresh_requested = False
        self._lazy_dirty = True
        self._last_visible_refresh_at = 0.0
        self._advanced_widgets: list[tk.Widget] = []

        self.content.bind("<Configure>", self._update_scrollregion)
        self.canvas.bind("<Configure>", self._sync_canvas_width)
        self._build_ui()
        self._bind_scrollable_page()
        self._refresh_status()

    def title(self) -> str:
        name = self.session_name_var.get().strip() or "Project"
        root = self.project_var.get().strip()
        tail = Path(root).name if root else ""
        if tail and tail != name:
            return f"{name} ({tail})"
        return name

    def as_settings(self) -> dict:
        return {
            "project_root": self.project_var.get().strip(),
            "plan_file": self.plan_var.get().strip() or "plan.md",
            "session_name_mode": _normalize_session_name_mode(self.session_name_mode_var.get()),
            "session_name": self.session_name_var.get().strip(),
            "session_number": int(self.session_number_var.get() or 1),
            "threshold_pct": int(self.threshold_var.get() or DEFAULT_THRESHOLD_PCT),
            "log_file": self.log_var.get().strip(),
            "conversation_file": self.conversation_file_var.get().strip(),
            "preflight_summary": bool(self.preflight_summary_var.get()),
            "run_mode": _normalize_run_mode(self.run_mode_var.get()),
            "model": self.model_var.get().strip(),
            "effort": _normalize_effort(self.effort_var.get()),
            "confirm_policy": _normalize_confirm_policy(self.confirm_policy_var.get()),
            "project_scope": _normalize_project_scope(self.project_scope_var.get()),
            "outside_scope_conflict": _normalize_outside_scope_conflict(self.outside_scope_conflict_var.get()),
            "network_access": _normalize_network_access(self.network_access_var.get()),
            "simple_mode": bool(self.simple_mode_var.get()),
            "notify_on_plan_done": bool(self.notify_on_plan_done_var.get()),
            "notify_on_needs_user": bool(self.notify_on_needs_user_var.get()),
            "auto_git_backup_on_done": bool(self.auto_git_backup_on_done_var.get()),
            "fast_mode": bool(self.fast_mode_var.get()),
            "conversation_recycled_titles": sorted(self.conversation_recycled_titles),
            "plan_inline": self.plan_inline_text.get("1.0", "end").strip().replace("\r\n", "\n"),
        }

    def _t(self, key: str, **kwargs: str) -> str:
        return self.app._t(key, **kwargs)

    def _lang(self) -> str:
        lang = self.app.language_var.get().strip() or "en"
        return _base_language(lang)

    def _run_mode_label(self, mode: str) -> str:
        labels = RUN_MODE_LABELS[_normalize_run_mode(mode)]
        return labels.get(self._lang()) or labels.get("en") or mode

    def _refresh_run_mode_combo(self) -> None:
        labels = [self._run_mode_label(mode) for mode in RUN_MODE_VALUES]
        self.run_mode_combo.configure(values=labels)
        self.run_mode_combo.set(self._run_mode_label(self.run_mode_var.get()))

    def _on_run_mode_selected(self) -> None:
        selected = self.run_mode_combo.get().strip()
        for mode in RUN_MODE_VALUES:
            if selected == self._run_mode_label(mode):
                self.run_mode_var.set(mode)
                break
        self.app.mark_settings_dirty()

    def _confirm_policy_label(self, policy: str) -> str:
        labels = CONFIRM_POLICY_LABELS[_normalize_confirm_policy(policy)]
        return labels.get(self._lang()) or labels.get("en") or policy

    def _refresh_confirm_policy_combo(self) -> None:
        labels = [self._confirm_policy_label(policy) for policy in CONFIRM_POLICY_VALUES]
        self.confirm_policy_combo.configure(values=labels)
        self.confirm_policy_combo.set(self._confirm_policy_label(self.confirm_policy_var.get()))

    def _on_confirm_policy_selected(self) -> None:
        selected = self.confirm_policy_combo.get().strip()
        for policy in CONFIRM_POLICY_VALUES:
            if selected == self._confirm_policy_label(policy):
                self.confirm_policy_var.set(policy)
                break
        self.app.mark_settings_dirty()

    def _project_scope_label(self, scope: str) -> str:
        labels = PROJECT_SCOPE_LABELS[_normalize_project_scope(scope)]
        return labels.get(self._lang()) or labels.get("en") or scope

    def _refresh_project_scope_combo(self) -> None:
        labels = [self._project_scope_label(scope) for scope in PROJECT_SCOPE_VALUES]
        self.project_scope_combo.configure(values=labels)
        self.project_scope_combo.set(self._project_scope_label(self.project_scope_var.get()))

    def _on_project_scope_selected(self) -> None:
        selected = self.project_scope_combo.get().strip()
        for scope in PROJECT_SCOPE_VALUES:
            if selected == self._project_scope_label(scope):
                self.project_scope_var.set(scope)
                break
        self.app.mark_settings_dirty()

    def _session_name_mode_label(self, mode: str) -> str:
        labels = SESSION_NAME_MODE_LABELS[_normalize_session_name_mode(mode)]
        return labels.get(self._lang()) or labels.get("en") or mode

    def _refresh_session_name_mode_combo(self) -> None:
        labels = [self._session_name_mode_label(mode) for mode in SESSION_NAME_MODE_VALUES]
        self.session_name_mode_combo.configure(values=labels)
        self.session_name_mode_combo.set(self._session_name_mode_label(self.session_name_mode_var.get()))

    def _on_session_name_mode_selected(self) -> None:
        selected = self.session_name_mode_combo.get().strip()
        for mode in SESSION_NAME_MODE_VALUES:
            if selected == self._session_name_mode_label(mode):
                self.session_name_mode_var.set(mode)
                break
        if self.session_name_mode_var.get() == "project_time":
            self.session_name_var.set(_format_project_time_session_name(self.project_var.get()))
        self.app.mark_settings_dirty()

    def _outside_scope_conflict_label(self, mode: str) -> str:
        labels = OUTSIDE_SCOPE_CONFLICT_LABELS[_normalize_outside_scope_conflict(mode)]
        return labels.get(self._lang()) or labels.get("en") or mode

    def _refresh_outside_scope_conflict_combo(self) -> None:
        labels = [self._outside_scope_conflict_label(mode) for mode in OUTSIDE_SCOPE_CONFLICT_VALUES]
        self.outside_scope_conflict_combo.configure(values=labels)
        self.outside_scope_conflict_combo.set(self._outside_scope_conflict_label(self.outside_scope_conflict_var.get()))

    def _on_outside_scope_conflict_selected(self) -> None:
        selected = self.outside_scope_conflict_combo.get().strip()
        for mode in OUTSIDE_SCOPE_CONFLICT_VALUES:
            if selected == self._outside_scope_conflict_label(mode):
                self.outside_scope_conflict_var.set(mode)
                break
        self.app.mark_settings_dirty()

    def _network_access_label(self, access: str) -> str:
        labels = NETWORK_ACCESS_LABELS[_normalize_network_access(access)]
        return labels.get(self._lang()) or labels.get("en") or access

    def _refresh_network_access_combo(self) -> None:
        labels = [self._network_access_label(access) for access in NETWORK_ACCESS_VALUES]
        self.network_access_combo.configure(values=labels)
        self.network_access_combo.set(self._network_access_label(self.network_access_var.get()))

    def _on_network_access_selected(self) -> None:
        selected = self.network_access_combo.get().strip()
        for access in NETWORK_ACCESS_VALUES:
            if selected == self._network_access_label(access):
                self.network_access_var.set(access)
                break
        self.app.mark_settings_dirty()

    def _toggle_simple_mode(self) -> None:
        self._apply_simple_mode()
        self._refresh_checkbutton_labels()
        self.app.mark_settings_dirty()

    def _toggle_fast_mode(self) -> None:
        self._refresh_checkbutton_labels()
        self.app.mark_settings_dirty()

    def _on_checkbutton_changed(self) -> None:
        self._refresh_checkbutton_labels()
        self.app.mark_settings_dirty()

    def _apply_simple_mode(self) -> None:
        simple = bool(self.simple_mode_var.get())
        for widget in self._advanced_widgets:
            try:
                if simple:
                    widget.grid_remove()
                else:
                    widget.grid()
            except Exception as exc:
                _append_app_log(
                    f"WARN: simple mode grid toggle failed: {type(exc).__name__}: {exc}",
                    key="simple_mode_grid",
                    min_interval_seconds=30.0,
                )
        try:
            self._update_scrollregion()
        except Exception as exc:
            _append_app_log(
                f"WARN: apply simple mode scrollregion failed: {type(exc).__name__}: {exc}",
                key="simple_mode_scrollregion",
                min_interval_seconds=30.0,
            )

    def _effort_label(self, effort: str) -> str:
        labels = EFFORT_LABELS[_normalize_effort(effort)]
        return labels.get(self._lang()) or labels.get("en") or effort

    def _refresh_effort_combo(self) -> None:
        labels = [self._effort_label(effort) for effort in EFFORT_VALUES]
        self.effort_combo.configure(values=labels)
        self.effort_combo.set(self._effort_label(self.effort_var.get()))

    def _on_effort_selected(self) -> None:
        selected = self.effort_combo.get().strip()
        for effort in EFFORT_VALUES:
            if selected == self._effort_label(effort):
                self.effort_var.set(effort)
                break
        self._on_estimate_input_changed()

    def _on_estimate_input_changed(self) -> None:
        self._refresh_estimated_time()
        self.app.mark_settings_dirty()

    def _refresh_estimated_time(self) -> None:
        try:
            raw_plan = self.plan_inline_text.get("1.0", "end-1c")
        except Exception:
            raw_plan = self.plan_inline_default
        normalized = self._normalize_plan_text(raw_plan) if raw_plan.strip() else ""
        if not normalized.strip():
            value = self._t("estimate_unknown")
        else:
            step_count = len([line for line in normalized.splitlines() if line.strip().startswith("- [ ]")])
            step_count = max(1, min(24, step_count or 1))
            char_count = len(normalized)
            effort_factor = {
                "low": 0.75,
                "medium": 1.0,
                "high": 1.45,
                "xhigh": 2.0,
            }.get(_normalize_effort(self.effort_var.get()), 1.0)
            model_text = self.model_var.get().strip().lower()
            model_factor = 1.0
            if "mini" in model_text:
                model_factor = 0.65
            elif "5.5" in model_text:
                model_factor = 1.25
            elif "5.4" in model_text:
                model_factor = 1.1
            base_minutes = (step_count * 8.0 + char_count / 2500.0) * effort_factor * model_factor
            low = max(1, int(base_minutes * 0.7))
            high = max(low + 1, int(base_minutes * 1.5) + 1)
            value = self._format_duration_range(low, high)
        self.estimated_time_var.set(self._t("estimated_time", value=value))

    def _refresh_checkbutton_labels(self) -> None:
        self.preflight_summary_chk.configure(text=_checked_label(self._t("preflight_summary"), bool(self.preflight_summary_var.get())))
        self.notify_on_plan_done_chk.configure(text=_checked_label(self._t("notify_on_plan_done"), bool(self.notify_on_plan_done_var.get())))
        self.notify_on_needs_user_chk.configure(text=_checked_label(self._t("notify_on_needs_user"), bool(self.notify_on_needs_user_var.get())))
        self.auto_git_backup_on_done_chk.configure(text=_checked_label(self._t("auto_git_backup_on_done"), bool(self.auto_git_backup_on_done_var.get())))
        self.simple_mode_chk.configure(text=_checked_label(self._t("simple_mode"), bool(self.simple_mode_var.get())))
        self.fast_mode_chk.configure(text=_checked_label(self._t("fast_mode"), bool(self.fast_mode_var.get())))

    def _refresh_plan_progress(self) -> None:
        if self._plan_progress_refresh_pending:
            return
        try:
            plan_path = self._resolve_plan_path()
        except Exception:
            plan_path = None
        inline_text = ""
        try:
            raw_plan = self.plan_inline_text.get("1.0", "end-1c")
            inline_text = self._normalize_plan_text(raw_plan) if raw_plan.strip() else ""
        except Exception:
            inline_text = ""
        self._plan_progress_refresh_pending = True

        def worker() -> None:
            start = time.perf_counter()
            text = ""
            signature = ""
            if plan_path is not None:
                try:
                    signature = _file_signature(plan_path)
                    if "|missing" not in signature:
                        text = _read_tail_text_from_path(plan_path, 60000)
                except Exception:
                    text = ""
            if not text:
                text = inline_text
                signature = f"inline|{len(inline_text)}|{hash(inline_text)}"
            value = self._t("plan_progress", value=_plan_progress_text(text))
            elapsed_ms = (time.perf_counter() - start) * 1000.0

            def apply() -> None:
                ui_start = time.perf_counter()
                self._plan_progress_refresh_pending = False
                if signature:
                    self._last_plan_progress_signature = signature
                    self._last_plan_progress_at = time.monotonic()
                self.plan_progress_var.set(value)
                self.app._perf_record("read.plan_progress", elapsed_ms)
                self.app._perf_record("ui.plan_progress_apply", (time.perf_counter() - ui_start) * 1000.0)

            try:
                self.app.root.after(0, apply)
            except Exception:
                self._plan_progress_refresh_pending = False
                self.app._append_app_log(
                    "plan_progress apply scheduling failed",
                    exc_info=True,
                    throttle_key="plan_progress_apply_after",
                    throttle_seconds=10.0,
                )

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_plan_progress_sync(self) -> None:
        text = ""
        try:
            plan_path = self._resolve_plan_path()
            if plan_path.exists():
                stat = plan_path.stat()
                signature = f"{plan_path}|{stat.st_mtime_ns}|{stat.st_size}"
                now = time.monotonic()
                if signature == self._last_plan_progress_signature and (now - self._last_plan_progress_at) < (PLAN_PROGRESS_POLL_MS / 1000.0):
                    return
                self._last_plan_progress_signature = signature
                self._last_plan_progress_at = now
                text = self._read_tail_text(plan_path, 60000)
        except Exception:
            text = ""
        if not text:
            try:
                raw_plan = self.plan_inline_text.get("1.0", "end-1c")
                text = self._normalize_plan_text(raw_plan) if raw_plan.strip() else ""
            except Exception:
                text = ""
        self.plan_progress_var.set(self._t("plan_progress", value=_plan_progress_text(text)))

    def mark_mobile_snapshot_dirty(self) -> None:
        self._mobile_snapshot_dirty = True
        self._mobile_snapshot_cache_at = 0.0
        self._mobile_snapshot_file_cache.clear()

    def _schedule_mobile_snapshot_refresh(self) -> None:
        with self._mobile_snapshot_thread_lock:
            self._mobile_snapshot_refresh_requested = True
            if self._mobile_snapshot_refresh_pending:
                return
            self._mobile_snapshot_refresh_pending = True

        def worker() -> None:
            while True:
                with self._mobile_snapshot_thread_lock:
                    if not self._mobile_snapshot_refresh_requested:
                        self._mobile_snapshot_refresh_pending = False
                        return
                    self._mobile_snapshot_refresh_requested = False
                try:
                    self.root.after(0, self._refresh_mobile_snapshot_summary)
                except Exception:
                    with self._mobile_snapshot_thread_lock:
                        self._mobile_snapshot_refresh_pending = False
                    self._append_app_log(
                        "mobile_snapshot apply scheduling failed",
                        exc_info=True,
                        throttle_key="mobile_snapshot_apply_after",
                        throttle_seconds=10.0,
                    )
                    return
                # Coalesce bursty refresh requests from multiple UI events.
                threading.Event().wait(0.15)

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_mobile_snapshot_summary(self) -> None:
        start = time.perf_counter()
        now = time.monotonic()
        if self._mobile_snapshot_cache and not self._mobile_snapshot_dirty and (now - self._mobile_snapshot_cache_at) < MOBILE_SNAPSHOT_CACHE_SECONDS:
            return
        projects = list(self.panels)
        status_labels = {
            "idle": self._t("idle"),
            "running": self._t("status_running"),
            "paused": self._t("status_paused"),
            "stopping": self._t("status_stopping"),
        }
        snapshot_projects: list[dict] = []
        running_count = 0
        for index, panel in enumerate(projects):
            status = "idle"
            status_label = status_labels["idle"]
            if panel.state.stopping:
                status = "stopping"
                status_label = status_labels["stopping"]
            elif panel.state.paused:
                status = "paused"
                status_label = status_labels["paused"]
            elif panel.state.running:
                status = "running"
                status_label = status_labels["running"]
                running_count += 1
            elif panel.state.needs_user:
                status = "paused"
                status_label = "Need user"
            snapshot_projects.append(
                {
                    "index": index,
                    "title": panel.title(),
                    "project_root": panel.project_var.get().strip(),
                    "plan_file": panel.plan_var.get().strip() or "plan.md",
                    "running": bool(panel.state.running),
                    "paused": bool(panel.state.paused),
                    "stopping": bool(panel.state.stopping),
                    "needs_user": bool(panel.state.needs_user or panel.state.paused),
                    "status": status,
                    "status_label": status_label,
                    "context_usage": panel.context_usage_value_var.get().strip(),
                    "conversation_tail": "",
                    "has_detail": bool(panel._conversation_file_text_cache or panel._conversation_widget_text_cache),
                }
            )
        self._mobile_snapshot_cache = {"projects": snapshot_projects, "running_count": running_count}
        self._mobile_snapshot_cache_at = now
        self._mobile_snapshot_dirty = False
        self._perf_record("status.mobile_summary", (time.perf_counter() - start) * 1000.0)

    def _format_duration_range(self, low_minutes: int, high_minutes: int) -> str:
        def fmt(minutes: int) -> str:
            if minutes < 60:
                return f"{minutes}鍒嗛挓" if _is_chinese_language(self.app.language_var.get()) else f"{minutes} min"
            hours = minutes / 60.0
            if _is_chinese_language(self.app.language_var.get()):
                return f"{hours:.1f}灏忔椂"
            return f"{hours:.1f} h"
        return f"{fmt(low_minutes)} - {fmt(high_minutes)}"

    def _normalize_plan_text(self, text: str) -> str:
        """
        Users may paste a freeform plan/spec instead of a markdown checklist.
        Normalize it into a checklist so the runner can find `- [ ]` steps.
        """
        text = (text or "").replace("\r\n", "\n").strip()
        if not text:
            return ""
        lines = text.splitlines()
        has_checkbox = any(l.strip().startswith("- [") for l in lines)
        if has_checkbox:
            return text + ("\n" if not text.endswith("\n") else "")

        heading_steps: list[str] = []
        fallback_steps: list[str] = []
        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("### "):
                heading_steps.append(line[4:].strip())
                continue
            if re.match(r"^#{1,2}\s+", line):
                continue
            if re.match(r"^\d+(?:[\.\)]|-)\s+", line):
                fallback_steps.append(line)
                continue
            if re.match(r"^[A-Za-z]\)\s+", line):
                fallback_steps.append(line)
                continue
            if re.match(r"^[-*]\s+\d+(?:[\.\)]|-)\s+", line):
                fallback_steps.append(re.sub(r"^[-*]\s+", "", line).strip())
                continue
            if line.startswith("- ") and len(line) <= 80:
                fallback_steps.append(line[2:].strip())

        derived_steps = heading_steps + fallback_steps
        deduped_steps: list[str] = []
        for step in derived_steps:
            if step and step not in deduped_steps:
                deduped_steps.append(step)

        if not deduped_steps:
            deduped_steps = ["按方案完成本轮优化"]

        checklist = "\n".join(f"- [ ] {step}" for step in deduped_steps[:120])
        wrapped = checklist + "\n\n----\n" + text + ("\n" if not text.endswith("\n") else "")
        return wrapped

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 5}
        frm = self.content

        row = 0
        self.project_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.project_label.grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(frm, textvariable=self.project_var, width=70).grid(row=row, column=1, sticky="we", **pad)
        self.project_browse_btn = ttk.Button(frm, text="", command=self._pick_project)
        self.project_browse_btn.grid(row=row, column=2, sticky="e", **pad)

        row += 1
        self.plan_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.plan_label.grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(frm, textvariable=self.plan_var, width=70).grid(row=row, column=1, sticky="we", **pad)
        plan_btns = ttk.Frame(frm, style="Panel.TFrame")
        plan_btns.grid(row=row, column=2, sticky="e", **pad)
        self.plan_browse_btn = ttk.Button(plan_btns, text="", command=self._pick_plan)
        self.plan_browse_btn.pack(side="left")
        self.create_plan_btn = ttk.Button(plan_btns, text="", command=self._create_plan_template)
        self.create_plan_btn.pack(side="left", padx=8)

        row += 1
        plan_inline_row = row
        plan_inline_label_frame = ttk.Frame(frm, style="Panel.TFrame")
        plan_inline_label_frame.grid(row=plan_inline_row, column=0, sticky="nw", **pad)
        self.plan_inline_label = ttk.Label(plan_inline_label_frame, text="", style="Panel.TLabel")
        self.plan_inline_label.pack(anchor="w")
        self.view_plan_btn = ttk.Button(plan_inline_label_frame, text="", command=self._open_plan_viewer)
        self.view_plan_btn.pack(anchor="w", pady=(8, 0))
        self.plan_inline_text = scrolledtext.ScrolledText(frm, height=8, width=80, wrap="word")
        _configure_text_widget(self.plan_inline_text)
        self.plan_inline_text.grid(row=plan_inline_row, column=1, columnspan=2, sticky="nsew", **pad)
        if self.plan_inline_default:
            self.plan_inline_text.insert("1.0", self.plan_inline_default)
        self.plan_inline_text.bind("<KeyRelease>", lambda _event: (self._refresh_estimated_time(), self._refresh_plan_progress()))
        self.plan_inline_text.bind("<FocusOut>", lambda _event: self.app.mark_settings_dirty())
        self.plan_size_hint_lbl = ttk.Label(frm, text="", style="Muted.TLabel")
        self.plan_size_hint_lbl.grid(row=plan_inline_row + 1, column=1, columnspan=2, sticky="w", padx=10, pady=(0, 4))
        self.plan_progress_lbl = ttk.Label(frm, textvariable=self.plan_progress_var, style="Muted.TLabel")
        self.plan_progress_lbl.grid(row=plan_inline_row + 2, column=1, columnspan=2, sticky="w", padx=10, pady=(0, 4))
        row = plan_inline_row + 2

        row += 1
        self.session_name_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.session_name_label.grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(frm, textvariable=self.session_name_var, width=40).grid(row=row, column=1, sticky="w", **pad)
        session_num_box = ttk.Frame(frm, style="Panel.TFrame")
        session_num_box.grid(row=row, column=2, sticky="e", **pad)
        self.session_number_label = ttk.Label(session_num_box, text="")
        self.session_number_label.pack(side="left")
        ttk.Spinbox(session_num_box, from_=1, to=9999, textvariable=self.session_number_var, width=8).pack(side="left", padx=8)
        self.simple_mode_chk = ttk.Checkbutton(session_num_box, text="", variable=self.simple_mode_var, command=self._toggle_simple_mode)
        self.simple_mode_chk.pack(side="left", padx=(12, 0))
        self.fast_mode_chk = ttk.Checkbutton(session_num_box, text="", variable=self.fast_mode_var, command=self._toggle_fast_mode)
        self.fast_mode_chk.pack(side="left", padx=(12, 0))
        self._advanced_widgets.append(self.session_number_label)

        row += 1
        self.session_name_mode_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.session_name_mode_label.grid(row=row, column=0, sticky="w", **pad)
        self.session_name_mode_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.session_name_mode_combo.grid(row=row, column=1, sticky="w", **pad)
        self.session_name_mode_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_session_name_mode_selected())
        self._advanced_widgets.extend([self.session_name_mode_label, self.session_name_mode_combo])

        row += 1
        self.run_mode_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.run_mode_label.grid(row=row, column=0, sticky="w", **pad)
        self.run_mode_combo = ttk.Combobox(frm, state="readonly", width=30)
        self.run_mode_combo.grid(row=row, column=1, sticky="w", **pad)
        self.run_mode_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_run_mode_selected())
        self._advanced_widgets.extend([self.run_mode_label, self.run_mode_combo])

        row += 1
        self.model_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.model_label.grid(row=row, column=0, sticky="w", **pad)
        self.model_combo = ttk.Combobox(frm, textvariable=self.model_var, values=MODEL_VALUES, width=30)
        self.model_combo.grid(row=row, column=1, sticky="w", **pad)
        self.model_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_estimate_input_changed())
        self.model_combo.bind("<FocusOut>", lambda _event: self._on_estimate_input_changed())
        self.estimated_time_lbl = ttk.Label(frm, textvariable=self.estimated_time_var, style="Muted.TLabel")
        self.estimated_time_lbl.grid(row=row, column=2, sticky="e", **pad)

        row += 1
        self.effort_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.effort_label.grid(row=row, column=0, sticky="w", **pad)
        self.effort_combo = ttk.Combobox(frm, state="readonly", width=30)
        self.effort_combo.grid(row=row, column=1, sticky="w", **pad)
        self.effort_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_effort_selected())
        self._advanced_widgets.extend([self.effort_label, self.effort_combo])

        row += 1
        self.confirm_policy_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.confirm_policy_label.grid(row=row, column=0, sticky="w", **pad)
        self.confirm_policy_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.confirm_policy_combo.grid(row=row, column=1, sticky="w", **pad)
        self.confirm_policy_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_confirm_policy_selected())
        self._advanced_widgets.extend([self.confirm_policy_label, self.confirm_policy_combo])

        row += 1
        self.project_scope_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.project_scope_label.grid(row=row, column=0, sticky="w", **pad)
        self.project_scope_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.project_scope_combo.grid(row=row, column=1, sticky="w", **pad)
        self.project_scope_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_project_scope_selected())
        self._advanced_widgets.extend([self.project_scope_label, self.project_scope_combo])

        row += 1
        self.outside_scope_conflict_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.outside_scope_conflict_label.grid(row=row, column=0, sticky="w", **pad)
        self.outside_scope_conflict_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.outside_scope_conflict_combo.grid(row=row, column=1, sticky="w", **pad)
        self.outside_scope_conflict_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_outside_scope_conflict_selected())
        self._advanced_widgets.extend([self.outside_scope_conflict_label, self.outside_scope_conflict_combo])

        row += 1
        self.network_access_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.network_access_label.grid(row=row, column=0, sticky="w", **pad)
        self.network_access_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.network_access_combo.grid(row=row, column=1, sticky="w", **pad)
        self.network_access_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_network_access_selected())
        self._advanced_widgets.extend([self.network_access_label, self.network_access_combo])

        row += 1
        self.threshold_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.threshold_label.grid(row=row, column=0, sticky="w", **pad)
        self.threshold_spin = ttk.Spinbox(frm, from_=10, to=95, textvariable=self.threshold_var, width=10)
        self.threshold_spin.grid(row=row, column=1, sticky="w", **pad)
        self.context_usage_lbl = ttk.Label(frm, textvariable=self.context_usage_var, style="Muted.TLabel")
        self.context_usage_lbl.grid(row=row, column=1, sticky="e", **pad)

        self.preflight_summary_chk = ttk.Checkbutton(frm, text="", variable=self.preflight_summary_var, command=self._on_checkbutton_changed)
        self.preflight_summary_chk.grid(row=row, column=2, sticky="e", **pad)
        self._advanced_widgets.extend([self.threshold_label, self.threshold_spin, self.context_usage_lbl, self.preflight_summary_chk])

        row += 1
        self.notify_on_plan_done_chk = ttk.Checkbutton(frm, text="", variable=self.notify_on_plan_done_var, command=self._on_checkbutton_changed)
        self.notify_on_plan_done_chk.grid(row=row, column=1, sticky="w", **pad)
        self.notify_on_needs_user_chk = ttk.Checkbutton(frm, text="", variable=self.notify_on_needs_user_var, command=self._on_checkbutton_changed)
        self.notify_on_needs_user_chk.grid(row=row, column=2, sticky="e", **pad)
        row += 1
        self.auto_git_backup_on_done_chk = ttk.Checkbutton(frm, text="", variable=self.auto_git_backup_on_done_var, command=self._on_checkbutton_changed)
        self.auto_git_backup_on_done_chk.grid(row=row, column=1, columnspan=2, sticky="w", **pad)
        self._advanced_widgets.extend([self.notify_on_plan_done_chk, self.notify_on_needs_user_chk, self.auto_git_backup_on_done_chk])

        row += 2
        self.log_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.log_label.grid(row=row, column=0, sticky="w", **pad)
        self.log_entry = ttk.Entry(frm, textvariable=self.log_var, width=70)
        self.log_entry.grid(row=row, column=1, sticky="we", **pad)
        self.open_log_btn = ttk.Button(frm, text="", command=self._open_log)
        self.open_log_btn.grid(row=row, column=2, sticky="e", **pad)
        self._advanced_widgets.extend([self.log_label, self.log_entry, self.open_log_btn])

        row += 1
        self.conversation_file_label = ttk.Label(frm, text="", style="Panel.TLabel")
        self.conversation_file_label.grid(row=row, column=0, sticky="w", **pad)
        self.conversation_file_entry = ttk.Entry(frm, textvariable=self.conversation_file_var, width=70)
        self.conversation_file_entry.grid(row=row, column=1, sticky="we", **pad)
        self.conversation_file_browse_btn = ttk.Button(frm, text="", command=self._pick_conversation_file)
        self.conversation_file_browse_btn.grid(row=row, column=2, sticky="e", **pad)
        self._advanced_widgets.extend([self.conversation_file_label, self.conversation_file_entry, self.conversation_file_browse_btn])

        row += 1
        btn_row = ttk.Frame(frm, style="Panel.TFrame")
        btn_row.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        self.run_btn = ttk.Button(btn_row, text="", command=self._run, style="Accent.TButton")
        self.run_btn.pack(side="left")
        self.pause_btn = ttk.Button(btn_row, text="", command=self._pause_takeover)
        self.pause_btn.pack(side="left", padx=8)
        self.resume_btn = ttk.Button(btn_row, text="", command=self._resume_run)
        self.resume_btn.pack(side="left")
        self.stop_btn = ttk.Button(btn_row, text="", command=self._stop)
        self.stop_btn.pack(side="left", padx=8)
        self.check_codex_btn = ttk.Button(btn_row, text="", command=self._check_codex)
        self.check_codex_btn.pack(side="left")
        self.help_btn = ttk.Button(btn_row, text="", command=self._show_help)
        self.help_btn.pack(side="left", padx=8)

        row += 1
        self.status_lbl = ttk.Label(frm, text="", style="Muted.TLabel")
        self.status_lbl.grid(row=row, column=0, columnspan=3, sticky="w", **pad)

        row += 1
        conversation_label_frame = ttk.Frame(frm, style="Panel.TFrame")
        conversation_label_frame.grid(row=row, column=0, sticky="nw", **pad)
        self.conversation_label = ttk.Label(conversation_label_frame, text="", style="Panel.TLabel")
        self.conversation_label.pack(anchor="w")
        self.view_conversation_btn = ttk.Button(conversation_label_frame, text="", command=self._open_conversation_viewer)
        self.view_conversation_btn.pack(anchor="w", pady=(8, 0))
        self.conversation_recycle_btn = ttk.Button(conversation_label_frame, text="", command=self._recycle_selected_conversation)
        self.conversation_recycle_btn.pack(anchor="w", pady=(8, 0))
        self.conversation_recycle_bin_btn = ttk.Button(conversation_label_frame, text="", command=self._show_conversation_recycle_bin)
        self.conversation_recycle_bin_btn.pack(anchor="w", pady=(8, 0))
        conversation_header = ttk.Frame(frm, style="Panel.TFrame")
        conversation_header.grid(row=row, column=1, columnspan=2, sticky="we", padx=10, pady=(0, 0))
        conversation_header.columnconfigure(1, weight=1)
        self.conversation_context_lbl = ttk.Label(conversation_header, textvariable=self.context_usage_var, style="Muted.TLabel")
        self.conversation_context_lbl.grid(row=0, column=0, sticky="w")
        self.conversation_path_lbl = ttk.Label(conversation_header, textvariable=self.conversation_path_var, style="Muted.TLabel")
        self.conversation_path_lbl.grid(row=0, column=1, sticky="we", padx=(18, 8))
        self.open_conversation_btn = ttk.Button(conversation_header, text="", command=self._open_conversation, width=14)
        self.open_conversation_btn.grid(row=0, column=2, sticky="e")
        self.export_md_btn = ttk.Button(conversation_header, text="", command=lambda: self._export_conversation("md"), width=10)
        self.export_md_btn.grid(row=0, column=3, sticky="e", padx=(8, 0))
        self.export_txt_btn = ttk.Button(conversation_header, text="", command=lambda: self._export_conversation("txt"), width=10)
        self.export_txt_btn.grid(row=0, column=4, sticky="e", padx=(8, 0))
        self.conversation_notebook = ttk.Notebook(frm)
        self.conversation_notebook.grid(row=row + 1, column=1, columnspan=2, sticky="nsew", **pad)
        self.conversation_notebook.bind("<<NotebookTabChanged>>", lambda _event: self._refresh_context_usage_for_selected_tab())
        self.conversation_tabs: dict[str, scrolledtext.ScrolledText] = {}

        frm.columnconfigure(1, weight=1)
        frm.rowconfigure(plan_inline_row, weight=2, minsize=150)
        frm.rowconfigure(row + 1, weight=3, minsize=220)
        self._apply_language()
        self._apply_simple_mode()
        self._schedule_conversation_poll()

    def _update_scrollregion(self, _event=None) -> None:
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except Exception as exc:
            _append_app_log(
                f"WARN: update scrollregion failed: {type(exc).__name__}: {exc}",
                key="update_scrollregion",
                min_interval_seconds=30.0,
            )

    def _sync_canvas_width(self, event) -> None:
        try:
            self.canvas.itemconfigure(self._canvas_window, width=event.width)
        except Exception as exc:
            _append_app_log(
                f"WARN: sync canvas width failed: {type(exc).__name__}: {exc}",
                key="sync_canvas_width",
                min_interval_seconds=30.0,
            )

    def _bind_scrollable_page(self) -> None:
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)
        self.content.bind("<Enter>", self._bind_mousewheel)
        self.content.bind("<Leave>", self._unbind_mousewheel)

    def _bind_mousewheel(self, _event=None) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Shift-MouseWheel>", self._on_shift_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel_linux)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel_linux)

    def _unbind_mousewheel(self, _event=None) -> None:
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Shift-MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")

    def _event_from_text_input(self, event) -> bool:
        widget = getattr(event, "widget", None)
        return isinstance(widget, (tk.Text, tk.Entry, ttk.Entry, ttk.Combobox, tk.Listbox, tk.Spinbox, ttk.Spinbox))

    def _on_shift_mousewheel(self, event) -> str | None:
        if self._event_from_text_input(event):
            return None
        delta = 0
        if getattr(event, "delta", 0):
            delta = -1 if event.delta > 0 else 1
        if delta:
            self.canvas.xview_scroll(delta, "units")
            return "break"
        return None

    def _on_mousewheel(self, event) -> str | None:
        if self._event_from_text_input(event):
            return None
        delta = getattr(event, "delta", 0)
        if not delta:
            return None
        step = -max(1, min(3, abs(int(delta / 120)))) if delta > 0 else max(1, min(3, abs(int(delta / 120))))
        self.canvas.yview_scroll(step, "units")
        return "break"

    def _on_mousewheel_linux(self, event) -> str | None:
        if self._event_from_text_input(event):
            return None
        num = getattr(event, "num", 0)
        if num == 4:
            self.canvas.yview_scroll(-1, "units")
            return "break"
        if num == 5:
            self.canvas.yview_scroll(1, "units")
            return "break"
        return None

    def _apply_language(self) -> None:
        self.project_label.configure(text=self._t("project_root"))
        self.plan_label.configure(text=self._t("plan_file"))
        self.threshold_label.configure(text=self._t("threshold"))
        self._refresh_checkbutton_labels()
        self.log_label.configure(text=self._t("log_file"))
        self.conversation_file_label.configure(text=self._t("conversation_save_path"))
        self.plan_size_hint_lbl.configure(text=self._t("plan_size_hint"))
        self.project_browse_btn.configure(text=self._t("browse"))
        self.plan_browse_btn.configure(text=self._t("browse"))
        self.conversation_file_browse_btn.configure(text=self._t("browse"))
        self.open_log_btn.configure(text=self._t("open_log"))
        self.create_plan_btn.configure(text=self._t("create_plan"))
        self.session_name_label.configure(text=self._t("session_name"))
        self.session_name_mode_label.configure(text=self._t("session_name_mode"))
        self._refresh_session_name_mode_combo()
        self.session_number_label.configure(text=self._t("session_number"))
        self.run_mode_label.configure(text=self._t("run_mode"))
        self._refresh_run_mode_combo()
        self.model_label.configure(text=self._t("model"))
        self.effort_label.configure(text=self._t("intelligence"))
        self._refresh_effort_combo()
        self.confirm_policy_label.configure(text=self._t("confirm_policy"))
        self._refresh_confirm_policy_combo()
        self.project_scope_label.configure(text=self._t("project_scope"))
        self._refresh_project_scope_combo()
        self.outside_scope_conflict_label.configure(text=self._t("outside_scope_conflict"))
        self._refresh_outside_scope_conflict_combo()
        self.network_access_label.configure(text=self._t("network_access"))
        self._refresh_network_access_combo()
        self._refresh_checkbutton_labels()
        self.plan_inline_label.configure(text=self._t("plan_inline"))
        self.view_plan_btn.configure(text=self._t("view_plan"))
        self.conversation_label.configure(text=self._t("conversation_output"))
        self.view_conversation_btn.configure(text=self._t("view_conversation"))
        self.conversation_recycle_btn.configure(text=self._t("recycle_conversation"))
        self.conversation_recycle_bin_btn.configure(text=self._t("conversation_recycle_bin"))
        self.open_conversation_btn.configure(text=self._t("open_conversation"))
        self.export_md_btn.configure(text=self._t("export_md"))
        self.export_txt_btn.configure(text=self._t("export_txt"))
        self.run_btn.configure(text=self._t("run"))
        self.pause_btn.configure(text=self._t("pause_takeover"))
        self.resume_btn.configure(text=self._t("resume_run"))
        self.stop_btn.configure(text=self._t("stop"))
        self.check_codex_btn.configure(text=self._t("check_codex"))
        self.help_btn.configure(text=self._t("help"))
        self._refresh_status()
        self._refresh_estimated_time()
        if self.app.is_panel_visible(self):
            self._refresh_conversation_meta()
            self._refresh_plan_progress()

    def _pick_project(self) -> None:
        p = filedialog.askdirectory()
        if p:
            err = _validate_project_root_path(Path(p))
            if err:
                messagebox.showerror(self._t("error_title"), self._t("invalid_project_root", message=err))
                return
            self.project_var.set(p)
            if not self.plan_var.get().strip():
                self.plan_var.set("plan.md")
            if not self.log_var.get().strip():
                self.log_var.set(str(Path(p) / "tools" / "codex-longrunner" / ".longrunner" / "run.log"))
            self.app._sync_tab_titles()

    def _pick_plan(self) -> None:
        p = filedialog.askopenfilename(filetypes=[("Markdown", "*.md"), ("All files", "*.*")])
        if p:
            self.plan_var.set(p)
            self.app.mark_settings_dirty()

    def _resolve_plan_path(self) -> Path:
        project = Path(self.project_var.get().strip())
        plan_text = self.plan_var.get().strip() or "plan.md"
        plan = Path(plan_text)
        return (project / plan).resolve() if not plan.is_absolute() else plan.resolve()

    def _pick_conversation_file(self) -> None:
        initial_dir = self._conversation_path().parent
        p = filedialog.asksaveasfilename(
            initialdir=str(initial_dir),
            initialfile="conversation.md",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("JSON Lines", "*.jsonl"), ("All files", "*.*")],
        )
        if p:
            self.conversation_file_var.set(p)
            self._last_conversation_signature = ""
            self._refresh_conversation_meta()
            self.app.mark_settings_dirty()

    def _check_codex(self) -> None:
        def worker() -> None:
            try:
                proc = subprocess.run(
                    ["codex", "--version"],
                    capture_output=True,
                    text=True,
                    creationflags=_hidden_creationflags(),
                )
                ok = proc.returncode == 0
                message = self._t("codex_ok") if ok else (proc.stderr or proc.stdout or self._t("codex_failed"))
            except Exception as e:
                ok = False
                message = str(e)

            def apply() -> None:
                if ok:
                    messagebox.showinfo(self._t("codex_title"), message)
                else:
                    messagebox.showerror(self._t("codex_title"), message)

            try:
                self.app.root.after(0, apply)
            except Exception as exc:
                _append_app_log(f"WARN: root.after(0, apply) failed: {type(exc).__name__}: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _open_log(self) -> None:
        path = Path(self.log_var.get().strip())
        if not path.exists():
            messagebox.showinfo(self._t("log_title"), self._t("log_missing", path=str(path)))
            return
        try:
            subprocess.Popen(["notepad.exe", str(path)])
        except Exception as e:
            messagebox.showerror(self._t("log_title"), str(e))

    def _read_tail_text(self, path: Path, max_bytes: int) -> str:
        return _read_tail_text_from_path(path, max_bytes)

    def _latest_context_usage_from_log(self) -> str:
        log_text = self.log_var.get().strip()
        if not log_text:
            return ""
        path = Path(log_text)
        if not path.exists():
            return ""
        raw = self._read_tail_text(path, 200000)
        if not raw:
            return ""
        matches = re.findall(r"contextTokens=(-?\d+).*?contextWindow=(\d+)", raw)
        for tokens_text, window_text in reversed(matches):
            try:
                tokens = int(tokens_text)
                window = int(window_text)
            except Exception:
                continue
            if tokens >= 0 and window > 0:
                pct = round((tokens / window) * 100, 2)
                return f"{pct}% ({tokens}/{window})"
        return ""

    def _normalize_context_usage_text(self, text: str) -> str:
        text = (text or "").strip()
        if "：" in text:
            return text.split("：", 1)[1].strip()
        if ":" in text:
            return text.split(":", 1)[1].strip()
        return text

    def _refresh_conversation_meta(self) -> None:
        usage_value = self.context_usage_value_var.get().strip()
        if not usage_value or usage_value == "-":
            usage_value = self._t("context_usage_missing")
        self.context_usage_var.set(self._t("context_usage", value=usage_value))
        self.conversation_path_var.set(f"{self._t('conversation_file')}: {self._short_path(self._conversation_path())}")

    def _refresh_context_usage_for_selected_tab(self) -> None:
        try:
            selected = self.conversation_notebook.tab(self.conversation_notebook.select(), "text")
        except Exception:
            selected = ""
        usage_value = self.context_usage_by_tab.get(str(selected), "").strip()
        if usage_value:
            self.context_usage_value_var.set(usage_value)
        else:
            self.context_usage_value_var.set("-")
        self._refresh_conversation_meta()

    def _open_conversation(self) -> None:
        path = self._conversation_path()
        if not path.exists():
            messagebox.showinfo(self._t("log_title"), self._t("conversation_missing", path=str(path)))
            return
        try:
            subprocess.Popen(["notepad.exe", str(path)])
        except Exception as e:
            messagebox.showerror(self._t("log_title"), str(e))

    def _open_plan_viewer(self) -> None:
        self._open_text_viewer(
            self._t("plan_inline"),
            self._read_plan_viewer_text,
            save_text=self._save_plan_viewer_text,
            editable=True,
        )

    def _open_conversation_viewer(self) -> None:
        self._open_text_viewer(
            self._t("conversation_output"),
            self._current_conversation_text,
            refresh_before_read=self._refresh_conversation_from_disk,
        )

    def _read_plan_viewer_text(self) -> str:
        try:
            plan_path = self._resolve_plan_path()
            original_path = _default_original_plan_path(plan_path)
            path = original_path if original_path.exists() else plan_path
            if path.exists():
                return _read_text_best_effort(path)
        except Exception as exc:
            _append_app_log(f"WARN: read plan viewer text failed: {type(exc).__name__}: {exc}")
        return self.plan_inline_text.get("1.0", "end-1c")

    def _save_plan_viewer_text(self, value: str) -> None:
        plan_path = self._resolve_plan_path()
        original_path = _default_original_plan_path(plan_path)
        path = original_path if original_path.exists() else original_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value.rstrip() + "\n", encoding="utf-8")
        self.plan_var.set(str(plan_path))
        self.plan_inline_text.delete("1.0", "end")
        self.plan_inline_text.insert("1.0", value)
        self._refresh_estimated_time()
        self._refresh_plan_progress()
        self.app.mark_settings_dirty()

    def _export_conversation(self, file_type: str) -> None:
        try:
            if file_type == "md":
                content = self._conversation_markdown()
                suffix = "md"
            else:
                content = self._current_conversation_text()
                suffix = "txt"
            if not content.strip():
                messagebox.showinfo(self._t("log_title"), self._t("conversation_missing", path=str(self._conversation_path())))
                return
            export_dir = self._conversation_path().parent
            export_dir.mkdir(parents=True, exist_ok=True)
            timestamp = time.strftime("%Y%m%d-%H%M%S")
            export_path = export_dir / f"conversation-{timestamp}.{suffix}"
            export_path.write_text(content.rstrip() + "\n", encoding="utf-8")
            messagebox.showinfo(self._t("log_title"), self._t("export_done", path=str(export_path)))
            try:
                subprocess.Popen(["notepad.exe", str(export_path)])
            except Exception as exc:
                _append_app_log(f"WARN: open exported file failed: {type(exc).__name__}: {exc}")
        except Exception as e:
            messagebox.showerror(self._t("error_title"), str(e))

    def _conversation_markdown(self) -> str:
        content = self._current_conversation_text()
        if not content.strip():
            return ""
        return "\n".join(
            [
                f"# {self._t('conversation_output')}",
                "",
                f"- {self._t('conversation_file')}: `{self._conversation_path()}`",
                "",
                content,
            ]
        ).rstrip()

    def _current_conversation_text(self) -> str:
        try:
            selected = self.conversation_notebook.select()
            if selected:
                for title, widget in self.conversation_tabs.items():
                    if str(self._conversation_tab_frame(widget)) == selected:
                        return self._conversation_widget_text_cache.get(title, "")
        except Exception as exc:
            _append_app_log(
                f"WARN: current conversation text failed: {type(exc).__name__}: {exc}",
                key="current_conversation_text",
                min_interval_seconds=30.0,
            )
        if self._conversation_widget_text_cache:
            return "\n\n".join(f"==== {title} ====\n{text}" for title, text in self._conversation_widget_text_cache.items())
        return self._conversation_file_text_cache

    def _refresh_conversation_from_disk(self) -> None:
        self.request_conversation_refresh(force=True)

    def force_refresh(self) -> None:
        self._lazy_dirty = False
        self._last_visible_refresh_at = time.monotonic()
        self._refresh_status()
        self._refresh_estimated_time()
        self._refresh_plan_progress()
        self._refresh_conversation_meta()
        self._refresh_conversation_from_disk()
        self._refresh_checkbutton_labels()

    def refresh_visible_panel(self) -> None:
        if not self.app.is_panel_visible(self):
            self._lazy_dirty = True
            return
        if self.app.is_restore_light_phase():
            self._lazy_dirty = True
            return
        now = time.monotonic()
        if not self._lazy_dirty and (now - self._last_visible_refresh_at) < 1.5:
            self._refresh_status()
            return
        self._lazy_dirty = False
        self._last_visible_refresh_at = now
        self._refresh_status()
        self._refresh_estimated_time()
        self._refresh_plan_progress()
        self._refresh_conversation_meta()
        self._refresh_conversation_from_disk()

    def _selected_conversation_title(self) -> str:
        try:
            return str(self.conversation_notebook.tab(self.conversation_notebook.select(), "text") or "")
        except Exception:
            return ""

    def _selected_conversation_titles(self) -> tuple[str, str]:
        try:
            selected = self.conversation_notebook.select()
            display_title = str(self.conversation_notebook.tab(selected, "text") or "")
            for title, widget in self.conversation_tabs.items():
                if str(self._conversation_tab_frame(widget)) == selected:
                    return display_title, title
            return display_title, display_title
        except Exception:
            return "", ""

    def _recycle_selected_conversation(self) -> None:
        display_title, full_title = self._selected_conversation_titles()
        if not display_title and not full_title:
            return
        if display_title:
            self.conversation_recycled_titles.add(display_title)
        if full_title:
            self.conversation_recycled_titles.add(full_title)
        self._last_conversation_signature = ""
        self._conversation_render_cache_signature = ""
        self._lazy_dirty = True
        current_rendered = dict(self._conversation_widget_text_cache)
        if current_rendered:
            self._sync_conversation_tabs_v2(current_rendered)
        self._refresh_conversation_from_disk()
        self.app._save_settings()
        messagebox.showinfo(self._t("conversation_recycle_bin"), self._t("conversation_recycled"))

    def _show_conversation_recycle_bin(self) -> None:
        if not self.conversation_recycled_titles:
            messagebox.showinfo(self._t("conversation_recycle_bin"), self._t("empty_recycle_bin"))
            return
        win = tk.Toplevel(self.frame)
        win.title(self._t("conversation_recycle_bin"))
        win.geometry("520x300")
        frame = ttk.Frame(win)
        frame.pack(fill="both", expand=True, padx=10, pady=10)
        listbox = tk.Listbox(frame, height=10)
        listbox.pack(fill="both", expand=True)
        for title in sorted(self.conversation_recycled_titles):
            listbox.insert("end", title)

        def restore_selected() -> None:
            sel = listbox.curselection()
            if not sel:
                return
            title = str(listbox.get(sel[0]))
            self.conversation_recycled_titles.discard(title)
            self._last_conversation_signature = ""
            self._lazy_dirty = True
            self._refresh_conversation_from_disk()
            self.app._save_settings()
            win.destroy()

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text=self._t("restore_conversation"), command=restore_selected).pack(side="left")
        ttk.Button(btns, text=self._t("close"), command=win.destroy).pack(side="right")

    def _open_text_viewer(
        self,
        title: str,
        read_text,
        refresh_before_read=None,
        save_text=None,
        editable: bool = False,
    ) -> None:
        win = tk.Toplevel(self.frame)
        win.title(title)
        win.geometry("980x680")
        win.minsize(640, 420)

        toolbar = ttk.Frame(win)
        toolbar.pack(fill="x", padx=10, pady=(10, 4))

        text = scrolledtext.ScrolledText(win, wrap="word")
        _configure_text_widget(text)
        text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        def reload_text() -> None:
            if refresh_before_read:
                refresh_before_read()
            value = read_text() or ""
            if not editable and len(value) > 60000:
                value = value[-60000:]
            text.configure(state="normal")
            text.delete("1.0", "end")
            if value:
                text.insert("1.0", value)
            text.configure(state=("normal" if editable else "disabled"))
            text.see("end")

        def save_current() -> None:
            if not save_text:
                return
            save_text(text.get("1.0", "end-1c"))
            status_var.set(self._t("saved"))

        def maximize_or_restore() -> None:
            try:
                if win.state() == "zoomed":
                    win.state("normal")
                    max_btn.configure(text=self._t("maximize"))
                else:
                    win.state("zoomed")
                    max_btn.configure(text=self._t("restore"))
            except Exception:
                full = not bool(getattr(win, "_longrunner_fullscreen", False))
                setattr(win, "_longrunner_fullscreen", full)
                win.attributes("-fullscreen", full)
                max_btn.configure(text=self._t("restore") if full else self._t("maximize"))

        status_var = tk.StringVar(value="")
        refresh_btn = ttk.Button(toolbar, text=self._t("refresh"), command=reload_text)
        refresh_btn.pack(side="left")
        if save_text:
            ttk.Button(toolbar, text=self._t("save"), command=save_current).pack(side="left", padx=8)
        max_btn = ttk.Button(toolbar, text=self._t("maximize"), command=maximize_or_restore)
        max_btn.pack(side="left", padx=8)
        ttk.Label(toolbar, textvariable=status_var, foreground="#444").pack(side="left", padx=8)
        ttk.Button(toolbar, text=self._t("close"), command=win.destroy).pack(side="right")

        win.bind("<F5>", lambda _event: reload_text())
        win.bind("<F11>", lambda _event: maximize_or_restore())
        win.bind("<Escape>", lambda _event: win.attributes("-fullscreen", False))
        reload_text()
        win.focus_force()

    def _conversation_path(self) -> Path:
        custom_text = self.conversation_file_var.get().strip()
        if custom_text:
            return Path(custom_text)
        log_text = self.log_var.get().strip()
        if log_text:
            return Path(log_text).parent / "conversation.md"
        project = Path(self.project_var.get().strip())
        return project / "tools" / "codex-longrunner" / ".longrunner" / "conversation.md"

    def _short_path(self, path: Path, max_chars: int = 76) -> str:
        text = str(path)
        if len(text) <= max_chars:
            return text
        parts = path.parts
        if len(parts) >= 4:
            candidate = os.path.join("...", *parts[-3:])
            if len(candidate) <= max_chars:
                return candidate
        return "..." + text[-(max_chars - 3):]

    def _read_conversation_events_v2(self, path: Path) -> list[dict]:
        signature = _file_signature(path)
        if signature == self._conversation_events_cache_signature:
            return list(self._conversation_events_cache)
        if not path.exists():
            self._conversation_events_cache_signature = signature
            self._conversation_events_cache = []
            return []
        raw = self._read_tail_text(path, CONVERSATION_EVENT_TAIL_BYTES)
        if not raw:
            self._conversation_events_cache_signature = signature
            self._conversation_events_cache = []
            return []
        events: list[dict] = []
        event_lines: list[str] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("<!-- LONGRUNNER_EVENT "):
                event_lines.append(line)
            elif line.startswith("{"):
                event_lines.append(line)
        for line in event_lines[-CONVERSATION_RENDER_MAX_EVENTS:]:
            try:
                if line.startswith("<!-- LONGRUNNER_EVENT ") and line.endswith(" -->"):
                    line = line[len("<!-- LONGRUNNER_EVENT "):-len(" -->")]
                item = json.loads(line)
            except Exception:
                continue
            if isinstance(item, dict):
                events.append(item)
        self._conversation_events_cache_signature = signature
        self._conversation_events_cache = list(events)
        return events

    def _conversation_rendered_cached(self, path: Path) -> dict[str, str]:
        signature = f"{_file_signature(path)}|{self._lang()}|{','.join(sorted(self.conversation_recycled_titles))}"
        if signature == self._conversation_render_cache_signature:
            return dict(self._conversation_render_cache)
        rendered = self._render_conversation_events_v2(self._read_conversation_events_v2(path))
        self._conversation_render_cache_signature = signature
        self._conversation_render_cache = dict(rendered)
        return rendered

    def _render_conversation_events_v2(self, events: list[dict]) -> dict[str, str]:
        blocks_by_key: dict[str, list[str]] = {}
        title_by_key: dict[str, str] = {"main": self._t("current_conversation")}
        context_by_key: dict[str, str] = {}
        active_key = "main"
        for item in events:
            ts = str(item.get("ts") or "")
            event = str(item.get("event") or "")
            marker = str(item.get("marker") or "").strip()
            if event == "context":
                text = str(item.get("text") or "").strip()
                key = str(item.get("thread_id") or "").strip() or active_key
                if not text:
                    try:
                        tokens = int(item.get("context_tokens") or -1)
                        window = int(item.get("context_window") or -1)
                        if tokens >= 0 and window > 0:
                            pct = round((tokens / window) * 100, 2)
                            text = f"{pct}% ({tokens}/{window})"
                    except Exception:
                        text = ""
                usage_text = self._normalize_context_usage_text(text)
                if usage_text:
                    context_by_key[key] = usage_text
                continue
            if event == "thread":
                thread_id = str(item.get("thread_id") or "").strip()
                title = str(item.get("title") or item.get("text") or "").strip()
                active_key = thread_id or title or f"thread-{len(title_by_key) + 1}"
                title_by_key[active_key] = title or active_key
                blocks_by_key.setdefault(active_key, []).append(f"[{ts}] {item.get('text') or title_by_key[active_key]}")
                continue
            key = str(item.get("thread_id") or "").strip() or active_key
            title_by_key.setdefault(key, self._t("current_conversation") if key == "main" else self._t("conversation_n", n=str(len(title_by_key))))
            event_title = {
                "prompt": self._t("event_prompt"),
                "assistant": self._t("event_assistant"),
                "status": self._t("event_status"),
            }.get(event, event or self._t("event_generic"))
            suffix = f" [{marker}]" if marker else ""
            step = str(item.get("step") or "").strip()
            header = f"[{ts}] {event_title}{suffix}"
            if step and event != "status":
                header += f" | {self._t('current_step')}: {step}"
            text = str(item.get("text") or "").strip()
            if event == "prompt" and step:
                text = "LongRunner 已发送继续指令。"
            blocks_by_key.setdefault(key, []).append(f"{header}\n{text}" if text else header)
        rendered: dict[str, str] = {}
        self.context_usage_by_tab = {}
        non_empty_keys = [key for key, blocks in blocks_by_key.items() if blocks]
        if "main" in blocks_by_key and len(non_empty_keys) == 1:
            only_key = non_empty_keys[0]
            title_by_key[only_key] = self._t("current_conversation")
        for key, blocks in blocks_by_key.items():
            title = title_by_key.get(key, key)
            usage = context_by_key.get(key, "")
            if usage:
                self.context_usage_by_tab[title[:24]] = usage
                blocks = [f"{self._t('context_usage', value=usage)}"] + blocks
            rendered[title] = "\n\n".join(blocks).strip()[-CONVERSATION_RENDER_LIMIT_CHARS:]
        return rendered

    def _sync_conversation_tabs_v2(self, rendered: dict[str, str]) -> None:
        if not rendered:
            rendered = {self._t("current_conversation"): ""}
        if len(rendered) > 1 and self._t("current_conversation") in rendered and not rendered[self._t("current_conversation")].strip():
            rendered = {title: text for title, text in rendered.items() if title != self._t("current_conversation")}
        rendered = {title: text for title, text in rendered.items() if title[:24] not in self.conversation_recycled_titles and title not in self.conversation_recycled_titles}
        existing = set(self.conversation_tabs.keys())
        wanted = set(rendered.keys())
        for title in existing - wanted:
            widget = self.conversation_tabs.pop(title)
            self._conversation_widget_signatures.pop(title, None)
            self._conversation_widget_text_cache.pop(title, None)
            tab_frame = self._conversation_tab_frame(widget)
            if tab_frame is not None:
                self.conversation_notebook.forget(tab_frame)
        for title in rendered:
            if title not in self.conversation_tabs:
                frame = ttk.Frame(self.conversation_notebook)
                text = scrolledtext.ScrolledText(frame, height=16, width=80, wrap="word", state="disabled")
                _configure_text_widget(text)
                text.pack(fill="both", expand=True)
                self.conversation_tabs[title] = text
                self.conversation_notebook.add(frame, text=title[:24])
        for title, text_value in rendered.items():
            widget = self.conversation_tabs[title]
            value_signature = f"{len(text_value)}:{hash(text_value)}"
            if self._conversation_widget_signatures.get(title) == value_signature:
                continue
            previous = self._conversation_widget_text_cache.get(title, "")
            delta = _text_append_delta(previous, text_value)
            if not delta:
                self._conversation_widget_signatures[title] = value_signature
                self._conversation_widget_text_cache[title] = text_value
                continue
            widget.configure(state="normal")
            widget.insert("end", delta)
            widget.configure(state="disabled")
            widget.see("end")
            self._conversation_widget_signatures[title] = value_signature
            self._conversation_widget_text_cache[title] = text_value
        self._refresh_context_usage_for_selected_tab()

    def _conversation_tab_frame(self, widget: tk.Widget) -> tk.Widget | None:
        parent = widget.master
        while parent is not None:
            if getattr(parent, "master", None) is self.conversation_notebook:
                return parent
            parent = getattr(parent, "master", None)
        return None

    def request_conversation_refresh(self, *, force: bool = False) -> None:
        if self._conversation_refresh_pending:
            self._conversation_refresh_requested = self._conversation_refresh_requested or force
            return
        path = self._conversation_path()
        lang = self._lang()
        recycled = set(self.conversation_recycled_titles)
        current_conversation = self._t("current_conversation")
        conversation_n_label = self._t("conversation_n", n="{n}")
        current_step_label = self._t("current_step")
        context_usage_label = self._t("context_usage", value="{value}")
        self._conversation_refresh_pending = True
        self._conversation_refresh_requested = False

        def worker() -> None:
            start = time.perf_counter()
            with self._conversation_reader_lock:
                state = dict(self._conversation_reader_state)
            file_signature, events, next_state = _read_conversation_events_incremental(path, state)
            render_signature = f"{file_signature}|{lang}|{','.join(sorted(recycled))}"
            rendered, usage_by_tab, tail = _render_conversation_events_background(
                events,
                lang=lang,
                current_conversation=current_conversation,
                conversation_n_label=conversation_n_label,
                current_step_label=current_step_label,
                context_usage_label=context_usage_label,
                recycled_titles=recycled,
            )
            result = {
                "signature": render_signature,
                "rendered": rendered,
                "usage_by_tab": usage_by_tab,
                "tail": tail,
            }
            elapsed_ms = (time.perf_counter() - start) * 1000.0

            def apply() -> None:
                ui_start = time.perf_counter()
                self._conversation_refresh_pending = False
                signature = str(result["signature"])
                changed = force or signature != self._last_conversation_signature
                with self._conversation_reader_lock:
                    self._conversation_reader_state = dict(next_state)
                if changed:
                    self._last_conversation_signature = signature
                    self.context_usage_by_tab = dict(result["usage_by_tab"])  # type: ignore[arg-type]
                    self._conversation_file_text_cache_signature = signature
                    self._conversation_file_text_cache = str(result["tail"])
                    if self.app.is_panel_visible(self):
                        rendered_value = dict(result["rendered"])  # type: ignore[arg-type]
                        if rendered_value:
                            self._sync_conversation_tabs_v2(rendered_value)
                        else:
                            self._sync_conversation_tabs_v2({self._t("current_conversation"): ""})
                if self._conversation_refresh_requested:
                    self._conversation_refresh_requested = False
                    self.request_conversation_refresh(force=True)
                self.app._perf_record("read.conversation_render", elapsed_ms)
                self.app._perf_record("ui.conversation_apply", (time.perf_counter() - ui_start) * 1000.0)

            try:
                self.app.root.after(0, apply)
            except Exception:
                self._conversation_refresh_pending = False

        threading.Thread(target=worker, daemon=True).start()

    def _render_conversation_file(self, path: Path) -> str:
        signature = _file_signature(path)
        if signature == self._conversation_file_text_cache_signature:
            return self._conversation_file_text_cache
        if not path.exists():
            self._conversation_file_text_cache_signature = signature
            self._conversation_file_text_cache = ""
            return ""
        raw = self._read_tail_text(path, CONVERSATION_EVENT_TAIL_BYTES)
        if not raw:
            self._conversation_file_text_cache_signature = signature
            self._conversation_file_text_cache = ""
            return ""
        lines = []
        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("<!-- LONGRUNNER_EVENT ") or line.startswith("{"):
                lines.append(line)
        lines = lines[-CONVERSATION_RENDER_MAX_EVENTS:]
        blocks: list[str] = []
        for line in lines:
            try:
                if line.startswith("<!-- LONGRUNNER_EVENT ") and line.endswith(" -->"):
                    line = line[len("<!-- LONGRUNNER_EVENT "):-len(" -->")]
                item = json.loads(line)
            except Exception:
                continue
            ts = str(item.get("ts") or "")
            event = str(item.get("event") or "")
            marker = str(item.get("marker") or "").strip()
            step = str(item.get("step") or "").strip()
            text = str(item.get("text") or "").strip()
            title = {
                "prompt": self._t("event_prompt"),
                "assistant": self._t("event_assistant"),
                "status": self._t("event_status"),
            }.get(event, event or self._t("event_generic"))
            suffix = f" [{marker}]" if marker else ""
            header = f"[{ts}] {title}{suffix}"
            if step and event != "status":
                header += f" | {self._t('current_step')}: {step}"
            if event == "prompt" and step:
                text = "LongRunner 已发送继续指令。"
            blocks.append(f"{header}\n{text}" if text else header)
        result = "\n\n".join(blocks).strip()[-CONVERSATION_RENDER_LIMIT_CHARS:]
        self._conversation_file_text_cache_signature = signature
        self._conversation_file_text_cache = result
        return result

    def _discover_latest_rollout_from_log(self) -> Path | None:
        log_text = self.log_var.get().strip()
        if not log_text:
            return None
        path = Path(log_text)
        if not path.exists():
            return None
        raw = self._read_tail_text(path, 30000)
        if not raw:
            return None
        matches = re.findall(r"THREAD_PATH:\s+\S+\s+path=(.+)$", raw, flags=re.MULTILINE)
        for value in reversed(matches):
            candidate = Path(value.strip())
            if candidate.exists():
                return candidate
        return None

    def _render_rollout_fallback(self) -> str:
        rollout = self._discover_latest_rollout_from_log()
        if not rollout:
            return ""
        raw = self._read_tail_text(rollout, 90000)
        if not raw:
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

        for line in raw.splitlines():
            try:
                collect(json.loads(line))
            except Exception:
                continue
        deduped: list[str] = []
        for text in texts:
            if text and text not in deduped:
                deduped.append(text)
        if not deduped:
            return ""
        body = "\n\n".join(deduped[-4:])[-CONVERSATION_RENDER_LIMIT_CHARS:]
        return f"原始 rollout: {rollout}\n\n{body}"

    def _set_conversation_text(self, text: str) -> None:
        current = self.conversation_text.get("1.0", "end-1c")
        if current == text:
            return
        self.conversation_text.configure(state="normal")
        self.conversation_text.delete("1.0", "end")
        if text:
            self.conversation_text.insert("1.0", text)
        self.conversation_text.configure(state="disabled")
        self.conversation_text.see("end")

    def _schedule_conversation_poll(self) -> None:
        def tick() -> None:
            running_panels = self.app._running_panels()
            try:
                if self.app.is_ready_for_polling() and self.app.is_panel_visible(self):
                    self._refresh_conversation_meta()
                    if self.state.running:
                        self._refresh_plan_progress()
                    self.request_conversation_refresh()
            except Exception as exc:
                _append_gui_log(
                    self.state.log_path,
                    f"WARN: conversation poll tick failed: {type(exc).__name__}: {exc}",
                    include_traceback=True,
                )
            # When window is minimized or in restore-light phase, aggressively back off polling.
            if not self.app.is_ready_for_polling() or self.app.is_restore_light_phase():
                self.app.root.after(max(4000, CONVERSATION_POLL_MS), tick)
                return
            panel_count = max(1, len(getattr(self.app, "panels", []) or [self]))
            scale = 1.0 + max(0, panel_count - 1) * 0.25
            delay = int(CONVERSATION_POLL_MS * scale)
            if not running_panels:
                delay *= 4
            if not self.state.running:
                delay *= 2
            # If LongRunner is not in foreground and this panel is idle, keep CPU/IO extremely low.
            if not self.app.is_window_foreground() and not self.state.running:
                delay *= 2
            if not self.app.is_panel_visible(self):
                delay *= 4
            self.app.root.after(delay, tick)

        self.app.root.after(1200, tick)

    def _create_plan_template(self) -> None:
        try:
            target = self._resolve_plan_path()
            if target.exists():
                messagebox.showinfo(self._t("log_title"), self._t("plan_created", path=str(target)))
                try:
                    subprocess.Popen(["notepad.exe", str(target)])
                except Exception as exc:
                    _append_app_log(f"WARN: notepad open plan failed: {type(exc).__name__}: {exc}")
                return

            text = "- [ ] Write the first task clearly\n- [ ] Write the second task\n- [ ] Optional third task\n"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            self.plan_var.set(str(target))
            self.app.mark_settings_dirty()
            messagebox.showinfo(self._t("log_title"), self._t("plan_created", path=str(target)))
            try:
                subprocess.Popen(["notepad.exe", str(target)])
            except Exception as exc:
                _append_app_log(f"WARN: notepad open plan failed: {type(exc).__name__}: {exc}")
        except Exception as e:
            messagebox.showerror(self._t("error_title"), self._t("plan_create_failed", err=str(e)))

    def _run(self) -> None:
        if self.state.running:
            return

        project = Path(self.project_var.get().strip())
        err = _validate_project_root_path(project)
        if err:
            messagebox.showerror(self._t("error_title"), self._t("invalid_project_root", message=err))
            return
        plan = self._resolve_plan_path()
        log_text = self.log_var.get().strip()
        # When running from packaged EXE, cwd may be dist/. Keep default log under the project root.
        default_log = (project / "tools" / "codex-longrunner" / ".longrunner" / "run.log").resolve()
        log_path = Path(log_text) if log_text else default_log
        # If an old persisted log path points into dist\tools\..., reset to project-root log.
        try:
            log_lower = str(log_path).lower()
            if "\\dist\\tools\\codex-longrunner\\.longrunner\\run.log" in log_lower:
                log_path = default_log
        except Exception:
            log_path = default_log
        if str(log_path) != log_text:
            self.log_var.set(str(log_path))
        conversation_text = self.conversation_file_var.get().strip()
        conversation_path = Path(conversation_text) if conversation_text else (log_path.parent / "conversation.md")
        if conversation_text and not conversation_path.is_absolute():
            conversation_path = (project / conversation_path).resolve()
            self.conversation_file_var.set(str(conversation_path))
        threshold = int(self.threshold_var.get())
        session_name = self.session_name_var.get().strip()
        session_number = int(self.session_number_var.get() or 1)
        preflight_summary = bool(self.preflight_summary_var.get())
        run_mode = _normalize_run_mode(self.run_mode_var.get())
        model = self.model_var.get().strip()
        effort = _normalize_effort(self.effort_var.get())
        fast_mode = bool(self.fast_mode_var.get())
        confirm_policy = _normalize_confirm_policy(self.confirm_policy_var.get())
        project_scope = _normalize_project_scope(self.project_scope_var.get())
        outside_scope_conflict = _normalize_outside_scope_conflict(self.outside_scope_conflict_var.get())
        network_access = _normalize_network_access(self.network_access_var.get())
        project_resolved = project.resolve()
        lock_path = (project_resolved / "tools" / "codex-longrunner" / ".longrunner" / "runner.lock").resolve()

        for panel in self.app.panels:
            if panel is self or not panel.state.running:
                continue
            try:
                other_project = Path(panel.project_var.get().strip()).resolve()
            except Exception:
                continue
            if other_project == project_resolved:
                messagebox.showinfo(self._t("error_title"), self._t("duplicate_running", pid=str(os.getpid())))
                return

        # (Already validated above, keep a second guard for safety)
        if not (project / "AGENTS.md").exists():
            messagebox.showerror(self._t("error_title"), self._t("missing_agents", path=str(project)))
            return

        lock_handle, lock_pid = _acquire_run_lock(lock_path, project)
        if lock_handle is None:
            messagebox.showinfo(self._t("error_title"), self._t("duplicate_running", pid=str(lock_pid or "?")))
            return

        target_plan = plan.resolve()
        original_plan = _default_original_plan_path(target_plan)
        plan_inline_raw = self.plan_inline_text.get("1.0", "end")
        plan_inline = self._normalize_plan_text(plan_inline_raw)
        if plan_inline.strip():
            original_text = plan_inline_raw.replace("\r\n", "\n").strip()
            desired = plan_inline
            target_plan.parent.mkdir(parents=True, exist_ok=True)
            # Preserve in-progress checklist state across app upgrades and restarts.
            if not target_plan.exists():
                target_plan.write_text(desired, encoding="utf-8")
            if not original_plan.exists():
                original_plan.write_text(original_text + ("\n" if original_text else ""), encoding="utf-8")

        plan_candidate = plan
        if not plan_candidate.exists():
            _release_run_lock(lock_handle, lock_path, project)
            messagebox.showerror(self._t("error_title"), self._t("missing_plan", path=str(plan)))
            return

        def worker() -> None:
            started_at = time.time()
            try:
                _append_gui_log(log_path, f"RUN_WORKER_START: project={project} pid={os.getpid()} mode={run_mode} model={model or '-'} effort={effort} fastMode={fast_mode} confirmPolicy={confirm_policy} projectScope={project_scope} outsideScopeConflict={outside_scope_conflict} networkAccess={network_access}")
                assert self.state.stop_event is not None
                assert self.state.pause_event is not None
                if run_mode == "ui":
                    rc = run_ui_loop(
                        project_root=project,
                        plan_path=plan_candidate,
                        threshold_pct=threshold,
                        poll_seconds=0.5,
                        log_path=log_path,
                        stop_event=self.state.stop_event,
                        pause_event=self.state.pause_event,
                        session_base_name=session_name,
                        session_start_number=session_number,
                        session_name_mode=self.session_name_mode_var.get(),
                        preflight_summary=preflight_summary,
                        model=model,
                        effort=effort,
                        fast_mode=fast_mode,
                        confirm_policy=confirm_policy,
                        project_scope=project_scope,
                        outside_scope_conflict=outside_scope_conflict,
                        network_access=network_access,
                        original_plan_path=original_plan,
                    )
                else:
                    rc = run_loop(
                        project_root=project,
                        plan_path=plan_candidate,
                        threshold_pct=threshold,
                        poll_seconds=0.5,
                        log_path=log_path,
                        stop_event=self.state.stop_event,
                        pause_event=self.state.pause_event,
                        session_base_name=session_name,
                        session_start_number=session_number,
                        session_name_mode=self.session_name_mode_var.get(),
                        preflight_summary=preflight_summary,
                        run_mode=run_mode,
                        model=model,
                        effort=effort,
                        fast_mode=fast_mode,
                        confirm_policy=confirm_policy,
                        project_scope=project_scope,
                        outside_scope_conflict=outside_scope_conflict,
                        network_access=network_access,
                        conversation_path=conversation_path,
                        original_plan_path=original_plan,
                    )
                _append_gui_log(log_path, f"RUN_WORKER_EXIT: rc={rc}")
                if rc == 0:
                    self.state.last_status = "计划已完成。"
                    duration_text = _format_duration(time.time() - started_at)
                    _append_gui_log(log_path, f"PLAN_COMPLETED_DURATION: {duration_text}")
                    try:
                        conversation_path.parent.mkdir(parents=True, exist_ok=True)
                        with conversation_path.open("a", encoding="utf-8") as handle:
                            handle.write(f"\n## 计划完成总用时\n\n{duration_text}\n")
                    except Exception as exc:
                        _append_gui_log(log_path, f"PLAN_DURATION_WRITE_FAILED: {exc}")
                    self.state.needs_user = False
                    if bool(self.auto_git_backup_on_done_var.get()):
                        self._auto_git_backup(project, log_path)
                    if bool(self.notify_on_plan_done_var.get()):
                        self.app.notify_desktop(self.title(), "项目计划已完成。")
                elif rc == 1 and bool(self.notify_on_needs_user_var.get()):
                    self.state.needs_user = True
                    self.state.last_status = "已暂停：需要用户处理或项目边界阻塞。"
                    self.app.notify_desktop(self.title(), "需要用户批准或接管。")
                elif rc == 1:
                    self.state.needs_user = True
                    self.state.last_status = "已暂停：需要用户处理或项目边界阻塞。"
                elif rc == 4:
                    self.state.last_status = "已停止。"
                else:
                    self.state.last_status = f"已停止：返回码 {rc}。"
            except BaseException as exc:
                err = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                category = _error_category(exc)
                self.state.last_status = f"异常停止：{category}。"
                _append_gui_log(log_path, f"RUN_WORKER_CRASH[{category}]: {err}")
                err_text = str(exc).strip() or exc.__class__.__name__
                self.app.root.after(
                    0,
                    lambda err_text=err_text, category=category: messagebox.showerror(
                        self._t("error_title"),
                        f"LongRunner stopped [{category}]:\n{err_text}",
                    ),
                )
            finally:
                _release_run_lock(self.state.lock_handle, lock_path, project)
                self.state.running = False
                self.state.paused = False
                self.state.stopping = False
                self.state.stop_event = None
                self.state.pause_event = None
                self.state.lock_handle = None
                self.app.root.after(0, self.app._maybe_schedule_global_completion_power_action)
                self.app.root.after(0, self._refresh_status)

        self.state.running = True
        self.state.paused = False
        self.state.stopping = False
        self.state.needs_user = False
        self.state.last_status = "运行中。"
        self.state.stop_event = threading.Event()
        self.state.pause_event = threading.Event()
        self.state.lock_handle = lock_handle
        self.state.thread = threading.Thread(target=worker, daemon=True)
        self.state.thread.start()
        self._refresh_status()

    def _run_git(self, args: list[str], project: Path, log_path: Path, timeout: int = 120) -> subprocess.CompletedProcess:
        command = ["git", "-c", "http.sslBackend=schannel", *args]
        _append_gui_log(log_path, f"AUTO_GIT: {' '.join(command)}")
        return subprocess.run(
            command,
            cwd=str(project),
            text=True,
            capture_output=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def _auto_git_backup(self, project: Path, log_path: Path) -> None:
        try:
            if not (project / ".git").exists():
                _append_gui_log(log_path, "AUTO_GIT_SKIP: project has no .git directory")
                self.app.notify_desktop(self.title(), "项目完成，但未自动备份：项目没有 Git 仓库。")
                return
            remote = self._run_git(["remote"], project, log_path)
            if remote.returncode != 0 or not remote.stdout.strip():
                _append_gui_log(log_path, f"AUTO_GIT_SKIP: no remote stdout={remote.stdout!r} stderr={remote.stderr!r}")
                self.app.notify_desktop(self.title(), "项目完成，但未自动备份：没有 Git 远程仓库。")
                return
            status = self._run_git(["status", "--porcelain"], project, log_path)
            if status.returncode != 0:
                _append_gui_log(log_path, f"AUTO_GIT_STATUS_FAILED: {status.stderr or status.stdout}")
                self.app.notify_desktop(self.title(), "项目完成，但自动备份失败：Git 状态检查失败。")
                return
            if status.stdout.strip():
                add = self._run_git(["add", "-A"], project, log_path)
                if add.returncode != 0:
                    _append_gui_log(log_path, f"AUTO_GIT_ADD_FAILED: {add.stderr or add.stdout}")
                    self.app.notify_desktop(self.title(), "项目完成，但自动备份失败：git add 失败。")
                    return
                stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                commit = self._run_git(["commit", "-m", f"LongRunner backup {stamp}"], project, log_path)
                if commit.returncode != 0:
                    _append_gui_log(log_path, f"AUTO_GIT_COMMIT_FAILED: {commit.stderr or commit.stdout}")
                    self.app.notify_desktop(self.title(), "项目完成，但自动备份失败：git commit 失败。")
                    return
            else:
                _append_gui_log(log_path, "AUTO_GIT_NO_CHANGES: pushing current branch only")
            push = self._run_git(["push", "-u", "origin", "HEAD"], project, log_path, timeout=180)
            if push.returncode != 0:
                _append_gui_log(log_path, f"AUTO_GIT_PUSH_FAILED: {push.stderr or push.stdout}")
                self.app.notify_desktop(self.title(), "项目完成，但自动备份失败：git push 失败。")
                return
            _append_gui_log(log_path, "AUTO_GIT_DONE: committed and pushed")
            self.app.notify_desktop(self.title(), "项目完成，已自动提交并推送到仓库。")
        except Exception as exc:
            _append_gui_log(log_path, f"AUTO_GIT_CRASH: {exc}")
            self.app.notify_desktop(self.title(), "项目完成，但自动备份发生异常。")

    def _stop(self) -> None:
        self.request_stop(show_message=True)

    def request_stop(self, *, show_message: bool = False) -> None:
        if not self.state.running:
            return
        if self.state.stop_event is not None:
            self.state.stop_event.set()
        if self.state.pause_event is not None:
            self.state.pause_event.clear()
        self.state.paused = False
        self.state.stopping = True
        self.state.last_status = "正在停止。"
        self._refresh_status()
        if show_message:
            messagebox.showinfo(self._t("stop_title"), self._t("stop_message"))

    def _pause_takeover(self) -> None:
        self.request_pause_takeover()

    def request_pause_takeover(self) -> None:
        if not self.state.running or self.state.pause_event is None:
            return
        self.state.pause_event.set()
        self.state.paused = True
        self.state.needs_user = True
        self.state.last_status = "已手动暂停。"
        self._refresh_status()

    def _resume_run(self) -> None:
        self.request_resume_run()

    def request_resume_run(self) -> None:
        if self.state.pause_event is not None:
            self.state.pause_event.clear()
        self.state.paused = False
        self.state.needs_user = False
        self.state.last_status = "继续运行。"
        self._refresh_status()

    def _help_content(self) -> tuple[str, str]:
        lang = self.app.language_var.get()
        if _is_traditional_language(lang):
            return (
                "Codex LongRunner 使用说明",
                "Codex LongRunner 用法\n\n"
                "1. 选择包含 AGENTS.md 的项目根目录。\n"
                "2. 首次使用前在 PowerShell 执行 codex --version；能看到版本号表示本机 codex CLI 可用。\n"
                "3. 计划内容可直接输入方案、需求文档或清单；LongRunner 会同时保存原始计划和执行清单。\n"
                "4. 后台模式不占用 Windows 焦点；Windows UI 驱动模式更像人工操作 Codex Desktop，但会占用焦点。\n"
                "5. 选择“计划完成前完全不打扰”时，Codex 只应在当前项目根目录内工作；必须越界时应停止并输出 NEEDS_USER。\n"
                "6. 对话记录默认保存为 conversation.md，也可以自选保存路径并导出 MD/TXT。\n"
                "7. 上下文阈值触发新对话前，LongRunner 会先把新项目知识追加到 AGENTS.md。\n"
                "8. 执行清单全勾后会先做最终审计；若仍有残留问题，会追加回计划继续处理。\n\n"
                "问题反馈：请附截图和日志。\n邮箱：xiaojuner_2005@foxmail.com\n微信：F2280417825",
            )
        if _base_language(lang) == "zh":
            return (
                "Codex LongRunner 使用帮助",
                "Codex LongRunner 用法\n\n"
                "1. 选择包含 AGENTS.md 的项目根目录。\n"
                "2. 首次使用前在 PowerShell 执行 codex --version；能看到版本号表示本机 codex CLI 可用。\n"
                "3. 计划内容可直接输入方案、需求文档或清单；LongRunner 会同时保存原始计划和执行清单。\n"
                "4. 后台模式不占用 Windows 焦点；Windows UI 驱动模式更像人工操作 Codex Desktop，但会占用焦点。\n"
                "5. 选择“计划完成前完全不打扰”时，Codex 只应在当前项目根目录内工作；必须越界时应停止并输出 NEEDS_USER。\n"
                "6. 对话记录默认保存为 conversation.md，也可以自选保存路径并导出 MD/TXT。\n"
                "7. 上下文阈值触发新对话前，LongRunner 会先把新项目知识追加到 AGENTS.md。\n"
                "8. 执行清单全勾后会先做最终审计；若仍有残留问题，会追加回计划继续处理。\n\n"
                "问题反馈：请附截图和日志。\n邮箱：xiaojuner_2005@foxmail.com\n微信：F2280417825",
            )
        return (
            "Codex LongRunner Help",
            "How to use Codex LongRunner\n\n"
            "1. Select a project root that contains AGENTS.md.\n"
            "2. Before first use, run codex --version in PowerShell. Seeing a version means the local codex CLI is available.\n"
            "3. Paste a plan, spec, or checklist. - [ ] syntax is optional. LongRunner saves both the original plan and the execution checklist; Codex treats the original plan as authoritative.\n"
            "4. Background mode does not occupy Windows focus, so you can keep using the computer. The conversation output shows LongRunner prompts, Codex replies, STEP_DONE / NEEDS_USER, the current step, and context usage, but Codex Desktop's native context meter may not always appear.\n"
            "5. Windows UI driver mode behaves more like a human operating Codex Desktop directly, so it is more likely to preserve the native conversation feel and context meter, but it occupies Windows focus and is not suitable while you are actively using the computer.\n"
            "6. Codex Desktop visible mode opens Codex Desktop and drives it through the app-server proxy. It is less focus-hungry than UI driver mode, but threads may appear as custom, so the native context meter may not appear.\n"
            "7. When Do not interrupt is selected, LongRunner tells Codex to work only inside the current project root. Reading, accessing, scanning, or modifying other project roots or files outside the project is forbidden; if that is required, Codex must stop with NEEDS_USER.\n"
            "8. Conversation records default to conversation.md, but you can choose the save path. Use Open conversation to view it, or export MD/TXT.\n"
            "9. Changing model or intelligence during a run does not affect the active run. These controls are locked while running and changes take effect on the next run.\n"
            "10. Before context-threshold rotation, LongRunner appends learned project knowledge to AGENTS.md, then continues in a new conversation.\n"
            "11. When the execution checklist is fully checked, LongRunner runs a final audit first. If real issues remain, it appends new checklist items and continues.\n"
            "12. Pause takeover pauses after the current turn; Continue resumes; Stop run stops after the current turn.\n"
            "13. Removing a project only moves the LongRunner tab to the recycle bin; it does not delete project files.\n\n"
            "Feedback: attach screenshots and logs.\nEmail: xiaojuner_2005@foxmail.com\nWeChat: F2280417825",
        )

    def _show_help(self) -> None:
        title, text = self._help_content()
        win = tk.Toplevel(self.frame)
        win.title(title)
        win.geometry("820x620")
        win.minsize(560, 360)

        body = scrolledtext.ScrolledText(win, wrap="word")
        _configure_text_widget(body)
        body.pack(fill="both", expand=True, padx=12, pady=(12, 8))
        body.insert("1.0", text)
        body.configure(state="disabled")

        btns = ttk.Frame(win)
        btns.pack(fill="x", padx=12, pady=(0, 12))

        status_var = tk.StringVar(value="")

        def copy_help() -> None:
            win.clipboard_clear()
            win.clipboard_append(text)
            status_var.set(self._t("help_copied"))

        ttk.Label(btns, textvariable=status_var, foreground="#444").pack(side="left")
        ttk.Button(btns, text=self._t("copy_help"), command=copy_help).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text=self._t("close"), command=win.destroy).pack(side="right")
        win.focus_force()

    def _refresh_status(self) -> None:
        self.run_btn.configure(state=("disabled" if self.state.running else "normal"))
        self.pause_btn.configure(state=("normal" if self.state.running and not self.state.paused and not self.state.stopping else "disabled"))
        self.resume_btn.configure(state=("normal" if self.state.running and self.state.paused and not self.state.stopping else "disabled"))
        self.stop_btn.configure(state=("normal" if self.state.running else "disabled"))
        self.model_combo.configure(state=("disabled" if self.state.running else "normal"))
        self.effort_combo.configure(state=("disabled" if self.state.running else "readonly"))
        self.fast_mode_chk.configure(state=("disabled" if self.state.running else "normal"))
        self.project_scope_combo.configure(state=("disabled" if self.state.running else "readonly"))
        self.network_access_combo.configure(state=("disabled" if self.state.running else "readonly"))
        self.auto_git_backup_on_done_chk.configure(state=("disabled" if self.state.running else "normal"))
        if self.state.stopping:
            text = self._t("stopping")
        elif self.state.paused:
            text = self._t("paused")
        elif self.state.needs_user:
            text = self.state.last_status or self._t("paused")
        else:
            text = self._t("running") if self.state.running else self._t("idle")
            if not self.state.running and self.state.last_status:
                text = self.state.last_status
        self.status_lbl.configure(text=text)


class LongRunnerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.settings_path = self._get_settings_path()
        settings = self._load_settings()

        self.language_var = tk.StringVar(value=self._load_language_default(settings))
        self.panels: list[ProjectPanel] = []
        recycled = settings.get("recycled_projects")
        self.recycled_projects: list[dict] = recycled if isinstance(recycled, list) else []
        self.proc_status_var = tk.StringVar(value="")
        self.running_count_var = tk.StringVar(value="")
        self.mobile_url_var = tk.StringVar(value="")
        self.mobile_copy_status_var = tk.StringVar(value="")
        self._settings_status_var = tk.StringVar(value="")
        self._settings_dirty = False
        self._perf_lock = threading.Lock()
        self._perf_metrics: dict[str, PerfMetric] = {}
        self._mobile_snapshot_cache: dict = {}
        self._mobile_snapshot_cache_at = 0.0
        self._mobile_snapshot_refresh_pending = False
        self._mobile_snapshot_refresh_requested = False
        self._mobile_snapshot_dirty = True
        self._mobile_snapshot_thread_lock = threading.Lock()
        self._mobile_snapshot_file_cache: dict[str, tuple[str, str]] = {}
        self.mobile_url_raw = ""
        self.global_completion_power_action_var = tk.StringVar(value=_normalize_completion_power_action(settings.get("global_completion_power_action", "")))
        self.global_completion_power_delay_var = tk.IntVar(value=max(0, int(settings.get("global_completion_power_delay_minutes") or 0)))
        self._global_power_action_scheduled = False
        self._global_power_action_lock = threading.Lock()
        self._poll_resume_at = 0.0
        self._restore_light_until = 0.0
        self._process_status_cache = ""
        self._process_status_cache_at = 0.0
        self._process_status_refresh_pending = False
        self._restore_request_poll_pending = False
        self.mobile_server: MobileControlServer | None = None
        self.tray_icon: _WindowsTrayIcon | None = None
        self._hidden_to_tray = False
        self._tray_actions: "queue.Queue[str]" = queue.Queue()
        self._last_restore_request = 0.0
        self._selected_panel_refresh_after_id: str | None = None

        self._configure_stable_theme()
        self._build_ui()
        self.root.after(40, lambda: self._load_projects(settings))
        self.root.after(120, self._start_tray_icon)
        self.root.after(180, self._poll_tray_actions)
        self.root.after(240, self._poll_restore_request)
        self.root.after(320, self._start_process_status_poll)
        self.root.after(500, self._start_mobile_server)

    def _start_mobile_server(self) -> None:
        def worker() -> None:
            try:
                server = MobileControlServer(self)
                server.start()
                urls = getattr(server, "urls", [server.url])

                def apply() -> None:
                    self.mobile_server = server
                    self.mobile_url_raw = urls[0] if urls else server.url
                    self.mobile_url_var.set("手机控制: " + "  |  ".join(urls))

            except Exception as exc:
                message = f"Mobile unavailable: {exc}"

                def apply() -> None:
                    self.mobile_url_raw = ""
                    self.mobile_url_var.set(message)

            try:
                self.root.after(0, apply)
            except Exception as exc:
                _append_app_log(f"WARN: after(0, mobile_apply) failed: {type(exc).__name__}: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _start_tray_icon(self) -> None:
        try:
            icon_path = _resource_path("installer/assets/CodexLongRunner.ico")
            tray = _WindowsTrayIcon(self, icon_path)
            tray.start()
            self.tray_icon = tray
            self.mobile_copy_status_var.set("")
        except Exception as exc:
            self.tray_icon = None
            self.mobile_copy_status_var.set(f"托盘图标启动失败，关闭窗口将直接退出：{exc}")

    def enqueue_tray_action(self, action: str) -> None:
        self._tray_actions.put(action)
        try:
            self.root.after(0, self._poll_tray_actions)
        except Exception as exc:
            _append_app_log(f"WARN: after(0, poll_tray_actions) failed: {type(exc).__name__}: {exc}")

    def _poll_tray_actions(self) -> None:
        handled = 0
        start = time.perf_counter()
        while handled < 20 and (time.perf_counter() - start) * 1000.0 < UI_TASK_BUDGET_MS:
            try:
                action = self._tray_actions.get_nowait()
            except queue.Empty:
                break
            handled += 1
            if action == "restore":
                self.restore_from_tray()
            elif action == "exit":
                self.exit_from_tray()
        self._perf_record("ui.tray_actions", (time.perf_counter() - start) * 1000.0)
        self.root.after(120 if handled else 2000, self._poll_tray_actions)

    def _poll_restore_request(self) -> None:
        if not self._restore_request_poll_pending:
            self._restore_request_poll_pending = True

            def worker() -> None:
                value = 0.0
                try:
                    path = _restore_request_path(self.settings_path)
                    if path.exists():
                        value = float(path.read_text(encoding="utf-8").strip() or "0")
                except Exception:
                    value = 0.0

                def apply() -> None:
                    self._restore_request_poll_pending = False
                    if value > self._last_restore_request:
                        self._last_restore_request = value
                        self.restore_from_tray()

                try:
                    self.root.after(0, apply)
                except Exception:
                    self._restore_request_poll_pending = False
                    self._append_app_log(
                        "restore_request apply scheduling failed",
                        exc_info=True,
                        throttle_key="restore_request_apply_after",
                        throttle_seconds=10.0,
                    )

            threading.Thread(target=worker, daemon=True).start()
        self.root.after(3000, self._poll_restore_request)

    def _get_settings_path(self) -> Path:
        return _default_settings_path()

    def _perf_record(self, name: str, elapsed_ms: float, *, budget_ms: float = UI_TASK_BUDGET_MS) -> None:
        try:
            with self._perf_lock:
                metric = self._perf_metrics.setdefault(name, PerfMetric())
                metric.add(elapsed_ms, budget_ms)
        except Exception as exc:
            _append_app_log(
                f"WARN: perf record failed: {type(exc).__name__}: {exc}",
                key="perf_record",
                min_interval_seconds=30.0,
            )

    def perf_snapshot(self) -> dict[str, dict[str, object]]:
        with self._perf_lock:
            return {name: metric.summary() for name, metric in sorted(self._perf_metrics.items())}

    def _load_settings(self) -> dict:
        try:
            if self.settings_path.exists():
                raw = self.settings_path.read_text(encoding="utf-8-sig")
                data = json.loads(raw)
                return data if isinstance(data, dict) else {}
        except Exception:
            # Fall back to last known-good backup.
            try:
                bak = _settings_backup_path(self.settings_path)
                if bak.exists():
                    data = json.loads(bak.read_text(encoding="utf-8-sig"))
                    return data if isinstance(data, dict) else {}
            except Exception as exc:
                _append_app_log(f"WARN: read settings backup failed: {type(exc).__name__}: {exc}")
            return {}
        return {}

    def _save_settings(self) -> None:
        try:
            for panel in self.panels:
                err = _validate_project_root_path(Path(panel.project_var.get().strip()))
                if err:
                    messagebox.showerror(self._t("error_title"), self._t("invalid_project_root", message=err))
                    return
            data = {
                "language": self.language_var.get().strip() or "zh",
                "global_completion_power_action": _normalize_completion_power_action(self.global_completion_power_action_var.get()),
                "global_completion_power_delay_minutes": int(self.global_completion_power_delay_var.get() or 0),
                "projects": [p.as_settings() for p in self.panels],
                "recycled_projects": self.recycled_projects,
            }
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(data, ensure_ascii=False, indent=2)
            tmp = self.settings_path.with_suffix(self.settings_path.suffix + ".tmp")
            tmp.write_text(payload, encoding="utf-8")
            try:
                bak = _settings_backup_path(self.settings_path)
                if self.settings_path.exists():
                    try:
                        bak.write_text(self.settings_path.read_text(encoding="utf-8-sig"), encoding="utf-8")
                    except Exception as exc:
                        _append_app_log(f"WARN: write settings backup failed: {type(exc).__name__}: {exc}")
            finally:
                tmp.replace(self.settings_path)
            self._settings_dirty = False
            self._settings_status_var.set(self._t("settings_saved"))
            self.root.after(2000, lambda: self._settings_status_var.set(""))
        except Exception:
            _append_app_log("WARN: save settings failed", key="save_settings", min_interval_seconds=30.0, include_traceback=True)

    def mark_settings_dirty(self) -> None:
        self._settings_dirty = True
        self._settings_status_var.set(self._t("settings_unsaved"))

    def save_settings(self) -> None:
        self._save_settings()

    def _load_language_default(self, settings: dict) -> str:
        lang = str(settings.get("language", "")).strip()
        return lang if lang in LANGUAGE_VALUES else "zh"

    def _t(self, key: str, **kwargs: str) -> str:
        lang = self.language_var.get().strip() or "en"
        base_lang = _base_language(lang)
        text = UI_TEXT.get(base_lang, UI_TEXT["en"]).get(key)
        if text is None:
            fallback = FALLBACK_UI_TEXT.get(key)
            if fallback:
                text = fallback.get(base_lang) or fallback.get("en")
        if text is None:
            text = UI_TEXT["en"].get(key, key)
        return text.format(**kwargs)

    def _configure_stable_theme(self) -> None:
        """Use explicit light colors to avoid native ttk black repaint flashes on restore."""
        try:
            self.root.configure(background=UI_BG)
            style = ttk.Style(self.root)
            # Prefer native Windows look; fall back to clam.
            names = set(style.theme_names() or [])
            if os.name == "nt" and "vista" in names:
                style.theme_use("vista")
            elif "clam" in names:
                style.theme_use("clam")
            style.configure(".", background=UI_BG, foreground=UI_FG_TEXT, fieldbackground=UI_CARD)
            style.configure("TFrame", background=UI_BG)
            style.configure("AppShell.TFrame", background=UI_BG)
            style.configure("Toolbar.TFrame", background=UI_CARD, relief="solid", borderwidth=1)
            style.configure("Panel.TFrame", background=UI_CARD, relief="solid", borderwidth=1)
            style.configure("BottomBar.TFrame", background=UI_CARD, relief="solid", borderwidth=1)
            style.configure("TLabel", background=UI_BG, foreground=UI_FG_TEXT)
            style.configure("Toolbar.TLabel", background=UI_CARD, foreground=UI_FG_TEXT)
            style.configure("Muted.TLabel", background=UI_CARD, foreground=UI_MUTED)
            style.configure("Panel.TLabel", background=UI_CARD, foreground=UI_FG_TEXT)
            style.configure("TButton", background="#ffffff", foreground=UI_FG_TEXT, padding=(12, 7), borderwidth=1, relief="solid")
            style.map(
                "TButton",
                background=[("active", "#f8fafc"), ("disabled", "#f3f4f6")],
                foreground=[("disabled", "#98a2b3")],
            )
            # Keep a separate style name for "primary" buttons, but still neutral (no blue).
            style.configure("Accent.TButton", background="#111827", foreground="#ffffff", padding=(12, 7), borderwidth=1, relief="solid")
            style.map("Accent.TButton", background=[("active", "#0b1220"), ("disabled", "#9ca3af")])
            style.configure("TCheckbutton", background=UI_CARD, foreground=UI_FG_TEXT)
            style.configure("TEntry", fieldbackground=UI_CARD, foreground=UI_FG_TEXT, bordercolor=UI_BORDER, lightcolor=UI_BORDER, darkcolor=UI_BORDER)
            style.configure("TCombobox", fieldbackground=UI_CARD, foreground=UI_FG_TEXT, background=UI_CARD, bordercolor=UI_BORDER, lightcolor=UI_BORDER, darkcolor=UI_BORDER)
            style.configure("TSpinbox", fieldbackground=UI_CARD, foreground=UI_FG_TEXT, background=UI_CARD, bordercolor=UI_BORDER, lightcolor=UI_BORDER, darkcolor=UI_BORDER)
            style.configure("TNotebook", background=UI_BG, borderwidth=0)
            style.configure("TNotebook.Tab", background=UI_PANEL, foreground=UI_MUTED, padding=(14, 7))
            style.map(
                "TNotebook.Tab",
                background=[("selected", UI_CARD), ("active", UI_ACCENT_SOFT)],
                foreground=[("selected", UI_FG_TEXT), ("active", UI_FG_TEXT)],
            )
        except Exception:
            _append_app_log("WARN: ttk style map failed", key="style_map", min_interval_seconds=60.0)

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        self.root.bind("<Map>", self._on_window_mapped, add="+")
        self.root.bind("<Unmap>", self._on_window_unmapped, add="+")

        main = ttk.Frame(self.root, style="AppShell.TFrame")
        main.pack(fill="both", expand=True, padx=16, pady=14)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)

        top = ttk.Frame(main, style="Toolbar.TFrame", padding=(10, 8))
        top.pack(fill="x", padx=16, pady=(14, 8))

        self.version_label = ttk.Label(top, text=f"v{APP_VERSION}", style="Muted.TLabel")
        self.version_label.pack(side="left", padx=(2, 10), pady=3)

        self.language_label = ttk.Label(top, text="", style="Toolbar.TLabel")
        self.language_label.pack(side="left", **pad)
        self.language_combo = ttk.Combobox(top, values=[LANGUAGE_LABELS[code] for code in LANGUAGE_VALUES], state="readonly", width=16)
        self.language_combo.pack(side="left", **pad)
        self.language_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_language_changed())

        self.add_btn = ttk.Button(top, text="", command=self._add_project, style="TButton")
        self.add_btn.pack(side="left", **pad)
        self.remove_btn = ttk.Button(top, text="", command=self._remove_project)
        self.remove_btn.pack(side="left", **pad)
        self.recycle_btn = ttk.Button(top, text="", command=self._show_recycle_bin)
        self.recycle_btn.pack(side="left", **pad)
        self.running_count_label = ttk.Label(top, textvariable=self.running_count_var, style="Muted.TLabel")
        self.running_count_label.pack(side="left", padx=(18, 6), pady=6)
        self.pause_all_btn = ttk.Button(top, text="", command=lambda: self._control_panels(self._running_panels(), "pause"))
        self.pause_all_btn.pack(side="left", padx=(10, 4), pady=6)
        self.resume_all_btn = ttk.Button(top, text="", command=lambda: self._control_panels(self._running_panels(), "resume"))
        self.resume_all_btn.pack(side="left", padx=4, pady=6)
        self.stop_all_btn = ttk.Button(top, text="", command=lambda: self._control_panels(self._running_panels(), "stop"))
        self.stop_all_btn.pack(side="left", padx=4, pady=6)
        self.process_manager_btn = ttk.Button(top, text="", command=self._show_process_manager, width=18)
        self.process_manager_btn.pack(side="right", padx=(6, 10), pady=6)
        self.save_settings_btn = ttk.Button(top, text="", command=self.save_settings, width=12)
        self.save_settings_btn.pack(side="right", padx=(6, 0), pady=6)
        self.mobile_btn = ttk.Button(top, text="", command=self._copy_mobile_url, width=12)
        self.mobile_btn.pack(side="right", padx=(6, 0), pady=6)
        self.refresh_all_btn = ttk.Button(top, text="", command=self._refresh_all_panels, width=12, style="TButton")
        self.refresh_all_btn.pack(side="right", padx=(6, 0), pady=6)

        global_power = ttk.Frame(main, style="Toolbar.TFrame", padding=(10, 6))
        global_power.pack(fill="x", padx=16, pady=(0, 10))
        gp_pad = {"padx": 8, "pady": 3}
        self.global_completion_power_action_label = ttk.Label(global_power, text="", style="Toolbar.TLabel")
        self.global_completion_power_action_label.pack(side="left", **gp_pad)
        self.global_completion_power_action_combo = ttk.Combobox(global_power, state="readonly", width=22)
        self.global_completion_power_action_combo.pack(side="left", padx=(0, 10), pady=(0, 6))
        self.global_completion_power_action_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_global_completion_power_action_selected())
        self.global_completion_power_delay_label = ttk.Label(global_power, text="", style="Toolbar.TLabel")
        self.global_completion_power_delay_label.pack(side="left", pady=3)
        self.global_completion_power_delay_spin = ttk.Spinbox(global_power, from_=0, to=1440, textvariable=self.global_completion_power_delay_var, width=8)
        self.global_completion_power_delay_spin.pack(side="left", padx=(8, 0), pady=(0, 6))
        self.global_completion_power_delay_spin.bind("<FocusOut>", lambda _event: self.mark_settings_dirty())
        self.global_completion_power_delay_spin.bind("<Return>", lambda _event: self.mark_settings_dirty())

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self.notebook.bind("<<NotebookTabChanged>>", lambda _event: self._refresh_selected_panel_light())

        # Bottom status bar: show which LongRunner processes/panels are running.
        bottom = ttk.Frame(main, style="BottomBar.TFrame", padding=(10, 7))
        bottom.pack(fill="x", padx=16, pady=(0, 12))
        self.mobile_status_label = ttk.Label(bottom, textvariable=self.mobile_url_var, foreground=UI_ACCENT, anchor="w")
        self.mobile_status_label.pack(fill="x", padx=10, pady=(0, 2))
        self.mobile_status_label.configure(cursor="hand2")
        self.mobile_status_label.bind("<Button-1>", lambda _event: self._copy_mobile_url())
        self.mobile_copy_status_label = ttk.Label(bottom, textvariable=self.mobile_copy_status_var, foreground="#0f766e", anchor="w")
        self.mobile_copy_status_label.pack(fill="x", padx=10, pady=(0, 2))
        self.settings_status_label = ttk.Label(bottom, textvariable=self._settings_status_var, foreground="#b45309", anchor="w")
        self.settings_status_label.pack(fill="x", padx=10, pady=(0, 2))
        self.proc_status_label = ttk.Label(bottom, textvariable=self.proc_status_var, style="Muted.TLabel", anchor="w")
        self.proc_status_label.pack(fill="x", padx=10, pady=(0, 2))

        self.root.geometry("1220x820")
        self._apply_language()

    def _on_window_mapped(self, event: tk.Event) -> None:
        if event.widget is self.root:
            now = time.monotonic()
            self._poll_resume_at = now + 1.5
            self._restore_light_until = now + 2.5
            self._schedule_restore_redraw()

    def _on_window_unmapped(self, event: tk.Event) -> None:
        if event.widget is self.root:
            self._poll_resume_at = time.monotonic() + 1.5

    def is_ready_for_polling(self) -> bool:
        try:
            if self.root.state() == "iconic":
                return False
        except Exception:
            return False
        # When LongRunner is not foreground and nothing is running, reduce background impact.
        if not self.is_window_foreground() and not self._running_panels():
            return False
        return time.monotonic() >= self._poll_resume_at

    def is_window_foreground(self) -> bool:
        try:
            if os.name != "nt":
                return True
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            return bool(hwnd) and int(hwnd) == int(self.root.winfo_id())
        except Exception:
            return True

    def is_restore_light_phase(self) -> bool:
        return time.monotonic() < self._restore_light_until

    def is_panel_visible(self, panel: ProjectPanel) -> bool:
        try:
            return self.notebook.select() == str(panel.frame)
        except Exception:
            return False

    def _schedule_restore_redraw(self) -> None:
        self.root.after(180, self._force_restore_redraw)

    def _force_restore_redraw(self) -> None:
        try:
            if self.root.state() == "iconic":
                return
            self.root.configure(background=UI_BG)
        except Exception:
            _append_app_log("WARN: force restore redraw failed", key="force_restore_redraw", min_interval_seconds=30.0)

    def _apply_language(self) -> None:
        self.root.title(f"{self._t('window_title')} v{APP_VERSION}")
        self.version_label.configure(text=f"v{APP_VERSION}")
        self.language_label.configure(text=self._t("language"))
        self.language_combo.set(LANGUAGE_LABELS.get(self.language_var.get(), LANGUAGE_LABELS["zh"]))
        self.add_btn.configure(text=self._t("add_project"))
        self.remove_btn.configure(text=self._t("remove_project"))
        self.recycle_btn.configure(text=self._t("recycle_bin"))
        self.pause_all_btn.configure(text=self._t("pause_all"))
        self.resume_all_btn.configure(text=self._t("resume_all"))
        self.stop_all_btn.configure(text=self._t("stop_all"))
        process_text = self._t("process_manager")
        self.process_manager_btn.configure(text=process_text, width=max(18, len(process_text) + 4))
        self.save_settings_btn.configure(text=self._t("save_settings"))
        self.mobile_btn.configure(text=self._t("mobile_control"))
        self.refresh_all_btn.configure(text=self._t("refresh_all"))
        self.global_completion_power_action_label.configure(text=self._t("global_completion_power_action"))
        self.global_completion_power_delay_label.configure(text=self._t("global_completion_power_delay"))
        self._refresh_global_completion_power_action_combo()
        for p in self.panels:
            p._apply_language()
        try:
            self._refresh_global_process_controls()
        except Exception:
            _append_app_log(
                "WARN: refresh global process controls failed",
                key="refresh_global_process_controls",
                min_interval_seconds=30.0,
                include_traceback=True,
            )

    def _on_language_changed(self) -> None:
        selected = self.language_combo.get().strip()
        lang = LANGUAGE_CODES_BY_LABEL.get(selected, selected)
        if lang not in LANGUAGE_VALUES:
            lang = "en"
        self.language_var.set(lang)
        self._apply_language()
        self.mark_settings_dirty()

    def _refresh_all_panels(self) -> None:
        selected = None
        try:
            selected = self.notebook.select()
        except Exception:
            selected = None
        for panel in self.panels:
            try:
                if selected and str(panel.frame) == selected:
                    panel.refresh_visible_panel()
                else:
                    panel._lazy_dirty = True
            except Exception:
                _append_app_log("WARN: refresh panel failed", key="refresh_panel", min_interval_seconds=30.0)
        self._refresh_global_process_controls()

    def _refresh_selected_panel_light(self) -> None:
        if self._selected_panel_refresh_after_id:
            try:
                self.root.after_cancel(self._selected_panel_refresh_after_id)
            except Exception:
                _append_app_log("WARN: after_cancel failed", key="after_cancel", min_interval_seconds=30.0)
            self._selected_panel_refresh_after_id = None

        def refresh() -> None:
            self._selected_panel_refresh_after_id = None
            if self.is_restore_light_phase():
                self._selected_panel_refresh_after_id = self.root.after(800, refresh)
                return
            try:
                selected = self.notebook.select()
                for panel in self.panels:
                    if str(panel.frame) == selected:
                        panel.refresh_visible_panel()
                        break
            except Exception:
                _append_app_log(
                    "WARN: refresh selected panel failed",
                    key="refresh_selected_panel",
                    min_interval_seconds=30.0,
                    include_traceback=True,
                )

        try:
            for panel in self.panels:
                panel._lazy_dirty = True
        except Exception as exc:
            _append_app_log(f"WARN: mark panels dirty failed: {type(exc).__name__}: {exc}")
        self._selected_panel_refresh_after_id = self.root.after(420, refresh)

    def _global_completion_power_action_label(self, action: str) -> str:
        labels = COMPLETION_POWER_ACTION_LABELS[_normalize_completion_power_action(action)]
        return labels.get(_base_language(self.language_var.get())) or labels.get("en") or action

    def _refresh_global_completion_power_action_combo(self) -> None:
        labels = [self._global_completion_power_action_label(action) for action in COMPLETION_POWER_ACTION_VALUES]
        self.global_completion_power_action_combo.configure(values=labels)
        self.global_completion_power_action_combo.set(self._global_completion_power_action_label(self.global_completion_power_action_var.get()))

    def _on_global_completion_power_action_selected(self) -> None:
        selected = self.global_completion_power_action_combo.get().strip()
        for action in COMPLETION_POWER_ACTION_VALUES:
            if selected == self._global_completion_power_action_label(action):
                self.global_completion_power_action_var.set(action)
                break
        self.mark_settings_dirty()

    def _copy_mobile_url(self) -> None:
        url = self.mobile_url_raw.strip()
        if not url:
            text = self.mobile_url_var.get().strip()
            match = re.search(r"https?://\S+", text)
            url = match.group(0) if match else ""
        if not url or url.lower().startswith("mobile unavailable"):
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(url)
        self.mobile_copy_status_var.set("已复制手机控制链接；如果打不开，请尝试状态栏里的其他地址")
        self.root.after(2500, lambda: self.mobile_copy_status_var.set(""))

    def hide_to_tray(self) -> None:
        if self.tray_icon is None:
            messagebox.showwarning("Codex LongRunner", "托盘图标没有启动，无法隐藏到后台。本次将直接退出，避免后台残留占用新版启动。")
            self.exit_from_tray()
            return
        self._hidden_to_tray = True
        self.root.withdraw()
        self.mobile_copy_status_var.set(self._t("tray_hidden"))
        self.root.after(2500, lambda: self.mobile_copy_status_var.set(""))
        if self.tray_icon is not None:
            self.tray_icon.notify(self._t("window_title"), self._t("tray_hidden"))

    def restore_from_tray(self) -> None:
        self._hidden_to_tray = False
        now = time.monotonic()
        self._poll_resume_at = now + 1.5
        self._restore_light_until = now + 2.5
        self.root.deiconify()
        try:
            self.root.state("normal")
        except Exception as exc:
            _append_app_log(f"WARN: root.state('normal') failed: {type(exc).__name__}: {exc}")
        self.root.after(180, self.root.lift)

    def exit_from_tray(self) -> None:
        self.shutdown()
        self.root.destroy()

    def notify_desktop(self, title: str, message: str) -> None:
        if self.tray_icon is not None:
            self.tray_icon.notify(title, message)

    def _run_on_ui_thread(self, func):
        done = threading.Event()
        result: dict[str, object] = {}

        def invoke() -> None:
            try:
                result["value"] = func()
            except BaseException as exc:
                result["error"] = exc
            finally:
                done.set()

        self.root.after(0, invoke)
        done.wait(timeout=10)
        if not done.is_set():
            raise RuntimeError("LongRunner UI did not respond")
        if "error" in result:
            raise result["error"]  # type: ignore[misc]
        return result.get("value")

    def mobile_snapshot(self) -> dict:
        if self._mobile_snapshot_cache:
            # Keep HTTP path read-only and avoid synchronous recompute from API polling.
            if self._mobile_snapshot_dirty:
                self._schedule_mobile_snapshot_refresh()
            return dict(self._mobile_snapshot_cache)
        if self._mobile_snapshot_dirty:
            self._schedule_mobile_snapshot_refresh()
        return {"projects": [], "running_count": 0}

    def _refresh_mobile_snapshot_summary(self) -> None:
        start = time.perf_counter()
        projects = list(self.panels)
        status_labels = {
            "idle": self._t("idle"),
            "running": self._t("status_running"),
            "paused": self._t("status_paused"),
            "stopping": self._t("status_stopping"),
        }
        snapshot_projects: list[dict] = []
        running_count = 0
        for index, panel in enumerate(projects):
            status = "idle"
            status_label = status_labels["idle"]
            if panel.state.stopping:
                status = "stopping"
                status_label = status_labels["stopping"]
            elif panel.state.paused:
                status = "paused"
                status_label = status_labels["paused"]
            elif panel.state.running:
                status = "running"
                status_label = status_labels["running"]
                running_count += 1
            elif panel.state.needs_user:
                status = "paused"
                status_label = self._t("status_paused")
            snapshot_projects.append(
                {
                    "index": index,
                    "title": panel.title(),
                    "project_root": panel.project_var.get().strip(),
                    "plan_file": panel.plan_var.get().strip() or "plan.md",
                    "running": bool(panel.state.running),
                    "paused": bool(panel.state.paused),
                    "stopping": bool(panel.state.stopping),
                    "needs_user": bool(panel.state.needs_user or panel.state.paused),
                    "status": status,
                    "status_label": status_label,
                    "last_status": panel.state.last_status,
                    "context_usage": panel.context_usage_value_var.get().strip(),
                    "conversation_tail": "",
                    "has_detail": bool(panel._conversation_file_text_cache or panel._conversation_widget_text_cache),
                }
            )
        self._mobile_snapshot_cache = {"projects": snapshot_projects, "running_count": running_count}
        self._mobile_snapshot_cache_at = time.monotonic()
        self._mobile_snapshot_dirty = False
        self._perf_record("status.mobile_summary", (time.perf_counter() - start) * 1000.0)

    def mobile_project_detail(self, index: int) -> dict:
        def collect() -> dict:
            if index < 0 or index >= len(self.panels):
                raise ValueError("bad project index")
            panel = self.panels[index]
            text = panel._conversation_file_text_cache or panel._current_conversation_text()
            if len(text) > MOBILE_DETAIL_LIMIT_CHARS:
                text = "...\n" + text[-MOBILE_DETAIL_LIMIT_CHARS:]
            return {
                "index": index,
                "title": panel.title(),
                "conversation_tail": text,
                    "last_status": panel.state.last_status,
                    "context_usage": panel.context_usage_value_var.get().strip(),
            }

        return self._run_on_ui_thread(collect)  # type: ignore[return-value]

    def mobile_control(self, index: int, action: str) -> dict:
        def control() -> dict:
            if index < 0 or index >= len(self.panels):
                raise ValueError("bad project index")
            panel = self.panels[index]
            if action == "run":
                panel._run()
            elif action == "pause":
                panel.request_pause_takeover()
            elif action == "resume":
                if panel.state.running:
                    panel.request_resume_run()
                elif panel.state.needs_user:
                    panel.state.needs_user = False
                    panel._run()
            elif action == "stop":
                panel.request_stop(show_message=False)
                panel.state.needs_user = False
            else:
                raise ValueError("bad action")
            return {"ok": True}

        return self._run_on_ui_thread(control)  # type: ignore[return-value]

    def _load_projects(self, settings: dict) -> None:
        start = time.perf_counter()
        try:
            projects = settings.get("projects")
            if not isinstance(projects, list) or not projects:
                projects = [
                    {
                        "project_root": str(Path.cwd()),
                        "plan_file": "plan.md",
                        "session_name_mode": DEFAULT_SESSION_NAME_MODE,
                        "session_name": "LawFirmCRM",
                        "session_number": 1,
                        "threshold_pct": DEFAULT_THRESHOLD_PCT,
                        "log_file": str(Path.cwd() / "tools" / "codex-longrunner" / ".longrunner" / "run.log"),
                        "conversation_file": "",
                        "preflight_summary": True,
                        "run_mode": "background",
                        "model": DEFAULT_MODEL,
                        "effort": "medium",
                        "confirm_policy": DEFAULT_CONFIRM_POLICY,
                        "project_scope": "outside_readonly",
                        "outside_scope_conflict": DEFAULT_OUTSIDE_SCOPE_CONFLICT,
                        "network_access": DEFAULT_NETWORK_ACCESS,
                        "simple_mode": DEFAULT_SIMPLE_MODE,
                        "notify_on_plan_done": DEFAULT_NOTIFY_ON_PLAN_DONE,
                        "notify_on_needs_user": DEFAULT_NOTIFY_ON_NEEDS_USER,
                        "auto_git_backup_on_done": DEFAULT_AUTO_GIT_BACKUP_ON_DONE,
                        "fast_mode": DEFAULT_FAST_MODE,
                        "plan_inline": "",
                    }
                ]

            valid_projects = [proj for proj in projects if isinstance(proj, dict)]
            if not valid_projects:
                valid_projects = list(projects)

            # Sanitize project roots loaded from settings: avoid dist/ as root.
            auto_fixed: list[tuple[str, str]] = []
            for proj in valid_projects:
                try:
                    root_text = str(proj.get("project_root", "")).strip()
                    if root_text:
                        fixed = _autofix_project_root(Path(root_text))
                        if str(fixed) != root_text:
                            auto_fixed.append((root_text, str(fixed)))
                            proj["project_root"] = str(fixed)
                except Exception:
                    _append_app_log("WARN: autofix project root failed", key="autofix_project_root", min_interval_seconds=30.0)

            if auto_fixed:
                try:
                    msg = "已自动修正项目根目录（不要选 dist/build）： " + "；".join(f"{old} -> {new}" for old, new in auto_fixed[:2])
                    if len(auto_fixed) > 2:
                        msg += f" …共 {len(auto_fixed)} 项"
                    self._settings_status_var.set(msg)
                    self.root.after(8000, lambda: self._settings_status_var.set(""))
                except Exception:
                    _append_app_log("WARN: set settings status failed", key="settings_status", min_interval_seconds=30.0)

            self._bulk_loading_projects = True
            first = valid_projects[:1]
            remaining = valid_projects[1:]
            for proj in first:
                self._add_project(initial=proj, save=False)
            self._bulk_loading_projects = False
            self._apply_language()
            self._sync_tab_titles()
            self._refresh_global_process_controls()
            self._perf_record("startup.load_first_project", (time.perf_counter() - start) * 1000.0)
            if remaining:
                self.root.after(PROJECT_LOAD_BATCH_MS, lambda: self._load_projects_batch(remaining))
        except Exception as exc:
            # Never start with an empty UI due to a load exception.
            try:
                self._settings_status_var.set(f"加载项目失败：{exc}")
            except Exception:
                _append_app_log("WARN: set load projects failed status failed", key="load_projects_status", min_interval_seconds=30.0)
            try:
                self._bulk_loading_projects = False
                self._add_project(initial=None, save=False)
                self._apply_language()
                self._sync_tab_titles()
                self._refresh_global_process_controls()
            except Exception:
                _append_app_log("WARN: recover from load projects failure failed", key="load_projects_recover", min_interval_seconds=30.0)

    def _load_projects_batch(self, projects: list[dict]) -> None:
        if not projects:
            self._sync_tab_titles()
            self._refresh_global_process_controls()
            return
        start = time.perf_counter()
        self._bulk_loading_projects = True
        try:
            self._add_project(initial=projects[0], save=False)
        finally:
            self._bulk_loading_projects = False
        self._sync_tab_titles()
        self._perf_record("startup.load_project_batch", (time.perf_counter() - start) * 1000.0)
        self.root.after(PROJECT_LOAD_BATCH_MS, lambda: self._load_projects_batch(projects[1:]))

    def _add_project(self, *, initial: dict | None = None, save: bool = True) -> None:
        proj = initial or {
            "project_root": str(Path.cwd()),
            "plan_file": "plan.md",
            "session_name_mode": DEFAULT_SESSION_NAME_MODE,
            "session_name": f"Project{len(self.panels) + 1}",
            "session_number": 1,
            "threshold_pct": DEFAULT_THRESHOLD_PCT,
            "log_file": str(Path.cwd() / "tools" / "codex-longrunner" / ".longrunner" / "run.log"),
            "conversation_file": "",
            "preflight_summary": True,
            "run_mode": "background",
            "model": DEFAULT_MODEL,
            "effort": "medium",
            "confirm_policy": DEFAULT_CONFIRM_POLICY,
            "project_scope": "outside_readonly",
            "outside_scope_conflict": DEFAULT_OUTSIDE_SCOPE_CONFLICT,
            "network_access": DEFAULT_NETWORK_ACCESS,
            "simple_mode": DEFAULT_SIMPLE_MODE,
            "notify_on_plan_done": DEFAULT_NOTIFY_ON_PLAN_DONE,
            "notify_on_needs_user": DEFAULT_NOTIFY_ON_NEEDS_USER,
            "auto_git_backup_on_done": DEFAULT_AUTO_GIT_BACKUP_ON_DONE,
            "fast_mode": DEFAULT_FAST_MODE,
            "plan_inline": "",
        }
        panel = ProjectPanel(self, self.notebook, proj)
        self.panels.append(panel)
        self.notebook.add(panel.frame, text=panel.title())
        self.notebook.select(panel.frame)
        if not getattr(self, "_bulk_loading_projects", False):
            self._apply_language()
            self._sync_tab_titles()
            self._refresh_global_process_controls()
        if save:
            self._save_settings()

    def _remove_project(self) -> None:
        idx = self.notebook.index(self.notebook.select())
        panel = self.panels[idx]
        if panel.state.running:
            messagebox.showinfo(self._t("error_title"), self._t("remove_running"))
            return
        self.recycled_projects.append(panel.as_settings())
        self.notebook.forget(panel.frame)
        self.panels.pop(idx)
        if not self.panels:
            self._add_project(save=False)
        self._sync_tab_titles()
        self._save_settings()

    def _show_recycle_bin(self) -> None:
        if not self.recycled_projects:
            messagebox.showinfo(self._t("recycle_bin"), self._t("empty_recycle_bin"))
            return

        win = tk.Toplevel(self.root)
        win.title(self._t("recycle_bin"))
        win.geometry("620x320")
        frame = ttk.Frame(win)
        frame.pack(fill="both", expand=True, padx=10, pady=10)
        listbox = tk.Listbox(frame, height=10)
        listbox.pack(fill="both", expand=True)
        for item in self.recycled_projects:
            name = str(item.get("session_name") or Path(str(item.get("project_root") or "")).name or "Project")
            root = str(item.get("project_root") or "")
            listbox.insert("end", f"{name}  |  {root}")

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=(10, 0))

        def restore_selected() -> None:
            sel = listbox.curselection()
            if not sel:
                return
            index = int(sel[0])
            item = self.recycled_projects.pop(index)
            self._add_project(initial=item, save=False)
            self._sync_tab_titles()
            self._save_settings()
            win.destroy()

        ttk.Button(btns, text=self._t("restore_project"), command=restore_selected).pack(side="left")
        ttk.Button(btns, text=self._t("close"), command=win.destroy).pack(side="right")

    def _sync_tab_titles(self) -> None:
        for i, p in enumerate(self.panels):
            self.notebook.tab(i, text=p.title())

    def _running_panels(self) -> list[ProjectPanel]:
        return [panel for panel in self.panels if panel.state.running]

    def _control_panels(self, panels: list[ProjectPanel], action: str) -> None:
        for panel in panels:
            if action == "pause":
                panel.request_pause_takeover()
            elif action == "resume":
                panel.request_resume_run()
            elif action == "stop":
                panel.request_stop(show_message=False)
        self._refresh_global_process_controls()

    def _refresh_global_process_controls(self) -> None:
        running = self._running_panels()
        count = len(running)
        self.running_count_var.set(self._t("running_count", count=str(count)))
        any_running = count > 0
        any_paused = any(panel.state.paused for panel in running)
        any_active = any(not panel.state.paused and not panel.state.stopping for panel in running)
        self.pause_all_btn.configure(state=("normal" if any_active else "disabled"))
        self.resume_all_btn.configure(state=("normal" if any_paused else "disabled"))
        self.stop_all_btn.configure(state=("normal" if any_running else "disabled"))
        self.process_manager_btn.configure(state=("normal" if any_running else "disabled"))
        # Mark snapshot dirty and refresh lazily in background to avoid blocking Tk thread.
        self._mobile_snapshot_dirty = True
        self._schedule_mobile_snapshot_refresh()

    def _show_process_manager(self) -> None:
        running = self._running_panels()
        if not running:
            messagebox.showinfo(self._t("process_manager"), self._t("no_running_projects"))
            return

        win = tk.Toplevel(self.root)
        win.title(self._t("process_manager"))
        win.geometry("760x380")
        frame = ttk.Frame(win)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        ttk.Label(frame, text=self._t("select_projects_hint")).pack(anchor="w", pady=(0, 8))

        rows = ttk.Frame(frame)
        rows.pack(fill="both", expand=True)
        selected: list[tuple[tk.BooleanVar, ProjectPanel]] = []
        for panel in running:
            var = tk.BooleanVar(value=True)
            selected.append((var, panel))
            status = self._t("status_paused") if panel.state.paused else (self._t("status_stopping") if panel.state.stopping else self._t("status_running"))
            text = f"{panel.title()}  [{status}]"
            ttk.Checkbutton(rows, text=text, variable=var).pack(anchor="w", pady=3)

        def checked_panels() -> list[ProjectPanel]:
            return [panel for var, panel in selected if var.get()]

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text=self._t("pause_selected"), command=lambda: self._control_panels(checked_panels(), "pause")).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text=self._t("resume_selected"), command=lambda: self._control_panels(checked_panels(), "resume")).pack(side="left", padx=6)
        ttk.Button(btns, text=self._t("stop_selected"), command=lambda: self._control_panels(checked_panels(), "stop")).pack(side="left", padx=6)
        ttk.Button(btns, text=self._t("pause_all"), command=lambda: self._control_panels(running, "pause")).pack(side="left", padx=(18, 6))
        ttk.Button(btns, text=self._t("resume_all"), command=lambda: self._control_panels(running, "resume")).pack(side="left", padx=6)
        ttk.Button(btns, text=self._t("stop_all"), command=lambda: self._control_panels(running, "stop")).pack(side="left", padx=6)
        ttk.Button(btns, text=self._t("close"), command=win.destroy).pack(side="right")

    def _start_process_status_poll(self) -> None:
        def tick() -> None:
            try:
                running = self._running_panels()
                if self.is_ready_for_polling() and running:
                    self._refresh_process_status_async()
                if self.is_ready_for_polling() and (running or self.is_window_foreground()):
                    self._refresh_global_process_controls()
            except Exception:
                # Never let UI break because status polling failed, but do not swallow silently.
                self._append_app_log("process_status_poll failed", exc_info=True, throttle_key="process_status_poll", throttle_seconds=10.0)
            delay = PROCESS_STATUS_POLL_MS
            if not self.is_ready_for_polling() or self.is_restore_light_phase():
                delay = max(delay, PROCESS_STATUS_POLL_MS * 2)
            elif not self._running_panels():
                delay = max(delay, PROCESS_STATUS_POLL_MS * 3)
            self.root.after(delay, tick)

        self.root.after(1200, tick)

    def _refresh_process_status_async(self) -> None:
        if not self._running_panels():
            # Avoid tasklist calls when nothing is running; keep cached summary text.
            self._process_status_cache = self._t("process_status", panels="-", pids="-")
            self.proc_status_var.set(self._process_status_cache)
            self._process_status_cache_at = time.monotonic()
            return
        if self._process_status_refresh_pending:
            return
        self._process_status_refresh_pending = True
        panels_text = " / ".join(p.title() for p in self.panels if getattr(p.state, "running", False)) or "-"

        def worker() -> None:
            start = time.perf_counter()
            pids_text = self._get_codex_longrunner_pids_text()
            text = self._t("process_status", panels=panels_text, pids=pids_text)
            elapsed_ms = (time.perf_counter() - start) * 1000.0

            def apply() -> None:
                ui_start = time.perf_counter()
                self._process_status_refresh_pending = False
                self._process_status_cache = text
                self._process_status_cache_at = time.monotonic()
                self.proc_status_var.set(text)
                self._perf_record("scan.process_status", elapsed_ms)
                self._perf_record("ui.process_status_apply", (time.perf_counter() - ui_start) * 1000.0)

            try:
                self.root.after(0, apply)
            except Exception:
                self._process_status_refresh_pending = False
                self._append_app_log(
                    "process_status apply scheduling failed",
                    exc_info=True,
                    throttle_key="process_status_apply_after",
                    throttle_seconds=10.0,
                )

        threading.Thread(target=worker, daemon=True).start()

    def _build_process_status_text(self) -> str:
        return self._process_status_cache or self._t("process_status", panels="-", pids="-")

    def _get_codex_longrunner_pids_text(self) -> str:
        # Use tasklist so this works without extra dependencies (psutil).
        creationflags = 0
        try:
            if os.name == "nt":
                creationflags = subprocess.CREATE_NO_WINDOW
        except Exception:
            creationflags = 0

        try:
            proc = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq CodexLongRunner*.exe", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )
        except Exception:
            return "?"

        out = (proc.stdout or "").strip()
        if not out or "INFO:" in out:
            return "-"

        # CSV lines: "CodexLongRunner.exe","1234","Console","1","12,345 K"
        pids: list[str] = []
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            # naive CSV split is fine here because tasklist fields are simple and quoted
            parts = [p.strip().strip('"') for p in line.split('","')]
            image_name = parts[0].lower()
            if len(parts) >= 2 and image_name.startswith("codexlongrunner") and image_name.endswith(".exe"):
                pid = parts[1].strip().strip('"')
                if pid.isdigit():
                    pids.append(pid)
        return ",".join(pids) if pids else "-"

    def _all_projects_stopped(self) -> bool:
        return all(not p.state.running and not p.state.stopping for p in self.panels)

    def _schedule_global_completion_power_action_worker(self, action: str, delay_minutes: int) -> None:
        delay_seconds = max(0, int(delay_minutes)) * 60
        if delay_seconds:
            threading.Event().wait(delay_seconds)
        try:
            if action == "sleep":
                subprocess.run(
                    ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                    check=False,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            elif action == "shutdown":
                subprocess.run(
                    ["shutdown.exe", "/s", "/t", "0"],
                    check=False,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
        finally:
            with self._global_power_action_lock:
                self._global_power_action_scheduled = False

    def _maybe_schedule_global_completion_power_action(self) -> None:
        action = _normalize_completion_power_action(self.global_completion_power_action_var.get())
        if action == "none":
            return
        if not self._all_projects_stopped():
            return
        with self._global_power_action_lock:
            if self._global_power_action_scheduled:
                return
            self._global_power_action_scheduled = True
        delay_minutes = max(0, int(self.global_completion_power_delay_var.get() or 0))
        threading.Thread(
            target=self._schedule_global_completion_power_action_worker,
            args=(action, delay_minutes),
            daemon=True,
        ).start()

    def shutdown(self) -> None:
        try:
            if self.mobile_server is not None:
                self.mobile_server.stop()
        except Exception as exc:
            _append_app_log(f"WARN: mobile server stop failed: {type(exc).__name__}: {exc}")
        try:
            if self.tray_icon is not None:
                self.tray_icon.stop()
        except Exception as exc:
            _append_app_log(f"WARN: tray icon stop failed: {type(exc).__name__}: {exc}")


def main() -> None:
    _enable_faulthandler_tk()
    root = tk.Tk()
    root.withdraw()
    root.configure(background=UI_BG)
    app_settings = _default_settings_path()
    app_lock = _acquire_app_lock(app_settings)
    if app_lock is None:
        existing_pid = _read_app_lock_pid(app_settings)
        _write_restore_request(app_settings)
        restored = _restore_existing_app_window()
        pid_text = f"（PID {existing_pid}）" if existing_pid else ""
        if restored:
            message = (
                f"Codex LongRunner 已经在运行{pid_text}。\n\n"
                f"你当前启动的是 v{APP_VERSION}，现有实例已被恢复显示。\n"
                "如果看到旧版本号，请先退出旧版窗口或托盘图标，再重新打开新版 exe。"
            )
        else:
            message = (
                f"Codex LongRunner 已经在后台运行{pid_text}。\n\n"
                f"请先退出现有实例，再重新打开 v{APP_VERSION}。"
            )
        messagebox.showinfo("Codex LongRunner", message)
        root.destroy()
        return
    root._longrunner_app_lock = app_lock  # type: ignore[attr-defined]
    app = LongRunnerApp(root)

    def on_close() -> None:
        app.hide_to_tray()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.update_idletasks()
    root.after(80, root.deiconify)
    root.mainloop()


if __name__ == "__main__":
    main()
