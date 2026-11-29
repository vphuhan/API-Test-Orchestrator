#!/usr/bin/env python3
"""Chạy `qadept` với xác thực model qua relay của anh (eval/harness/claude_local.py), cho cấu hình target bất kỳ.

    python3 eval/harness/run_target.py <lệnh qadept> --config <qadept.json> [--new "mục tiêu"]

Ví dụ: python3 eval/harness/run_target.py run --config eval/results/f30-l2-superset/qadept.json --new "..."
Người nhận bàn giao không cần file này: đặt biến ANTHROPIC_BASE_URL, ANTHROPIC_AUTH_TOKEN (hoặc ANTHROPIC_API_KEY,
CLAUDE_CODE_OAUTH_TOKEN) rồi gọi `python3 -m qadept` trực tiếp (docs/RUNBOOK.md).
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE.parents[1] / "src" / "pipeline"))

import claude_local  # noqa: E402


def main():
    args = sys.argv[1:]
    cfg = json.loads(Path(args[args.index("--config") + 1]).read_text())
    model = (cfg.get("sandbox") or {}).get("model", "claude-sonnet-5-5")
    r = claude_local.relay(model)
    if not r:
        raise SystemExit("relay không sẵn sàng (ATO_RELAY_BASE_URL, Keychain `claude-relay`)")
    for m in (cfg.get("role_models") or {}).values():
        claude_local.relay_check(r, m)
    os.environ.update(r)
    from qadept.cli import main as qmain
    return qmain(args)


if __name__ == "__main__":
    sys.exit(main())
