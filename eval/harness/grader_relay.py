#!/usr/bin/env python3
"""Chạy grader session qua relay, không dùng gói Claude của anh (quyết định 02/12/2026).

    python3 eval/harness/grader_relay.py start --name vikunja-planted --task path/to/task.md [--model claude-opus-5-5]
    python3 eval/harness/grader_relay.py send  --name vikunja-planted --task path/to/next.md     # giao thêm việc, giữ context
    python3 eval/harness/grader_relay.py status --name vikunja-planted

Grader là Claude Code headless (`claude -p`) trên máy, nhận ANTHROPIC_BASE_URL và ANTHROPIC_AUTH_TOKEN từ relay
(`claude_local.relay_env`, như các lượt agent). Mọi biến `CLAUDE*`, `ANTHROPIC*` (kể cả biến của app desktop) bị gỡ
khỏi môi trường, và grader
chạy với thư mục cấu hình riêng (`CLAUDE_CONFIG_DIR`, trống, không có đăng nhập của anh): token relay là cách xác thực
duy nhất, relay lỗi thì báo lỗi chứ không tự dùng gói của anh.
`--fallback-account`: relay lỗi (từ chối, hết hạn mức) thì chạy lại bằng tài khoản đăng nhập của Claude Code.

Chống overfit: log đầy đủ (có nội dung `eval/private`) nằm ở `eval/private/grader-runs/<name>/`. Session phát triển
chỉ đọc `status` (số turn, chi phí, thời gian, xong hay chưa) và bản tóm tắt chỉ có số đếm mà grader ghi ở
`eval/results/grader/<name>.md`.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import claude_local  # noqa: E402

RUNS = ROOT / "eval" / "private" / "grader-runs"
OUTBOX = ROOT / "eval" / "results" / "grader"
RELAY_CONFIG = RUNS / "_claude-config"  # cấu hình Claude Code riêng của grader chạy qua relay
OTHER_AUTH = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL")
RELAY_ERRORS = ("authentication", "401", "403", "429", "rate limit", "overloaded", "credit", "quota", "relay")

ALLOWED = [
    "Read", "Glob", "Grep", "Edit", "Write", "TodoWrite", "WebFetch", "WebSearch",
    "Bash(docker:*)", "Bash(python3:*)", "Bash(go:*)", "Bash(git clone:*)", "Bash(git -C:*)", "Bash(git diff:*)",
    "Bash(git apply:*)", "Bash(git log:*)", "Bash(git show:*)", "Bash(curl:*)", "Bash(ls:*)", "Bash(mkdir:*)",
    "Bash(cp:*)", "Bash(mv:*)", "Bash(cat:*)", "Bash(sed:*)", "Bash(grep:*)", "Bash(find:*)", "Bash(tar:*)",
    "Bash(unzip:*)", "Bash(patch:*)", "Bash(diff:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(sleep:*)",
    "Bash(sort:*)", "Bash(jq:*)", "Bash(bash eval/*)", "Bash(sh eval/*)", "Bash(chmod:*)", "Bash(echo:*)",
    "Bash(test:*)", "Bash(cd:*)",
]
DISALLOWED = ["Bash(git push:*)", "Bash(git commit:*)", "Bash(git checkout:*)", "Bash(git reset:*)",
              "Bash(rm -rf /*)", "Bash(security:*)"]

RULES = """Bạn là grader session của dự án mode2-explore (chấm và dựng case eval), không phải session phát triển agent.
- Được đọc và ghi `eval/private/`, `eval/cases/`, `eval/bench/`. Không sửa `src/`, `tests/`, `docs/`, `notes/`.
- Không commit, không đổi branch, không push. Không xóa container hay dữ liệu không do bạn tạo.
- Session phát triển không được biết chi tiết lỗi. Mọi thứ ghi ngoài `eval/private/` chỉ chứa số đếm và lớp chung:
  không tên lỗi, path, tên trường, giá trị, mô tả hành vi lỗi.
- Khi xong một việc (hoặc dừng giữa chừng), ghi tóm tắt chỉ có số đếm, trạng thái và việc còn lại vào `{outbox}`
  (ghi đè), tiếng Việt, giọng trang trọng, không dùng em dash.
- Chi tiết kèm bằng chứng ghi trong `eval/private/<case>/`.
"""


def _dir(name):
    d = RUNS / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _state(name):
    f = _dir(name) / "state.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _save(name, st):
    (_dir(name) / "state.json").write_text(json.dumps(st, ensure_ascii=False, indent=1))


def _env(use_relay, model):
    # Bỏ mọi biến CLAUDE*, ANTHROPIC*: khi chạy từ app desktop, các biến `CLAUDE_CODE_*` của app làm CLI con xác thực
    # bằng tài khoản của anh thay cho token relay (đã gặp 02/12: relay báo "Credit balance is too low").
    env = {k: v for k, v in os.environ.items()
           if k not in OTHER_AUTH and not k.startswith("CLAUDE") and not k.startswith("ANTHROPIC")}
    secrets = []
    if use_relay:
        r = claude_local.relay(model)  # kiểm token và model (miễn phí)
        if not r:
            raise claude_local.RelayError("relay chưa bật (ATO_RELAY_BASE_URL)")
        env.update(r)
        RELAY_CONFIG.mkdir(parents=True, exist_ok=True)
        env["CLAUDE_CONFIG_DIR"] = str(RELAY_CONFIG)  # không có đăng nhập của anh: chỉ xác thực được bằng relay
        secrets.append(r["ANTHROPIC_AUTH_TOKEN"])
    return env, secrets


def _cmd(prompt, model, outbox, resume=None):
    c = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--model", model,
         "--permission-mode", "acceptEdits", "--setting-sources", "project,local", "--strict-mcp-config",
         "--append-system-prompt", RULES.format(outbox=outbox),
         "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]
    if resume:
        c += ["--resume", resume]
    return c


def _run(name, prompt, model, use_relay, resume=None):
    """Chạy một lượt grader tới khi xong. Trả (session_id, result event hoặc None, lỗi relay?)."""
    d = _dir(name)
    outbox = OUTBOX / f"{name}.md"
    OUTBOX.mkdir(parents=True, exist_ok=True)
    env, secrets = _env(use_relay, model)
    log = d / "events.jsonl"
    sid, result, relay_bad = resume, None, False
    with log.open("a") as fh:
        fh.write(json.dumps({"launcher": "start", "at": dt.datetime.now().isoformat(timespec="seconds"),
                             "relay": use_relay, "model": model, "resume": resume}) + "\n")
        p = subprocess.Popen(_cmd(prompt, model, outbox.relative_to(ROOT), resume), cwd=ROOT, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            for s in secrets:
                line = line.replace(s, "[relay-token]")
            fh.write(line)
            fh.flush()
            try:
                ev = json.loads(line)
            except ValueError:
                if use_relay and any(k in line.lower() for k in RELAY_ERRORS):
                    relay_bad = True
                continue
            if ev.get("type") == "system" and ev.get("subtype") == "init":
                sid = ev.get("session_id") or sid
                st = _state(name)
                st.update(session_id=sid, running=True, relay=use_relay, model=model, pid=p.pid,
                          started=st.get("started") or time.time())
                _save(name, st)
            if ev.get("type") == "result":
                result = ev
                if use_relay and ev.get("is_error") and any(k in json.dumps(ev).lower() for k in RELAY_ERRORS):
                    relay_bad = True
        p.wait()
    st = _state(name)
    turns = (result or {}).get("num_turns") or 0
    st.update(running=False, last_exit=p.returncode, cost_usd=round(st.get("cost_usd", 0) + ((result or {}).get(
        "total_cost_usd") or 0), 3), turns=st.get("turns", 0) + turns, ended=time.time(),
        last_error=bool((result or {}).get("is_error")) or p.returncode != 0)
    _save(name, st)
    return sid, result, relay_bad


def cmd_run(a, resume=None):
    prompt = Path(a.task).read_text()
    try:
        sid, result, relay_bad = _run(a.name, prompt, a.model, True, resume)
    except claude_local.RelayError as e:
        sid, result, relay_bad = resume, None, True
        print(f"relay: {e}", flush=True)
    if relay_bad and a.fallback_account:
        print("relay lỗi: chạy tiếp bằng tài khoản đăng nhập của Claude Code (--fallback-account)", flush=True)
        # tài khoản đăng nhập lưu session ở thư mục cấu hình khác: không resume được, bắt đầu lại và đọc tiến độ
        cont = ("Lượt trước bị ngắt vì lỗi relay. Đọc lại tiến độ trong eval/private và làm tiếp việc dở.\n\n" + prompt
                if sid else prompt)
        sid, result, _ = _run(a.name, cont, a.model, False, None)
    elif relay_bad:
        print("relay lỗi; dừng. Chạy lại `send` khi relay sẵn sàng, hoặc thêm --fallback-account", flush=True)
    cmd_status(a)


def cmd_status(a):
    st = _state(a.name)
    outbox = OUTBOX / f"{a.name}.md"
    mins = round(((st.get("ended") if not st.get("running") else time.time()) - st["started"]) / 60) \
        if st.get("started") else None
    print(json.dumps({"name": a.name, "running": st.get("running"), "relay": st.get("relay"),
                      "turns": st.get("turns"), "cost_usd": st.get("cost_usd"), "minutes": mins,
                      "last_error": st.get("last_error"), "summary": str(outbox.relative_to(ROOT))
                      if outbox.exists() else None}, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("start", "send", "status"):
        s = sub.add_parser(n)
        s.add_argument("--name", required=True)
        if n != "status":
            s.add_argument("--task", required=True, help="file nhiệm vụ (markdown)")
            s.add_argument("--model", default="claude-opus-5-5")
            s.add_argument("--fallback-account", action="store_true",
                           help="relay lỗi thì chạy tiếp bằng tài khoản đăng nhập của Claude Code")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        return cmd_status(a)
    st = _state(a.name)
    if st.get("running"):
        raise SystemExit(f"grader {a.name} đang chạy (pid {st.get('pid')})")
    if a.cmd == "send" and not st.get("session_id"):
        raise SystemExit(f"grader {a.name} chưa có session; dùng start")
    return cmd_run(a, st.get("session_id") if a.cmd == "send" else None)


if __name__ == "__main__":
    main()
