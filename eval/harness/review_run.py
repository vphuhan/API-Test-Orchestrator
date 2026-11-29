#!/usr/bin/env python3
"""Chạy riêng tầng Reviewer (F15) trên ledger của một lượt đã có, không chạy lại Tester (docs/features/F15-reviewer.md).

Chép ledger của lượt sang `ws-review-<nhãn>/`, mở lại campaign, cho Dispatcher (review=True, không Verifier) giao task
Reviewer cho mọi finding `verified`, nạp `review.json`, viết report. Lượt gốc không bị sửa.

    python3 eval/harness/review_run.py --case mealie-multi-eval --run-id w1-l2a --label fake --mode fake      # 0 token
    python3 eval/harness/review_run.py --case mealie-multi-eval --run-id w1-l2a --label sonnet --model claude-sonnet-5-5
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import claude_local  # noqa: E402
import env  # noqa: E402
from qadept.cli import load_config, sandbox_from  # noqa: E402
from qadept.dispatch import DispatchConfig, Dispatcher  # noqa: E402
from qadept.ledger import Ledger  # noqa: E402
from qadept.report import write_report  # noqa: E402
from qadept.sessions.runner import DockerSessionBackend  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--mode", default="claude", choices=["claude", "fake"])
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--usd", type=float, default=1.0)
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--passed-sample", type=float, default=0.0, help="tỷ lệ unit passed mỗi area cho Reviewer rà")
    a = ap.parse_args()
    c = env.load_case(a.case)
    run_dir = env.RESULTS / a.run_id / a.case
    cfg = load_config(run_dir / "qadept.json")
    src = Path(cfg["workspace"])
    ws = run_dir / f"ws-review-{a.label}"
    if ws.exists():
        raise SystemExit(f"{ws} đã có; chọn nhãn khác")
    ws.mkdir(parents=True)
    shutil.copy(src / "ledger.db", ws / "ledger.db")
    if a.mode == "claude":
        r = claude_local.relay(a.model)
        if not r:
            raise SystemExit("không có relay (ATO_RELAY_BASE_URL)")
        os.environ.update(r)
        cfg["auth"] = {"mode": "env", "vars": list(claude_local.RELAY_VARS)}
    else:
        cfg["auth"] = {"mode": "none"}
    cfg["sandbox"]["model"] = a.model
    started = not env.is_up(c)
    if started:
        env.cmd_up(c)
    led = Ledger(ws / "ledger.db")
    try:
        cid = led.one("SELECT id FROM campaigns ORDER BY started DESC LIMIT 1")["id"]
        led.append("campaign.resumed", "system", {"id": cid}, campaign=cid)
        sb = sandbox_from(cfg, mode=a.mode)
        mounts = tuple((str(h), t) for h, t in ((sb.input_dir, "/work/input"), (sb.repo_dir, "/work/repo"),
                                                (sb.docs_dir, "/work/docs")) if h)
        d = Dispatcher(led, DockerSessionBackend(sb),
                       DispatchConfig(campaign=cid, workspace=ws, model=a.model, poll_seconds=2, review=True,
                                      review_budget={"usd": a.usd, "minutes": a.minutes}, hard_usd=1000, mounts=mounts,
                                      review_passed_sample=a.passed_sample, review_reopen_weak=False))
        before = {r["id"] for r in led.query("SELECT id FROM sessions")}
        d.run()
        rep = write_report(led, cid, ws / "reports" / f"{cid}.md")
        rows = led.query("SELECT id, status, classification, confidence FROM findings ORDER BY id")
        for f in rows:
            print(f["id"], f["status"], f["classification"], f["confidence"])
        for r in led.query("SELECT ref, payload FROM events WHERE kind = 'unit.reviewed'"):
            p = json.loads(r["payload"])
            u = led.one("SELECT aspect, subject FROM units WHERE id = ?", (p["id"],))
            print("passed-sample", p["verdict"], u["aspect"], u["subject"], "|", p["reason"][:200])
        cost = sum(r["cost_usd"] or 0 for r in led.query("SELECT id, cost_usd FROM sessions") if r["id"] not in before)
        print(json.dumps({"report": str(rep), "reviewer_usd": round(cost, 4)}))
    finally:
        led.close()
        if started:
            env.cmd_down(c)


if __name__ == "__main__":
    main()
