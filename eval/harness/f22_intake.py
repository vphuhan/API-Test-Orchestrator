#!/usr/bin/env python3
"""Thử intake (F22) trên một lượt đã có area map, qua relay: mỗi yêu cầu một session, ghi brief vào ledger riêng.

    python3 eval/harness/f22_intake.py --from-run f35-l2 --case mealie-multi-eval --run-id f22-intake "yêu cầu 1" ...
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "src")]

import claude_local  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-run", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("requests", nargs="+")
    a = ap.parse_args()
    src = ROOT / "eval" / "results" / a.from_run / a.case
    dst = ROOT / "eval" / "results" / a.run_id / a.case
    dst.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((src / "qadept.json").read_text())
    for d in ("input",):
        if not (dst / d).exists():
            shutil.copytree(src / d, dst / d)
    if not (dst / "ws" / "area-maps").exists():
        shutil.copytree(src / "ws" / "area-maps", dst / "ws" / "area-maps")
    model = (cfg.get("role_models") or {}).get("analyst") or cfg["sandbox"]["model"]
    r = claude_local.relay(model)
    if not r:
        raise SystemExit("không có relay")
    os.environ.update(r)
    cfg["auth"] = {"mode": "env", "vars": list(claude_local.RELAY_VARS)}
    (dst / "qadept.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
    from qadept.cli import main as qmain
    rc = 0
    for req in a.requests:
        print(f"=== {req}", flush=True)
        rc |= qmain(["intake", "--config", str(dst / "qadept.json"), req])
    return rc


if __name__ == "__main__":
    sys.exit(main())
