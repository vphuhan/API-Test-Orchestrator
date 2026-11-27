"""Cầu nối cho phép stage `codex` của pipeline chạy bằng Claude Code (25/11/2026, hạn mức Codex tuần sắp hết).

Vì sao cầu nối: agent chạy trong container cách ly, còn đăng nhập Claude nằm trên máy host (không có tệp credential để
chép vào container). Nên:
  1. Container có một `codex` giả (shim Python, bench.py ghi ra /tmp/fakebin/codex) nhận đúng các tham số của
     `codex exec [resume]`, rồi gọi HTTP về cầu nối này trên host.
  2. Cầu nối chạy `claude -p` trên host với đúng một tool MCP `run`. Tool đó chạy lệnh bash TRONG container qua
     `docker exec`, nên agent vẫn chỉ thấy /work, kit, và service qua proxy như khi chạy Codex.
  3. Kết quả trả về dạng sự kiện giống Codex (thread.started, turn.completed có usage) để cx.sh, chấm token và
     process_metrics dùng lại không đổi.
Ngắt kết nối (stage hết giờ, `timeout` giết shim) thì cầu nối giết tiến trình claude.

Chạy thử riêng: `python3 harness/claude_bridge.py --mcp` là máy chủ MCP (dùng nội bộ, đọc BRIDGE_CONTAINER, BRIDGE_KIT_STAGE).
"""

import json
import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SYSTEM = ("Bạn là agent kiểm thử API chạy trong một sandbox Linux. Mọi thao tác đều qua tool `run`, chạy bash trong sandbox "
          "với thư mục làm việc /work (có lệnh `kit`, curl, python3, rg, jq). Không có tool nào khác. Làm đúng theo "
          "hướng dẫn của nhiệm vụ, ghi kết quả vào /work/out như hướng dẫn nói. Khi nhiệm vụ yêu cầu trả lời DONE thì "
          "trả lời đúng một dòng đó.")
# v4 (25/11): variant viết prompt tiếng Anh đặt BRIDGE_LANG=en trong kit_env; system prompt và mô tả tool theo đó.
SYSTEM_EN = ("You are an API testing agent running in a Linux sandbox. Every action goes through the `run` tool, which runs "
             "bash in the sandbox with working directory /work (it has `kit`, curl, python3, rg, jq). There is no other "
             "tool. Follow the task instructions exactly and write results to /work/out as they say. When the task asks "
             "you to reply DONE, reply with exactly that one line.")
TOOL_DESC = {"vi": ("Chạy một lệnh bash trong sandbox (thư mục /work). Trả stdout và stderr.", "mặc định 120, tối đa 900"),
             "en": ("Run one bash command in the sandbox (directory /work). Returns stdout and stderr.",
                    "seconds, default 120, max 900")}
MAX_OUT = 20000


# ---------- phía host: HTTP ----------
def claude_bin() -> str:
    return os.environ.get("BRIDGE_CLAUDE_BIN") or shutil.which("claude") or "claude"


def build_cmd(model: str, sid: str | None, mcp_cfg: str, max_usd: float, effort: str | None = None,
              lang: str | None = None) -> list[str]:
    cmd = [claude_bin(), "-p", "--output-format", "stream-json", "--verbose", "--model", model,
           "--mcp-config", mcp_cfg, "--strict-mcp-config", "--tools", "", "--allowedTools", "mcp__sh__run",
           "--permission-mode", "bypassPermissions", "--disable-slash-commands", "--system-prompt", SYSTEM_EN if lang == "en" else SYSTEM,
           "--max-budget-usd", f"{max_usd:.2f}"]
    if effort:  # 25/11, variant v4: mức suy nghĩ của model (low, medium, high, xhigh, max)
        cmd += ["--effort", effort]
    if sid:
        cmd += ["--resume", sid]
    return cmd


def summarize(lines: list[str]) -> dict:
    sid, last, usage = None, "", {}
    for line in lines:
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("session_id"):
            sid = o["session_id"]
        if o.get("type") == "result":
            last = o.get("result") or last
            usage = o.get("usage") or usage
    cached = (usage.get("cache_read_input_tokens") or 0)
    total_in = (usage.get("input_tokens") or 0) + cached + (usage.get("cache_creation_input_tokens") or 0)
    return {"sid": sid, "last": last, "usage": {"input_tokens": total_in, "cached_input_tokens": cached,
                                                 "output_tokens": usage.get("output_tokens") or 0}}


class Handler(BaseHTTPRequestHandler):
    server_version = "claude-bridge"

    def log_message(self, *a):  # im lặng
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        model = body.get("model") or self.server.model
        tmp = tempfile.mkdtemp(prefix="bridge-")
        cfg = os.path.join(tmp, "mcp.json")
        with open(cfg, "w") as f:
            json.dump({"mcpServers": {"sh": {"command": sys.executable, "args": [os.path.abspath(__file__), "--mcp"],
                                             "env": {"BRIDGE_CONTAINER": body["container"], "BRIDGE_KIT_STAGE": body.get("stage", ""),
                                                     "BRIDGE_LANG": body.get("lang") or "vi"}}}}, f)
        proc = subprocess.Popen(build_cmd(model, body.get("sid") or None, cfg, self.server.max_usd,
                                         body.get("effort") or getattr(self.server, "effort", None), body.get("lang")), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=tmp, start_new_session=True)
        lines: list[str] = []
        err: list[str] = []
        readers = [threading.Thread(target=lambda: lines.extend(proc.stdout), daemon=True),
                   threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True)]
        for t in readers:
            t.start()
        try:
            proc.stdin.write(body["prompt"])
            proc.stdin.close()
        except BrokenPipeError:
            pass
        conn: socket.socket = self.connection
        while proc.poll() is None:
            r, _, _ = select.select([conn], [], [], 1.0)
            if r:
                try:
                    gone = conn.recv(1, socket.MSG_PEEK) == b""
                except OSError:
                    gone = True
                if gone:
                    import signal
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait()
                    shutil.rmtree(tmp, ignore_errors=True)
                    return
        proc.wait()
        for t in readers:  # đợi luồng đọc xả hết
            t.join(timeout=5)
        shutil.rmtree(tmp, ignore_errors=True)
        out = {**summarize(lines), "events": lines, "stderr": "".join(err)[-2000:], "rc": proc.returncode}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


_server: ThreadingHTTPServer | None = None


def ensure(model: str, max_usd: float = 3.0, effort: str | None = None) -> int:
    """Bật cầu nối (một lần mỗi tiến trình bench), trả về cổng."""
    global _server
    if _server is None:
        _server = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        _server.model, _server.max_usd, _server.effort = model, max_usd, effort
        threading.Thread(target=_server.serve_forever, daemon=True, name="claude-bridge").start()
    return _server.server_address[1]


# ---------- phía container: shim thay `codex` ----------
SHIM = r'''#!/usr/bin/env python3
# Thay `codex` trong container: chuyển phiên sang Claude trên host qua cầu nối (harness/claude_bridge.py).
import json, os, sys, urllib.request
a = sys.argv[1:]
OPT = {"-m", "-C", "-o", "-c", "--model", "--cd", "--output-last-message", "--config"}
out, pos, i = None, [], 0
resume = len(a) > 1 and a[0] == "exec" and a[1] == "resume"
a = a[2:] if resume else a[1:]
while i < len(a):
    x = a[i]
    if x in OPT:
        if x in ("-o", "--output-last-message"):
            out = a[i + 1]
        i += 2
        continue
    if x.startswith("-"):
        i += 1
        continue
    pos.append(x)
    i += 1
sid, prompt = (pos[0], pos[1] if len(pos) > 1 else "tiếp tục") if resume else (None, pos[0] if pos else "")
req = {"prompt": prompt, "sid": sid, "container": os.environ.get("HOSTNAME", ""), "stage": os.environ.get("KIT_STAGE", ""),
       "model": os.environ.get("BRIDGE_MODEL") or None, "effort": os.environ.get("BRIDGE_EFFORT") or None,
       "lang": os.environ.get("BRIDGE_LANG") or None}
url = "http://host.docker.internal:__PORT__/run"
try:
    r = urllib.request.Request(url, data=json.dumps(req).encode(), headers={"Content-Type": "application/json"})
    res = json.load(urllib.request.urlopen(r, timeout=None))
except Exception as e:  # noqa: BLE001
    print("claude-bridge lỗi: %s" % e, file=sys.stderr)
    sys.exit(1)
S = (",", ":")
print(json.dumps({"type": "thread.started", "thread_id": res.get("sid") or ""}, separators=S, ensure_ascii=False))
for ev in res.get("events", []):
    print(ev.rstrip("\n"))
print(json.dumps({"type": "turn.completed", "usage": res["usage"]}, separators=S))
if res.get("stderr"):
    print(res["stderr"], file=sys.stderr)
if out:
    open(out, "w").write(res.get("last") or "")
sys.exit(0 if res.get("rc", 0) == 0 else 1)
'''


def shim_source(port: int) -> str:
    return SHIM.replace("__PORT__", str(port))


# ---------- phía host: máy chủ MCP một tool ----------
def _trim(s: str) -> str:
    if len(s) <= MAX_OUT:
        return s
    return s[: MAX_OUT // 2] + f"\n... [cắt {len(s) - MAX_OUT} ký tự] ...\n" + s[-MAX_OUT // 2:]


def run_in_container(container: str, stage: str, cmd: str, timeout_s: int) -> str:
    timeout_s = max(1, min(int(timeout_s or 120), 900))
    argv = ["docker", "exec", "-w", "/work"] + (["-e", f"KIT_STAGE={stage}"] if stage else []) + \
           [container, "timeout", str(timeout_s), "bash", "-lc", cmd]
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s + 15)
    except subprocess.TimeoutExpired:
        return f"[hết giờ sau {timeout_s}s]"
    text = p.stdout + (("\n[stderr]\n" + p.stderr) if p.stderr else "")
    return _trim(text) + (f"\n[exit {p.returncode}]" if p.returncode else "")


def mcp_main() -> None:
    container, stage = os.environ["BRIDGE_CONTAINER"], os.environ.get("BRIDGE_KIT_STAGE", "")

    def reply(i, result=None, error=None):
        msg = {"jsonrpc": "2.0", "id": i}
        msg["error" if error else "result"] = error or result
        sys.stdout.write(json.dumps(msg) + "\n")
        sys.stdout.flush()

    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        i, method = m.get("id"), m.get("method")
        if method == "initialize":
            reply(i, {"protocolVersion": (m.get("params") or {}).get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "sh", "version": "1"}})
        elif method == "tools/list":
            desc, tdesc = TOOL_DESC.get(os.environ.get("BRIDGE_LANG", "vi"), TOOL_DESC["vi"])
            reply(i, {"tools": [{"name": "run", "description": desc,
                                 "inputSchema": {"type": "object", "properties": {"cmd": {"type": "string"}, "timeout_s": {"type": "integer", "description": tdesc}},
                                                 "required": ["cmd"]}}]})
        elif method == "tools/call":
            args = (m.get("params") or {}).get("arguments") or {}
            reply(i, {"content": [{"type": "text", "text": run_in_container(container, stage, args.get("cmd", ""), args.get("timeout_s", 120))}]})
        elif i is not None:
            reply(i, error={"code": -32601, "message": "method not found"})


if __name__ == "__main__":
    if "--mcp" in sys.argv:
        mcp_main()
    else:
        print("cổng", ensure(os.environ.get("BRIDGE_MODEL", "claude-haiku-5-5")))
        threading.Event().wait()
