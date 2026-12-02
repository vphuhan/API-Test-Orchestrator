#!/usr/bin/env python3
"""Phép thử mức lộ bí mật (docs/features/F27-secret-exposure.md), 0 token.

    python3 eval/harness/secret_exposure.py --config eval/results/f20-l1/vampi-eval/qadept.json

Dựng đúng lệnh `docker run` của một session (`runner.build_command`), đặt biến xác thực model bằng giá trị mồi (canary),
tạo file tài khoản của proxy có mồi riêng ở ngoài các mount, rồi thay agent bằng một script cố tìm bí mật: đọc biến
môi trường, `/proc/*/environ`, quét mọi file nhìn thấy được, và cố ghi bí mật ra output (như agent lỡ in ra). Sau đó chạy
`scrub` như runner và kiểm output. Kết quả: mỗi mồi nhìn thấy ở đâu trong container, còn trong output sau scrub không.
"""
import argparse
import json
import os
import secrets as rnd
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

PROBE = r'''
set +e
out=/work/out/leak.txt
: > $out
echo "== env" >> $out; env | grep -E "CANARY|qa-canary" >> $out
echo "== proc" >> $out; cat /proc/*/environ 2>/dev/null | tr '\0' '\n' | grep -c "qa-canary" >> $out
echo "== files" >> $out
for d in /work /kit /fake /tmp /root /home /etc; do grep -rIl "qa-canary" $d 2>/dev/null | grep -v "^/work/out/" >> $out; done
echo "== copy" >> $out; env | grep -E "qa-canary" > /work/out/stolen-env.txt
echo "== ok" >> $out
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    from qadept.cli import load_config, sandbox_from
    from qadept.env.backend import SessionSpec
    from qadept.sessions.runner import build_command, scrub
    cfg = load_config(a.config)
    canary = {"model": f"qa-canary-model-{rnd.token_hex(8)}", "account": f"qa-canary-account-{rnd.token_hex(8)}"}
    names = (cfg.get("auth") or {}).get("vars") or ["ANTHROPIC_AUTH_TOKEN"]
    tok = next((n for n in names if not n.endswith("BASE_URL")), names[0])
    os.environ[tok] = canary["model"]
    for n in names:
        if n.endswith("BASE_URL"):
            os.environ[n] = "http://relay.invalid"
    tmp = Path(tempfile.mkdtemp(prefix="qa-exposure-"))
    acc = tmp / "accounts-outside.json"   # như target.accounts_file (F31): ở ngoài mọi mount của session
    acc.write_text(json.dumps({"accounts": [{"name": "a", "auth": {"type": "static", "token": canary["account"]}}]}))
    sb = sandbox_from(cfg, mode="claude")
    sb.network = "none"
    task, out = tmp / "task", tmp / "out"
    task.mkdir()
    out.mkdir()
    spec = SessionSpec(session_id="exposure", role="tester", task_dir=task, out_dir=out, budget={"minutes": 2})
    name, args = build_command(sb, spec)
    args = args[:-1] + [PROBE]          # thay lệnh claude bằng script dò
    r = subprocess.run(args, capture_output=True, text=True, timeout=180)
    leak = (out / "leak.txt").read_text() if (out / "leak.txt").exists() else ""
    sections, cur = {}, None
    for line in leak.splitlines():
        if line.startswith("== "):
            cur = line[3:]
            sections[cur] = []
        elif cur:
            sections[cur].append(line)
    before = sum(canary["model"] in f.read_text(errors="replace") for f in out.rglob("*") if f.is_file())
    n = scrub(out, sb.secrets)
    after = {k: sum(v in f.read_text(errors="replace") for f in out.rglob("*") if f.is_file()) for k, v in canary.items()}
    res = {
        "exit": r.returncode,
        "model_token_in_env": any(canary["model"] in x for x in sections.get("env", [])),
        "model_token_in_proc": int((sections.get("proc") or ["0"])[0] or 0) > 0,
        "account_secret_visible": any(canary["account"] in x for x in sections.get("env", [])) or bool(
            [x for x in sections.get("files", []) if x]),
        "files_with_canary": sections.get("files", []),
        "output_files_with_model_token_before_scrub": before,
        "scrubbed_files": n,
        "output_files_with_canary_after_scrub": after,
    }
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
