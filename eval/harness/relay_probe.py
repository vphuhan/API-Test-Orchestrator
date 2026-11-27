"""Thử cổng trung gian trước khi đo (25/11): cổng nhận tên model nào, và có nhận `--effort` không.

    ATO_RELAY_BASE_URL=https://relay.example.invalid python3 harness/relay_probe.py [--model claude-opus-5-5]

1. GET /v1/models (miễn phí): token còn hiệu lực không, model có trong danh sách không, in danh sách id.
2. Hai lời gọi rất nhỏ bằng Claude Code (`Reply with exactly: OK`, không tool, trần 0,05 USD mỗi lời): một lời không có
   `--effort`, một lời có `--effort high`. In mã thoát và câu trả lời, không in biến môi trường.
Token đọc như src/orchestrator/ai.py (ATO_RELAY_TOKEN hoặc Keychain `claude-relay`); config Claude để ở thư mục tạm,
không đụng ~/.claude.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claude_local  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="high")
    a = ap.parse_args()
    if not os.environ.get("ATO_RELAY_BASE_URL"):
        raise SystemExit("đặt ATO_RELAY_BASE_URL trước (như trong ~/.zshrc)")
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
    from orchestrator import ai
    r = ai.relay_env()
    try:
        ai.relay_check(r, "__none__")
    except ai.AIError as e:  # model giả để relay_check in danh sách model thật
        print("1. /v1/models:", str(e).replace("relay không có model __none__; ", ""))
    claude_local.relay(a.model)  # dừng ở đây nếu model không có
    print(f"   {a.model}: có trong danh sách")
    with tempfile.TemporaryDirectory() as cfg:
        env = {**os.environ, "ANTHROPIC_BASE_URL": r["ANTHROPIC_BASE_URL"], "ANTHROPIC_AUTH_TOKEN": r["ANTHROPIC_AUTH_TOKEN"],
               "CLAUDE_CONFIG_DIR": cfg}
        for label, extra in (("không --effort", []), (f"--effort {a.effort}", ["--effort", a.effort])):
            cmd = ["claude", "-p", "--output-format", "json", "--model", a.model, "--tools", "", "--max-budget-usd", "0.05",
                   *extra]
            p = subprocess.run(cmd, input="Reply with exactly: OK", capture_output=True, text=True, env=env, timeout=180)
            try:
                res = json.loads(p.stdout).get("result", "")
            except ValueError:
                res = (p.stdout or p.stderr)[-300:]
            print(f"2. {label}: mã thoát {p.returncode}, trả lời: {str(res)[:120]!r}")


if __name__ == "__main__":
    main()
