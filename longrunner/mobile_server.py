from __future__ import annotations

import html
import json
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse


MOBILE_PORT = 8765


_LAN_WARN_LAST_AT = 0.0
_LAN_WARN_SUPPRESSED = 0


def _lan_warn(stage: str, exc: BaseException) -> None:
    global _LAN_WARN_LAST_AT, _LAN_WARN_SUPPRESSED
    now = time.monotonic()
    if now - _LAN_WARN_LAST_AT >= 30.0:
        suffix = f" suppressed={_LAN_WARN_SUPPRESSED}" if _LAN_WARN_SUPPRESSED else ""
        print(
            f"[LongRunner mobile] WARN: lan ip detection failed at {stage}: {type(exc).__name__}: {exc}{suffix}",
            file=sys.stderr,
        )
        _LAN_WARN_LAST_AT = now
        _LAN_WARN_SUPPRESSED = 0
    else:
        _LAN_WARN_SUPPRESSED += 1


def _local_lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


def _candidate_lan_ips() -> list[str]:
    values: list[str] = []

    def add(value: str) -> None:
        value = value.strip()
        if not value or value.startswith("127.") or value.startswith("169.254."):
            return
        if value not in values:
            values.append(value)

    try:
        add(_local_lan_ip())
    except Exception as exc:
        # Best-effort LAN ip detection.
        _lan_warn("udp_connect", exc)
        values = values or []
    try:
        for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(str(item[4][0]))
    except Exception as exc:
        _lan_warn("getaddrinfo", exc)
        values = values or []
    try:
        output = subprocess.check_output(["ipconfig"], text=True, encoding="utf-8", errors="ignore")
        for line in output.splitlines():
            if "IPv4" not in line:
                continue
            _, _, value = line.partition(":")
            add(value)
    except Exception as exc:
        _lan_warn("ipconfig", exc)
        values = values or []
    return values or ["127.0.0.1"]


def _missing_token_page() -> bytes:
    return """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LongRunner Mobile</title>
<style>
body { margin: 0; padding: 24px; font-family: "Segoe UI", "Microsoft YaHei", sans-serif; background: #f8fafc; color: #111827; }
.box { max-width: 560px; margin: 40px auto; padding: 18px; border: 1px solid #d7dee8; border-radius: 8px; background: #fff; }
h1 { margin: 0 0 10px; font-size: 20px; }
p { line-height: 1.6; color: #475569; }
</style>
</head>
<body>
<div class="box">
<h1>手机控制链接不完整</h1>
<p>请从 LongRunner 桌面端复制完整链接，链接末尾需要带 token。只输入 IP 和端口会被拒绝。</p>
<p>如果仍打不开，手机和电脑需要在同一个局域网，并尝试桌面端显示的其他地址。</p>
</div>
</body>
</html>
""".encode("utf-8")


def _page(token: str) -> bytes:
    token_json = json.dumps(token)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LongRunner Mobile</title>
<style>
:root {{
  color-scheme: light;
  --bg: #edf1f5;
  --ink: #111827;
  --muted: #64748b;
  --line: #d7dee8;
  --panel: #ffffff;
  --run: #0f766e;
  --pause: #b45309;
  --stop: #b91c1c;
  --blue: #1d4ed8;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  font-family: ui-sans-serif, "Segoe UI", "Microsoft YaHei", sans-serif;
  background: linear-gradient(180deg, #f8fafc 0%, var(--bg) 100%);
  color: var(--ink);
}}
header {{
  position: sticky;
  top: 0;
  z-index: 2;
  padding: 14px 16px 10px;
  background: rgba(248, 250, 252, .94);
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(12px);
}}
h1 {{ margin: 0; font-size: 20px; letter-spacing: 0; }}
.sub {{ margin-top: 4px; font-size: 12px; color: var(--muted); }}
main {{ padding: 14px; display: grid; gap: 12px; }}
.card {{
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, .06);
}}
.topline {{ display: flex; gap: 8px; align-items: center; justify-content: space-between; }}
.name {{ font-weight: 700; font-size: 16px; min-width: 0; overflow-wrap: anywhere; }}
.status {{
  flex: none;
  border-radius: 999px;
  padding: 4px 8px;
  font-size: 12px;
  color: #fff;
  background: var(--muted);
}}
.status.running {{ background: var(--run); }}
.status.paused {{ background: var(--pause); }}
.status.stopping {{ background: var(--stop); }}
.path {{ margin-top: 8px; font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }}
.meta {{ margin-top: 8px; display: flex; gap: 8px; flex-wrap: wrap; font-size: 12px; color: var(--muted); }}
.actions {{ margin-top: 12px; display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }}
button {{
  min-height: 42px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #f8fafc;
  color: var(--ink);
  font-weight: 700;
  font-size: 14px;
}}
button.primary {{ background: var(--blue); border-color: var(--blue); color: #fff; }}
button.warn {{ background: var(--pause); border-color: var(--pause); color: #fff; }}
button.danger {{ background: var(--stop); border-color: var(--stop); color: #fff; }}
button:disabled {{ opacity: .45; }}
pre {{
  margin: 12px 0 0;
  padding: 10px;
  max-height: 280px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  border-radius: 8px;
  background: #0f172a;
  color: #e5e7eb;
  font-size: 12px;
  line-height: 1.45;
}}
.detail {{ margin-top: 10px; }}
.empty {{ padding: 28px 18px; color: var(--muted); text-align: center; }}
</style>
</head>
<body>
<header>
  <h1>Codex LongRunner</h1>
  <div class="sub" id="summary">连接中...</div>
</header>
<main id="app"><div class="empty">加载项目...</div></main>
<script>
const TOKEN = {token_json};
const app = document.getElementById("app");
const summary = document.getElementById("summary");

async function api(path, options = {{}}) {{
  const headers = Object.assign({{"X-LongRunner-Token": TOKEN}}, options.headers || {{}});
  if (options.body && typeof options.body !== "string") {{
    options.body = JSON.stringify(options.body);
    headers["Content-Type"] = "application/json";
  }}
  const response = await fetch(path, Object.assign({{}}, options, {{headers}}));
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}}

function esc(text) {{
  return String(text || "").replace(/[&<>"']/g, ch => ({{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;","'":"&#39;"}})[ch]);
}}

async function control(index, action) {{
  await api("/api/control", {{method: "POST", body: {{index, action}}}});
  await load();
}}

async function loadDetail(index) {{
  const node = document.getElementById(`detail-${{index}}`);
  if (!node) return;
  node.textContent = "加载中...";
  try {{
    const detail = await api(`/api/detail?index=${{index}}`);
    node.textContent = detail.conversation_tail || "暂无对话输出";
  }} catch (err) {{
    node.textContent = err.message || "加载失败";
  }}
}}

function render(data) {{
  const projects = data.projects || [];
  summary.textContent = `${{projects.length}} 个项目 · ${{data.running_count || 0}} 个运行中`;
  if (!projects.length) {{
    app.innerHTML = '<div class="empty">没有项目</div>';
    return;
  }}
  app.innerHTML = projects.map(p => `
    <section class="card">
      <div class="topline">
        <div class="name">${{esc(p.title)}}</div>
        <div class="status ${{esc(p.status)}}">${{esc(p.status_label)}}</div>
      </div>
      <div class="path">${{esc(p.project_root)}}</div>
      <div class="meta">
        <span>计划：${{esc(p.plan_file)}}</span>
        <span>上下文：${{esc(p.context_usage || "-")}}</span>
        <span>${{p.needs_user ? "需要用户处理" : ""}}</span>
      </div>
      <div class="actions">
        <button class="primary" onclick="control(${{p.index}}, 'run')" ${{p.running ? "disabled" : ""}}>运行</button>
        <button class="warn" onclick="control(${{p.index}}, 'pause')" ${{(!p.running || p.paused || p.stopping) ? "disabled" : ""}}>暂停</button>
        <button onclick="control(${{p.index}}, 'resume')" ${{(!(p.paused || p.needs_user) || p.stopping) ? "disabled" : ""}}>继续</button>
        <button class="danger" onclick="control(${{p.index}}, 'stop')" ${{!p.running ? "disabled" : ""}}>停止</button>
      </div>
      <button class="detail" onclick="loadDetail(${{p.index}})">查看对话详情</button>
      <pre id="detail-${{p.index}}">${{p.has_detail ? "点击查看对话详情" : "暂无缓存详情"}}</pre>
    </section>
  `).join("");
}}

async function load() {{
  try {{
    render(await api("/api/status"));
  }} catch (err) {{
    summary.textContent = "连接失败";
    app.innerHTML = `<div class="empty">${{esc(err.message)}}</div>`;
  }}
}}

load();
setInterval(load, 5000);
</script>
</body>
</html>
""".encode("utf-8")


class MobileControlServer:
    def __init__(self, app: Any, port: int = MOBILE_PORT) -> None:
        self.app = app
        self.port = port
        self.token = secrets.token_urlsafe(18)
        self.host = "0.0.0.0"
        self.lan_ips = _candidate_lan_ips()
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return self.urls[0]

    @property
    def urls(self) -> list[str]:
        return [f"http://{ip}:{self.port}/?token={self.token}" for ip in self.lan_ips]

    def start(self) -> None:
        if self.httpd is not None:
            return
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: object) -> None:
                return

            def _token_ok(self) -> bool:
                parsed = urlparse(self.path)
                query_token = parse_qs(parsed.query).get("token", [""])[0]
                header_token = self.headers.get("X-LongRunner-Token", "")
                return query_token == owner.token or header_token == owner.token

            def _send(self, status: int, body: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _send_json(self, status: int, data: object) -> None:
                self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path == "/":
                    if not self._token_ok():
                        self._send(200, _missing_token_page(), "text/html; charset=utf-8")
                        return
                    self._send(200, _page(owner.token), "text/html; charset=utf-8")
                    return
                if parsed.path == "/api/status":
                    if not self._token_ok():
                        self._send_json(403, {"error": "forbidden"})
                        return
                    self._send_json(200, owner.app.mobile_snapshot())
                    return
                if parsed.path == "/api/detail":
                    if not self._token_ok():
                        self._send_json(403, {"error": "forbidden"})
                        return
                    query = parse_qs(parsed.query)
                    index = int(query.get("index", ["-1"])[0])
                    self._send_json(200, owner.app.mobile_project_detail(index))
                    return
                if parsed.path == "/api/perf":
                    if not self._token_ok():
                        self._send_json(403, {"error": "forbidden"})
                        return
                    self._send_json(200, owner.app.perf_snapshot())
                    return
                self._send(404, b"Not found", "text/plain; charset=utf-8")

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path != "/api/control":
                    self._send_json(404, {"error": "not_found"})
                    return
                if not self._token_ok():
                    self._send_json(403, {"error": "forbidden"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "0")
                    payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                    result = owner.app.mobile_control(int(payload.get("index")), str(payload.get("action") or ""))
                    self._send_json(200, result)
                except Exception as exc:
                    self._send_json(400, {"error": html.escape(str(exc))})

        self.httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.httpd is None:
            return
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = None
