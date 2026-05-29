from __future__ import annotations

import dataclasses
import contextvars
import datetime as _dt
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import traceback
from pathlib import Path
from typing import Optional


PLAN_PENDING_RE = re.compile(r"^\s*-\s*\[\s*\]\s+(?P<item>.+?)\s*$")
_CONVERSATION_PATH_OVERRIDE: contextvars.ContextVar[Path | None] = contextvars.ContextVar(
    "conversation_path_override",
    default=None,
)


class AppServerError(RuntimeError):
    pass


class ThreadUnavailableError(AppServerError):
    pass


class PlanReadError(AppServerError):
    pass


TRANSIENT_ERROR_PATTERNS = (
    "429",
    "524",
    "reconnecting",
    "rate limit",
    "temporarily",
    "timeout",
    "timed out",
    "network",
    "connection",
    "connect",
    "broken pipe",
    "reset",
    "app-server process is not running",
    "desktop app-server",
)


THREAD_UNAVAILABLE_PATTERNS = (
    "thread not found",
    "thread id",
    "unknown thread",
    "no thread",
    "not found",
)


def _is_transient_runner_error(exc: BaseException) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(pattern in text for pattern in TRANSIENT_ERROR_PATTERNS)


def _runner_error_category(exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}".lower()
    if isinstance(exc, PermissionError) or (
        "permission denied" in text and any(term in text for term in ("run.log", ".log", "conversation.md"))
    ):
        return "日志写入失败"
    if "429" in text or "rate limit" in text:
        return "API 429"
    if "524" in text:
        return "API 524"
    if any(term in text for term in ("network", "connection", "connect", "reconnect", "timeout", "timed out", "app-server process is not running")):
        return "网络断开"
    if "thread" in text and any(pattern in text for pattern in THREAD_UNAVAILABLE_PATTERNS):
        return "网络断开"
    return "运行异常"


def _is_thread_unavailable_error(exc: BaseException) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return "thread" in text and any(pattern in text for pattern in THREAD_UNAVAILABLE_PATTERNS)


def _sleep_for_reconnect(
    log_path: Path,
    pause_event: "object | None",
    stop_event: "object | None",
    label: str,
    attempt: int,
) -> bool:
    delay = min(120, max(5, 5 * attempt))
    _write_log(log_path, f"TRANSIENT_RETRY_WAIT: {label} attempt={attempt} delay={delay}s")
    _write_conversation_event(
        log_path,
        "status",
        f"临时连接问题，等待恢复后继续：{label}",
        marker="RECONNECTING",
        retry_attempt=attempt,
        retry_delay_seconds=delay,
    )
    if _interruptible_wait(delay, pause_event, stop_event, log_path):
        _write_log(log_path, "TRANSIENT_RETRY_STOP: stop requested")
        return False
    return True


def _now_ts() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write_log(log_path: Path, msg: str) -> None:
    line = f"[{_now_ts()}] {msg}\n"
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        return
    for _attempt in range(3):
        try:
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(line)
            return
        except (PermissionError, OSError):
            threading.Event().wait(0.05)
    try:
        fallback_path = log_path.with_name(f"{log_path.stem}.fallback.log")
        with fallback_path.open("a", encoding="utf-8") as handle:
            handle.write(line)
    except Exception:
        # Logging is best-effort; avoid crashing when disk is read-only or locked.
        return


def _conversation_path(log_path: Path) -> Path:
    override = _CONVERSATION_PATH_OVERRIDE.get()
    if override is not None:
        return override
    return log_path.parent / "conversation.md"


def _write_conversation_event(log_path: Path, event: str, text: str = "", **meta: object) -> None:
    path = _conversation_path(log_path)
    payload = {
        "ts": _now_ts(),
        "event": event,
        "text": text or "",
        **meta,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        _write_log(log_path, f"CONVERSATION_EVENT_WRITE_SKIPPED: mkdir failed path={path} err={exc}")
        return
    for attempt in range(3):
        try:
            with path.open("a", encoding="utf-8") as handle:
                if path.suffix.lower() == ".md":
                    handle.write(f"<!-- LONGRUNNER_EVENT {json.dumps(payload, ensure_ascii=False)} -->\n")
                    title = {"prompt": "LongRunner", "assistant": "Codex", "status": "Status", "thread": "Thread", "context": "Context"}.get(event, event or "Event")
                    marker = str(meta.get("marker") or "").strip()
                    if marker:
                        title += f" [{marker}]"
                    handle.write(f"\n## {title}\n\n")
                    if text:
                        handle.write(str(text).rstrip() + "\n\n")
                else:
                    handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
            return
        except (PermissionError, OSError) as exc:
            if attempt >= 2:
                _write_log(log_path, f"CONVERSATION_EVENT_WRITE_SKIPPED: path={path} err={exc}")
                return
            threading.Event().wait(0.05)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "gb18030", "gbk", "cp1252"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")


def _safe_read_text(path: Path) -> str:
    try:
        return _read_text(path)
    except Exception as exc:
        raise PlanReadError(f"Failed to read plan file {path}: {exc}") from exc


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _append_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)


def _find_next_plan_item(plan_text: str) -> Optional[str]:
    for line in plan_text.splitlines():
        m = PLAN_PENDING_RE.match(line)
        if m:
            return m.group("item")
    return None


def _mark_plan_done(plan_text: str, item: str) -> str:
    pat = re.compile(rf"(?m)^\s*-\s*\[\s*\]\s+{re.escape(item)}\s*$")
    # Use function replacement so backslashes in `item` (e.g. C:\Users\...) are treated literally.
    return pat.sub(lambda _m: f"- [x] {item}", plan_text, count=1)


def _append_plan_blocked(plan_text: str, item: str, reason: str) -> str:
    ts = _now_ts()
    return plan_text + f"\n\n<!-- [{ts}] BLOCKED: {item} | {reason} -->\n"


def _defer_plan_item(plan_text: str, item: str, reason: str) -> str:
    ts = _now_ts()
    lines = plan_text.splitlines()
    removed = False
    kept: list[str] = []
    pat = re.compile(rf"^\s*-\s*\[\s*\]\s+{re.escape(item)}\s*$")
    for line in lines:
        if not removed and pat.match(line):
            removed = True
            continue
        kept.append(line)
    base = "\n".join(kept).rstrip()
    block = [
        "",
        f"## LongRunner deferred items ({ts})",
        "",
        f"- [ ] {item}",
        "",
        f"<!-- [{ts}] DEFERRED: {item} | {reason} -->",
    ]
    return (base + "\n" + "\n".join(block).strip("\n") + "\n") if base else ("\n".join(block).strip("\n") + "\n")


def _append_plan_reopen_items(plan_text: str, items: list[str], audit_text: str = "") -> str:
    ts = _now_ts()
    clean_items = []
    for item in items:
        item = re.sub(r"^\s*-\s*\[\s*\]\s+", "", item).strip()
        item = _normalize_reopen_item(item)
        if item and item not in clean_items:
            clean_items.append(item)
    if not clean_items:
        clean_items = ["根据最终审计继续修复未完成问题"]
    block = [plan_text.rstrip(), "", f"## LongRunner final audit reopened items ({ts})", ""]
    block.extend(f"- [ ] {item}" for item in clean_items[:20])
    return "\n".join(block) + "\n"


def _normalize_reopen_item(item: str) -> str:
    item = re.sub(r"\s+", " ", item or "").strip()
    if not item:
        return ""
    lower = item.lower()
    if (
        "python interpreter" in lower
        and ("py_compile" in lower or "compile" in lower)
        and ("final audit" in lower or "audit smoke" in lower)
    ):
        return "重新运行最终审计烟测，确认 Python 可用并执行 py_compile 与输出契约检查"
    return item[:240].rstrip()


def _extract_reopen_items(text: str) -> list[str]:
    items = []
    for line in (text or "").splitlines():
        if PLAN_PENDING_RE.match(line):
            items.append(line.strip())
    return items


def _extract_completion_marker(text: str) -> str:
    for line in (text or "").splitlines():
        marker = line.strip()
        if marker in {"STEP_DONE", "NEEDS_USER", "PLAN_AUDIT_DONE", "PLAN_AUDIT_INCOMPLETE"}:
            return marker
    return ""


def _is_non_action_echo(text: str, step_text: str) -> bool:
    normalized = re.sub(r"\s+", "", (text or ""))
    step_normalized = re.sub(r"\s+", "", (step_text or ""))
    if not normalized or not step_normalized:
        return False
    echo_forms = {
        step_normalized,
        f"当前项{step_normalized}",
        f"当前项：{step_normalized}",
        f"当前计划项{step_normalized}",
        f"当前计划项：{step_normalized}",
    }
    return normalized in echo_forms


_DOC_STEP_TERMS = (
    "plan.md",
    "plan.original",
    "agents.md",
    "handoff.md",
    "readme",
    "doc",
    "docs",
    "markdown",
    "\u6587\u6863",
    "\u8bf4\u660e",
    "\u8bb0\u5f55",
    "\u77e5\u8bc6\u5e93",
)

_PLAN_ONLY_TERMS = (
    "plan.md",
    "plan.original",
    "checklist",
    "todo",
    "ledger",
    "agents.md",
    "handoff.md",
    "\u8ba1\u5212",
    "\u6267\u884c\u6e05\u5355",
    "\u6e05\u5355",
    "\u53f0\u8d26",
    "\u52fe\u9009",
    "\u62c6\u5206",
    "\u8ffd\u52a0",
    "\u8865\u5145\u5230",
    "\u6574\u7406",
    "\u5df2\u7ee7\u7eed\u8865\u8ba1\u5212",
)

_REAL_WORK_TERMS = (
    "py_compile",
    "pytest",
    "unittest",
    "npm test",
    "npm run",
    "pnpm",
    "yarn",
    "gradle",
    "build",
    "built",
    "verified",
    "verification",
    "tested",
    "test passed",
    "implemented",
    "fixed",
    "created",
    "updated",
    "modified",
    "\u5b9e\u73b0",
    "\u4fee\u590d",
    "\u6784\u5efa",
    "\u6253\u5305",
    "\u9a8c\u8bc1",
    "\u6d4b\u8bd5",
    "\u901a\u8fc7",
)

_CODE_PATH_RE = re.compile(
    r"(?i)(?:^|[`\\s\"'(:])([^`\\s\"')]+\\.(?:py|js|jsx|ts|tsx|css|html|json|yaml|yml|toml|ps1|bat|cmd|sh|java|kt|xml|sql|vue|svelte|go|rs|cs|cpp|c|h|hpp|mdx))"
)

_PLAN_DOC_NAMES = {
    "plan.md",
    "plan.original.md",
    "agents.md",
    "handoff.md",
    "readme.md",
}

_ABS_PATH_RE = re.compile(r"(?i)([A-Z]:[\\/][^\s\"'`<>|]+)")
_OUTSIDE_PENDING_TERMS = (
    "still old",
    "stale",
    "not refreshed",
    "not updated",
    "not synced",
    "sync failed",
    "needs sync",
    "need sync",
    "needs update",
    "need update",
    "needs modify",
    "need modify",
    "needs patch",
    "need patch",
    "requires modify",
    "requires patch",
    "requires update",
    "permission",
    "blocked",
    "mismatch",
    "outdated",
    "未刷新",
    "未更新",
    "未同步",
    "旧版",
    "老版本",
    "仍是旧版",
    "不一致",
    "不匹配",
    "失败",
    "缺失",
    "需要修改",
    "需要同步",
    "需要更新",
    "需要补充",
    "需要写入",
    "需要权限",
    "阻塞",
)
_OUTSIDE_WRITE_TERMS = (
    "modified",
    "updated",
    "patched",
    "synced",
    "refreshed",
    "wrote",
    "written",
    "copy",
    "copied",
    "同步",
    "刷新",
    "更新",
    "修改",
    "写入",
    "补丁",
    "复制",
)


def _is_documentation_step(step_text: str) -> bool:
    lower = (step_text or "").lower()
    return any(term in lower for term in _DOC_STEP_TERMS)


def _completion_mentions_real_files(text: str) -> bool:
    paths = []
    for match in _CODE_PATH_RE.finditer(text or ""):
        raw = (match.group(1) or "").strip("`\"'.,;:)]}")
        if raw:
            paths.append(raw.replace("\\", "/").lower().split("/")[-1])
    if not paths:
        return False
    return any(name not in _PLAN_DOC_NAMES for name in paths)


def _is_plan_only_completion(text: str, step_text: str) -> bool:
    if _is_documentation_step(step_text):
        return False
    lower = (text or "").lower()
    compact = re.sub(r"\s+", "", lower)
    plan_hits = sum(1 for term in _PLAN_ONLY_TERMS if term in lower or term in compact)
    real_hits = sum(1 for term in _REAL_WORK_TERMS if term in lower or term in compact)
    if _completion_mentions_real_files(text) and real_hits > 0:
        return False
    if plan_hits >= 2 and not _completion_mentions_real_files(text):
        return True
    if plan_hits >= 3 and real_hits <= 1:
        return True
    return False


def _build_plan_only_recovery_prompt(step_text: str, plan_path: Path | None = None, project_root: Path | None = None) -> str:
    plan_ref = _display_plan_path(plan_path, project_root)
    return (
        f"LongRunner noticed that the last reply only organized {plan_ref}, a checklist, or a ledger. "
        "That does not count as completing the current plan item.\n"
        f"Current item: {step_text}\n"
        "Continue with real implementation, inspection, build, test, integration, or verification work for this item. "
        "Do not only update the plan/checklist. "
        "Only end with a separate STEP_DONE line after concrete work is done and verified as far as this environment allows. "
        "If the item is genuinely blocked, record the blocker in the project files if useful, then continue any safe remaining work without asking the user."
    )


def _extract_outside_paths(text: str, project_root: Path) -> list[str]:
    root = str(project_root.resolve()).replace("\\", "/").lower().rstrip("/")
    found: list[str] = []
    for match in _ABS_PATH_RE.finditer(text or ""):
        raw = (match.group(1) or "").strip("`\"'.,;:)]}")
        normalized = raw.replace("\\", "/").lower().rstrip("/")
        if normalized.startswith(root):
            continue
        if normalized not in found:
            found.append(normalized)
    return found


def _outside_pending_reason(text: str, project_root: Path) -> str:
    outside_paths = _extract_outside_paths(text, project_root)
    if not outside_paths:
        return ""
    lower = (text or "").lower()
    compact = re.sub(r"\s+", "", lower)
    if not any(term in lower or term in compact for term in _OUTSIDE_PENDING_TERMS):
        return ""
    return outside_paths[0]


def _outside_write_completed(text: str, project_root: Path) -> bool:
    outside_paths = _extract_outside_paths(text, project_root)
    if not outside_paths:
        return False
    lower = (text or "").lower()
    compact = re.sub(r"\s+", "", lower)
    if any(term in lower or term in compact for term in _OUTSIDE_PENDING_TERMS):
        return False
    return any(term in lower or term in compact for term in _OUTSIDE_WRITE_TERMS)


def _build_outside_scope_continue_prompt(step_text: str, outside_path: str, project_scope: str) -> str:
    scope_note = (
        "Project boundary currently allows project-external modification."
        if project_scope == "outside_readwrite"
        else "Project boundary currently does not allow project-external modification."
    )
    return (
        f"The current item still depends on real changes outside the current project root: {outside_path}\n"
        f"{scope_note}\n"
        f"Current item: {step_text}\n"
        "Do not treat repository-side scripts, checklists, or local docs as completion. "
        "Continue the real external implementation, sync, patch, or verification work on the true target. "
        "Only output STEP_DONE after the external target is actually updated and re-verified."
    )


def _build_outside_scope_block_reason(step_text: str, outside_path: str, project_scope: str) -> str:
    if project_scope == "project_only":
        return f"current item requires reading/modifying outside the project root: {outside_path}"
    return f"current item requires modifying an outside path: {outside_path}"


def _normalize_outside_scope_conflict(value: object) -> str:
    text = str(value or "").strip().lower()
    return text if text in {"pause", "defer"} else "pause"


@dataclasses.dataclass
class ThreadContextUsage:
    context_tokens: int = -1
    cumulative_tokens: int = -1
    model_context_window: int = 258000


def _ensure_plan_path(project_root: Path, plan_path: Path) -> Path:
    if not plan_path.is_absolute():
        return (project_root / plan_path).resolve()
    return plan_path.resolve()


def _default_original_plan_path(plan_path: Path) -> Path:
    suffix = plan_path.suffix or ".md"
    return plan_path.with_name(f"{plan_path.stem}.original{suffix}")


def _display_plan_path(path: Path | None, project_root: Path | None = None) -> str:
    if path is None:
        return "plan.md"
    try:
        if project_root is not None:
            return str(path.resolve().relative_to(project_root.resolve()))
    except Exception:
        # Best-effort path formatting; keep fallback below.
        pass
    return str(path)


def _format_project_time_session_name(project_root: str) -> str:
    try:
        base = Path(project_root).name.strip() or "Project"
    except Exception:
        base = "Project"
    ts = _dt.datetime.now().strftime("%Y %m-%d-%H:%M")
    return f"{base} {ts}"


def _fmt_session_title(base_name: str, number: int) -> str:
    base_name = (base_name or "").strip()
    if not base_name:
        base_name = "LongRunner"
    return f"{base_name} {number}".strip()


def _fmt_session_title_for_mode(
    base_name: str,
    number: int,
    session_name_mode: str = "manual",
    project_root: Path | None = None,
) -> str:
    if session_name_mode == "project_time":
        if project_root is not None:
            return _format_project_time_session_name(str(project_root))
        return _format_project_time_session_name(base_name or "Project")
    return _fmt_session_title(base_name, number)


def _normalize_session_name_mode(value: object) -> str:
    mode = str(value or "").strip()
    return mode if mode in {"manual", "project_time"} else "manual"


def _build_step_prompt(step_text: str) -> str:
    return f"""【LongRunner 自动发送】
阅读当前项目根目录的 AGENTS.md。继续接着上一个对话完成项目。
如需细节，请同时阅读项目根目录的 plan.md 全文。

当前按顺序推进这一项；完成后 LongRunner 会自动进入下一项：
{step_text}

要求：
- 直接动手做，不要只讨论方案。
- 不要在回复开头复述、确认或改写本任务；直接开始检查、修改或验证。
- 不要越级一次性做完后续全部计划项；本轮完成当前项即可。
- 严格遵守 AGENTS.md；任何需要用户确认的高风险动作，必须停止。
- 如果这条计划已经完成，请在最后单独输出一行：STEP_DONE
- 如果因为需要用户确认、权限或外部依赖而无法继续，请在最后单独输出一行：NEEDS_USER
"""


def _build_next_step_prompt() -> str:
    return "继续按 plan.md 的下一条未完成事项直接做。完成后最后单独输出 STEP_DONE；需要我确认就最后单独输出 NEEDS_USER。"

def _build_continue_prompt(step_text: str) -> str:
    return "继续做，不要复述任务。完成后最后单独输出 STEP_DONE；需要我确认就最后单独输出 NEEDS_USER。"

def _project_scope_instruction(project_scope: str, project_root: Path | None = None) -> str:
    root_text = str(project_root) if project_root else "the current project root"
    if project_scope == "outside_readwrite":
        return "Outside-project policy: reading and modifying files outside the current project root is allowed, but AGENTS.md and high-risk operation rules still apply."
    if project_scope == "project_only":
        return (
            f"Outside-project policy: work only inside the current project root: {root_text}. "
            "Do not read, access, scan, modify, move, copy, or delete other project roots or any files outside the current project root. "
            "If the task requires access outside the project root, stop and end with NEEDS_USER."
        )
    return (
        f"Outside-project policy: the current project root is {root_text}. "
        "You may read files outside the current project root for context, but you must not modify, move, copy, or delete anything outside the current project root. "
        "If the task requires modifying an outside path, stop and end with NEEDS_USER."
    )


def _network_instruction(network_access: str) -> str:
    if network_access == "network_enabled":
        return "Network policy: network requests are allowed when useful, but all AGENTS.md, safety, and project boundary rules still apply."
    return (
        "Network policy: do not make network requests or use live web access. "
        "If completing the task truly requires network access, stop and end with NEEDS_USER."
    )


def _completion_instruction() -> str:
    return (
        "Completion rule: only output STEP_DONE after the current item is implemented and directly verified when feasible. "
        "Treat the user's original plan exactly like a full plan pasted directly into Codex; the execution checklist is only a navigation aid and never a scope reduction. "
        "Do not output STEP_DONE merely because a checklist, document, or parent heading was marked done. "
        "If the original plan contains numbered ranges, child bullets, delivery checks, device checks, integration checks, APK/build checks, or acceptance checks under this item, treat every one of them as part of the item. "
        "Finish and verify each relevant subitem before STEP_DONE; do not treat absorbed documentation or nearby code changes as completion. "
        "If work is partial, not individually verified, blocked by a missing dependency/network/device/server/user decision, or only visually assumed, continue working or end with NEEDS_USER."
    )


def _read_original_plan_excerpt(original_plan_path: Path | None, limit: int = 60000) -> str:
    if original_plan_path is None:
        return ""
    try:
        original_text = original_plan_path.read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return ""
    if len(original_text) > limit:
        return original_text[:limit] + "\n\n[LongRunner note: original plan is longer than this prompt excerpt. Read the full original plan file before acting.]"
    return original_text


def _build_final_audit_prompt(
    project_root: Path,
    plan_path: Path,
    original_plan_path: Path,
    confirm_policy: str = "auto_continue",
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
) -> str:
    plan_ref = _display_plan_path(plan_path, project_root)
    original_ref = _display_plan_path(original_plan_path, project_root)
    original_text = _read_original_plan_excerpt(original_plan_path, limit=60000)
    original_block = f"\nOriginal user plan excerpt:\n```text\n{original_text}\n```\n" if original_text else ""
    return f"""[LongRunner final audit] The execution checklist currently has no unchecked items. Do not assume the project is finished.

Plan files:
- Original user plan: {original_ref}
- Execution checklist: {plan_ref}
{original_block}

Audit requirements:
- Re-read AGENTS.md, the original user plan, and the execution checklist.
- Treat the original user plan exactly as if the user pasted the full plan directly into Codex. The execution checklist is only a navigation aid, not permission to skip, merge, summarize away, or weaken any original requirement.
- Build an internal item-by-item ledger from the original user plan, including all numbered items, child bullets, delivery checks, device checks, integration checks, APK/build checks, and acceptance checks.
- Inspect the actual repository state for unfinished implementation, broken text, mojibake, missing build artifacts, missing verification, or obvious regressions.
- Treat the original user plan as authoritative. A checked execution checklist is not enough.
- Do not mark the audit done while any original-plan item is only documented, partially absorbed into another change, unverified, or lacking concrete evidence.
- If parent items are complete but child items remain, reopen the concrete child items instead of reporting completion.
- If everything in the original user plan is truly implemented and verified as far as this environment allows, end with a separate line: PLAN_AUDIT_DONE
- If any real work remains, list concise, user-facing checklist items using markdown lines that start with "- [ ] ", then end with a separate line: PLAN_AUDIT_INCOMPLETE
- Write reopened checklist items in the same language as the original user plan when obvious. For Chinese original plans, use Chinese.
- Do not reopen an item as a long environment explanation. Convert blocked verification into a short actionable task.
- {_confirm_instruction(confirm_policy, project_root, project_scope, network_access)}
"""


def _confirm_instruction(
    confirm_policy: str,
    project_root: Path | None = None,
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
) -> str:
    scope_text = _project_scope_instruction(project_scope, project_root)
    network_text = _network_instruction(network_access)
    if confirm_policy == "no_interrupt":
        return (
            "Do not interrupt until the plan is complete. "
            f"{scope_text} {network_text} "
            "If a subtask is blocked by credentials, live data, user confirmation, devices, or external dependencies, finish every remaining part that can be done without the user, record the concrete blocker, and keep the main run moving. "
            "Do not ask the user unless AGENTS.md forbids the action, the action would delete/overwrite/deploy/change server or system configuration, the outside-project policy would be violated, or there is truly no remaining project work that can continue."
        )
    if confirm_policy == "auto_continue":
        return (
            "Usually continue without asking. Pause and end with NEEDS_USER only if AGENTS.md is violated, the action would delete/overwrite/deploy/change server or system configuration, "
            f"there is clear irreversible risk, or the action violates the outside-project policy. {scope_text} {network_text}"
        )
    return f"Pause and end with NEEDS_USER when user confirmation, permissions, external dependencies, high risk, or an outside-project policy violation is involved. {scope_text} {network_text}"


def _build_no_interrupt_recovery_prompt(
    step_text: str,
    project_root: Path | None = None,
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
    plan_path: Path | None = None,
    original_plan_path: Path | None = None,
) -> str:
    plan_ref = _display_plan_path(plan_path, project_root)
    original_ref = _display_plan_path(original_plan_path, project_root)
    return (
        f"Continue the plan without interrupting the user. The current item is still: {step_text}\n"
        f"Use {original_ref} as the authoritative plan. {plan_ref} is only navigation.\n"
        "Do not output NEEDS_USER now.\n"
        "If this item is blocked by credentials, live data, manual approval, a device, or an unavailable external dependency:\n"
        "1. Finish every remaining part of this item that can be done without the user.\n"
        "2. Record the exact blocker as an unchecked concrete subtask in the plan/checklist if it is still required.\n"
        "3. Continue with the next safe concrete work item instead of asking the user.\n"
        "Do not output STEP_DONE merely because you recorded a blocker or organized the plan.\n"
        "Only output NEEDS_USER if AGENTS.md forbids any safe continuation or the whole project has no remaining work that can proceed."
    )


def _build_step_prompt_policy(
    step_text: str,
    confirm_policy: str = "auto_continue",
    project_root: Path | None = None,
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
    plan_path: Path | None = None,
    original_plan_path: Path | None = None,
) -> str:
    plan_ref = _display_plan_path(plan_path, project_root)
    original_ref = _display_plan_path(original_plan_path, project_root)
    return f"""阅读 AGENTS.md、{original_ref} 和 {plan_ref}，继续做计划，当前计划项：{step_text}
把原始计划当作用户直接发给 Codex 的完整计划，不能偷懒、缩小范围或跳过细项。完成当前计划项后，最后单独输出一行 STEP_DONE；需要我确认时，最后单独输出一行 NEEDS_USER。"""


def _build_next_step_prompt_policy(
    confirm_policy: str = "auto_continue",
    project_root: Path | None = None,
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
    plan_path: Path | None = None,
    original_plan_path: Path | None = None,
) -> str:
    return "继续做计划。完成当前计划项后，最后单独输出一行 STEP_DONE；需要我确认时，最后单独输出一行 NEEDS_USER。"


def _build_continue_prompt_policy(
    step_text: str,
    confirm_policy: str = "auto_continue",
    project_root: Path | None = None,
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
    plan_path: Path | None = None,
    original_plan_path: Path | None = None,
) -> str:
    return "继续做计划。完成当前计划项后，最后单独输出一行 STEP_DONE；需要我确认时，最后单独输出一行 NEEDS_USER。"


def _build_completion_summary_prompt(project_root: Path) -> str:
    return f"""通读 `{project_root}` 当前项目文件夹，把本轮新学到的项目知识追加保存到这个项目的 AGENTS.md 中，用中文，格式清晰。

要求：
- 只能在原 AGENTS.md 末尾追加内容。
- 不要改写 AGENTS.md 已有内容。
- 只写对后续继续开发有帮助的项目知识、实现状态、风险点、运行方式。
- 完成后最后单独输出一行：SUMMARY_DONE
"""

def _context_usage_notice(usage: ThreadContextUsage | None, threshold_pct: int) -> str:
    if not usage or usage.context_tokens < 0 or usage.model_context_window <= 0:
        return ""
    pct = round((usage.context_tokens / usage.model_context_window) * 100, 2)
    return (
        f"\n\n【LongRunner 状态】当前对话背景信息占用率：{pct}% "
        f"({usage.context_tokens}/{usage.model_context_window})；"
        f"自动轮转阈值：{threshold_pct}%。"
    )


def _with_context_notice(prompt: str, usage: ThreadContextUsage | None, threshold_pct: int) -> str:
    return prompt + _context_usage_notice(usage, threshold_pct)


def _build_summary_prompt(project_root: Path) -> str:
    return f"""通读当前项目文件夹（{project_root}），把本轮新学到的项目知识追加到根目录 AGENTS.md 末尾。

硬性要求：
- 只能追加，不能删除或改写 AGENTS.md 现有内容。
- 用中文，结构清晰。
- 只写对后续继续开发有帮助的项目知识、实现状态、风险点、运行方式。
- 完成后最后单独输出一行：SUMMARY_DONE
"""


def _safe_read_preview(path: Path, max_chars: int = 1200) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except Exception:
        return ""


def _count_files_under(path: Path, limit: int = 10000) -> int:
    if not path.exists():
        return 0
    ignored_names = {".git", ".venv", "__pycache__", "build", "dist", ".gradle", ".edge-diagnostic-profile"}
    count = 0
    try:
        for root, dirs, files in os.walk(path):
            dirs[:] = [name for name in dirs if name not in ignored_names]
            count += len(files)
            if count >= limit:
                return limit
    except Exception:
        return count
    return count


def _local_project_summary(project_root: Path) -> str:
    now = _now_ts()
    files = []
    ignored_names = {".git", ".venv", "__pycache__", "build", "dist", ".gradle", ".edge-diagnostic-profile"}
    try:
        for root, dirs, names in os.walk(project_root):
            dirs[:] = [name for name in dirs if name not in ignored_names]
            for name in names:
                if len(files) >= 220:
                    break
                path = Path(root) / name
                rel = path.relative_to(project_root)
                files.append(rel.as_posix())
            if len(files) >= 220:
                break
    except Exception:
        files = []

    app_text = _safe_read_preview(project_root / "app.py", 700000)
    has_workbench = "def render_workbench" in app_text
    has_lead_detail = "def render_lead_detail" in app_text
    has_tasks = "def create_task" in app_text and "CREATE TABLE IF NOT EXISTS tasks" in app_text
    has_ai = "def build_lead_ai_analysis" in app_text or "/api/ai" in app_text
    has_notifications = "mobile_notifications" in app_text
    has_quick_followup = "quick_followup" in app_text or "quick-followup" in app_text

    static_count = _count_files_under(project_root / "static")
    android_count = _count_files_under(project_root / "native-apps" / "android")
    tool_count = _count_files_under(project_root / "tools" / "codex-longrunner")

    return f"""

---

# {now} LongRunner 本地自动追加知识（只追加，不覆盖）

> 本节由 Codex LongRunner 在运行前基于本地只读扫描生成，用于补充项目结构与实现状态摘要。

## 本轮目录观察

- 项目根目录：`{project_root}`
- 抽样纳入扫描的关键文件数：{len(files)}
- 主要目录规模：`static/` {static_count} 个文件，`native-apps/android/` {android_count} 个文件，`tools/codex-longrunner/` {tool_count} 个文件

## 关键实现确认

- 工作台入口：{"已在 app.py 中确认 render_workbench" if has_workbench else "本轮未在 app.py 预览中确认"}
- 线索详情入口：{"已在 app.py 中确认 render_lead_detail" if has_lead_detail else "本轮未在 app.py 预览中确认"}
- 快速跟进能力：{"已发现 quick_followup / quick-followup 相关实现" if has_quick_followup else "本轮未在 app.py 预览中确认"}
- 任务能力：{"已发现 create_task 与 tasks 表相关实现" if has_tasks else "本轮未在 app.py 预览中确认"}
- AI 能力：{"已发现 AI 分析或 AI API 相关实现" if has_ai else "本轮未在 app.py 预览中确认"}
- 移动通知能力：{"已发现 mobile_notifications 相关实现" if has_notifications else "本轮未在 app.py 预览中确认"}

## 后续开发提醒

- 继续遵守现有安全规则，不删除文件，不覆盖 AGENTS.md 既有内容。
- 后续若再次自动总结，仍应只做追加，不改写历史知识。
"""


def _append_local_project_summary(project_root: Path, log_path: Path) -> None:
    agents_path = project_root / "AGENTS.md"
    before_size = agents_path.stat().st_size if agents_path.exists() else 0
    _append_text(agents_path, _local_project_summary(project_root))
    after_size = agents_path.stat().st_size if agents_path.exists() else 0
    _write_log(log_path, f"LOCAL_SUMMARY_APPENDED: agents={agents_path} bytes={after_size - before_size}")
    _write_conversation_event(
        log_path,
        "status",
        "已在运行前把本轮项目知识追加到 AGENTS.md。",
        marker="SUMMARY_DONE",
    )


def _find_codex_app_server_exe() -> str:
    local_root = Path(os.environ.get("LOCALAPPDATA", "")) / "OpenAI" / "Codex" / "bin"
    if local_root.exists():
        candidates = sorted(local_root.glob("*/codex.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
        if candidates:
            return str(candidates[0])
    exe = shutil.which("codex")
    if exe:
        return exe
    raise AppServerError("Cannot find Codex app-server executable")


class _AppServerConnection:
    def __init__(
        self,
        project_root: Path,
        log_path: Path,
        run_mode: str = "background",
        model: str = "",
        effort: str = "medium",
        fast_mode: bool = False,
        sandbox: str = "danger-full-access",
        pause_event: "object | None" = None,
        stop_event: "object | None" = None,
    ) -> None:
        self.project_root = project_root
        self.log_path = log_path
        self.exe_path = _find_codex_app_server_exe()
        self.run_mode = run_mode if run_mode in {"background", "desktop"} else "background"
        self.model = (model or "").strip()
        self.effort = effort if effort in {"low", "medium", "high", "xhigh"} else "medium"
        self.fast_mode = bool(fast_mode)
        self.sandbox = sandbox if sandbox in {"danger-full-access", "workspace-write"} else "danger-full-access"
        self.pause_event = pause_event
        self.stop_event = stop_event
        self.proc: subprocess.Popen[str] | None = None
        self.queue: "queue.Queue[dict]" = queue.Queue()
        self.stash: list[dict] = []
        self.stderr_tail: list[str] = []
        self._stderr_last_log_at = 0.0
        self._stderr_suppressed_count = 0
        self._stdout_raw_suppressed_count = 0
        self._stdout_raw_last_log_at = 0.0
        self.next_id = 1
        self.thread_usage: dict[str, ThreadContextUsage] = {}
        self.thread_rollout_paths: dict[str, Path] = {}

    def __enter__(self) -> "_AppServerConnection":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def start(self) -> None:
        if self.proc is not None:
            return
        self.queue = queue.Queue()
        self.stash = []
        creationflags = 0
        try:
            if os.name == "nt":
                creationflags = subprocess.CREATE_NO_WINDOW
        except Exception:
            creationflags = 0
        if self.run_mode == "desktop":
            self._open_desktop_app()
            cmd = [self.exe_path, "app-server", "proxy"]
        else:
            cmd = [self.exe_path, "app-server", "--listen", "stdio://"]
        _write_log(self.log_path, f"APPSERVER_CMD: {' '.join(cmd)}")
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(self.project_root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        assert self.proc.stdout is not None
        assert self.proc.stderr is not None
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        try:
            self.request(
                "initialize",
                {"clientInfo": {"name": "CodexLongRunner", "version": "0.1"}},
                timeout=(8.0 if self.run_mode == "desktop" else 30.0),
            )
        except Exception as exc:
            detail = " | ".join(self.stderr_tail[-6:])
            self.close()
            if self.run_mode == "desktop":
                raise AppServerError(
                    "Codex Desktop visible mode could not connect to the running Desktop app-server. "
                    "Keep Codex Desktop open, then try again. "
                    f"{detail or exc}"
                ) from exc
            raise

    def _open_desktop_app(self) -> None:
        creationflags = 0
        try:
            if os.name == "nt":
                creationflags = subprocess.CREATE_NO_WINDOW
        except Exception:
            creationflags = 0
        try:
            subprocess.Popen(
                [self.exe_path, "app", str(self.project_root)],
                cwd=str(self.project_root),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            _write_log(self.log_path, f"DESKTOP_APP_OPEN: project={self.project_root}")
            _interruptible_wait(2.0, self.pause_event, self.stop_event, self.log_path)
        except Exception as exc:
            _write_log(self.log_path, f"WARN: failed to open Codex Desktop: {exc}")

    def close(self) -> None:
        if self.proc is None:
            return
        proc = self.proc
        pid = proc.pid
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception as exc:
            _write_log(self.log_path, f"WARN: stdin close failed: {type(exc).__name__}: {exc}")
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception as exc:
            try:
                proc.kill()
                proc.wait(timeout=3)
            except Exception as exc2:
                _write_log(
                    self.log_path,
                    f"WARN: proc.terminate/kill/wait failed: {type(exc).__name__}: {exc} | {type(exc2).__name__}: {exc2}",
                )
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except Exception as exc:
                _write_log(self.log_path, f"WARN: taskkill failed: {type(exc).__name__}: {exc}")
        _write_log(self.log_path, f"APPSERVER_CLOSED: pid={pid}")
        self.proc = None

    def _read_stdout(self) -> None:
        try:
            assert self.proc is not None and self.proc.stdout is not None
            for line in self.proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except Exception:
                    now = time.monotonic()
                    if now - self._stdout_raw_last_log_at >= 30.0:
                        suffix = (
                            f" suppressed={self._stdout_raw_suppressed_count}"
                            if self._stdout_raw_suppressed_count
                            else ""
                        )
                        _write_log(self.log_path, f"APPSERVER_STDOUT_RAW_SAMPLE: {line}{suffix}")
                        self._stdout_raw_suppressed_count = 0
                        self._stdout_raw_last_log_at = now
                    else:
                        self._stdout_raw_suppressed_count += 1
                    continue
                self.queue.put(msg)
            _write_log(self.log_path, "APPSERVER_STDOUT_EOF")
        except BaseException as exc:
            # If this background thread crashes silently, the main loop may hang waiting for messages.
            # Always log full context so "stops" are diagnosable.
            tb = traceback.format_exc()
            _write_log(self.log_path, f"APPSERVER_STDOUT_THREAD_CRASH: {type(exc).__name__}: {exc}\n{tb}")
            # Best-effort: unblock any waiters.
            try:
                self.queue.put({"type": "LONGRUNNER_INTERNAL", "event": "stdout_thread_crash"})
            except Exception:
                pass

    def _read_stderr(self) -> None:
        try:
            assert self.proc is not None and self.proc.stderr is not None
            for line in self.proc.stderr:
                line = line.rstrip("\r\n")
                if line:
                    self.stderr_tail.append(line)
                    self.stderr_tail = self.stderr_tail[-20:]
                    lowered = line.lower()
                    important = any(term in lowered for term in ("error", "fatal", "panic", "failed", "permission denied", "traceback"))
                    now = time.monotonic()
                    if important:
                        if self._stderr_suppressed_count:
                            _write_log(self.log_path, f"APPSERVER_STDERR_SUPPRESSED: count={self._stderr_suppressed_count}")
                            self._stderr_suppressed_count = 0
                        _write_log(self.log_path, f"APPSERVER_STDERR: {line}")
                        self._stderr_last_log_at = now
                    elif now - self._stderr_last_log_at >= 30.0:
                        suffix = f" suppressed={self._stderr_suppressed_count}" if self._stderr_suppressed_count else ""
                        _write_log(self.log_path, f"APPSERVER_STDERR_SAMPLE: {line}{suffix}")
                        self._stderr_suppressed_count = 0
                        self._stderr_last_log_at = now
                    else:
                        self._stderr_suppressed_count += 1
            _write_log(self.log_path, "APPSERVER_STDERR_EOF")
        except BaseException as exc:
            tb = traceback.format_exc()
            _write_log(self.log_path, f"APPSERVER_STDERR_THREAD_CRASH: {type(exc).__name__}: {exc}\n{tb}")

    def _send(self, payload: dict) -> None:
        if self.proc is None or self.proc.stdin is None:
            raise AppServerError("App-server process is not running")
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def _next_message(self, timeout: float) -> dict:
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty as exc:
            raise TimeoutError("Timed out waiting for app-server message") from exc

    def _take_message(self, predicate, timeout: float) -> dict:
        for index, msg in enumerate(self.stash):
            if predicate(msg):
                return self.stash.pop(index)

        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError("Timed out waiting for matching app-server message")
            msg = self._next_message(remaining)
            if predicate(msg):
                return msg
            self.stash.append(msg)

    def request(self, method: str, params: dict, timeout: float = 30.0) -> dict:
        req_id = self.next_id
        self.next_id += 1
        self._send({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        msg = self._take_message(lambda item: item.get("id") == req_id, timeout)
        if "error" in msg:
            raise AppServerError(f"{method} failed: {msg['error']}")
        return msg.get("result") or {}

    def _update_thread_usage(self, msg: dict) -> bool:
        if msg.get("method") != "thread/tokenUsage/updated":
            return False
        params = msg.get("params") or {}
        thread_id = str(params.get("threadId") or "")
        token_usage = params.get("tokenUsage") or {}
        total = token_usage.get("total") or {}
        last = token_usage.get("last") or total
        model_context_window = int(token_usage.get("modelContextWindow") or 258000)
        context_tokens = int(last.get("totalTokens") or -1)
        cumulative_tokens = int(total.get("totalTokens") or -1)
        if thread_id:
            self.thread_usage[thread_id] = ThreadContextUsage(
                context_tokens=context_tokens,
                cumulative_tokens=cumulative_tokens,
                model_context_window=model_context_window,
            )
        return True

    def get_thread_usage(self, thread_id: str) -> ThreadContextUsage | None:
        return self.thread_usage.get(thread_id)

    def _find_thread_rollout_path(self, thread_id: str) -> Path | None:
        known = self.thread_rollout_paths.get(thread_id)
        if known and known.exists():
            return known
        sessions_root = Path.home() / ".codex" / "sessions"
        if not sessions_root.exists():
            return None
        try:
            candidates = sorted(
                sessions_root.rglob(f"*{thread_id}*.jsonl"),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
        except Exception:
            return None
        if candidates:
            self.thread_rollout_paths[thread_id] = candidates[0]
            return candidates[0]
        return None

    def _thread_activity_stamp(self, thread_id: str) -> tuple[int, int] | None:
        path = self._find_thread_rollout_path(thread_id)
        if not path:
            return None
        try:
            stat = path.stat()
            return (int(stat.st_mtime_ns), int(stat.st_size))
        except Exception:
            return None

    def _rollout_contains_after(self, thread_id: str, start_size: int, needle: str) -> bool:
        path = self._find_thread_rollout_path(thread_id)
        if not path:
            return False
        try:
            stat = path.stat()
            if stat.st_size <= start_size:
                return False
            with path.open("rb") as handle:
                handle.seek(max(0, start_size))
                data = handle.read(2_000_000)
            return needle in data.decode("utf-8", errors="replace")
        except Exception:
            return False

    def _rollout_agent_text_after(self, thread_id: str, start_size: int) -> str:
        path = self._find_thread_rollout_path(thread_id)
        if not path:
            return ""
        try:
            stat = path.stat()
            if stat.st_size <= start_size:
                return ""
            with path.open("rb") as handle:
                handle.seek(max(0, start_size))
                data = handle.read(4_000_000)
        except Exception:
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

        try:
            for line in data.decode("utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    collect(json.loads(line))
                except Exception:
                    continue
        except Exception:
            return ""

        deduped: list[str] = []
        for text in texts:
            if text and text not in deduped:
                deduped.append(text)
        return "\n".join(deduped[-5:]).strip()

    def _start_thread_once(self, title: str) -> str:
        params = {
            "cwd": str(self.project_root),
            "approvalPolicy": "never",
            "sandbox": self.sandbox,
            "threadSource": "user",
        }
        if self.model:
            params["model"] = self.model
        if self.effort:
            params["config"] = {"model_reasoning_effort": self.effort}
        if self.fast_mode:
            params["fastMode"] = True
            params["fast_mode"] = True
        result = self.request(
            "thread/start",
            params,
            timeout=60.0,
        )
        thread = result.get("thread") or {}
        thread_id = str(thread.get("id") or "")
        if not thread_id:
            raise AppServerError("thread/start returned no thread id")
        raw_path = str(thread.get("path") or thread.get("rolloutPath") or "").strip()
        if raw_path:
            self.thread_rollout_paths[thread_id] = Path(raw_path)
            _write_log(self.log_path, f"THREAD_PATH: {thread_id} path={raw_path}")
        self.request("thread/name/set", {"threadId": thread_id, "name": title}, timeout=15.0)
        return thread_id

    def start_thread(self, title: str) -> str:
        attempt = 0
        while True:
            try:
                if self.proc is None:
                    self.start()
                return self._start_thread_once(title)
            except BaseException as exc:
                if not _is_transient_runner_error(exc):
                    raise
                attempt += 1
                _write_log(self.log_path, f"TRANSIENT_START_THREAD[{_runner_error_category(exc)}]: {exc}")
                self.close()
                if not _sleep_for_reconnect(self.log_path, self.pause_event, self.stop_event, "start_thread", attempt):
                    raise

    def _run_turn_once(self, thread_id: str, prompt: str, timeout: float = 900.0) -> str:
        req_id = self.next_id
        self.next_id += 1
        final_answers: list[str] = []
        other_messages: list[str] = []
        start_stamp = self._thread_activity_stamp(thread_id)
        start_size = start_stamp[1] if start_stamp else 0
        self._send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": "turn/start",
                "params": {
                    "threadId": thread_id,
                    "input": [{"type": "text", "text": prompt}],
                    **({"model": self.model} if self.model else {}),
                    "effort": self.effort,
                    **({"fastMode": True, "fast_mode": True} if self.fast_mode else {}),
                },
            }
        )
        response_seen = False
        last_activity_at = time.time()
        last_stamp = start_stamp
        saw_thread_activity = False
        saw_turn_output = False
        deadline = time.time() + timeout
        while True:
            stamp = self._thread_activity_stamp(thread_id)
            if stamp is not None and stamp != last_stamp:
                last_stamp = stamp
                saw_thread_activity = True
                last_activity_at = time.time()
            if not saw_turn_output and self._rollout_contains_after(thread_id, start_size, '"role":"assistant"'):
                saw_turn_output = True
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError(f"Timed out waiting for turn completion on thread {thread_id}")
            try:
                msg = self._take_message(
                    lambda item: item.get("id") == req_id
                    or (
                        item.get("method") == "item/completed"
                        and (item.get("params") or {}).get("threadId") == thread_id
                    )
                    or (
                        item.get("method") == "thread/tokenUsage/updated"
                        and (item.get("params") or {}).get("threadId") == thread_id
                    )
                    or (
                        item.get("method") == "thread/status/changed"
                        and (item.get("params") or {}).get("threadId") == thread_id
                        and ((item.get("params") or {}).get("status") or {}).get("type") == "idle"
                    )
                    or (
                        item.get("method") == "turn/completed"
                        and (item.get("params") or {}).get("threadId") == thread_id
                    ),
                    min(remaining, 2.0),
                )
            except TimeoutError:
                continue
            last_activity_at = time.time()
            pending_items: list[dict] = []
            while self.stash:
                candidate = self.stash.pop(0)
                if candidate.get("method") == "item/completed" and (candidate.get("params") or {}).get("threadId") == thread_id:
                    _append_agent_text((candidate.get("params") or {}).get("item") or {}, final_answers, other_messages)
                    if final_answers or other_messages:
                        saw_turn_output = True
                else:
                    pending_items.append(candidate)
            self.stash = pending_items
            if self._update_thread_usage(msg):
                saw_turn_output = True
                continue
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise AppServerError(f"turn/start failed: {msg['error']}")
                response_seen = True
                continue
            if msg.get("method") == "item/completed":
                params = msg.get("params") or {}
                if params.get("threadId") != thread_id:
                    self.stash.append(msg)
                    continue
                _append_agent_text(params.get("item") or {}, final_answers, other_messages)
                if final_answers or other_messages:
                    saw_turn_output = True
                continue
            if msg.get("method") == "thread/status/changed":
                _write_log(self.log_path, f"THREAD_IDLE_SEEN: thread={thread_id}; waiting for turn/completed")
                continue
            if msg.get("method") == "turn/completed":
                turn = (msg.get("params") or {}).get("turn") or {}
                text = _extract_turn_text(turn)
                if not text:
                    if final_answers:
                        text = "\n".join(final_answers).strip()
                    elif other_messages:
                        text = "\n".join(other_messages).strip()
                if not response_seen:
                    if not saw_turn_output and not self._rollout_contains_after(thread_id, start_size, '"role":"assistant"'):
                        _write_log(self.log_path, "IGNORE_STALE_TURN_COMPLETED: arrived before current turn output")
                        continue
                    _write_log(self.log_path, "WARN: turn/completed arrived before turn/start response")
                return text

    def run_turn(self, thread_id: str, prompt: str, timeout: float = 900.0) -> str:
        attempt = 0
        while True:
            try:
                if self.proc is None:
                    self.start()
                return self._run_turn_once(thread_id, prompt, timeout=timeout)
            except BaseException as exc:
                if _is_thread_unavailable_error(exc):
                    raise ThreadUnavailableError(str(exc)) from exc
                if not _is_transient_runner_error(exc):
                    raise
                attempt += 1
                _write_log(self.log_path, f"TRANSIENT_RUN_TURN[{_runner_error_category(exc)}]: thread={thread_id} error={exc}")
                self.close()
                if not _sleep_for_reconnect(self.log_path, self.pause_event, self.stop_event, "run_turn", attempt):
                    raise


def _extract_turn_text(turn: dict) -> str:
    items = list(turn.get("items") or [])
    final_answers: list[str] = []
    other_messages: list[str] = []
    for item in items:
        if item.get("type") != "agentMessage":
            continue
        text = str(item.get("text") or "")
        if not text:
            continue
        if item.get("phase") == "final_answer":
            final_answers.append(text)
        else:
            other_messages.append(text)
    if final_answers:
        return "\n".join(final_answers).strip()
    if other_messages:
        return "\n".join(other_messages).strip()
    return ""


def _append_agent_text(item: dict, final_answers: list[str], other_messages: list[str]) -> None:
    if item.get("type") != "agentMessage":
        return
    text = str(item.get("text") or "").strip()
    if not text:
        return
    if item.get("phase") == "final_answer":
        final_answers.append(text)
    else:
        other_messages.append(text)


def _start_new_thread(project_root: Path, title: str, log_path: Path) -> str:
    with _AppServerConnection(project_root, log_path) as conn:
        thread_id = conn.start_thread(title)
    _write_log(log_path, f"THREAD_CREATED: {thread_id} title={title}")
    return thread_id


def _run_turn(project_root: Path, thread_id: str, prompt: str, log_path: Path) -> str:
    with _AppServerConnection(project_root, log_path) as conn:
        out = conn.run_turn(thread_id, prompt)
    _write_log(log_path, f"TURN_DONE: thread={thread_id} chars={len(out)}")
    return out


def _event_is_set(event: "object | None") -> bool:
    return bool(event is not None and getattr(event, "is_set", None) and event.is_set())


def _wait_if_paused(pause_event: "object | None", stop_event: "object | None", log_path: Path) -> bool:
    if not _event_is_set(pause_event):
        return False
    _write_log(log_path, "PAUSE: waiting for resume")
    _write_conversation_event(log_path, "status", "LongRunner 已暂停：等待人工接管后继续", marker="PAUSED")
    while _event_is_set(pause_event):
        if _event_is_set(stop_event):
            _write_log(log_path, "PAUSE_STOP: stop requested while paused")
            return True
        if stop_event is not None and getattr(stop_event, "wait", None):
            stop_event.wait(0.5)
        else:
            threading.Event().wait(0.5)
    _write_log(log_path, "RESUME: pause cleared")
    _write_conversation_event(log_path, "status", "LongRunner 已继续执行", marker="RESUMED")
    return False


def _interruptible_wait(seconds: float, pause_event: "object | None", stop_event: "object | None", log_path: Path) -> bool:
    deadline = time.monotonic() + max(0.0, float(seconds or 0.0))
    while time.monotonic() < deadline:
        if _event_is_set(stop_event):
            return True
        if _wait_if_paused(pause_event, stop_event, log_path):
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if stop_event is not None and getattr(stop_event, "wait", None):
            if stop_event.wait(min(0.5, remaining)):
                return True
        else:
            threading.Event().wait(min(0.5, remaining))
    return _event_is_set(stop_event)


def run_loop(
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
    run_mode: str = "background",
    model: str = "",
    effort: str = "medium",
    fast_mode: bool = False,
    confirm_policy: str = "auto_continue",
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
    outside_scope_conflict: str = "pause",
    conversation_path: Path | None = None,
    original_plan_path: Path | None = None,
    **unexpected_kwargs: object,
) -> int:
    if unexpected_kwargs:
        keys = ", ".join(sorted(map(str, unexpected_kwargs.keys())))
        _write_log(log_path, f"FATAL: run_loop() received unexpected kwargs: {keys}")
        _write_conversation_event(
            log_path,
            "status",
            f"启动失败：run_loop() 收到不支持的参数：{keys}。这通常是 GUI/runner 版本不匹配，请更新 EXE 或重新打包。",
            marker="NEEDS_USER",
        )
        return 2
    override_token = None
    if conversation_path is not None:
        override_token = _CONVERSATION_PATH_OVERRIDE.set(conversation_path)
    try:
        try:
            return _run_loop_impl(
                project_root=project_root,
                plan_path=plan_path,
                threshold_pct=threshold_pct,
                poll_seconds=poll_seconds,
                log_path=log_path,
                stop_event=stop_event,
                pause_event=pause_event,
                session_base_name=session_base_name,
                session_start_number=session_start_number,
                session_name_mode=session_name_mode,
                preflight_summary=preflight_summary,
                run_mode=run_mode,
                model=model,
                effort=effort,
                fast_mode=fast_mode,
                confirm_policy=confirm_policy,
                project_scope=project_scope,
                network_access=network_access,
                outside_scope_conflict=outside_scope_conflict,
                original_plan_path=original_plan_path,
            )
        except BaseException as exc:
            category = _runner_error_category(exc)
            tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
            _write_log(log_path, f"FATAL: unhandled exception in run_loop: {type(exc).__name__}: {exc}\n{tb}")
            _write_conversation_event(
                log_path,
                "status",
                f"运行异常（{category}）：{type(exc).__name__}: {exc}",
                marker="NEEDS_USER",
            )
            return 3
    finally:
        if override_token is not None:
            _CONVERSATION_PATH_OVERRIDE.reset(override_token)


def _run_loop_impl(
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
    run_mode: str = "background",
    model: str = "",
    effort: str = "medium",
    fast_mode: bool = False,
    confirm_policy: str = "auto_continue",
    project_scope: str = "outside_readonly",
    network_access: str = "network_disabled",
    outside_scope_conflict: str = "pause",
    original_plan_path: Path | None = None,
) -> int:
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

    max_ctx_tokens = 258000
    stop_at = int(max_ctx_tokens * (threshold_pct / 100.0))
    run_mode = run_mode if run_mode in {"background", "desktop", "ui"} else "background"
    if run_mode == "ui":
        from longrunner.desktop_ui_runner import run_ui_loop

        return run_ui_loop(
            project_root=project_root,
            plan_path=plan_path,
            threshold_pct=threshold_pct,
            poll_seconds=poll_seconds,
            log_path=log_path,
            stop_event=stop_event,
            pause_event=pause_event,
            session_base_name=session_base_name,
            session_start_number=session_start_number,
            session_name_mode=session_name_mode,
            preflight_summary=preflight_summary,
            model=model,
            effort=effort,
            fast_mode=fast_mode,
            confirm_policy=confirm_policy,
            project_scope=project_scope,
            outside_scope_conflict=outside_scope_conflict,
            network_access=network_access,
            original_plan_path=original_plan_path,
        )
    model = (model or "").strip()
    effort = effort if effort in {"low", "medium", "high", "xhigh"} else "medium"
    confirm_policy = confirm_policy if confirm_policy in {"auto_continue", "pause", "no_interrupt"} else "auto_continue"
    project_scope = project_scope if project_scope in {"outside_readonly", "outside_readwrite", "project_only"} else "outside_readonly"
    network_access = network_access if network_access in {"network_disabled", "network_enabled"} else "network_disabled"
    outside_scope_conflict = _normalize_outside_scope_conflict(outside_scope_conflict)
    sandbox = "danger-full-access" if project_scope == "outside_readwrite" else "workspace-write"
    _write_log(log_path, f"START: project={project_root} plan={plan_path} originalPlan={original_plan_path} stopAt={stop_at} mode={run_mode} model={model or '-'} effort={effort} fastMode={bool(fast_mode)} confirmPolicy={confirm_policy} projectScope={project_scope} outsideScopeConflict={outside_scope_conflict} networkAccess={network_access}")

    session_number = int(session_start_number or 1)
    session_name_mode = _normalize_session_name_mode(session_name_mode)
    current_thread_id: Optional[str] = None
    first_prompt_in_thread = True
    last_rotation_at = 0.0
    last_rotation_tokens = -1

    with _AppServerConnection(
        project_root,
        log_path,
        run_mode=run_mode,
        model=model,
        effort=effort,
        fast_mode=fast_mode,
        sandbox=sandbox,
        pause_event=pause_event,
        stop_event=stop_event,
    ) as conn:
        if preflight_summary:
            title = _fmt_session_title_for_mode(session_base_name, session_number, session_name_mode, project_root)
            current_thread_id = conn.start_thread(title)
            first_prompt_in_thread = True
            _write_log(log_path, f"THREAD_START: {current_thread_id}")
            _write_conversation_event(log_path, "thread", f"新对话：{title}", thread_id=current_thread_id, title=title, marker="THREAD_START")
            _append_local_project_summary(project_root, log_path)
            _write_log(log_path, f"PREFLIGHT_DONE: local summary appended for thread={current_thread_id}")

        while True:
            if stop_event is not None and getattr(stop_event, "is_set", None) and stop_event.is_set():
                _write_log(log_path, "STOP: stop requested; exiting loop")
                if current_thread_id:
                    conn.run_turn(current_thread_id, "LongRunner 已停止（收到停止请求）。")
                return 4
            if _wait_if_paused(pause_event, stop_event, log_path):
                return 4

            plan_text = _safe_read_text(plan_path)
            step = _find_next_plan_item(plan_text)
            if not step:
                if not current_thread_id:
                    title = _fmt_session_title_for_mode(session_base_name, session_number, session_name_mode, project_root)
                    current_thread_id = conn.start_thread(title)
                    _write_log(log_path, f"THREAD_START_AUDIT: {current_thread_id}")
                    _write_conversation_event(log_path, "thread", f"审计对话：{title}", thread_id=current_thread_id, title=title, marker="THREAD_ROTATE")
                audit_prompt = _build_final_audit_prompt(
                    project_root,
                    plan_path,
                    original_plan_path,
                    confirm_policy,
                    project_scope,
                    network_access,
                )
                _write_log(log_path, "FINAL_AUDIT: checklist complete; verifying against original plan and repository state")
                _write_conversation_event(log_path, "prompt", audit_prompt, thread_id=current_thread_id, step="", marker="FINAL_AUDIT")
                try:
                    audit_out = conn.run_turn(current_thread_id, audit_prompt)
                except ThreadUnavailableError as exc:
                    _write_log(log_path, f"THREAD_UNAVAILABLE_FINAL_AUDIT: {exc}")
                    _write_conversation_event(log_path, "status", "Codex 对话暂不可用，LongRunner 会新开对话继续最终审计。", marker="THREAD_RECOVER")
                    conn.close()
                    current_thread_id = None
                    first_prompt_in_thread = True
                    session_number += 1
                    if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                        return 4
                    continue
                audit_marker = _extract_completion_marker(audit_out)
                _write_conversation_event(log_path, "assistant", audit_out, thread_id=current_thread_id, step="", marker=audit_marker or "FINAL_AUDIT")
                if audit_marker == "PLAN_AUDIT_DONE":
                    done_prompt = _build_completion_summary_prompt(project_root)
                    _write_conversation_event(log_path, "prompt", done_prompt, thread_id=current_thread_id, step="")
                    try:
                        done_out = conn.run_turn(current_thread_id, done_prompt)
                    except ThreadUnavailableError as exc:
                        _write_log(log_path, f"THREAD_UNAVAILABLE_COMPLETION_SUMMARY: {exc}")
                        _write_conversation_event(log_path, "status", "Codex 对话暂不可用，LongRunner 会新开对话继续完成收尾。", marker="THREAD_RECOVER")
                        conn.close()
                        current_thread_id = None
                        first_prompt_in_thread = True
                        session_number += 1
                        if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                            return 4
                        continue
                    _write_conversation_event(log_path, "assistant", done_out, thread_id=current_thread_id, step="", marker="DONE")
                    _write_log(log_path, "DONE: final audit passed")
                    return 0
                reopen_items = _extract_reopen_items(audit_out)
                _write_text(plan_path, _append_plan_reopen_items(plan_text, reopen_items, audit_out))
                _write_log(log_path, f"FINAL_AUDIT_REOPEN: items={len(reopen_items) or 1}")
                _write_conversation_event(log_path, "status", "最终审计发现未完成问题，已追加回计划继续执行。", marker="PLAN_AUDIT_INCOMPLETE")
                if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                    return 4
                continue

            usage = conn.get_thread_usage(current_thread_id) if current_thread_id else None
            tokens_used = usage.context_tokens if usage else -1
            cumulative_tokens = usage.cumulative_tokens if usage else -1
            model_context_window = usage.model_context_window if usage else max_ctx_tokens
            dynamic_stop_at = int(model_context_window * (threshold_pct / 100.0))
            _write_log(
                log_path,
                f"CHECK: thread={current_thread_id or '-'} contextTokens={tokens_used} cumulativeTokens={cumulative_tokens} stopAt={dynamic_stop_at} contextWindow={model_context_window}",
            )
            if tokens_used >= 0 and model_context_window > 0:
                pct = round((tokens_used / model_context_window) * 100, 2)
                _write_conversation_event(
                    log_path,
                    "context",
                    f"上下文占用：{pct}% ({tokens_used}/{model_context_window})",
                    thread_id=current_thread_id,
                    percent=pct,
                    context_tokens=tokens_used,
                    context_window=model_context_window,
                    threshold_pct=threshold_pct,
                    marker="CONTEXT_USAGE",
                )

            if (
                current_thread_id
                and usage
                and usage.context_tokens >= dynamic_stop_at
                and (time.monotonic() - last_rotation_at >= 30.0 or usage.context_tokens != last_rotation_tokens)
            ):
                _write_log(log_path, "ROTATE: context >= threshold; append local summary then start new session")
                _append_local_project_summary(project_root, log_path)
                current_thread_id = None
                first_prompt_in_thread = True
                session_number += 1
                last_rotation_at = time.monotonic()
                last_rotation_tokens = usage.context_tokens

            _write_log(log_path, f"STEP: {step}")
            _write_conversation_event(log_path, "status", f"当前计划项：{step}", step=step, marker="CURRENT_STEP")
            prompt = (
                _build_step_prompt_policy(step, confirm_policy, project_root, project_scope, network_access, plan_path, original_plan_path)
                if first_prompt_in_thread
                else _build_next_step_prompt_policy(confirm_policy, project_root, project_scope, network_access, plan_path, original_plan_path)
            )
            first_prompt_in_thread = False
            continue_count = 0

            while True:
                if stop_event is not None and getattr(stop_event, "is_set", None) and stop_event.is_set():
                    _write_log(log_path, "STOP: stop requested before turn; exiting loop")
                    if current_thread_id:
                        stop_prompt = "LongRunner 已停止（收到停止请求）。"
                        _write_conversation_event(log_path, "prompt", stop_prompt, thread_id=current_thread_id, step=step)
                        stop_out = conn.run_turn(current_thread_id, stop_prompt)
                        _write_conversation_event(log_path, "assistant", stop_out, thread_id=current_thread_id, step=step)
                    return 4
                if _wait_if_paused(pause_event, stop_event, log_path):
                    return 4

                usage = conn.get_thread_usage(current_thread_id) if current_thread_id else None
                if current_thread_id and usage:
                    dynamic_stop_at = int(usage.model_context_window * (threshold_pct / 100.0))
                    if usage.context_tokens >= dynamic_stop_at and (time.monotonic() - last_rotation_at >= 30.0 or usage.context_tokens != last_rotation_tokens):
                        _write_log(log_path, "ROTATE_DURING_STEP: context >= threshold; append local summary then continue step in new session")
                        _append_local_project_summary(project_root, log_path)
                        current_thread_id = None
                        first_prompt_in_thread = True
                        session_number += 1
                        last_rotation_at = time.monotonic()
                        last_rotation_tokens = usage.context_tokens

                if not current_thread_id:
                    title = _fmt_session_title_for_mode(session_base_name, session_number, session_name_mode, project_root)
                    current_thread_id = conn.start_thread(title)
                    first_prompt_in_thread = True
                    _write_log(log_path, f"THREAD_ROTATE: {current_thread_id}")
                    _write_conversation_event(log_path, "thread", f"新对话：{title}", thread_id=current_thread_id, title=title, marker="THREAD_ROTATE")
                    prompt = _build_step_prompt_policy(step, confirm_policy, project_root, project_scope, network_access, plan_path, original_plan_path)
                    usage = None
                    first_prompt_in_thread = False

                _write_conversation_event(
                    log_path,
                    "prompt",
                    prompt,
                    thread_id=current_thread_id,
                    step=step,
                    continue_count=continue_count,
                )
                try:
                    out = conn.run_turn(current_thread_id, prompt)
                except ThreadUnavailableError as exc:
                    _write_log(log_path, f"THREAD_UNAVAILABLE_STEP: step={step} error={exc}")
                    _write_conversation_event(
                        log_path,
                        "status",
                        "Codex 对话暂不可用，LongRunner 会新开对话继续当前计划项。",
                        thread_id=current_thread_id,
                        step=step,
                        marker="THREAD_RECOVER",
                    )
                    conn.close()
                    current_thread_id = None
                    first_prompt_in_thread = True
                    session_number += 1
                    prompt = _build_step_prompt_policy(step, confirm_policy, project_root, project_scope, network_access, plan_path, original_plan_path)
                    if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                        return 4
                    continue
                marker = _extract_completion_marker(out)
                _write_conversation_event(
                    log_path,
                    "assistant",
                    out,
                    thread_id=current_thread_id,
                    step=step,
                    marker=marker,
                    continue_count=continue_count,
                )
                _write_log(log_path, f"TURN_DONE: thread={current_thread_id} chars={len(out)} continueCount={continue_count}")

                outside_pending_path = _outside_pending_reason(out, project_root)
                if outside_pending_path:
                    if project_scope == "outside_readwrite":
                        if not _outside_write_completed(out, project_root):
                            _write_log(log_path, f"OUTSIDE_SCOPE_CONTINUE: {step} path={outside_pending_path}")
                            _write_conversation_event(
                                log_path,
                                "status",
                                f"当前项仍依赖项目外真实落地，LongRunner 继续要求修复外部目标并复验：{outside_pending_path}",
                                thread_id=current_thread_id,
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
                            _write_log(log_path, f"OUTSIDE_SCOPE_DEFERRED: {step} path={outside_pending_path}")
                            _write_conversation_event(
                                log_path,
                                "status",
                                f"当前项需要项目外真实修改，已按设置跳过当前项并继续后续计划：{outside_pending_path}",
                                thread_id=current_thread_id,
                                step=step,
                                marker="OUTSIDE_SCOPE_DEFER",
                            )
                            _write_text(plan_path, _defer_plan_item(plan_text, step, reason))
                            if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                                return 4
                            break
                        _write_log(log_path, f"OUTSIDE_SCOPE_BLOCKED: {step} path={outside_pending_path}")
                        _write_conversation_event(
                            log_path,
                            "status",
                            f"当前项需要项目外真实修改，按项目边界已暂停：{outside_pending_path}",
                            thread_id=current_thread_id,
                            step=step,
                            marker="NEEDS_USER",
                        )
                        _write_text(plan_path, _append_plan_blocked(plan_text, step, reason))
                        return 1

                if _is_non_action_echo(out, step):
                    _write_log(log_path, f"NON_ACTION_ECHO: {step}")
                    _write_conversation_event(
                        log_path,
                        "status",
                        "Codex 只回显了当前计划项，没有开始实际执行；LongRunner 已暂停，避免重复发送。",
                        step=step,
                        marker="NEEDS_USER",
                    )
                    _write_text(plan_path, _append_plan_blocked(plan_text, step, "Codex echoed the current step without doing work"))
                    return 1

                if stop_event is not None and getattr(stop_event, "is_set", None) and stop_event.is_set():
                    _write_log(log_path, "STOP: stop requested after turn; exiting loop")
                    if current_thread_id:
                        stop_prompt = "LongRunner 已停止（收到停止请求）。"
                        _write_conversation_event(log_path, "prompt", stop_prompt, thread_id=current_thread_id, step=step)
                        stop_out = conn.run_turn(current_thread_id, stop_prompt)
                        _write_conversation_event(log_path, "assistant", stop_out, thread_id=current_thread_id, step=step)
                    return 4

                if marker == "NEEDS_USER":
                    if confirm_policy == "no_interrupt":
                        _write_log(log_path, f"DEFER_USER_UNTIL_END: {step}")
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
                    _write_log(log_path, f"BLOCKED: {step}")
                    _write_conversation_event(log_path, "status", f"需要人工确认：{step}", step=step, marker="NEEDS_USER")
                    _write_text(plan_path, _append_plan_blocked(plan_text, step, "needs user confirmation"))
                    if current_thread_id:
                        blocked_prompt = f"LongRunner 已暂停：步骤需要用户确认。\n\n步骤：{step}"
                        _write_conversation_event(log_path, "prompt", blocked_prompt, thread_id=current_thread_id, step=step)
                        blocked_out = conn.run_turn(current_thread_id, blocked_prompt)
                        _write_conversation_event(log_path, "assistant", blocked_out, thread_id=current_thread_id, step=step)
                    return 1

                if marker == "STEP_DONE":
                    if _is_plan_only_completion(out, step):
                        _write_log(log_path, f"PLAN_ONLY_STEP_DONE_IGNORED: {step}")
                        _write_conversation_event(
                            log_path,
                            "status",
                            f"Codex 只整理了计划或清单，不算完成当前项；LongRunner 继续要求实际执行：{step}",
                            thread_id=current_thread_id,
                            step=step,
                            marker="PLAN_ONLY_STEP_DONE",
                        )
                        continue_count += 1
                        prompt = _build_plan_only_recovery_prompt(step, plan_path, project_root)
                        if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                            return 4
                        continue
                    _write_text(plan_path, _mark_plan_done(plan_text, step))
                    _write_log(log_path, f"MARKED_DONE: {step}")
                    _write_conversation_event(log_path, "status", f"已完成计划项：{step}", step=step, marker="STEP_DONE")
                    if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                        return 4
                    break

                continue_count += 1
                if continue_count >= 20:
                    if confirm_policy == "no_interrupt" and continue_count < 40:
                        _write_log(log_path, f"AMBIGUOUS_LIMIT_RECOVER: {step} count={continue_count}")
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
                    _write_log(log_path, f"AMBIGUOUS_LIMIT: {step} count={continue_count}")
                    _write_conversation_event(
                        log_path,
                        "status",
                        "Codex 连续多轮没有输出 STEP_DONE 或 NEEDS_USER，LongRunner 已暂停，避免无限循环。",
                        step=step,
                        marker="NEEDS_USER",
                    )
                    _write_text(plan_path, _append_plan_blocked(plan_text, step, "too many turns without STEP_DONE/NEEDS_USER marker"))
                    return 1
                _write_log(log_path, f"CONTINUE: {step} count={continue_count}")
                prompt = _build_continue_prompt_policy(step, confirm_policy, project_root, project_scope, network_access, plan_path, original_plan_path)
                if _interruptible_wait(poll_seconds, pause_event, stop_event, log_path):
                    return 4
