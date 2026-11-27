"""Agent `claude-container` (25/11/2026): Claude Code chạy NGAY TRONG container agent, đủ tool gốc (Read, Grep, Glob,
Edit, Write, Bash, TodoWrite, Agent), thay cho cầu nối host (claude_bridge.py chỉ cấp một tool `run`).

Vì sao chạy trong container: trên host, tool gốc đọc được đáp án kín trong experiments/. Trong container agent chỉ thấy
/work, /kit, /bench (prompt từng stage) và traffic, như khi chạy Codex.

Cách nối vào pipeline: run.sh ghi một `codex` giả (SHIM bên dưới) vào /tmp/fakebin. Shim nhận đúng tham số
`codex exec [resume]`, chạy `claude -p` tại chỗ, in sự kiện dạng Codex (thread.started, từng dòng stream-json,
turn.completed có usage) và ghi thông điệp cuối vào file `-o`. Nhờ vậy cx.sh (nối tiếp phiên, cổng DONE), `kit spawn`,
model và effort riêng theo stage (BRIDGE_MODEL, BRIDGE_EFFORT) và phần chấm token dùng lại không đổi.

Xác thực (25/11): ưu tiên cổng trung gian của anh, đọc đúng chỗ src/orchestrator/ai.py đọc (ATO_RELAY_BASE_URL, token
từ Keychain `claude-relay`), truyền ANTHROPIC_BASE_URL và ANTHROPIC_AUTH_TOKEN vào container bằng `docker run -e TÊN`
(chỉ tên, docker tự lấy giá trị). Không ghi token vào file nào; sau lượt chạy, scrub() xóa token nếu lỡ lọt vào kết quả.
Cổng là của bên thứ ba: prompt, tài liệu ticket và BRD, traffic agent đọc được đều đi qua host đó.

Chặn WebFetch, WebSearch (có thể tra ra lỗi đã biết của service). Lưu ý: Bash vẫn ra được mạng nếu mạng docker cho
phép, giống Codex trước đây.
"""
import inspect
import json

import claude_bridge

AUTH_VARS = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
DISALLOWED = ("WebFetch", "WebSearch")

SHIM_BODY = r'''
import json, os, signal, subprocess, sys
a = sys.argv[1:]
OPT = {"-m", "-C", "-o", "-c", "--model", "--cd", "--output-last-message", "--config"}
out, cwd, pos, i = None, os.getcwd(), [], 0
resume = len(a) > 1 and a[0] == "exec" and a[1] == "resume"
a = a[2:] if resume else a[1:]
while i < len(a):
    x = a[i]
    if x in OPT:
        if x in ("-o", "--output-last-message"):
            out = a[i + 1]
        if x in ("-C", "--cd"):
            cwd = a[i + 1]
        i += 2
        continue
    if x.startswith("-"):
        i += 1
        continue
    pos.append(x)
    i += 1
sid, prompt = (pos[0], pos[1] if len(pos) > 1 else "continue") if resume else (None, pos[0] if pos else "")
env = os.environ
cmd = [env.get("CLAUDE_BIN", "claude"), "-p", "--output-format", "stream-json", "--verbose",
       "--model", env.get("BRIDGE_MODEL") or env.get("CLAUDE_MODEL", "claude-opus-5-5"),
       "--permission-mode", "bypassPermissions", "--disallowedTools", *DISALLOWED,
       "--max-budget-usd", env.get("CLAUDE_MAX_USD", "15")]
eff = env.get("BRIDGE_EFFORT") or env.get("CLAUDE_EFFORT")
if eff:
    cmd += ["--effort", eff]
if os.path.exists("/tmp/claude-settings.json"):
    cmd += ["--settings", "/tmp/claude-settings.json"]
if env.get("BRIDGE_LANG") == "en":
    cmd += ["--append-system-prompt", SYSTEM_EN]
if sid:
    cmd += ["--resume", sid]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd,
                     start_new_session=True)

def _stop(*_):
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except OSError:
        pass
    sys.exit(124)
signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGINT, _stop)
try:
    p.stdin.write(prompt)
    p.stdin.close()
except BrokenPipeError:
    pass
S = (",", ":")
lines, started = [], False
for line in p.stdout:
    lines.append(line)
    if not started:
        try:
            o = json.loads(line)
        except ValueError:
            o = {}
        if o.get("session_id"):
            print(json.dumps({"type": "thread.started", "thread_id": o["session_id"]}, separators=S), flush=True)
            started = True
    print(line.rstrip("\n"), flush=True)
err = p.stderr.read()
p.wait()
res = summarize(lines)
if not started:
    print(json.dumps({"type": "thread.started", "thread_id": res.get("sid") or ""}, separators=S))
print(json.dumps({"type": "turn.completed", "usage": res["usage"]}, separators=S))
if err:
    print(err[-2000:], file=sys.stderr)
if out:
    open(out, "w").write(res.get("last") or "")
sys.exit(0 if p.returncode == 0 else 1)
'''


def shim_source() -> str:
    """Script Python độc lập chạy trong container (không import được harness), nên chép nguyên hàm summarize vào."""
    return ("#!/usr/bin/env python3\n# codex giả: chạy Claude Code tại chỗ (harness/claude_local.py)\nimport json\n"
            f"DISALLOWED = {DISALLOWED!r}\nSYSTEM_EN = {claude_bridge.SYSTEM_EN!r}\n"
            + inspect.getsource(claude_bridge.summarize) + SHIM_BODY)


def settings(hook_cmd: str = "/opt/tools/bin/python3 /kit/bin/kit todo-sync") -> str:
    """Cấu hình Claude Code trong container: hook PostToolUse chép danh sách TodoWrite ra /work/out/todo.md.
    Lượt thử 25/11 (Claude Code 2.1.318): bộ tool mặc định không có TodoWrite (tool quản lý việc nạp muộn qua
    ToolSearch), nên hook không được gọi; router bảo agent tự ghi todo.md. Giữ hook cho bản có TodoWrite. Anh chốt 25/11:
    giữ nguyên bộ tool mặc định như một coding agent bình thường, chỉ chặn WebFetch, WebSearch."""
    return json.dumps({"hooks": {"PostToolUse": [{"matcher": "TodoWrite",
                                                  "hooks": [{"type": "command", "command": hook_cmd}]}]}})


def setup_lines(v) -> list[str]:
    """Các dòng run.sh dựng shim, cấu hình và biến môi trường cho Claude trong container."""
    import shlex
    env = {"CLAUDE_MODEL": v.get("claude_model", "claude-opus-5-5"), "CLAUDE_MAX_USD": str(v.get("claude_max_usd", 15.0)),
           "IS_SANDBOX": "1",  # Claude Code chạy bằng root trong container cách ly
           "CLAUDE_CONFIG_DIR": "/work/.claude-home"}  # giữ transcript của phiên và subagent sau khi container bị xóa
    if v.get("claude_effort"):
        env["CLAUDE_EFFORT"] = v["claude_effort"]
    return ["mkdir -p /tmp/fakebin /work/.claude-home",
            "printf '%s' " + shlex.quote(shim_source()) + " > /tmp/fakebin/codex; chmod +x /tmp/fakebin/codex",
            # variant không mount kit (mốc không kit) thì không có hook todo-sync
            *(["printf '%s' " + shlex.quote(settings()) + " > /tmp/claude-settings.json"] if v.get("kit", True) else []),
            "export PATH=/tmp/fakebin:$PATH " + " ".join(f"{k}={shlex.quote(x)}" for k, x in env.items()),
            "log 'agent: Claude Code trong container, model " + env["CLAUDE_MODEL"] + "'"]


RELAY_VARS = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN")


class RelayError(SystemExit):
    pass


def relay_env():
    """Cổng trung gian (relay): bật khi có ATO_RELAY_BASE_URL. Token từ ATO_RELAY_TOKEN, không có thì từ Keychain macOS
    (mục ATO_RELAY_KEYCHAIN, mặc định `claude-relay`). Cùng quy ước với module chính (src/orchestrator/ai.py của repo cũ),
    chép lại ở đây để project này chạy độc lập. Trả {ANTHROPIC_BASE_URL, ANTHROPIC_AUTH_TOKEN} hoặc None."""
    import os
    import subprocess
    base = os.environ.get("ATO_RELAY_BASE_URL", "").strip().rstrip("/")
    if not base:
        return None
    token = os.environ.get("ATO_RELAY_TOKEN", "").strip()
    if not token:
        service = os.environ.get("ATO_RELAY_KEYCHAIN", "claude-relay")
        try:
            token = subprocess.run(["security", "find-generic-password", "-s", service, "-w"], capture_output=True,
                                   text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            token = ""
        if not token:
            raise RelayError(f"relay bật (ATO_RELAY_BASE_URL) nhưng không có token: đặt ATO_RELAY_TOKEN hoặc mục Keychain `{service}`")
    return {"ANTHROPIC_BASE_URL": base, "ANTHROPIC_AUTH_TOKEN": token}


def relay_check(r: dict, model: str) -> None:
    """GET /v1/models của relay (miễn phí): token sai thì báo ngay thay vì để Claude Code thử lại tới hết giờ; chặn model
    relay không phục vụ. Dùng curl (ssl của Python từ chối hostname có dấu `_`); token đi qua stdin, không hiện trên dòng lệnh."""
    import json
    import subprocess
    config = (f'url = "{r["ANTHROPIC_BASE_URL"]}/v1/models"\n'
              f'header = "Authorization: Bearer {r["ANTHROPIC_AUTH_TOKEN"]}"\nheader = "anthropic-version: 2023-06-01"\n')
    try:
        proc = subprocess.run(["curl", "-sS", "-m", "20", "-w", "\n%{http_code}", "-K", "-"], input=config,
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RelayError(f"relay: không gọi được: {exc}") from exc
    body, _, code = proc.stdout.rpartition("\n")
    if proc.returncode != 0 or not code.isdigit():
        raise RelayError(f"relay: không gọi được: {proc.stderr.strip()[:200]}")
    if code != "200":
        raise RelayError(f"relay từ chối (HTTP {code})")
    try:
        ids = [m.get("id") for m in json.loads(body).get("data", [])]
    except (ValueError, AttributeError):
        ids = []
    if ids and model not in ids:
        raise RelayError(f"relay không có model {model}; có: {', '.join(i for i in ids if i)}")


def relay(model: str) -> dict | None:
    r = relay_env()
    if r:
        relay_check(r, model)
    return r


def docker_auth(environ, model: str, relay_fn=relay) -> tuple[list[str], dict, list[str]]:
    """Trả (tham số `-e TÊN` cho docker run, biến thêm vào môi trường của tiến trình docker, giá trị bí mật cần xóa khỏi
    kết quả sau lượt). Chỉ truyền TÊN: docker tự lấy giá trị từ môi trường của chính nó, nên token không nằm trong
    docker-command.txt hay run.sh. Ưu tiên relay; không có relay thì dùng biến xác thực sẵn có trên host."""
    r = relay_fn(model)
    if r:
        return [x for k in RELAY_VARS for x in ("-e", k)], r, [r["ANTHROPIC_AUTH_TOKEN"]]
    have = [k for k in AUTH_VARS + RELAY_VARS if environ.get(k)]
    if not any(k in have for k in AUTH_VARS + ("ANTHROPIC_AUTH_TOKEN",)):
        raise SystemExit("agent claude-container cần relay (ATO_RELAY_BASE_URL và Keychain `claude-relay`), hoặc "
                         "ANTHROPIC_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, ANTHROPIC_AUTH_TOKEN trong môi trường của host")
    return [x for k in have for x in ("-e", k)], {}, [environ[k] for k in have if k != "ANTHROPIC_BASE_URL"]


def scrub(root, secrets) -> int:
    """Sau lượt chạy: thay mọi lần xuất hiện của token trong file kết quả bằng <redacted> (agent có Bash nên có thể lỡ
    in biến môi trường vào transcript). Trả số file đã sửa; không in giá trị."""
    from pathlib import Path
    secrets = [x for x in secrets if x and len(x) >= 8]
    n = 0
    if not secrets:
        return 0
    for f in Path(root).rglob("*"):
        if not f.is_file() or f.stat().st_size > 200_000_000:
            continue
        try:
            data = f.read_bytes()
        except OSError:
            continue
        new = data
        for x in secrets:
            new = new.replace(x.encode(), b"<redacted>")
        if new != data:
            f.write_bytes(new)
            n += 1
    return n
