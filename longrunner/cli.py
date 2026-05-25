from __future__ import annotations

import argparse
import dataclasses
import datetime as _dt
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional, Tuple


PLAN_PENDING_RE = re.compile(r"^\s*-\s*\[\s*\]\s+(?P<item>.+?)\s*$")


class StopRequested(Exception):
    pass


def _now_ts() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write_log(log_path: Path, msg: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.open("a", encoding="utf-8").write(f"[{_now_ts()}] {msg}\n")


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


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


@dataclasses.dataclass
class CodexThreadUsage:
    thread_id: str
    tokens_used: int
    updated_at_ms: int = 0


def _codex_state_db_path() -> Path:
    return Path(os.environ["USERPROFILE"]) / ".codex" / "state_5.sqlite"


def _normalize_cwd_for_state_db(project_root: Path) -> Tuple[str, str]:
    # Codex sometimes stores cwd as a normal path, sometimes with \\?\ prefix.
    p = str(project_root)
    # In the SQLite DB this is stored as the literal prefix "\\?\" (e.g. "\\?\\C:\\...").
    prefix = r"\\\\?\\"
    alt = p if p.startswith(prefix) else prefix + p
    return p, alt


def _db_cwd_for_project_root(project_root: Path) -> str:
    # Codex Desktop groups threads by cwd; in state_5.sqlite we observed it uses the "\\?\" prefix.
    p = str(project_root.resolve())
    return p if p.startswith("\\\\?\\") else "\\\\?\\" + p


def _get_latest_thread_usage(project_root: Path) -> Optional[CodexThreadUsage]:
    db_path = _codex_state_db_path()
    if not db_path.exists():
        return None

    cwd, cwd_alt = _normalize_cwd_for_state_db(project_root)
    con = sqlite3.connect(str(db_path))
    try:
        cur = con.cursor()
        cur.execute(
            """
            select id, tokens_used, updated_at_ms
            from threads
            where (cwd = ? or cwd = ?)
              and archived = 0
              and tokens_used is not null
              and tokens_used >= 0
            order by updated_at_ms desc
            limit 1
            """,
            (cwd, cwd_alt),
        )
        row = cur.fetchone()
        if not row:
            return None
        thread_id, tokens_used, updated_at_ms = row
        return CodexThreadUsage(thread_id=str(thread_id), tokens_used=int(tokens_used or 0), updated_at_ms=int(updated_at_ms or 0))
    finally:
        con.close()


def _get_thread_usage_by_id(thread_id: str) -> Optional[CodexThreadUsage]:
    db_path = _codex_state_db_path()
    if not db_path.exists():
        return None
    con = sqlite3.connect(str(db_path))
    try:
        cur = con.cursor()
        cur.execute(
            """
            select id, tokens_used, updated_at_ms
            from threads
            where id = ?
            limit 1
            """,
            (thread_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        current_id, tokens_used, updated_at_ms = row
        return CodexThreadUsage(thread_id=str(current_id), tokens_used=int(tokens_used or 0), updated_at_ms=int(updated_at_ms or 0))
    finally:
        con.close()


def _get_latest_thread_usage_after(project_root: Path, updated_after_ms: int) -> Optional[CodexThreadUsage]:
    db_path = _codex_state_db_path()
    if not db_path.exists():
        return None

    cwd, cwd_alt = _normalize_cwd_for_state_db(project_root)
    con = sqlite3.connect(str(db_path))
    try:
        cur = con.cursor()
        cur.execute(
            """
            select id, tokens_used, updated_at_ms
            from threads
            where (cwd = ? or cwd = ?)
              and archived = 0
              and updated_at_ms > ?
            order by updated_at_ms desc
            limit 1
            """,
            (cwd, cwd_alt, int(updated_after_ms or 0)),
        )
        row = cur.fetchone()
        if not row:
            return None
        thread_id, tokens_used, updated_at_ms = row
        return CodexThreadUsage(thread_id=str(thread_id), tokens_used=int(tokens_used or 0), updated_at_ms=int(updated_at_ms or 0))
    finally:
        con.close()


def _run_codex(
    project_root: Path,
    prompt: str,
    *,
    thread_id: Optional[str],
    log_path: Path,
    new_thread_title: Optional[str] = None,
) -> str:
    cmd = ["codex", "exec"]
    if thread_id:
        cmd += ["resume", thread_id, "-"]
    else:
        cmd += ["-C", str(project_root)]
        if new_thread_title:
            cmd += [new_thread_title]
        else:
            cmd += ["-"]

    _write_log(log_path, f"CODEx_CMD: {' '.join(cmd)}")
    creationflags = 0
    try:
        if os.name == "nt":
            creationflags = subprocess.CREATE_NO_WINDOW
    except Exception:
        creationflags = 0

    proc = subprocess.run(
        cmd,
        input=prompt,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(project_root),
        capture_output=True,
        creationflags=creationflags,
    )
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    _write_log(log_path, f"CODEx_RC: {proc.returncode}")
    if proc.returncode != 0:
        _write_log(log_path, "CODEx_ERR: non-zero exit; output follows")
        # Keep log bounded; still enough to diagnose.
        tail = out[-6000:] if len(out) > 6000 else out
        for line in tail.splitlines():
            _write_log(log_path, f"CODEx_OUT: {line}")
    return out


def _start_new_thread(project_root: Path, title: str, log_path: Path) -> tuple[Optional[str], str]:
    latest_before = _get_latest_thread_usage(project_root)
    latest_before_ms = latest_before.updated_at_ms if latest_before else 0
    out = _run_codex(project_root, "", thread_id=None, log_path=log_path, new_thread_title=title)
    thread_id = _extract_session_id(out)
    if not thread_id:
        created = _get_latest_thread_usage_after(project_root, latest_before_ms)
        thread_id = created.thread_id if created else None
    if thread_id:
        _mark_thread_visible_in_desktop(thread_id, title, project_root, log_path)
    return thread_id, out


def _mark_thread_visible_in_desktop(thread_id: str, title: str, project_root: Path, log_path: Path) -> None:
    db_path = _codex_state_db_path()
    if not db_path.exists():
        _write_log(log_path, f"WARN: Codex state DB missing; cannot mark thread visible: {db_path}")
        return
    cwd = _db_cwd_for_project_root(project_root)
    now_s = int(time.time())
    now_ms = int(time.time() * 1000)
    try:
        con = sqlite3.connect(str(db_path), timeout=10)
        try:
            cur = con.cursor()
            cur.execute(
                """
                update threads
                set cwd = ?,
                    source = 'vscode',
                    thread_source = 'user',
                    has_user_event = 1,
                    updated_at = ?,
                    updated_at_ms = ?,
                    preview = case when preview is null or preview = '' then ? else preview end
                where id = ?
                  and source = 'exec'
                """,
                (cwd, now_s, now_ms, title, thread_id),
            )
            con.commit()
            _write_log(log_path, f"THREAD_VISIBLE: {thread_id} title={title} changed={cur.rowcount}")
        finally:
            con.close()
    except Exception as exc:
        _write_log(log_path, f"WARN: failed to mark thread visible: {thread_id} err={exc}")


def _repair_visible_threads(project_root: Path, session_base_name: str, log_path: Path) -> None:
    """
    Best-effort repair for older runs:
    mark existing exec-created threads as visible under this project group.
    """
    base = (session_base_name or "").strip()
    if not base:
        return
    db_path = _codex_state_db_path()
    if not db_path.exists():
        return
    cwd = _db_cwd_for_project_root(project_root)
    now_s = int(time.time())
    now_ms = int(time.time() * 1000)
    like_pat = f"{base} %"
    try:
        con = sqlite3.connect(str(db_path), timeout=10)
        try:
            cur = con.cursor()
            cur.execute(
                """
                update threads
                set cwd = ?,
                    source = 'vscode',
                    thread_source = 'user',
                    has_user_event = 1,
                    updated_at = ?,
                    updated_at_ms = ?,
                    preview = case when preview is null or preview = '' then title else preview end
                where source = 'exec'
                  and archived = 0
                  and (cwd = ? or cwd like '%' || ?)
                  and title like ?
                """,
                (cwd, now_s, now_ms, cwd, str(project_root.resolve()), like_pat),
            )
            con.commit()
            if cur.rowcount:
                _write_log(log_path, f"THREAD_VISIBLE_REPAIR: base={base} changed={cur.rowcount}")
        finally:
            con.close()
    except Exception as exc:
        _write_log(log_path, f"WARN: visible repair failed: err={exc}")


def _ensure_plan_path(project_root: Path, plan_path: Path) -> Path:
    # Support relative plan paths typed directly in GUI text box.
    if not plan_path.is_absolute():
        return (project_root / plan_path).resolve()
    return plan_path.resolve()


def _extract_session_id(output_text: str) -> Optional[str]:
    match = re.search(r"session id:\s*([0-9a-fA-F-]{8,})", output_text or "")
    if not match:
        return None
    return match.group(1).strip()


def _fmt_session_title(base_name: str, number: int) -> str:
    base_name = (base_name or "").strip()
    if not base_name:
        base_name = "LongRunner"
    # User expectation: the thread title should match "session name".
    # We include the number in the visible title string so new sessions can be distinguished.
    return f"{base_name} {number}".strip()


def _prepend_title_for_new_session(prompt: str, title: str) -> str:
    # Kept as a fallback helper for older paths; new-thread creation now passes the title
    # as the actual prompt argument so Codex stores a clean thread title.
    title = (title or "").strip()
    if not title:
        return prompt
    return f"{title}\n\n{prompt}"


def _build_step_prompt(step_text: str) -> str:
    return f"""阅读此项目根目录的 AGENTS.md 文件。我需接着上一个对话框继续完成项目。

当前只处理这一条计划：
{step_text}

要求：
- 直接动手做，不要只讨论方案。
- 严格遵守 AGENTS.md：不删文件、不部署、不改服务器/Nginx；任何需要用户确认的高风险动作，必须停止。
- 如果这条计划已经完成，请在最后单独输出一行：STEP_DONE
- 如果因为需要用户确认/权限/外部依赖而无法继续，请在最后单独输出一行：NEEDS_USER
"""


def _build_summary_prompt(project_root: Path) -> str:
    return f"""阅读当前项目文件夹（{project_root}），把本轮新增学到的项目知识追加到根目录 AGENTS.md 末尾。

硬性要求：
- 只能追加，不能删除或改写 AGENTS.md 现有内容。
- 用中文，结构清晰。
- 只写对后续继续干活有帮助的项目知识、实现状态、风险点、运行方式。
- 完成后最后单独输出一行：SUMMARY_DONE
"""


def run_loop(
    *,
    project_root: Path,
    plan_path: Path,
    threshold_pct: int,
    poll_seconds: float,
    log_path: Path,
    stop_event: "object | None" = None,
    session_base_name: str = "",
    session_start_number: int = 1,
    preflight_summary: bool = True,
) -> int:
    project_root = project_root.resolve()
    plan_path = _ensure_plan_path(project_root, plan_path)
    if not (session_base_name or "").strip():
        session_base_name = project_root.name
    _repair_visible_threads(project_root, session_base_name, log_path)

    agents_path = project_root / "AGENTS.md"
    if not agents_path.exists():
        _write_log(log_path, f"FATAL: missing AGENTS.md at {agents_path}")
        return 2
    if not plan_path.exists():
        _write_log(log_path, f"FATAL: missing plan at {plan_path}")
        return 2

    max_ctx_tokens = 258000
    stop_at = int(max_ctx_tokens * (threshold_pct / 100.0))
    _write_log(log_path, f"START: project={project_root} plan={plan_path} stopAt={stop_at}")

    session_number = int(session_start_number or 1)
    current_thread_id: Optional[str] = None

    if preflight_summary:
        prompt = _build_summary_prompt(project_root)
        title = _fmt_session_title(session_base_name, session_number)
        current_thread_id, _ = _start_new_thread(project_root, title, log_path)
        _write_log(log_path, f"THREAD_START: {current_thread_id or '-'}")
        if not current_thread_id:
            _write_log(log_path, "FATAL: failed to create initial thread")
            return 3
        out = _run_codex(project_root, prompt, thread_id=current_thread_id, log_path=log_path)
        if "SUMMARY_DONE" not in out:
            _write_log(log_path, "WARN: preflight summary missing SUMMARY_DONE; stopping to avoid unintended writes")
            tail = out[-2000:] if len(out) > 2000 else out
            for line in tail.splitlines():
                _write_log(log_path, f"PREFLIGHT_TAIL: {line}")
            return 3

    while True:
        if stop_event is not None and getattr(stop_event, "is_set", None) and stop_event.is_set():
            _write_log(log_path, "STOP: stop requested; exiting loop")
            if current_thread_id:
                _run_codex(
                    project_root,
                    "LongRunner 已停止（收到停止请求）。",
                    thread_id=current_thread_id,
                    log_path=log_path,
                )
            return 4

        plan_text = _read_text(plan_path)
        step = _find_next_plan_item(plan_text)
        if not step:
            _write_log(log_path, "DONE: plan complete")
            if current_thread_id:
                _run_codex(
                    project_root,
                    "LongRunner 已完成：plan.md 全部勾选完毕。",
                    thread_id=current_thread_id,
                    log_path=log_path,
                )
            return 0

        usage = _get_thread_usage_by_id(current_thread_id) if current_thread_id else None
        tokens_used = usage.tokens_used if usage else -1
        _write_log(log_path, f"CHECK: thread={current_thread_id or '-'} tokensUsed={tokens_used} stopAt={stop_at}")

        if current_thread_id and usage and usage.tokens_used >= stop_at:
            _write_log(log_path, "ROTATE: context >= threshold; summarize then start new session")
            out = _run_codex(
                project_root,
                _build_summary_prompt(project_root),
                thread_id=current_thread_id,
                log_path=log_path,
            )
            if "SUMMARY_DONE" not in out:
                _write_log(log_path, "WARN: summary missing SUMMARY_DONE; stopping to avoid data loss")
                return 3
            # Force a fresh session by not resuming the old thread for the next step.
            current_thread_id = None
            session_number += 1

        _write_log(log_path, f"STEP: {step}")
        step_prompt = _build_step_prompt(step)
        if not current_thread_id:
            title = _fmt_session_title(session_base_name, session_number)
            current_thread_id, _ = _start_new_thread(project_root, title, log_path)
            _write_log(log_path, f"THREAD_ROTATE: {current_thread_id or '-'}")
            if not current_thread_id:
                _write_log(log_path, "FATAL: failed to create rotated thread")
                return 3
            out = _run_codex(project_root, step_prompt, thread_id=current_thread_id, log_path=log_path)
        else:
            out = _run_codex(project_root, step_prompt, thread_id=current_thread_id, log_path=log_path)
        if stop_event is not None and getattr(stop_event, "is_set", None) and stop_event.is_set():
            _write_log(log_path, "STOP: stop requested after codex call; exiting loop")
            if current_thread_id:
                _run_codex(
                    project_root,
                    "LongRunner 已停止（收到停止请求）。",
                    thread_id=current_thread_id,
                    log_path=log_path,
                )
            return 4
        if "NEEDS_USER" in out:
            _write_log(log_path, f"BLOCKED: {step}")
            new_text = _append_plan_blocked(plan_text, step, "needs user confirmation")
            _write_text(plan_path, new_text)
            if current_thread_id:
                _run_codex(
                    project_root,
                    f"LongRunner 已暂停：步骤需要用户确认。\n\n步骤：{step}",
                    thread_id=current_thread_id,
                    log_path=log_path,
                )
            return 1
        if "STEP_DONE" not in out:
            _write_log(log_path, f"AMBIGUOUS: {step} (missing STEP_DONE)")
            new_text = _append_plan_blocked(plan_text, step, "missing STEP_DONE marker")
            _write_text(plan_path, new_text)
            if current_thread_id:
                _run_codex(
                    project_root,
                    f"LongRunner 已暂停：步骤未返回 STEP_DONE 标记。\n\n步骤：{step}",
                    thread_id=current_thread_id,
                    log_path=log_path,
                )
            return 1

        new_text = _mark_plan_done(plan_text, step)
        _write_text(plan_path, new_text)
        _write_log(log_path, f"MARKED_DONE: {step}")
        if stop_event is not None and getattr(stop_event, "wait", None):
            if stop_event.wait(max(0.0, float(poll_seconds or 0.0))):
                return 4
        else:
            threading.Event().wait(max(0.0, float(poll_seconds or 0.0)))


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="codex-longrunner")
    sub = p.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="Run plan until complete / blocked")
    run_p.add_argument("--project", required=True, help="Project root (contains AGENTS.md)")
    run_p.add_argument("--plan", required=True, help="Path to plan.md")
    run_p.add_argument("--threshold-pct", type=int, default=70)
    run_p.add_argument("--poll-seconds", type=float, default=0.5)
    run_p.add_argument("--log", default="", help="Log path (default: tools/codex-longrunner/.longrunner/run.log)")

    args = p.parse_args(argv)

    if args.cmd == "run":
        project_root = Path(args.project)
        plan_path = Path(args.plan)
        log_path = Path(args.log) if args.log else (project_root / "tools" / "codex-longrunner" / ".longrunner" / "run.log")
        return run_loop(
            project_root=project_root,
            plan_path=plan_path,
            threshold_pct=int(args.threshold_pct),
            poll_seconds=float(args.poll_seconds),
            log_path=log_path,
        )

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
