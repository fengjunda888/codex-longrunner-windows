from __future__ import annotations

import ctypes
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

from longrunner.appserver_runner import _default_original_plan_path, run_loop
from longrunner.mobile_server import MobileControlServer


APP_VERSION = "0.6.35"

DEFAULT_THRESHOLD_PCT = 75
DEFAULT_MODEL = "gpt-5.5"
DEFAULT_CONFIRM_POLICY = "no_interrupt"
DEFAULT_NETWORK_ACCESS = "network_enabled"
DEFAULT_SIMPLE_MODE = False
DEFAULT_COMPLETION_POWER_ACTION = "none"
DEFAULT_COMPLETION_POWER_DELAY_MINUTES = 0
DEFAULT_NOTIFY_ON_PLAN_DONE = True
DEFAULT_NOTIFY_ON_NEEDS_USER = True
DEFAULT_AUTO_GIT_BACKUP_ON_DONE = True

LANGUAGE_VALUES = ("zh", "zh-TW", "en", "ja", "ko", "fr", "de", "es", "pt", "ru")
LANGUAGE_LABELS = {
    "zh": "中文(简体)",
    "zh-TW": "中文（繁體）",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "pt": "Português",
    "ru": "Русский"
}
LANGUAGE_CODES_BY_LABEL = {label: code for code, label in LANGUAGE_LABELS.items()}

RUN_MODE_VALUES = ("background", "desktop", "ui")
CONFIRM_POLICY_VALUES = ("auto_continue", "pause", "no_interrupt")
PROJECT_SCOPE_VALUES = ("outside_readonly", "outside_readwrite", "project_only")
NETWORK_ACCESS_VALUES = ("network_disabled", "network_enabled")
MODEL_VALUES = ("gpt-5.2", "gpt-5.4", "gpt-5.4-mini", "gpt-5.3-codex", "gpt-5.5")
EFFORT_VALUES = ("low", "medium", "high", "xhigh")


def _configure_text_widget(widget: tk.Text) -> None:
    try:
        widget.configure(
            background="#ffffff",
            foreground="#111827",
            insertbackground="#111827",
            selectbackground="#bfdbfe",
            selectforeground="#111827",
            relief="solid",
            borderwidth=1,
        )
    except Exception:
        pass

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
        "session_number": "Conversation number",
        "threshold": "Context threshold (%)",
        "run_mode": "Run mode",
        "model": "Model",
        "intelligence": "Intelligence",
        "confirm_policy": "Confirm policy",
        "project_scope": "Project boundary",
        "network_access": "Network requests",
        "completion_power_action": "After completion",
        "completion_power_delay": "Delay (minutes)",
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
    "zh": {
        "window_title": "Codex LongRunner",
        "language": "语言",
        "add_project": "新增项目",
        "remove_project": "移入回收站",
        "recycle_bin": "回收站",
        "project_root": "项目根目录（包含 AGENTS.md）",
        "plan_file": "计划文件（plan.md）",
        "plan_inline": "计划内容（直接输入）",
        "preflight_summary": "运行前先总结项目到 AGENTS.md",
        "session_name": "对话名",
        "session_number": "对话序号",
        "threshold": "上下文阈值（%）",
        "run_mode": "运行模式",
        "model": "模型",
        "intelligence": "智能度",
        "confirm_policy": "确认策略",
        "project_scope": "项目边界",
        "network_access": "联网请求",
        "completion_power_action": "完成后操作",
        "completion_power_delay": "延迟（分钟）",
        "notify_on_plan_done": "项目完成时桌面通知",
        "notify_on_needs_user": "需要用户处理时桌面通知",
        "auto_git_backup_on_done": "项目完成后自动提交并推送",
        "simple_mode": "简洁模式",
        "log_file": "日志文件",
        "conversation_save_path": "对话记录保存路径",
        "plan_size_hint": "建议 20 万字以内；太长会增加启动耗时和 token 消耗。",
        "estimated_time": "???????{value}",
        "estimate_unknown": "????????",
        "copy_help": "????",
        "help_copied": "???",
        "conversation_output": "对话输出",
        "conversation_file": "对话记录",
        "open_conversation": "打开对话记录",
        "view_plan": "独立窗口查看",
        "view_conversation": "独立窗口查看",
        "export_md": "导出MD",
        "export_txt": "导出TXT",
        "export_done": "已导出：{path}",
        "refresh": "刷新",
        "maximize": "最大化",
        "restore": "还原",
        "context_usage": "背景信息占用率：{value}",
        "context_usage_missing": "未检测到最近数据；运行一次后刷新",
        "conversation_missing": "还没有对话记录：{path}",
        "browse": "选择...",
        "open_log": "打开日志",
        "create_plan": "创建/打开计划",
        "run": "运行",
        "pause_takeover": "暂停接管",
        "resume_run": "继续执行",
        "stop": "停止运行",
        "check_codex": "检查 codex",
        "help": "帮助",
        "restore_project": "恢复项目",
        "empty_recycle_bin": "回收站为空。",
        "running": "运行中...",
        "paused": "已暂停接管",
        "stopping": "当前回合结束后停止...",
        "idle": "空闲",
        "running_count": "正在运行：{count}",
        "pause_all": "全部暂停",
        "resume_all": "全部继续",
        "stop_all": "全部停止",
        "process_manager": "进程管理",
        "mobile_control": "手机控制",
        "hide_to_tray": "隐藏到托盘",
        "tray_hidden": "LongRunner 已在右下角托盘后台运行。",
        "tray_restore": "打开主页面",
        "tray_exit": "退出",
        "mobile_open": "手机控制：{url}",
        "pause_selected": "暂停勾选",
        "resume_selected": "继续勾选",
        "stop_selected": "停止勾选",
        "close": "关闭",
        "no_running_projects": "当前没有正在运行的项目。",
        "select_projects_hint": "勾选要控制的项目；也可以直接使用全部控制。",
        "status_running": "运行中",
        "status_paused": "暂停",
        "status_stopping": "停止中",
        "codex_ok": "codex CLI 正常",
        "codex_failed": "codex 调用失败",
        "error_title": "错误",
        "log_title": "日志",
        "codex_title": "codex",
        "stop_title": "停止",
        "stop_message": "已收到停止请求。当前 Codex 回合返回后，LongRunner 会彻底停止。",
        "log_missing": "未找到日志文件：{path}",
        "missing_agents": "项目目录缺少 AGENTS.md：{path}",
        "missing_plan": "缺少计划文件：{path}",
        "plan_created": "已创建计划模板：{path}",
        "plan_create_failed": "创建计划失败：{err}",
        "remove_running": "该项目正在运行，请先停止再移入回收站。",
        "duplicate_running": "该项目已经有 LongRunner 在运行（PID {pid}）。请先停止那次运行。",
        "process_status": "运行面板：{panels} | CodexLongRunner.exe：{pids}",
        "current_conversation": "当前对话",
        "conversation_n": "对话 {n}",
        "event_prompt": "LongRunner 发出",
        "event_assistant": "Codex 回复",
        "event_status": "状态",
        "event_generic": "事件",
        "current_step": "当前项",
        "raw_rollout": "原始 rollout",
        "plan_template": "- [ ] 写下你要做的第一件事（越具体越好）\n- [ ] 写下第二件事\n- [ ] （可选）写下第三件事\n",
        "app_already_open": "Codex LongRunner 已经打开。请只保留一个窗口。"
    },
    "zh-TW": {
        "window_title": "Codex LongRunner",
        "language": "語言",
        "add_project": "新增項目",
        "remove_project": "移入回收站",
        "recycle_bin": "回收站",
        "project_root": "項目根目錄（包含 AGENTS.md）",
        "plan_file": "計劃文件（plan.md）",
        "plan_inline": "計劃內容（直接輸入）",
        "preflight_summary": "運行前先總結項目到 AGENTS.md",
        "session_name": "對話名",
        "session_number": "對話序號",
        "threshold": "上下文閾值（%）",
        "run_mode": "運行模式",
        "model": "模型",
        "intelligence": "智能度",
        "confirm_policy": "確認策略",
        "project_scope": "項目邊界",
        "network_access": "聯網請求",
        "log_file": "日誌文件",
        "conversation_save_path": "對話記錄保存路徑",
        "plan_size_hint": "建議 20 萬字以內；太長會增加啟動耗時和 token 消耗。",
        "estimated_time": "???????{value}",
        "estimate_unknown": "????????",
        "copy_help": "????",
        "help_copied": "???",
        "conversation_output": "對話輸出",
        "conversation_file": "對話記錄",
        "open_conversation": "打開對話記錄",
        "view_plan": "獨立視窗查看",
        "view_conversation": "獨立視窗查看",
        "export_md": "匯出MD",
        "export_txt": "匯出TXT",
        "export_done": "已匯出：{path}",
        "refresh": "重新整理",
        "maximize": "最大化",
        "restore": "還原",
        "context_usage": "背景信息佔用率：{value}",
        "context_usage_missing": "未檢測到最近數據；運行一次後刷新",
        "conversation_missing": "還沒有對話記錄：{path}",
        "browse": "選擇...",
        "open_log": "打開日誌",
        "create_plan": "創建/打開計劃",
        "run": "運行",
        "pause_takeover": "暫停接管",
        "resume_run": "繼續執行",
        "stop": "停止運行",
        "check_codex": "檢查 codex",
        "help": "幫助",
        "restore_project": "恢復項目",
        "empty_recycle_bin": "回收站為空。",
        "running": "運行中...",
        "paused": "已暫停接管",
        "stopping": "當前回合結束後停止...",
        "idle": "空閒",
        "running_count": "正在運行：{count}",
        "pause_all": "全部暫停",
        "resume_all": "全部繼續",
        "stop_all": "全部停止",
        "process_manager": "進程管理",
        "pause_selected": "暂停勾选",
        "resume_selected": "继续勾选",
        "stop_selected": "停止勾选",
        "close": "關閉",
        "no_running_projects": "当前没有正在运行的项目。",
        "select_projects_hint": "勾选要控制的项目；也可以直接使用全部控制。",
        "status_running": "运行中",
        "status_paused": "暂停",
        "status_stopping": "停止中",
        "codex_ok": "codex CLI 正常",
        "codex_failed": "codex 调用失败",
        "error_title": "错误",
        "log_title": "日志",
        "codex_title": "codex",
        "stop_title": "停止",
        "stop_message": "已收到停止请求。当前 Codex 回合返回后，LongRunner 会彻底停止。",
        "log_missing": "未找到日志文件：{path}",
        "missing_agents": "项目目录缺少 AGENTS.md：{path}",
        "missing_plan": "缺少计划文件：{path}",
        "plan_created": "已创建计划模板：{path}",
        "plan_create_failed": "创建计划失败：{err}",
        "remove_running": "该项目正在运行，请先停止再移入回收站。",
        "duplicate_running": "该项目已经有 LongRunner 在运行（PID {pid}）。请先停止那次运行。",
        "process_status": "运行面板：{panels} | CodexLongRunner.exe：{pids}",
        "current_conversation": "當前對話",
        "conversation_n": "對話 {n}",
        "event_prompt": "LongRunner 發出",
        "event_assistant": "Codex 回覆",
        "event_status": "狀態",
        "event_generic": "事件",
        "current_step": "當前項",
        "raw_rollout": "原始 rollout",
        "plan_template": "- [ ] 写下你要做的第一件事（越具体越好）\n- [ ] 写下第二件事\n- [ ] （可选）写下第三件事\n",
        "app_already_open": "Codex LongRunner 已經打開。請只保留一個窗口。"
    },
    "ja": {
        "window_title": "Codex LongRunner",
        "language": "言語",
        "add_project": "プロジェクト追加",
        "remove_project": "ごみ箱へ移動",
        "recycle_bin": "ごみ箱",
        "project_root": "プロジェクトルート（AGENTS.md を含む）",
        "plan_file": "計画ファイル（plan.md）",
        "plan_inline": "計画内容（直接入力）",
        "preflight_summary": "実行前にプロジェクトを AGENTS.md に要約",
        "session_name": "会話名",
        "session_number": "会話番号",
        "threshold": "コンテキスト閾値（%）",
        "run_mode": "実行モード",
        "model": "モデル",
        "intelligence": "知能度",
        "confirm_policy": "確認ポリシー",
        "log_file": "ログファイル",
        "conversation_save_path": "会話記録の保存先",
        "plan_size_hint": "推奨: 200,000文字以内。長すぎる計画は起動とトークン消費を増やします。",
        "estimated_time": "?????: {value}",
        "estimate_unknown": "???????????",
        "copy_help": "???????",
        "help_copied": "???????",
        "conversation_output": "会話出力",
        "conversation_file": "会話記録",
        "open_conversation": "会話記録を開く",
        "view_plan": "別ウィンドウで表示",
        "view_conversation": "別ウィンドウで表示",
        "export_md": "MD出力",
        "export_txt": "TXT出力",
        "export_done": "出力しました: {path}",
        "refresh": "更新",
        "maximize": "最大化",
        "restore": "元に戻す",
        "context_usage": "コンテキスト使用率：{value}",
        "context_usage_missing": "未検出。次回実行後に更新",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "選択...",
        "open_log": "ログを開く",
        "create_plan": "plan.md 作成",
        "run": "実行",
        "pause_takeover": "引き継ぎ一時停止",
        "resume_run": "続行",
        "stop": "実行停止",
        "check_codex": "codex 確認",
        "help": "ヘルプ",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "実行中...",
        "paused": "引き継ぎ待ちで一時停止",
        "stopping": "現在のターン後に停止...",
        "idle": "待機中",
        "running_count": "実行中：{count}",
        "pause_all": "すべて一時停止",
        "resume_all": "すべて続行",
        "stop_all": "すべて停止",
        "process_manager": "プロセス",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "閉じる",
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
    "ko": {
        "window_title": "Codex LongRunner",
        "language": "언어",
        "add_project": "프로젝트 추가",
        "remove_project": "휴지통으로 이동",
        "recycle_bin": "휴지통",
        "project_root": "프로젝트 루트(AGENTS.md 포함)",
        "plan_file": "계획 파일(plan.md)",
        "plan_inline": "계획 내용(직접 입력)",
        "preflight_summary": "실행 전 프로젝트를 AGENTS.md에 요약",
        "session_name": "대화 이름",
        "session_number": "대화 번호",
        "threshold": "컨텍스트 임계값(%)",
        "run_mode": "실행 모드",
        "model": "모델",
        "intelligence": "지능도",
        "confirm_policy": "확인 정책",
        "log_file": "로그 파일",
        "conversation_save_path": "대화 기록 저장 경로",
        "plan_size_hint": "권장: 200,000자 이하. 너무 긴 계획은 시작과 토큰 사용을 늘립니다.",
        "estimated_time": "?? ?? ??: {value}",
        "estimate_unknown": "?? ???? ?? ???",
        "copy_help": "??? ??",
        "help_copied": "???",
        "conversation_output": "대화 출력",
        "conversation_file": "대화 기록",
        "open_conversation": "대화 기록 열기",
        "view_plan": "별도 창에서 보기",
        "view_conversation": "별도 창에서 보기",
        "export_md": "MD 내보내기",
        "export_txt": "TXT 내보내기",
        "export_done": "내보냄: {path}",
        "refresh": "새로 고침",
        "maximize": "최대화",
        "restore": "복원",
        "context_usage": "컨텍스트 사용률: {value}",
        "context_usage_missing": "아직 감지되지 않음; 한 번 실행 후 갱신",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "선택...",
        "open_log": "로그 열기",
        "create_plan": "plan.md 만들기",
        "run": "실행",
        "pause_takeover": "인수 일시 중지",
        "resume_run": "계속 실행",
        "stop": "실행 중지",
        "check_codex": "codex 확인",
        "help": "도움말",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "실행 중...",
        "paused": "인수 대기 중 일시 중지",
        "stopping": "현재 턴 후 중지...",
        "idle": "대기",
        "running_count": "실행 중: {count}",
        "pause_all": "모두 일시 중지",
        "resume_all": "모두 계속",
        "stop_all": "모두 중지",
        "process_manager": "프로세스",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "닫기",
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
    "fr": {
        "window_title": "Codex LongRunner",
        "language": "Langue",
        "add_project": "Ajouter un projet",
        "remove_project": "Mettre à la corbeille",
        "recycle_bin": "Corbeille",
        "project_root": "Racine du projet (contient AGENTS.md)",
        "plan_file": "Fichier de plan (plan.md)",
        "plan_inline": "Plan (saisie directe)",
        "preflight_summary": "Résumer le projet dans AGENTS.md avant exécution",
        "session_name": "Nom de conversation",
        "session_number": "Numéro de conversation",
        "threshold": "Seuil de contexte (%)",
        "run_mode": "Mode d’exécution",
        "model": "Modèle",
        "intelligence": "Intelligence",
        "confirm_policy": "Politique de confirmation",
        "log_file": "Fichier journal",
        "conversation_save_path": "Chemin d’enregistrement",
        "plan_size_hint": "Recommandé : moins de 200 000 caractères. Un plan trop long ralentit le démarrage.",
        "estimated_time": "Fin estim?e : {value}",
        "estimate_unknown": "selon la complexit? du plan",
        "copy_help": "Copier l?aide",
        "help_copied": "Copi?",
        "conversation_output": "Sortie de conversation",
        "conversation_file": "Historique de conversation",
        "open_conversation": "Ouvrir l’historique",
        "view_plan": "Voir en fenêtre",
        "view_conversation": "Voir en fenêtre",
        "export_md": "Exporter MD",
        "export_txt": "Exporter TXT",
        "export_done": "Exporté : {path}",
        "refresh": "Actualiser",
        "maximize": "Agrandir",
        "restore": "Restaurer",
        "context_usage": "Utilisation du contexte : {value}",
        "context_usage_missing": "non détecté ; lancez une exécution",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "Parcourir...",
        "open_log": "Ouvrir le journal",
        "create_plan": "Créer plan.md",
        "run": "Exécuter",
        "pause_takeover": "Pause reprise manuelle",
        "resume_run": "Continuer",
        "stop": "Arrêter",
        "check_codex": "Vérifier codex",
        "help": "Aide",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "En cours...",
        "paused": "En pause pour reprise",
        "stopping": "Arrêt après le tour actuel...",
        "idle": "Inactif",
        "running_count": "En cours : {count}",
        "pause_all": "Tout mettre en pause",
        "resume_all": "Tout continuer",
        "stop_all": "Tout arrêter",
        "process_manager": "Processus",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "Fermer",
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
    "de": {
        "window_title": "Codex LongRunner",
        "language": "Sprache",
        "add_project": "Projekt hinzufügen",
        "remove_project": "In Papierkorb verschieben",
        "recycle_bin": "Papierkorb",
        "project_root": "Projektwurzel (enthält AGENTS.md)",
        "plan_file": "Plandatei (plan.md)",
        "plan_inline": "Planinhalt (direkt eingeben)",
        "preflight_summary": "Projekt vor dem Lauf in AGENTS.md zusammenfassen",
        "session_name": "Konversationsname",
        "session_number": "Konversationsnummer",
        "threshold": "Kontextschwelle (%)",
        "run_mode": "Ausführungsmodus",
        "model": "Modell",
        "intelligence": "Intelligenz",
        "confirm_policy": "Bestätigungsrichtlinie",
        "log_file": "Protokolldatei",
        "conversation_save_path": "Speicherpfad",
        "plan_size_hint": "Empfohlen: unter 200.000 Zeichen. Sehr lange Pläne verlangsamen den Start.",
        "estimated_time": "Gesch?tzte Fertigstellung: {value}",
        "estimate_unknown": "abh?ngig von der Plan-Komplexit?t",
        "copy_help": "Hilfe kopieren",
        "help_copied": "Kopiert",
        "conversation_output": "Konversationsausgabe",
        "conversation_file": "Konversationsprotokoll",
        "open_conversation": "Konversation öffnen",
        "view_plan": "In Fenster anzeigen",
        "view_conversation": "In Fenster anzeigen",
        "export_md": "MD exportieren",
        "export_txt": "TXT exportieren",
        "export_done": "Exportiert: {path}",
        "refresh": "Aktualisieren",
        "maximize": "Maximieren",
        "restore": "Wiederherstellen",
        "context_usage": "Kontextnutzung: {value}",
        "context_usage_missing": "noch nicht erkannt; einmal ausführen",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "Auswählen...",
        "open_log": "Protokoll öffnen",
        "create_plan": "plan.md erstellen",
        "run": "Starten",
        "pause_takeover": "Übernahme pausieren",
        "resume_run": "Fortsetzen",
        "stop": "Lauf stoppen",
        "check_codex": "codex prüfen",
        "help": "Hilfe",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "Läuft...",
        "paused": "Für Übernahme pausiert",
        "stopping": "Stoppt nach aktuellem Turn...",
        "idle": "Bereit",
        "running_count": "Läuft: {count}",
        "pause_all": "Alle pausieren",
        "resume_all": "Alle fortsetzen",
        "stop_all": "Alle stoppen",
        "process_manager": "Prozesse",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "Schließen",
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
    "es": {
        "window_title": "Codex LongRunner",
        "language": "Idioma",
        "add_project": "Añadir proyecto",
        "remove_project": "Mover a la papelera",
        "recycle_bin": "Papelera",
        "project_root": "Raíz del proyecto (contiene AGENTS.md)",
        "plan_file": "Archivo de plan (plan.md)",
        "plan_inline": "Contenido del plan (entrada directa)",
        "preflight_summary": "Resumir el proyecto en AGENTS.md antes de ejecutar",
        "session_name": "Nombre de conversación",
        "session_number": "Número de conversación",
        "threshold": "Umbral de contexto (%)",
        "run_mode": "Modo de ejecución",
        "model": "Modelo",
        "intelligence": "Inteligencia",
        "confirm_policy": "Política de confirmación",
        "log_file": "Archivo de registro",
        "conversation_save_path": "Ruta de guardado",
        "plan_size_hint": "Recomendado: menos de 200.000 caracteres. Los planes grandes ralentizan el inicio.",
        "estimated_time": "Finalizaci?n estimada: {value}",
        "estimate_unknown": "depende de la complejidad del plan",
        "copy_help": "Copiar ayuda",
        "help_copied": "Copiado",
        "conversation_output": "Salida de conversación",
        "conversation_file": "Registro de conversación",
        "open_conversation": "Abrir conversación",
        "view_plan": "Ver en ventana",
        "view_conversation": "Ver en ventana",
        "export_md": "Exportar MD",
        "export_txt": "Exportar TXT",
        "export_done": "Exportado: {path}",
        "refresh": "Actualizar",
        "maximize": "Maximizar",
        "restore": "Restaurar",
        "context_usage": "Uso de contexto: {value}",
        "context_usage_missing": "aún no detectado; ejecute una vez",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "Elegir...",
        "open_log": "Abrir registro",
        "create_plan": "Crear plan.md",
        "run": "Ejecutar",
        "pause_takeover": "Pausar para tomar control",
        "resume_run": "Continuar",
        "stop": "Detener",
        "check_codex": "Comprobar codex",
        "help": "Ayuda",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "Ejecutando...",
        "paused": "Pausado para control manual",
        "stopping": "Se detendrá tras el turno actual...",
        "idle": "Inactivo",
        "running_count": "Ejecutando: {count}",
        "pause_all": "Pausar todo",
        "resume_all": "Continuar todo",
        "stop_all": "Detener todo",
        "process_manager": "Procesos",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "Cerrar",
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
    "pt": {
        "window_title": "Codex LongRunner",
        "language": "Idioma",
        "add_project": "Adicionar projeto",
        "remove_project": "Mover para a lixeira",
        "recycle_bin": "Lixeira",
        "project_root": "Raiz do projeto (contém AGENTS.md)",
        "plan_file": "Arquivo de plano (plan.md)",
        "plan_inline": "Conteúdo do plano (entrada direta)",
        "preflight_summary": "Resumir o projeto no AGENTS.md antes de executar",
        "session_name": "Nome da conversa",
        "session_number": "Número da conversa",
        "threshold": "Limite de contexto (%)",
        "run_mode": "Modo de execução",
        "model": "Modelo",
        "intelligence": "Inteligência",
        "confirm_policy": "Política de confirmação",
        "log_file": "Arquivo de log",
        "conversation_save_path": "Caminho de salvamento",
        "plan_size_hint": "Recomendado: menos de 200.000 caracteres. Planos grandes deixam a inicialização lenta.",
        "estimated_time": "Conclus?o estimada: {value}",
        "estimate_unknown": "depende da complexidade do plano",
        "copy_help": "Copiar ajuda",
        "help_copied": "Copiado",
        "conversation_output": "Saída da conversa",
        "conversation_file": "Registro da conversa",
        "open_conversation": "Abrir conversa",
        "view_plan": "Ver em janela",
        "view_conversation": "Ver em janela",
        "export_md": "Exportar MD",
        "export_txt": "Exportar TXT",
        "export_done": "Exportado: {path}",
        "refresh": "Atualizar",
        "maximize": "Maximizar",
        "restore": "Restaurar",
        "context_usage": "Uso de contexto: {value}",
        "context_usage_missing": "ainda não detectado; execute uma vez",
        "context_usage_missing": "aún no detectado; ejecute una vez",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "Escolher...",
        "open_log": "Abrir log",
        "create_plan": "Criar plan.md",
        "run": "Executar",
        "pause_takeover": "Pausar para assumir",
        "resume_run": "Continuar",
        "stop": "Parar execução",
        "check_codex": "Verificar codex",
        "help": "Ajuda",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "Executando...",
        "paused": "Pausado para controle manual",
        "stopping": "Parando após o turno atual...",
        "idle": "Ocioso",
        "running_count": "Executando: {count}",
        "pause_all": "Pausar tudo",
        "resume_all": "Continuar tudo",
        "stop_all": "Parar tudo",
        "process_manager": "Processos",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "Fechar",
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
    "ru": {
        "window_title": "Codex LongRunner",
        "language": "Язык",
        "add_project": "Добавить проект",
        "remove_project": "В корзину",
        "recycle_bin": "Корзина",
        "project_root": "Корень проекта (с AGENTS.md)",
        "plan_file": "Файл плана (plan.md)",
        "plan_inline": "План (прямой ввод)",
        "preflight_summary": "Перед запуском записать сводку проекта в AGENTS.md",
        "session_name": "Название диалога",
        "session_number": "Номер диалога",
        "threshold": "Порог контекста (%)",
        "run_mode": "Режим запуска",
        "model": "Модель",
        "intelligence": "Интеллект",
        "confirm_policy": "Политика подтверждений",
        "log_file": "Файл журнала",
        "conversation_save_path": "Путь сохранения",
        "plan_size_hint": "Рекомендуется до 200 000 символов. Большие планы замедляют запуск.",
        "estimated_time": "?????? ??????????: {value}",
        "estimate_unknown": "??????? ?? ????????? ?????",
        "copy_help": "?????????? ???????",
        "help_copied": "???????????",
        "conversation_output": "Вывод диалога",
        "conversation_file": "Запись диалога",
        "open_conversation": "Открыть запись",
        "view_plan": "Открыть в окне",
        "view_conversation": "Открыть в окне",
        "export_md": "Экспорт MD",
        "export_txt": "Экспорт TXT",
        "export_done": "Экспортировано: {path}",
        "refresh": "Обновить",
        "maximize": "Развернуть",
        "restore": "Восстановить",
        "context_usage": "Использование контекста: {value}",
        "context_usage_missing": "пока не обнаружено; запустите один раз",
        "conversation_missing": "No conversation record yet: {path}",
        "browse": "Выбрать...",
        "open_log": "Открыть журнал",
        "create_plan": "Создать plan.md",
        "run": "Запуск",
        "pause_takeover": "Пауза для ручного управления",
        "resume_run": "Продолжить",
        "stop": "Остановить",
        "check_codex": "Проверить codex",
        "help": "Справка",
        "restore_project": "Restore project",
        "empty_recycle_bin": "Recycle bin is empty.",
        "running": "Выполняется...",
        "paused": "Пауза для ручного управления",
        "stopping": "Остановка после текущего хода...",
        "idle": "Ожидание",
        "running_count": "Выполняется: {count}",
        "pause_all": "Пауза для всех",
        "resume_all": "Продолжить все",
        "stop_all": "Остановить все",
        "process_manager": "Процессы",
        "pause_selected": "Pause selected",
        "resume_selected": "Continue selected",
        "stop_selected": "Stop selected",
        "close": "Закрыть",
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
    }
}
UI_TEXT["zh"].update({
    "estimated_time": "预计完成时间：{value}",
    "estimate_unknown": "取决于计划复杂度",
    "copy_help": "复制帮助",
    "help_copied": "已复制",
})
UI_TEXT["zh-TW"].update({
    "estimated_time": "預計完成時間：{value}",
    "estimate_unknown": "取決於計劃複雜度",
    "copy_help": "複製幫助",
    "help_copied": "已複製",
})
UI_TEXT["ja"].update({
    "estimated_time": "完了見込み: {value}",
    "estimate_unknown": "計画の複雑さによります",
    "copy_help": "ヘルプをコピー",
    "help_copied": "コピーしました",
})
UI_TEXT["ko"].update({
    "estimated_time": "예상 완료 시간: {value}",
    "estimate_unknown": "계획 복잡도에 따라 달라짐",
    "copy_help": "도움말 복사",
    "help_copied": "복사됨",
})
UI_TEXT["fr"].update({
    "estimated_time": "Fin estimée : {value}",
    "estimate_unknown": "selon la complexité du plan",
    "copy_help": "Copier l’aide",
    "help_copied": "Copié",
})
UI_TEXT["de"].update({
    "estimated_time": "Geschätzte Fertigstellung: {value}",
    "estimate_unknown": "abhängig von der Plan-Komplexität",
    "copy_help": "Hilfe kopieren",
    "help_copied": "Kopiert",
})
UI_TEXT["es"].update({
    "estimated_time": "Finalización estimada: {value}",
    "estimate_unknown": "depende de la complejidad del plan",
    "copy_help": "Copiar ayuda",
    "help_copied": "Copiado",
})
UI_TEXT["pt"].update({
    "estimated_time": "Conclusão estimada: {value}",
    "estimate_unknown": "depende da complexidade do plano",
    "copy_help": "Copiar ajuda",
    "help_copied": "Copiado",
})
UI_TEXT["ru"].update({
    "estimated_time": "Оценка завершения: {value}",
    "estimate_unknown": "зависит от сложности плана",
    "copy_help": "Копировать справку",
    "help_copied": "Скопировано",
})
RUN_MODE_LABELS = {
    "background": {
        "en": "Background mode",
        "zh": "后台模式",
        "zh-TW": "後台模式",
        "ja": "バックグラウンドモード",
        "ko": "백그라운드 모드",
        "fr": "Mode arrière-plan",
        "de": "Hintergrundmodus",
        "es": "Modo en segundo plano",
        "pt": "Modo em segundo plano",
        "ru": "Фоновый режим"
    },
    "desktop": {
        "en": "Codex Desktop visible mode",
        "zh": "Codex Desktop 可视模式",
        "zh-TW": "Codex Desktop 可視模式",
        "ja": "Codex Desktop 表示モード",
        "ko": "Codex Desktop 표시 모드",
        "fr": "Mode Codex Desktop visible",
        "de": "Codex Desktop Sichtmodus",
        "es": "Modo visible de Codex Desktop",
        "pt": "Modo visível do Codex Desktop",
        "ru": "Видимый режим Codex Desktop"
    },
    "ui": {
        "en": "Windows UI driver mode",
        "zh": "Windows UI 驱动模式",
        "zh-TW": "Windows UI 驅動模式",
        "ja": "Windows UI ドライバーモード",
        "ko": "Windows UI 드라이버 모드",
        "fr": "Mode pilote UI Windows",
        "de": "Windows-UI-Steuerungsmodus",
        "es": "Modo controlador UI de Windows",
        "pt": "Modo driver de UI do Windows",
        "ru": "Режим управления Windows UI"
    }
}
CONFIRM_POLICY_LABELS = {
    "auto_continue": {
        "en": "Auto continue unless high risk",
        "zh": "一般不确认，高风险才暂停",
        "zh-TW": "一般不確認，高風險才暫停",
        "ja": "高リスク以外は自動続行",
        "ko": "고위험이 아니면 자동 계속",
        "fr": "Continuer sauf risque élevé",
        "de": "Automatisch weiter außer bei hohem Risiko",
        "es": "Continuar salvo alto riesgo",
        "pt": "Continuar salvo alto risco",
        "ru": "Продолжать, кроме высокого риска"
    },
    "pause": {
        "en": "Pause when confirmation is needed",
        "zh": "需要确认时暂停",
        "zh-TW": "需要確認時暫停",
        "ja": "確認が必要なら一時停止",
        "ko": "확인이 필요하면 일시 중지",
        "fr": "Pause si confirmation requise",
        "de": "Pausieren, wenn Bestätigung nötig ist",
        "es": "Pausar si requiere confirmación",
        "pt": "Pausar se precisar confirmação",
        "ru": "Пауза при необходимости подтверждения"
    },
    "no_interrupt": {
        "en": "Do not interrupt; current project root only",
        "zh": "计划完成前完全不打扰（仅限当前项目根目录）",
        "zh-TW": "計劃完成前完全不打擾（僅限當前項目根目錄）",
        "ja": "計画完了まで中断しない（確認を飛ばすリスク）",
        "ko": "계획 완료 전까지 중단하지 않음(확인을 건너뛸 위험)",
        "fr": "Ne pas interrompre avant la fin (risque de confirmations ignorées)",
        "de": "Bis Planende nicht unterbrechen (Bestätigungen können übersprungen werden)",
        "es": "No interrumpir hasta terminar (puede omitir confirmaciones)",
        "pt": "Não interromper até concluir (pode pular confirmações)",
        "ru": "Не прерывать до конца плана (риск пропуска подтверждений)"
    }
}
PROJECT_SCOPE_LABELS = {
    "outside_readonly": {
        "en": "Outside projects: read only",
        "zh": "项目外：可读取，禁止改动",
        "zh-TW": "項目外：可讀取，禁止改動",
    },
    "outside_readwrite": {
        "en": "Outside projects: read and modify",
        "zh": "项目外：可读可改",
        "zh-TW": "項目外：可讀可改",
    },
    "project_only": {
        "en": "Outside projects: no read or modify",
        "zh": "项目外：禁止读取和改动",
        "zh-TW": "項目外：禁止讀取和改動",
    },
}
NETWORK_ACCESS_LABELS = {
    "network_disabled": {
        "en": "Network disabled",
        "zh": "禁止联网请求",
        "zh-TW": "禁止聯網請求",
        "ja": "ネットワーク無効",
        "ko": "네트워크 비활성화",
        "fr": "Réseau désactivé",
        "de": "Netzwerk deaktiviert",
        "es": "Red desactivada",
        "pt": "Rede desativada",
        "ru": "Сеть отключена",
    },
    "network_enabled": {
        "en": "Network allowed",
        "zh": "允许联网请求",
        "zh-TW": "允許聯網請求",
        "ja": "ネットワーク許可",
        "ko": "네트워크 허용",
        "fr": "Réseau autorisé",
        "de": "Netzwerk erlaubt",
        "es": "Red permitida",
        "pt": "Rede permitida",
        "ru": "Сеть разрешена",
    },
}
EFFORT_LABELS = {
    "low": {
        "en": "Low",
        "zh": "低",
        "zh-TW": "低",
        "ja": "低",
        "ko": "낮음",
        "fr": "Faible",
        "de": "Niedrig",
        "es": "Baja",
        "pt": "Baixa",
        "ru": "Низкий"
    },
    "medium": {
        "en": "Medium",
        "zh": "中",
        "zh-TW": "中",
        "ja": "中",
        "ko": "중간",
        "fr": "Moyen",
        "de": "Mittel",
        "es": "Media",
        "pt": "Média",
        "ru": "Средний"
    },
    "high": {
        "en": "High",
        "zh": "高",
        "zh-TW": "高",
        "ja": "高",
        "ko": "높음",
        "fr": "Élevé",
        "de": "Hoch",
        "es": "Alta",
        "pt": "Alta",
        "ru": "Высокий"
    },
    "xhigh": {
        "en": "Extra high",
        "zh": "超高",
        "zh-TW": "超高",
        "ja": "最高",
        "ko": "매우 높음",
        "fr": "Très élevé",
        "de": "Sehr hoch",
        "es": "Muy alta",
        "pt": "Muito alta",
        "ru": "Очень высокий"
    }
}

def _normalize_run_mode(value: object) -> str:
    mode = str(value or "").strip()
    return mode if mode in RUN_MODE_VALUES else "background"


def _normalize_confirm_policy(value: object) -> str:
    policy = str(value or "").strip()
    return policy if policy in CONFIRM_POLICY_VALUES else DEFAULT_CONFIRM_POLICY


def _normalize_project_scope(value: object) -> str:
    scope = str(value or "").strip()
    return scope if scope in PROJECT_SCOPE_VALUES else "outside_readonly"


def _normalize_network_access(value: object) -> str:
    access = str(value or "").strip()
    return access if access in NETWORK_ACCESS_VALUES else DEFAULT_NETWORK_ACCESS


COMPLETION_POWER_ACTION_VALUES = ("none", "sleep", "shutdown")
COMPLETION_POWER_ACTION_LABELS = {
    "none": {
        "en": "Do nothing",
        "zh": "不操作",
    },
    "sleep": {
        "en": "Sleep computer",
        "zh": "电脑睡眠",
    },
    "shutdown": {
        "en": "Shut down computer",
        "zh": "电脑关机",
    },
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
        self.user32.DefWindowProcW.restype = wintypes.LRESULT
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
        self.user32.TrackPopupMenu.restype = wintypes.UINT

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
                wintypes.LRESULT,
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
                    ("hCursor", wintypes.HCURSOR),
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
        except Exception:
            pass
        return self.user32.LoadIconW(None, ctypes.c_wchar_p(self.IDI_APPLICATION))

    def _show_menu(self) -> None:
        menu = self.user32.CreatePopupMenu()
        restore_text = self.app._t("tray_restore")
        exit_text = self.app._t("tray_exit")
        restore_buf = ctypes.create_unicode_buffer(restore_text)
        exit_buf = ctypes.create_unicode_buffer(exit_text)
        item = _TrayMenuItem()
        item.cbSize = ctypes.sizeof(_TrayMenuItem)
        item.fMask = 0x00000040
        item.wID = self.ID_RESTORE
        item.dwTypeData = ctypes.cast(restore_buf, wintypes.LPWSTR)
        self.user32.InsertMenuItemW(menu, 0, True, ctypes.byref(item))
        item2 = _TrayMenuItem()
        item2.cbSize = ctypes.sizeof(_TrayMenuItem)
        item2.fMask = 0x00000040
        item2.wID = self.ID_EXIT
        item2.dwTypeData = ctypes.cast(exit_buf, wintypes.LPWSTR)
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
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "CodexLongRunner" / "settings.json"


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
    except Exception:
        pass


def _append_gui_log(log_path: Path, msg: str) -> None:
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] GUI: {msg}\n")
    except Exception:
        pass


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
    except Exception:
        pass
    try:
        handle.close()
    except Exception:
        pass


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


def _restore_request_path(settings_path: Path) -> Path:
    return settings_path.parent / "restore.request"


def _write_restore_request(settings_path: Path) -> None:
    try:
        path = _restore_request_path(settings_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(time.time()), encoding="utf-8")
    except Exception:
        pass


class ProjectPanel:
    def __init__(self, app: "LongRunnerApp", parent: ttk.Frame, initial: dict) -> None:
        self.app = app
        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self.frame, highlightthickness=0, borderwidth=0, background="#f3f4f6")
        self.v_scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.v_scroll.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=self.v_scroll.set)
        self.content = ttk.Frame(self.canvas)
        self._canvas_window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.state = RunnerState()

        self.project_var = tk.StringVar(value=str(initial.get("project_root") or Path.cwd()))
        self.plan_var = tk.StringVar(value=str(initial.get("plan_file") or "plan.md"))
        default_session_name = str(initial.get("session_name") or "").strip()
        if not default_session_name:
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
        self.network_access_var = tk.StringVar(value=_normalize_network_access(initial.get("network_access") or DEFAULT_NETWORK_ACCESS))
        self.simple_mode_var = tk.BooleanVar(value=bool(initial.get("simple_mode", DEFAULT_SIMPLE_MODE)))
        self.completion_power_action_var = tk.StringVar(value=_normalize_completion_power_action(initial.get("completion_power_action")))
        self.completion_power_delay_var = tk.IntVar(value=max(0, int(initial.get("completion_power_delay_minutes") or DEFAULT_COMPLETION_POWER_DELAY_MINUTES)))
        self.notify_on_plan_done_var = tk.BooleanVar(value=bool(initial.get("notify_on_plan_done", DEFAULT_NOTIFY_ON_PLAN_DONE)))
        self.notify_on_needs_user_var = tk.BooleanVar(value=bool(initial.get("notify_on_needs_user", DEFAULT_NOTIFY_ON_NEEDS_USER)))
        self.auto_git_backup_on_done_var = tk.BooleanVar(value=bool(initial.get("auto_git_backup_on_done", DEFAULT_AUTO_GIT_BACKUP_ON_DONE)))
        self.plan_inline_default = str(initial.get("plan_inline") or "").replace("\r\n", "\n")
        self.context_usage_value_var = tk.StringVar(value="-")
        self.context_usage_var = tk.StringVar(value="")
        self.estimated_time_var = tk.StringVar(value="")
        self.conversation_path_var = tk.StringVar(value="")
        self.context_usage_by_tab: dict[str, str] = {}
        self._last_conversation_signature = ""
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
            "network_access": _normalize_network_access(self.network_access_var.get()),
            "simple_mode": bool(self.simple_mode_var.get()),
            "completion_power_action": _normalize_completion_power_action(self.completion_power_action_var.get()),
            "completion_power_delay_minutes": int(self.completion_power_delay_var.get() or 0),
            "notify_on_plan_done": bool(self.notify_on_plan_done_var.get()),
            "notify_on_needs_user": bool(self.notify_on_needs_user_var.get()),
            "auto_git_backup_on_done": bool(self.auto_git_backup_on_done_var.get()),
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
        self.app._save_settings()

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
        self.app._save_settings()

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
        self.app._save_settings()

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
        self.app._save_settings()

    def _completion_power_action_label(self, action: str) -> str:
        labels = COMPLETION_POWER_ACTION_LABELS[_normalize_completion_power_action(action)]
        return labels.get(self._lang()) or labels.get("en") or action

    def _refresh_completion_power_action_combo(self) -> None:
        labels = [self._completion_power_action_label(action) for action in COMPLETION_POWER_ACTION_VALUES]
        self.completion_power_action_combo.configure(values=labels)
        self.completion_power_action_combo.set(self._completion_power_action_label(self.completion_power_action_var.get()))

    def _on_completion_power_action_selected(self) -> None:
        selected = self.completion_power_action_combo.get().strip()
        for action in COMPLETION_POWER_ACTION_VALUES:
            if selected == self._completion_power_action_label(action):
                self.completion_power_action_var.set(action)
                break
        self.app._save_settings()

    def _toggle_simple_mode(self) -> None:
        self._apply_simple_mode()
        self.app._save_settings()

    def _apply_simple_mode(self) -> None:
        simple = bool(self.simple_mode_var.get())
        for widget in self._advanced_widgets:
            try:
                if simple:
                    widget.grid_remove()
                else:
                    widget.grid()
            except Exception:
                pass
        try:
            self._update_scrollregion()
        except Exception:
            pass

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
        self.app._save_settings()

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

    def _format_duration_range(self, low_minutes: int, high_minutes: int) -> str:
        def fmt(minutes: int) -> str:
            if minutes < 60:
                return f"{minutes}分钟" if _is_chinese_language(self.app.language_var.get()) else f"{minutes} min"
            hours = minutes / 60.0
            if _is_chinese_language(self.app.language_var.get()):
                return f"{hours:.1f}小时"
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
        pad = {"padx": 10, "pady": 6}
        frm = self.content

        row = 0
        self.project_label = ttk.Label(frm, text="")
        self.project_label.grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(frm, textvariable=self.project_var, width=70).grid(row=row, column=1, sticky="we", **pad)
        self.project_browse_btn = ttk.Button(frm, text="", command=self._pick_project)
        self.project_browse_btn.grid(row=row, column=2, sticky="e", **pad)

        row += 1
        self.plan_label = ttk.Label(frm, text="")
        self.plan_label.grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(frm, textvariable=self.plan_var, width=70).grid(row=row, column=1, sticky="we", **pad)
        plan_btns = ttk.Frame(frm)
        plan_btns.grid(row=row, column=2, sticky="e", **pad)
        self.plan_browse_btn = ttk.Button(plan_btns, text="", command=self._pick_plan)
        self.plan_browse_btn.pack(side="left")
        self.create_plan_btn = ttk.Button(plan_btns, text="", command=self._create_plan_template)
        self.create_plan_btn.pack(side="left", padx=8)

        row += 1
        plan_inline_row = row
        plan_inline_label_frame = ttk.Frame(frm)
        plan_inline_label_frame.grid(row=plan_inline_row, column=0, sticky="nw", **pad)
        self.plan_inline_label = ttk.Label(plan_inline_label_frame, text="")
        self.plan_inline_label.pack(anchor="w")
        self.view_plan_btn = ttk.Button(plan_inline_label_frame, text="", command=self._open_plan_viewer)
        self.view_plan_btn.pack(anchor="w", pady=(8, 0))
        self.plan_inline_text = scrolledtext.ScrolledText(frm, height=8, width=80, wrap="word")
        _configure_text_widget(self.plan_inline_text)
        self.plan_inline_text.grid(row=plan_inline_row, column=1, columnspan=2, sticky="nsew", **pad)
        if self.plan_inline_default:
            self.plan_inline_text.insert("1.0", self.plan_inline_default)
        self.plan_inline_text.bind("<KeyRelease>", lambda _event: self._refresh_estimated_time())
        self.plan_inline_text.bind("<FocusOut>", lambda _event: self.app._save_settings())
        self.plan_size_hint_lbl = ttk.Label(frm, text="", foreground="#666")
        self.plan_size_hint_lbl.grid(row=plan_inline_row + 1, column=1, columnspan=2, sticky="w", padx=10, pady=(0, 4))
        row = plan_inline_row + 1

        row += 1
        self.session_name_label = ttk.Label(frm, text="")
        self.session_name_label.grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(frm, textvariable=self.session_name_var, width=40).grid(row=row, column=1, sticky="w", **pad)
        session_num_box = ttk.Frame(frm)
        session_num_box.grid(row=row, column=2, sticky="e", **pad)
        self.session_number_label = ttk.Label(session_num_box, text="")
        self.session_number_label.pack(side="left")
        ttk.Spinbox(session_num_box, from_=1, to=9999, textvariable=self.session_number_var, width=8).pack(side="left", padx=8)
        self.simple_mode_chk = ttk.Checkbutton(session_num_box, text="", variable=self.simple_mode_var, command=self._toggle_simple_mode)
        self.simple_mode_chk.pack(side="left", padx=(12, 0))
        self._advanced_widgets.append(self.session_number_label)

        row += 1
        self.run_mode_label = ttk.Label(frm, text="")
        self.run_mode_label.grid(row=row, column=0, sticky="w", **pad)
        self.run_mode_combo = ttk.Combobox(frm, state="readonly", width=30)
        self.run_mode_combo.grid(row=row, column=1, sticky="w", **pad)
        self.run_mode_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_run_mode_selected())
        self._advanced_widgets.extend([self.run_mode_label, self.run_mode_combo])

        row += 1
        self.model_label = ttk.Label(frm, text="")
        self.model_label.grid(row=row, column=0, sticky="w", **pad)
        self.model_combo = ttk.Combobox(frm, textvariable=self.model_var, values=MODEL_VALUES, width=30)
        self.model_combo.grid(row=row, column=1, sticky="w", **pad)
        self.model_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_estimate_input_changed())
        self.model_combo.bind("<FocusOut>", lambda _event: self._on_estimate_input_changed())
        self.estimated_time_lbl = ttk.Label(frm, textvariable=self.estimated_time_var, foreground="#444")
        self.estimated_time_lbl.grid(row=row, column=2, sticky="e", **pad)

        row += 1
        self.effort_label = ttk.Label(frm, text="")
        self.effort_label.grid(row=row, column=0, sticky="w", **pad)
        self.effort_combo = ttk.Combobox(frm, state="readonly", width=30)
        self.effort_combo.grid(row=row, column=1, sticky="w", **pad)
        self.effort_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_effort_selected())
        self._advanced_widgets.extend([self.effort_label, self.effort_combo])

        row += 1
        self.confirm_policy_label = ttk.Label(frm, text="")
        self.confirm_policy_label.grid(row=row, column=0, sticky="w", **pad)
        self.confirm_policy_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.confirm_policy_combo.grid(row=row, column=1, sticky="w", **pad)
        self.confirm_policy_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_confirm_policy_selected())
        self._advanced_widgets.extend([self.confirm_policy_label, self.confirm_policy_combo])

        row += 1
        self.project_scope_label = ttk.Label(frm, text="")
        self.project_scope_label.grid(row=row, column=0, sticky="w", **pad)
        self.project_scope_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.project_scope_combo.grid(row=row, column=1, sticky="w", **pad)
        self.project_scope_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_project_scope_selected())
        self._advanced_widgets.extend([self.project_scope_label, self.project_scope_combo])

        row += 1
        self.network_access_label = ttk.Label(frm, text="")
        self.network_access_label.grid(row=row, column=0, sticky="w", **pad)
        self.network_access_combo = ttk.Combobox(frm, state="readonly", width=44)
        self.network_access_combo.grid(row=row, column=1, sticky="w", **pad)
        self.network_access_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_network_access_selected())
        self._advanced_widgets.extend([self.network_access_label, self.network_access_combo])

        row += 1
        self.threshold_label = ttk.Label(frm, text="")
        self.threshold_label.grid(row=row, column=0, sticky="w", **pad)
        self.threshold_spin = ttk.Spinbox(frm, from_=10, to=95, textvariable=self.threshold_var, width=10)
        self.threshold_spin.grid(row=row, column=1, sticky="w", **pad)
        self.context_usage_lbl = ttk.Label(frm, textvariable=self.context_usage_var, foreground="#444")
        self.context_usage_lbl.grid(row=row, column=1, sticky="e", **pad)

        self.preflight_summary_chk = ttk.Checkbutton(frm, text="", variable=self.preflight_summary_var)
        self.preflight_summary_chk.grid(row=row, column=2, sticky="e", **pad)
        self._advanced_widgets.extend([self.threshold_label, self.threshold_spin, self.context_usage_lbl, self.preflight_summary_chk])

        row += 1
        self.completion_power_action_label = ttk.Label(frm, text="")
        self.completion_power_action_label.grid(row=row, column=0, sticky="w", **pad)
        self.completion_power_action_combo = ttk.Combobox(frm, state="readonly", width=30)
        self.completion_power_action_combo.grid(row=row, column=1, sticky="w", **pad)
        self.completion_power_action_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_completion_power_action_selected())
        power_delay_box = ttk.Frame(frm)
        power_delay_box.grid(row=row, column=2, sticky="e", **pad)
        self.completion_power_delay_label = ttk.Label(power_delay_box, text="")
        self.completion_power_delay_label.pack(side="left")
        self.completion_power_delay_spin = ttk.Spinbox(power_delay_box, from_=0, to=1440, textvariable=self.completion_power_delay_var, width=8)
        self.completion_power_delay_spin.pack(side="left", padx=(8, 0))
        self._advanced_widgets.extend([
            self.completion_power_action_label,
            self.completion_power_action_combo,
            power_delay_box,
        ])

        row += 1
        self.notify_on_plan_done_chk = ttk.Checkbutton(frm, text="", variable=self.notify_on_plan_done_var, command=self.app._save_settings)
        self.notify_on_plan_done_chk.grid(row=row, column=1, sticky="w", **pad)
        self.notify_on_needs_user_chk = ttk.Checkbutton(frm, text="", variable=self.notify_on_needs_user_var, command=self.app._save_settings)
        self.notify_on_needs_user_chk.grid(row=row, column=2, sticky="e", **pad)
        row += 1
        self.auto_git_backup_on_done_chk = ttk.Checkbutton(frm, text="", variable=self.auto_git_backup_on_done_var, command=self.app._save_settings)
        self.auto_git_backup_on_done_chk.grid(row=row, column=1, columnspan=2, sticky="w", **pad)
        self._advanced_widgets.extend([self.notify_on_plan_done_chk, self.notify_on_needs_user_chk, self.auto_git_backup_on_done_chk])

        row += 2
        self.log_label = ttk.Label(frm, text="")
        self.log_label.grid(row=row, column=0, sticky="w", **pad)
        self.log_entry = ttk.Entry(frm, textvariable=self.log_var, width=70)
        self.log_entry.grid(row=row, column=1, sticky="we", **pad)
        self.open_log_btn = ttk.Button(frm, text="", command=self._open_log)
        self.open_log_btn.grid(row=row, column=2, sticky="e", **pad)
        self._advanced_widgets.extend([self.log_label, self.log_entry, self.open_log_btn])

        row += 1
        self.conversation_file_label = ttk.Label(frm, text="")
        self.conversation_file_label.grid(row=row, column=0, sticky="w", **pad)
        self.conversation_file_entry = ttk.Entry(frm, textvariable=self.conversation_file_var, width=70)
        self.conversation_file_entry.grid(row=row, column=1, sticky="we", **pad)
        self.conversation_file_browse_btn = ttk.Button(frm, text="", command=self._pick_conversation_file)
        self.conversation_file_browse_btn.grid(row=row, column=2, sticky="e", **pad)
        self._advanced_widgets.extend([self.conversation_file_label, self.conversation_file_entry, self.conversation_file_browse_btn])

        row += 1
        btn_row = ttk.Frame(frm)
        btn_row.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        self.run_btn = ttk.Button(btn_row, text="", command=self._run)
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
        self.status_lbl = ttk.Label(frm, text="", foreground="#444")
        self.status_lbl.grid(row=row, column=0, columnspan=3, sticky="w", **pad)

        row += 1
        conversation_label_frame = ttk.Frame(frm)
        conversation_label_frame.grid(row=row, column=0, sticky="nw", **pad)
        self.conversation_label = ttk.Label(conversation_label_frame, text="")
        self.conversation_label.pack(anchor="w")
        self.view_conversation_btn = ttk.Button(conversation_label_frame, text="", command=self._open_conversation_viewer)
        self.view_conversation_btn.pack(anchor="w", pady=(8, 0))
        conversation_header = ttk.Frame(frm)
        conversation_header.grid(row=row, column=1, columnspan=2, sticky="we", padx=10, pady=(0, 0))
        conversation_header.columnconfigure(1, weight=1)
        self.conversation_context_lbl = ttk.Label(conversation_header, textvariable=self.context_usage_var, foreground="#444")
        self.conversation_context_lbl.grid(row=0, column=0, sticky="w")
        self.conversation_path_lbl = ttk.Label(conversation_header, textvariable=self.conversation_path_var, foreground="#666")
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
        except Exception:
            pass

    def _sync_canvas_width(self, event) -> None:
        try:
            self.canvas.itemconfigure(self._canvas_window, width=event.width)
        except Exception:
            pass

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
        step = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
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
        self.preflight_summary_chk.configure(text=self._t("preflight_summary"))
        self.log_label.configure(text=self._t("log_file"))
        self.conversation_file_label.configure(text=self._t("conversation_save_path"))
        self.plan_size_hint_lbl.configure(text=self._t("plan_size_hint"))
        self.project_browse_btn.configure(text=self._t("browse"))
        self.plan_browse_btn.configure(text=self._t("browse"))
        self.conversation_file_browse_btn.configure(text=self._t("browse"))
        self.open_log_btn.configure(text=self._t("open_log"))
        self.create_plan_btn.configure(text=self._t("create_plan"))
        self.session_name_label.configure(text=self._t("session_name"))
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
        self.network_access_label.configure(text=self._t("network_access"))
        self._refresh_network_access_combo()
        self.completion_power_action_label.configure(text=self._t("completion_power_action"))
        self.completion_power_delay_label.configure(text=self._t("completion_power_delay"))
        self._refresh_completion_power_action_combo()
        self.notify_on_plan_done_chk.configure(text=self._t("notify_on_plan_done"))
        self.notify_on_needs_user_chk.configure(text=self._t("notify_on_needs_user"))
        self.auto_git_backup_on_done_chk.configure(text=self._t("auto_git_backup_on_done"))
        self.simple_mode_chk.configure(text=self._t("simple_mode"))
        self.plan_inline_label.configure(text=self._t("plan_inline"))
        self.view_plan_btn.configure(text=self._t("view_plan"))
        self.conversation_label.configure(text=self._t("conversation_output"))
        self.view_conversation_btn.configure(text=self._t("view_conversation"))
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
        self._refresh_conversation_meta()
        self._refresh_estimated_time()

    def _pick_project(self) -> None:
        p = filedialog.askdirectory()
        if p:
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
            self.app._save_settings()

    def _resolve_plan_path(self) -> Path:
        project = Path(self.project_var.get().strip())
        plan_text = self.plan_var.get().strip() or "plan.md"
        plan = Path(plan_text)
        return (project / plan).resolve() if not plan.is_absolute() else plan.resolve()

    def _pick_conversation_file(self) -> None:
        initial_dir = self._conversation_path().parent
        p = filedialog.asksaveasfilename(
            initialdir=str(initial_dir),
            initialfile="conversation.jsonl",
            defaultextension=".jsonl",
            filetypes=[("JSON Lines", "*.jsonl"), ("All files", "*.*")],
        )
        if p:
            self.conversation_file_var.set(p)
            self._last_conversation_signature = ""
            self._refresh_conversation_meta()
            self.app._save_settings()

    def _check_codex(self) -> None:
        try:
            proc = subprocess.run(["codex", "--version"], capture_output=True, text=True)
            if proc.returncode == 0:
                messagebox.showinfo(self._t("codex_title"), self._t("codex_ok"))
            else:
                messagebox.showerror(self._t("codex_title"), proc.stderr or proc.stdout or self._t("codex_failed"))
        except Exception as e:
            messagebox.showerror(self._t("codex_title"), str(e))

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
        try:
            size = path.stat().st_size
            with path.open("rb") as handle:
                handle.seek(max(0, size - max_bytes))
                return handle.read(max_bytes).decode("utf-8", errors="replace")
        except Exception:
            return ""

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
            usage_value = self._latest_context_usage_from_log()
            if usage_value:
                self.context_usage_value_var.set(usage_value)
        if not usage_value or usage_value == "-":
            usage_value = self._t("context_usage_missing")
        self.context_usage_var.set(self._t("context_usage", value=usage_value))
        self.conversation_path_var.set(f"{self._t('conversation_file')}：{self._short_path(self._conversation_path())}")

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
            lambda: self.plan_inline_text.get("1.0", "end-1c"),
        )

    def _open_conversation_viewer(self) -> None:
        self._open_text_viewer(
            self._t("conversation_output"),
            self._current_conversation_text,
            refresh_before_read=self._refresh_conversation_from_disk,
        )

    def _export_conversation(self, file_type: str) -> None:
        try:
            self._refresh_conversation_from_disk()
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
            except Exception:
                pass
        except Exception as e:
            messagebox.showerror(self._t("error_title"), str(e))

    def _conversation_markdown(self) -> str:
        path = self._conversation_path()
        events = self._read_conversation_events_v2(path)
        if not events:
            return self._current_conversation_text()
        lines = [
            f"# {self._t('conversation_output')}",
            "",
            f"- {self._t('conversation_file')}: `{path}`",
            "",
        ]
        for item in events:
            event = str(item.get("event") or "")
            ts = str(item.get("ts") or "")
            marker = str(item.get("marker") or "").strip()
            step = str(item.get("step") or "").strip()
            title = {
                "prompt": self._t("event_prompt"),
                "assistant": self._t("event_assistant"),
                "status": self._t("event_status"),
            }.get(event, event or self._t("event_generic"))
            header = f"## {title}"
            if marker:
                header += f" [{marker}]"
            lines.extend([header, ""])
            meta = []
            if ts:
                meta.append(f"时间：{ts}")
            if step and event != "status":
                meta.append(f"{self._t('current_step')}：{step}")
            if meta:
                lines.extend(["> " + " | ".join(meta), ""])
            text = str(item.get("text") or "").strip()
            if text:
                lines.extend([text, ""])
        return "\n".join(lines).rstrip()

    def _current_conversation_text(self) -> str:
        try:
            selected = self.conversation_notebook.select()
            if selected:
                for widget in self.conversation_tabs.values():
                    if str(widget.master) == selected:
                        return widget.get("1.0", "end-1c")
        except Exception:
            pass
        path = self._conversation_path()
        events = self._read_conversation_events_v2(path)
        rendered = self._render_conversation_events_v2(events)
        if rendered:
            return "\n\n".join(f"==== {title} ====\n{text}" for title, text in rendered.items())
        return ""

    def _refresh_conversation_from_disk(self) -> None:
        path = self._conversation_path()
        events = self._read_conversation_events_v2(path)
        rendered = self._render_conversation_events_v2(events)
        self._sync_conversation_tabs_v2(rendered)

    def _open_text_viewer(
        self,
        title: str,
        read_text,
        refresh_before_read=None,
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
            text.configure(state="normal")
            text.delete("1.0", "end")
            if value:
                text.insert("1.0", value)
            text.configure(state="disabled")
            text.see("end")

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

        refresh_btn = ttk.Button(toolbar, text=self._t("refresh"), command=reload_text)
        refresh_btn.pack(side="left")
        max_btn = ttk.Button(toolbar, text=self._t("maximize"), command=maximize_or_restore)
        max_btn.pack(side="left", padx=8)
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
            return Path(log_text).parent / "conversation.jsonl"
        project = Path(self.project_var.get().strip())
        return project / "tools" / "codex-longrunner" / ".longrunner" / "conversation.jsonl"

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
        if not path.exists():
            return []
        raw = self._read_tail_text(path, 800000)
        if not raw:
            return []
        events: list[dict] = []
        for line in [line for line in raw.splitlines() if line.strip()][-180:]:
            try:
                item = json.loads(line)
            except Exception:
                continue
            if isinstance(item, dict):
                events.append(item)
        return events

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
                header += f" | {self._t('current_step')}：{step}"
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
            rendered[title] = "\n\n".join(blocks).strip()[-60000:]
        return rendered

    def _sync_conversation_tabs_v2(self, rendered: dict[str, str]) -> None:
        if not rendered:
            rendered = {self._t("current_conversation"): ""}
        if len(rendered) > 1 and self._t("current_conversation") in rendered and not rendered[self._t("current_conversation")].strip():
            rendered = {title: text for title, text in rendered.items() if title != self._t("current_conversation")}
        existing = set(self.conversation_tabs.keys())
        wanted = set(rendered.keys())
        for title in existing - wanted:
            widget = self.conversation_tabs.pop(title)
            self.conversation_notebook.forget(widget.master)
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
            current = widget.get("1.0", "end-1c")
            if current == text_value:
                continue
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            if text_value:
                widget.insert("1.0", text_value)
            widget.configure(state="disabled")
            widget.see("end")
        self._refresh_context_usage_for_selected_tab()

    def _render_conversation_file(self, path: Path) -> str:
        if not path.exists():
            return ""
        raw = self._read_tail_text(path, 500000)
        if not raw:
            return ""
        lines = [line for line in raw.splitlines() if line.strip()][-120:]
        blocks: list[str] = []
        for line in lines:
            try:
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
                header += f" | {self._t('current_step')}：{step}"
            if event == "prompt" and step:
                text = "LongRunner 已发送继续指令。"
            blocks.append(f"{header}\n{text}" if text else header)
        return "\n\n".join(blocks).strip()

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
        raw = self._read_tail_text(rollout, 800000)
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
        body = "\n\n".join(deduped[-8:])
        return f"原始 rollout：{rollout}\n\n{body}"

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
            try:
                if self.app.is_ready_for_polling():
                    self._refresh_conversation_meta()
                    conversation_path = self._conversation_path()
                    try:
                        stat = conversation_path.stat()
                        signature = f"{conversation_path}|{stat.st_mtime_ns}|{stat.st_size}|{self._lang()}"
                    except Exception:
                        signature = f"{conversation_path}|missing|{self._lang()}"
                    if signature == self._last_conversation_signature:
                        self.app.root.after(1000, tick)
                        return
                    self._last_conversation_signature = signature
                    events = self._read_conversation_events_v2(conversation_path)
                    rendered = self._render_conversation_events_v2(events)
                    if rendered:
                        self._sync_conversation_tabs_v2(rendered)
                    else:
                        self._sync_conversation_tabs_v2({self._t("current_conversation"): self._render_rollout_fallback()})
            except Exception:
                pass
            self.app.root.after(1000, tick)

        self.app.root.after(500, tick)

    def _create_plan_template(self) -> None:
        try:
            target = self._resolve_plan_path()
            if target.exists():
                messagebox.showinfo(self._t("log_title"), self._t("plan_created", path=str(target)))
                try:
                    subprocess.Popen(["notepad.exe", str(target)])
                except Exception:
                    pass
                return

            text = "- [ ] Write the first task clearly\n- [ ] Write the second task\n- [ ] Optional third task\n"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            self.plan_var.set(str(target))
            self.app._save_settings()
            messagebox.showinfo(self._t("log_title"), self._t("plan_created", path=str(target)))
            try:
                subprocess.Popen(["notepad.exe", str(target)])
            except Exception:
                pass
        except Exception as e:
            messagebox.showerror(self._t("error_title"), self._t("plan_create_failed", err=str(e)))

    def _run(self) -> None:
        if self.state.running:
            return

        project = Path(self.project_var.get().strip())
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
        conversation_path = Path(conversation_text) if conversation_text else (log_path.parent / "conversation.jsonl")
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
        confirm_policy = _normalize_confirm_policy(self.confirm_policy_var.get())
        project_scope = _normalize_project_scope(self.project_scope_var.get())
        network_access = _normalize_network_access(self.network_access_var.get())
        completion_power_action = _normalize_completion_power_action(self.completion_power_action_var.get())
        completion_power_delay_minutes = max(0, int(self.completion_power_delay_var.get() or 0))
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
            try:
                _append_gui_log(log_path, f"RUN_WORKER_START: project={project} pid={os.getpid()} mode={run_mode} model={model or '-'} effort={effort} confirmPolicy={confirm_policy} projectScope={project_scope} networkAccess={network_access}")
                assert self.state.stop_event is not None
                assert self.state.pause_event is not None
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
                    preflight_summary=preflight_summary,
                    run_mode=run_mode,
                    model=model,
                    effort=effort,
                    confirm_policy=confirm_policy,
                    project_scope=project_scope,
                    network_access=network_access,
                    conversation_path=conversation_path,
                    original_plan_path=original_plan,
                )
                _append_gui_log(log_path, f"RUN_WORKER_EXIT: rc={rc}")
                if rc == 0:
                    self.state.needs_user = False
                    if bool(self.auto_git_backup_on_done_var.get()):
                        self._auto_git_backup(project, log_path)
                    if bool(self.notify_on_plan_done_var.get()):
                        self.app.notify_desktop(self.title(), "项目计划已完成。")
                    self._schedule_completion_power_action(
                        completion_power_action,
                        completion_power_delay_minutes,
                        log_path,
                    )
                elif rc == 1 and bool(self.notify_on_needs_user_var.get()):
                    self.state.needs_user = True
                    self.app.notify_desktop(self.title(), "需要用户批准或接管。")
            except BaseException as exc:
                err = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                _append_gui_log(log_path, f"RUN_WORKER_CRASH: {err}")
                self.app.root.after(
                    0,
                    lambda: messagebox.showerror(self._t("error_title"), f"LongRunner stopped:\n{exc}"),
                )
            finally:
                _release_run_lock(self.state.lock_handle, lock_path, project)
                self.state.running = False
                self.state.paused = False
                self.state.stopping = False
                self.state.stop_event = None
                self.state.pause_event = None
                self.state.lock_handle = None
                self.app.root.after(0, self._refresh_status)

        self.state.running = True
        self.state.paused = False
        self.state.stopping = False
        self.state.needs_user = False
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
                    self.app.notify_desktop(self.title(), "项目完成，但自动备份失败：Git add 失败。")
                    return
                stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                commit = self._run_git(["commit", "-m", f"LongRunner backup {stamp}"], project, log_path)
                if commit.returncode != 0:
                    _append_gui_log(log_path, f"AUTO_GIT_COMMIT_FAILED: {commit.stderr or commit.stdout}")
                    self.app.notify_desktop(self.title(), "项目完成，但自动备份失败：Git commit 失败。")
                    return
            else:
                _append_gui_log(log_path, "AUTO_GIT_NO_CHANGES: pushing current branch only")
            push = self._run_git(["push", "-u", "origin", "HEAD"], project, log_path, timeout=180)
            if push.returncode != 0:
                _append_gui_log(log_path, f"AUTO_GIT_PUSH_FAILED: {push.stderr or push.stdout}")
                self.app.notify_desktop(self.title(), "项目完成，但自动备份失败：Git push 失败。")
                return
            _append_gui_log(log_path, "AUTO_GIT_DONE: committed and pushed")
            self.app.notify_desktop(self.title(), "项目完成，已自动提交并推送到私有仓库。")
        except Exception as exc:
            _append_gui_log(log_path, f"AUTO_GIT_CRASH: {exc}")
            self.app.notify_desktop(self.title(), "项目完成，但自动备份异常。")

    def _schedule_completion_power_action(self, action: str, delay_minutes: int, log_path: Path) -> None:
        action = _normalize_completion_power_action(action)
        if action == "none":
            return
        delay_seconds = max(0, int(delay_minutes)) * 60
        _append_gui_log(log_path, f"COMPLETION_POWER_ACTION: action={action} delaySeconds={delay_seconds}")

        def power_worker() -> None:
            if delay_seconds:
                time.sleep(delay_seconds)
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
            except Exception as exc:
                _append_gui_log(log_path, f"COMPLETION_POWER_ACTION_FAILED: {exc}")

        threading.Thread(target=power_worker, daemon=True).start()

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
        self._refresh_status()

    def _resume_run(self) -> None:
        self.request_resume_run()

    def request_resume_run(self) -> None:
        if self.state.pause_event is not None:
            self.state.pause_event.clear()
        self.state.paused = False
        self.state.needs_user = False
        self._refresh_status()

    def _help_content(self) -> tuple[str, str]:
        lang = self.app.language_var.get()
        if _is_traditional_language(lang):
            return (
                "Codex LongRunner 使用說明",
                "Codex LongRunner 用法\n\n"
                "1. 選擇包含 AGENTS.md 的項目根目錄。\n"
                "2. 首次使用前請在 PowerShell 執行 codex --version；能看到版本號才表示本機 codex CLI 可用。\n"
                "3. 計劃內容可以直接輸入方案、需求文檔或清單，不要求 - [ ] 格式；LongRunner 會同時保存原始計劃和執行清單，執行時以原始計劃為準。\n"
                "4. 後台模式：不佔用 Windows 焦點，你可以繼續正常使用電腦；對話輸出區會顯示 prompt、Codex 回覆和背景資訊占用率。\n"
                "5. Windows UI 驅動模式：更像人工操作 Codex Desktop，通常更容易看到原生對話和上下文占用率，但會佔用 Windows 焦點。\n"
                "6. Codex Desktop 可視模式：透過 app-server 代理控制，較少佔用焦點，但執行緒可能顯示為 custom，原生上下文占用率不一定顯示。\n"
                "7. 選擇「計劃完成前完全不打擾」時，LongRunner 會要求 Codex 只在當前項目根目錄內工作；禁止讀取、訪問、掃描、修改其他項目根目錄或項目外文件。若必須越界，必須停止並輸出 NEEDS_USER。\n"
                "8. 對話記錄預設保存為 conversation.jsonl，也可以自行選擇保存路徑，並可導出 MD/TXT。\n"
                "9. 上下文閾值觸發新對話前，LongRunner 會先把新學到的項目知識追加到 AGENTS.md，再新建對話繼續。\n"
                "10. 執行清單全部勾選後，LongRunner 會先做最終審計；若發現殘留問題，會自動把新待辦追加回計劃繼續處理。\n"
                "11. 暫停接管：當前回合結束後暫停；繼續執行：從暫停狀態恢復；停止運行：當前回合結束後徹底停止。\n\n"
                "問題反饋：請附截圖和日誌。\n郵箱：xiaojuner_2005@foxmail.com\n微信：F2280417825",
            )
        if _base_language(lang) == "zh":
            return (
                "Codex LongRunner 使用帮助",
                "Codex LongRunner 用法\n\n"
                "1. 选择包含 AGENTS.md 的项目根目录。\n"
                "2. 首次使用前请在 PowerShell 执行 codex --version；能看到版本号才表示本机 codex CLI 可用。\n"
                "3. 计划内容可以直接输入方案、需求文档或清单，不要求 - [ ] 格式；LongRunner 会同时保存原始计划和执行清单，执行时以原始计划为准。\n"
                "4. 后台模式：不占用 Windows 焦点，你可以继续正常使用电脑；对话输出区会显示 prompt、Codex 回复和背景信息占用率。\n"
                "5. Windows UI 驱动模式：更像人工操作 Codex Desktop，通常更容易看到原生对话和上下文占用率，但会占用 Windows 焦点。\n"
                "6. Codex Desktop 可视模式：通过 app-server 代理控制，较少占用焦点，但线程可能显示为 custom，原生上下文占用率不一定显示。\n"
                "7. 选择“计划完成前完全不打扰”时，LongRunner 会要求 Codex 只在当前项目根目录内工作；禁止读取、访问、扫描、修改其他项目根目录或项目外文件。若必须越界，必须停止并输出 NEEDS_USER。\n"
                "8. 对话记录默认保存为 conversation.jsonl，也可以自行选择保存路径，并可导出 MD/TXT。\n"
                "9. 上下文阈值触发新对话前，LongRunner 会先把新学到的项目知识追加到 AGENTS.md，再新建对话继续。\n"
                "10. 执行清单全部勾选后，LongRunner 会先做最终审计；若发现残留问题，会自动把新待办追加回计划继续处理。\n"
                "11. 暂停接管：当前回合结束后暂停；继续执行：从暂停状态恢复；停止运行：当前回合结束后彻底停止。\n\n"
                "问题反馈：请附截图和日志。\n邮箱：xiaojuner_2005@foxmail.com\n微信：F2280417825",
            )
        if _is_chinese_language(lang):
            if _is_traditional_language(lang):
                return (
                    "Codex LongRunner ????",
                    "Codex LongRunner ??\n\n"
                    "1. ???? AGENTS.md ???????\n"
                    "2. ??????? PowerShell ?? codex --version???????????? codex CLI ???\n"
                    "3. ???????????????????????? - [ ] ????? 20 ??????????????? token ???\n"
                    "4. ???????? Windows ??????????????????????? LongRunner ??? prompt?Codex ???STEP_DONE / NEEDS_USER???????????????? Codex Desktop ??????????????????\n"
                    "5. Windows UI ???????????? Codex Desktop ????????????????????????????? Windows ????????????????\n"
                    "6. Codex Desktop ???????? Codex Desktop ?????? app-server ??????? UI ?????????????????? custom?????????????????\n"
                    "7. ????????? conversation.jsonl????????????????????????????????????? MD/TXT?\n"
                    "8. ?????????????????????????????????????????????????\n"
                    "9. ????????????LongRunner ?????????????? AGENTS.md?????????\n"
                    "10. ??????????????????????????????????????????????????????\n"
                    "11. ???????? LongRunner ???????????????\n\n"
                    "?????????????\n???xiaojuner_2005@foxmail.com\n???F2280417825",
                )
            return (
                "Codex LongRunner ????",
                "Codex LongRunner ??\n\n"
                "1. ???? AGENTS.md ???????\n"
                "2. ??????? PowerShell ?? codex --version???????????? codex CLI ???\n"
                "3. ???????????????????????? - [ ] ????? 20 ??????????????? token ???\n"
                "4. ???????? Windows ??????????????????????? LongRunner ??? prompt?Codex ???STEP_DONE / NEEDS_USER???????????????? Codex Desktop ??????????????????\n"
                "5. Windows UI ???????????? Codex Desktop ????????????????????????????? Windows ?????????????????\n"
                "6. Codex Desktop ???????? Codex Desktop ?????? app-server ??????? UI ????????????????? custom?????????????????\n"
                "7. ????????? conversation.jsonl????????????????????????????????????? MD/TXT?\n"
                "8. ?????????????????????????????????????????????????\n"
                "9. ????????????LongRunner ?????????????? AGENTS.md?????????\n"
                "10. ??????????????????????????????????????????????????????\n"
                "11. ???????? LongRunner ???????????????\n\n"
                "?????????????\n???xiaojuner_2005@foxmail.com\n???F2280417825",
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
            "8. Conversation records default to conversation.jsonl, but you can choose the save path. Use Open conversation to view it, or export MD/TXT.\n"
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
        self.project_scope_combo.configure(state=("disabled" if self.state.running else "readonly"))
        self.network_access_combo.configure(state=("disabled" if self.state.running else "readonly"))
        self.completion_power_action_combo.configure(state=("disabled" if self.state.running else "readonly"))
        self.completion_power_delay_spin.configure(state=("disabled" if self.state.running else "normal"))
        self.auto_git_backup_on_done_chk.configure(state=("disabled" if self.state.running else "normal"))
        if self.state.stopping:
            text = self._t("stopping")
        elif self.state.paused:
            text = self._t("paused")
        else:
            text = self._t("running") if self.state.running else self._t("idle")
        self.status_lbl.configure(text=text)
        self._refresh_conversation_meta()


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
        self.mobile_url_raw = ""
        self._poll_resume_at = 0.0
        self.mobile_server: MobileControlServer | None = None
        self.tray_icon: _WindowsTrayIcon | None = None
        self._hidden_to_tray = False
        self._tray_actions: "queue.Queue[str]" = queue.Queue()
        self._last_restore_request = 0.0

        self._configure_stable_theme()
        self._build_ui()
        self._start_tray_icon()
        self._poll_tray_actions()
        self._poll_restore_request()
        self._load_projects(settings)
        self._sync_tab_titles()
        self._start_process_status_poll()
        self.root.after(120, self._start_mobile_server)

    def _start_mobile_server(self) -> None:
        try:
            server = MobileControlServer(self)
            server.start()
            self.mobile_server = server
            urls = getattr(server, "urls", [server.url])
            self.mobile_url_raw = urls[0] if urls else server.url
            self.mobile_url_var.set("手机控制：" + "  |  ".join(urls))
        except Exception as exc:
            self.mobile_url_raw = ""
            self.mobile_url_var.set(f"Mobile unavailable: {exc}")

    def _start_tray_icon(self) -> None:
        try:
            tray = _WindowsTrayIcon(self, Path("installer/assets/CodexLongRunner.ico").resolve())
            tray.start()
            self.tray_icon = tray
            self.mobile_copy_status_var.set("")
        except Exception as exc:
            self.tray_icon = None
            self.mobile_copy_status_var.set(f"托盘图标启动失败：{exc}")

    def enqueue_tray_action(self, action: str) -> None:
        self._tray_actions.put(action)

    def _poll_tray_actions(self) -> None:
        while True:
            try:
                action = self._tray_actions.get_nowait()
            except queue.Empty:
                break
            if action == "restore":
                self.restore_from_tray()
            elif action == "exit":
                self.exit_from_tray()
        self.root.after(120, self._poll_tray_actions)

    def _poll_restore_request(self) -> None:
        try:
            path = _restore_request_path(self.settings_path)
            if path.exists():
                value = float(path.read_text(encoding="utf-8").strip() or "0")
                if value > self._last_restore_request:
                    self._last_restore_request = value
                    self.restore_from_tray()
        except Exception:
            pass
        self.root.after(500, self._poll_restore_request)

    def _get_settings_path(self) -> Path:
        return _default_settings_path()

    def _load_settings(self) -> dict:
        try:
            if self.settings_path.exists():
                data = json.loads(self.settings_path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}
        return {}

    def _save_settings(self) -> None:
        try:
            data = {
                "language": self.language_var.get().strip() or "zh",
                "projects": [p.as_settings() for p in self.panels],
                "recycled_projects": self.recycled_projects,
            }
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            self.settings_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _load_language_default(self, settings: dict) -> str:
        lang = str(settings.get("language", "")).strip()
        return lang if lang in LANGUAGE_VALUES else "zh"

    def _t(self, key: str, **kwargs: str) -> str:
        lang = self.language_var.get().strip() or "en"
        base_lang = _base_language(lang)
        text = UI_TEXT.get(base_lang, UI_TEXT["en"]).get(key)
        if text is None:
            text = UI_TEXT["en"].get(key, key)
        return text.format(**kwargs)

    def _configure_stable_theme(self) -> None:
        """Use explicit light colors to avoid native ttk black repaint flashes on restore."""
        try:
            self.root.configure(background="#f3f4f6")
            style = ttk.Style(self.root)
            if "clam" in style.theme_names():
                style.theme_use("clam")
            style.configure(".", background="#f3f4f6", foreground="#111827", fieldbackground="#ffffff")
            style.configure("TFrame", background="#f3f4f6")
            style.configure("TLabel", background="#f3f4f6", foreground="#111827")
            style.configure("TButton", background="#ffffff", foreground="#111827", padding=(8, 4))
            style.map("TButton", background=[("active", "#e5e7eb"), ("disabled", "#f3f4f6")])
            style.configure("TCheckbutton", background="#f3f4f6", foreground="#111827")
            style.configure("TEntry", fieldbackground="#ffffff", foreground="#111827")
            style.configure("TCombobox", fieldbackground="#ffffff", foreground="#111827", background="#ffffff")
            style.configure("TSpinbox", fieldbackground="#ffffff", foreground="#111827", background="#ffffff")
            style.configure("TNotebook", background="#f3f4f6", borderwidth=0)
            style.configure("TNotebook.Tab", background="#e5e7eb", foreground="#111827", padding=(10, 4))
            style.map("TNotebook.Tab", background=[("selected", "#ffffff"), ("active", "#f9fafb")])
        except Exception:
            pass

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        self.root.bind("<Map>", self._on_window_mapped, add="+")
        self.root.bind("<Unmap>", self._on_window_unmapped, add="+")

        top = ttk.Frame(self.root)
        top.pack(fill="x")

        self.version_label = ttk.Label(top, text=f"v{APP_VERSION}", foreground="#666")
        self.version_label.pack(side="left", padx=(10, 4), pady=6)

        self.language_label = ttk.Label(top, text="")
        self.language_label.pack(side="left", **pad)
        self.language_combo = ttk.Combobox(top, values=[LANGUAGE_LABELS[code] for code in LANGUAGE_VALUES], state="readonly", width=16)
        self.language_combo.pack(side="left", **pad)
        self.language_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_language_changed())

        self.add_btn = ttk.Button(top, text="", command=self._add_project)
        self.add_btn.pack(side="left", **pad)
        self.remove_btn = ttk.Button(top, text="", command=self._remove_project)
        self.remove_btn.pack(side="left", **pad)
        self.recycle_btn = ttk.Button(top, text="", command=self._show_recycle_bin)
        self.recycle_btn.pack(side="left", **pad)
        self.running_count_label = ttk.Label(top, textvariable=self.running_count_var, foreground="#444")
        self.running_count_label.pack(side="left", padx=(18, 6), pady=6)
        self.pause_all_btn = ttk.Button(top, text="", command=lambda: self._control_panels(self._running_panels(), "pause"))
        self.pause_all_btn.pack(side="left", **pad)
        self.resume_all_btn = ttk.Button(top, text="", command=lambda: self._control_panels(self._running_panels(), "resume"))
        self.resume_all_btn.pack(side="left", **pad)
        self.stop_all_btn = ttk.Button(top, text="", command=lambda: self._control_panels(self._running_panels(), "stop"))
        self.stop_all_btn.pack(side="left", **pad)
        self.process_manager_btn = ttk.Button(top, text="", command=self._show_process_manager, width=18)
        self.process_manager_btn.pack(side="right", padx=(6, 10), pady=6)
        self.mobile_btn = ttk.Button(top, text="", command=self._copy_mobile_url, width=12)
        self.mobile_btn.pack(side="right", padx=(6, 0), pady=6)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True)

        # Bottom status bar: show which LongRunner processes/panels are running.
        bottom = ttk.Frame(self.root)
        bottom.pack(fill="x")
        self.mobile_status_label = ttk.Label(bottom, textvariable=self.mobile_url_var, foreground="#1d4ed8", anchor="w")
        self.mobile_status_label.pack(fill="x", padx=10, pady=(0, 2))
        self.mobile_status_label.configure(cursor="hand2")
        self.mobile_status_label.bind("<Button-1>", lambda _event: self._copy_mobile_url())
        self.mobile_copy_status_label = ttk.Label(bottom, textvariable=self.mobile_copy_status_var, foreground="#0f766e", anchor="w")
        self.mobile_copy_status_label.pack(fill="x", padx=10, pady=(0, 2))
        self.proc_status_label = ttk.Label(bottom, textvariable=self.proc_status_var, foreground="#444", anchor="w")
        self.proc_status_label.pack(fill="x", padx=10, pady=(0, 8))

        self.root.geometry("1180x800")
        self._apply_language()

    def _on_window_mapped(self, event: tk.Event) -> None:
        if event.widget is self.root:
            self._poll_resume_at = time.monotonic() + 1.5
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
        return time.monotonic() >= self._poll_resume_at

    def _schedule_restore_redraw(self) -> None:
        for delay in (20, 80, 180, 420):
            self.root.after(delay, self._force_restore_redraw)

    def _force_restore_redraw(self) -> None:
        try:
            if self.root.state() == "iconic":
                return
            self.root.configure(background="#f3f4f6")
            self.root.update_idletasks()
            for panel in self.panels:
                panel.frame.update_idletasks()
            self.notebook.update_idletasks()
        except Exception:
            pass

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
        self.mobile_btn.configure(text=self._t("mobile_control"))
        for p in self.panels:
            p._apply_language()
        try:
            self._refresh_global_process_controls()
        except Exception:
            pass

    def _on_language_changed(self) -> None:
        selected = self.language_combo.get().strip()
        lang = LANGUAGE_CODES_BY_LABEL.get(selected, selected)
        if lang not in LANGUAGE_VALUES:
            lang = "en"
        self.language_var.set(lang)
        self._apply_language()
        self._save_settings()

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
        self.mobile_copy_status_var.set("已复制手机控制链接；打不开时请尝试状态栏里的其他地址")
        self.root.after(2500, lambda: self.mobile_copy_status_var.set(""))

    def hide_to_tray(self) -> None:
        self._hidden_to_tray = True
        self.root.withdraw()
        self.mobile_copy_status_var.set(self._t("tray_hidden"))
        self.root.after(2500, lambda: self.mobile_copy_status_var.set(""))
        if self.tray_icon is not None:
            self.tray_icon.notify(self._t("window_title"), self._t("tray_hidden"))

    def restore_from_tray(self) -> None:
        self._hidden_to_tray = False
        self.root.deiconify()
        try:
            self.root.state("normal")
        except Exception:
            pass
        self.root.lift()
        self.root.after(80, self.root.focus_force)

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
        def collect() -> dict:
            projects = []
            for index, panel in enumerate(self.panels):
                status = "idle"
                status_label = self._t("idle")
                if panel.state.stopping:
                    status = "stopping"
                    status_label = self._t("status_stopping")
                elif panel.state.paused:
                    status = "paused"
                    status_label = self._t("status_paused")
                elif panel.state.running:
                    status = "running"
                    status_label = self._t("status_running")
                elif panel.state.needs_user:
                    status = "paused"
                    status_label = "需要用户处理"
                conversation_tail = panel._render_conversation_file(panel._conversation_path())
                if len(conversation_tail) > 6000:
                    conversation_tail = "...\n" + conversation_tail[-6000:]
                projects.append(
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
                        "conversation_tail": conversation_tail,
                    }
                )
            return {"projects": projects, "running_count": len([p for p in self.panels if p.state.running])}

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
        projects = settings.get("projects")
        if not isinstance(projects, list) or not projects:
            projects = [
                {
                    "project_root": str(Path.cwd()),
                    "plan_file": "plan.md",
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
                    "network_access": DEFAULT_NETWORK_ACCESS,
                    "simple_mode": DEFAULT_SIMPLE_MODE,
                    "completion_power_action": DEFAULT_COMPLETION_POWER_ACTION,
                    "completion_power_delay_minutes": DEFAULT_COMPLETION_POWER_DELAY_MINUTES,
                    "notify_on_plan_done": DEFAULT_NOTIFY_ON_PLAN_DONE,
                    "notify_on_needs_user": DEFAULT_NOTIFY_ON_NEEDS_USER,
                    "auto_git_backup_on_done": DEFAULT_AUTO_GIT_BACKUP_ON_DONE,
                    "plan_inline": "",
                }
            ]
        else:
            for proj in projects:
                if not isinstance(proj, dict):
                    continue
                if int(proj.get("threshold_pct") or 0) == 70:
                    proj["threshold_pct"] = DEFAULT_THRESHOLD_PCT
                if str(proj.get("model") or "").strip() in {"", "gpt-5.2"}:
                    proj["model"] = DEFAULT_MODEL
                if str(proj.get("confirm_policy") or "").strip() in {"", "auto_continue"}:
                    proj["confirm_policy"] = DEFAULT_CONFIRM_POLICY
                if str(proj.get("network_access") or "").strip() in {"", "network_disabled"}:
                    proj["network_access"] = DEFAULT_NETWORK_ACCESS
                if "simple_mode" not in proj:
                    proj["simple_mode"] = DEFAULT_SIMPLE_MODE
                elif proj.get("simple_mode") is True:
                    proj["simple_mode"] = DEFAULT_SIMPLE_MODE
                if "completion_power_action" not in proj:
                    proj["completion_power_action"] = DEFAULT_COMPLETION_POWER_ACTION
                if "completion_power_delay_minutes" not in proj:
                    proj["completion_power_delay_minutes"] = DEFAULT_COMPLETION_POWER_DELAY_MINUTES
                if "notify_on_plan_done" not in proj:
                    proj["notify_on_plan_done"] = DEFAULT_NOTIFY_ON_PLAN_DONE
                if "notify_on_needs_user" not in proj:
                    proj["notify_on_needs_user"] = DEFAULT_NOTIFY_ON_NEEDS_USER
                if "auto_git_backup_on_done" not in proj:
                    proj["auto_git_backup_on_done"] = DEFAULT_AUTO_GIT_BACKUP_ON_DONE

        for proj in projects:
            self._add_project(initial=proj, save=False)
        self._save_settings()

    def _add_project(self, *, initial: dict | None = None, save: bool = True) -> None:
        proj = initial or {
            "project_root": str(Path.cwd()),
            "plan_file": "plan.md",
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
            "network_access": DEFAULT_NETWORK_ACCESS,
            "simple_mode": DEFAULT_SIMPLE_MODE,
            "completion_power_action": DEFAULT_COMPLETION_POWER_ACTION,
            "completion_power_delay_minutes": DEFAULT_COMPLETION_POWER_DELAY_MINUTES,
            "notify_on_plan_done": DEFAULT_NOTIFY_ON_PLAN_DONE,
            "notify_on_needs_user": DEFAULT_NOTIFY_ON_NEEDS_USER,
            "auto_git_backup_on_done": DEFAULT_AUTO_GIT_BACKUP_ON_DONE,
            "plan_inline": "",
        }
        panel = ProjectPanel(self, self.notebook, proj)
        self.panels.append(panel)
        self.notebook.add(panel.frame, text=panel.title())
        self.notebook.select(panel.frame)
        self._apply_language()
        self._sync_tab_titles()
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
                if self.is_ready_for_polling():
                    self.proc_status_var.set(self._build_process_status_text())
                    self._refresh_global_process_controls()
            except Exception:
                # Never let UI break because status polling failed.
                pass
            self.root.after(3000, tick)

        self.root.after(1200, tick)

    def _build_process_status_text(self) -> str:
        # Panel states (per project tab)
        running_panels = [p.title() for p in self.panels if getattr(p.state, "running", False)]
        panels_text = " / ".join(running_panels) if running_panels else "-"

        # OS processes (CodexLongRunner.exe)
        pids_text = self._get_codex_longrunner_pids_text()
        return self._t("process_status", panels=panels_text, pids=pids_text)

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
                ["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq CodexLongRunner.exe"],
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
            if len(parts) >= 2 and parts[0].lower() == "codexlongrunner.exe":
                pid = parts[1].strip().strip('"')
                if pid.isdigit():
                    pids.append(pid)
        return ",".join(pids) if pids else "-"

    def shutdown(self) -> None:
        try:
            if self.mobile_server is not None:
                self.mobile_server.stop()
        except Exception:
            pass
        try:
            if self.tray_icon is not None:
                self.tray_icon.stop()
        except Exception:
            pass


def main() -> None:
    root = tk.Tk()
    root.withdraw()
    root.configure(background="#f3f4f6")
    app_settings = _default_settings_path()
    app_lock = _acquire_app_lock(app_settings)
    if app_lock is None:
        _write_restore_request(app_settings)
        if not _restore_existing_app_window():
            messagebox.showinfo("Codex LongRunner", "Codex LongRunner 已经在后台运行。")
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
