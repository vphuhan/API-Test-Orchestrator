#!/usr/bin/env python3
"""Nạp lại output của một session đã chạy vào ledger mới rồi cho Verifier chạy lại trên service thật, 0 token.
Dùng khi sửa ingest hoặc Verifier mà không muốn chạy lại Tester (docs/features/F09-verifier.md).

    python3 eval/harness/reverify_session.py --case mealie-multi-eval --run-id w0-l2c --session s0002
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

import backend_docker  # noqa: E402
import env  # noqa: E402
from qadept.ledger import Ledger  # noqa: E402
from qadept.ledger.ingest import ingest_tester  # noqa: E402
from qadept.planning import plan_skeleton  # noqa: E402
from qadept.planning import spec as specmod  # noqa: E402
from qadept.verify.checks import QuoteIndex  # noqa: E402
from qadept.verify.verifier import Verifier  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--session", required=True)
    ap.add_argument("--ledger-suffix", default="", help="thư mục ledger riêng, để không ghi đè lần kiểm trước")
    a = ap.parse_args()
    c = env.load_case(a.case)
    run_dir = env.RESULTS / a.run_id / a.case
    cfg = json.loads((run_dir / "qadept.json").read_text())
    sdir = run_dir / "ws" / "sessions" / a.session
    task = json.loads((sdir / "task" / "task.json").read_text())
    started = not env.is_up(c)
    if started:
        env.cmd_up(c)
    try:
        led = Ledger(run_dir / f"ws-reverify-{a.session}{a.ledger_suffix}" / "ledger.db")
        led.append("campaign.created", "system", {"id": task["campaign"], "goal": f"reverify {a.run_id}/{a.session}"})
        plan_skeleton(led, cfg["department"], specmod.load(run_dir / cfg["spec"]), cfg.get("areas"))
        # unit không phải skeleton (của Analyst, F13): chép từ ledger gốc của lượt
        have = {r["id"] for r in led.query("SELECT id FROM units")}
        orig = Ledger(run_dir / "ws" / "ledger.db")
        for u in task["units"]:
            if u["id"] not in have:
                r = orig.one("SELECT * FROM units WHERE id = ?", (u["id"],))
                if r:
                    led.append("unit.created", "system", {k: (json.loads(r[k]) if k == "basis" and r[k] else r[k])
                                                          for k in ("id", "area", "subject_kind", "subject", "aspect",
                                                                    "expectation", "origin", "risk", "priority",
                                                                    "basis")})
        orig.close()
        led.append("task.created", "system", {"id": task["task_id"], "campaign": task["campaign"], "role": "tester",
                                              "units": [u["id"] for u in task["units"]]})
        for n in range(1, task["attempt"] + 1):
            led.append("task.leased", "system", {"id": task["task_id"], "lease_until": "2099-01-01T00:00:00+00:00"},
                       attempt=n)
        ing = ingest_tester(led, task, sdir / "out")
        print("ingest:", {k: ing.get(k) for k in ("ok", "units", "tests", "findings", "errors")}, flush=True)
        with backend_docker.DockerBackend(c, run_dir / f"tool-reverify-{a.session}", kit_dir=ROOT / "src" / "agent_kit",
                                          service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md",
                                          auth=False) as tool:
            sb = cfg["sandbox"]
            repo = Path(sb["repo_dir"]) if sb.get("repo_dir") else None
            src = QuoteIndex(run_dir / sb["input_dir"], sb.get("docs_dir") and Path(sb["docs_dir"]), repo,
                             run_dir / cfg["spec"])
            print("verify:", Verifier(led, tool, task["campaign"], sources=src, repo_dir=repo).verify_drafts(),
                  flush=True)
        for f in led.query("SELECT id, status, tests, note FROM findings ORDER BY id"):
            print(f["id"], f["status"], json.loads(f["tests"])[0], (f["note"] or "")[:200])
        led.close()
    finally:
        if started:
            env.cmd_down(c)


if __name__ == "__main__":
    main()
