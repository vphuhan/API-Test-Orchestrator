#!/usr/bin/env python3
"""L1 của W0 (docs/tech/06-testing.md, docs/features/F06, F09, F10), 0 token: không gọi model.

Phần A: một campaign trọn luồng trên case với fake tester trong container (Dispatcher, session runner, ingest,
        Verifier, Reporter).
Phần B: Verifier trên finding thật của lượt t3 (tests/fixtures/t3): chạy lại hai lần sau reset trên service thật.

    python3 eval/harness/w0_l1.py --case mealie-multi-eval [--areas organizer-tags,organizer-categories] [--keep-up]
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

import env  # noqa: E402
import backend_docker  # noqa: E402
from qadept.dispatch import DispatchConfig, Dispatcher  # noqa: E402
from qadept.ledger import Ledger  # noqa: E402
from qadept.ledger.ingest import ingest_tester  # noqa: E402
from qadept.planning import plan_skeleton  # noqa: E402
from qadept.report import write_report  # noqa: E402
from qadept.roles.tester import build_task, write_task_dir  # noqa: E402
from qadept.sessions.runner import DockerSessionBackend, SandboxConfig  # noqa: E402
from qadept.verify.verifier import Verifier  # noqa: E402


def part_a(c, run_dir, tool, areas):
    ws = run_dir / "ws"
    led = Ledger(ws / "ledger.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": f"W0 L1, fake tester, area {areas}"})
    spec = json.loads((tool.work / "input" / c["spec"]).read_text())
    plan = plan_skeleton(led, c["id"], spec, areas)
    sb = SandboxConfig(image=backend_docker.AGENT_IMAGE, network=c["edge_net"],
                       base_url=f"http://{env.TARGET_HOST}:8000", api_url=f"http://{env.TARGET_HOST}:8000{c.get('base_path', '')}",
                       spec_name=c["spec"], input_dir=tool.work / "input", kit_dir=ROOT / "src" / "agent_kit",
                       repo_dir=c["dir"] / "source", mode="fake")
    d = Dispatcher(led, DockerSessionBackend(sb),
                   DispatchConfig(campaign="c1", workspace=ws, task_units=8, task_budget={"usd": 0, "minutes": 5},
                                  poll_seconds=2),
                   verifier=Verifier(led, tool, "c1"))
    t0 = time.time()
    done = d.run(max_steps=600)
    rep = write_report(led, "c1", ws / "reports" / "c1.md")
    st = {r["status"]: r["n"] for r in led.query("SELECT status, COUNT(*) n FROM units GROUP BY status")}
    fs = {r["status"]: r["n"] for r in led.query("SELECT status, COUNT(*) n FROM findings GROUP BY status")}
    out = {"done": done, "campaign": led.one("SELECT status FROM campaigns")["status"], "plan": plan["new_units"],
           "units": st, "findings": fs, "sessions": len(led.query("SELECT id FROM sessions")),
           "wall_s": round(time.time() - t0), "report": str(rep)}
    led.close()
    return out


def part_b(c, run_dir, tool):
    """Finding thật của t3 nạp qua ingest, rồi Verifier chạy lại trên service thật."""
    ws = run_dir / "ws-b"
    led = Ledger(ws / "ledger.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "W0 L1, Verifier trên finding của t3"})
    led.append("area.created", "system", {"id": "t3", "name": "t3", "operations": []})
    fx = ROOT / "tests" / "fixtures" / "t3"
    mapping = {"F001": "limited_cannot_create_tag", "F002": "tag_dup_create_second", "F003": "tag_update_missing_404",
               "F004": "recipe_comments_missing_slug_404"}
    for fid in mapping:
        led.append("unit.created", "system", {"id": f"u{fid}", "area": "t3", "subject_kind": "finding", "subject": fid,
                                              "aspect": "K7", "origin": "rule"})
    led.append("task.created", "system", {"id": "t1", "campaign": "c1", "role": "tester",
                                          "units": [f"u{f}" for f in mapping]})
    led.append("task.leased", "system", {"id": "t1", "lease_until": "2099-01-01T00:00:00+00:00"}, attempt=1)
    sd = ws / "sessions" / "s1"
    write_task_dir(sd / "task", build_task(led, "t1"))
    shutil.copytree(fx / "tests", sd / "out" / "tests")
    shutil.copy(fx / "findings.jsonl", sd / "out" / "findings.jsonl")
    res = {"task_id": "t1", "attempt": 1, "units": [
        {"id": f"u{f}", "status": "defect", "tests": [t], "findings": [f]} for f, t in mapping.items()]}
    (sd / "out" / "task-result.json").write_text(json.dumps(res))
    ing = ingest_tester(led, build_task(led, "t1"), sd / "out")
    ver = Verifier(led, tool, "c1").verify_drafts()
    rows = led.query("SELECT id, status, note FROM findings ORDER BY id")
    led.close()
    return {"ingest": {k: ing.get(k) for k in ("ok", "findings", "tests")}, "verify": ver, "findings": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--areas", default="organizer-tags,organizer-categories")
    ap.add_argument("--keep-up", action="store_true")
    a = ap.parse_args()
    c = env.load_case(a.case)
    started = not env.is_up(c)
    if started:
        env.cmd_up(c)
    run_dir = env.RESULTS / ("w0-l1-" + time.strftime("%H%M%S")) / a.case
    result = {}
    try:
        with backend_docker.DockerBackend(c, run_dir / "tool", kit_dir=ROOT / "src" / "agent_kit",
                                          repo_dir=c["dir"] / "source",
                                          service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md",
                                          auth=False) as tool:
            print("reset:", tool.reset(warm=True), flush=True)
            result["a"] = part_a(c, run_dir, tool, a.areas.split(","))
            print("A:", json.dumps(result["a"], ensure_ascii=False), flush=True)
            result["b"] = part_b(c, run_dir, tool)
            print("B:", json.dumps(result["b"], ensure_ascii=False), flush=True)
    finally:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print("kết quả:", run_dir / "result.json")
        if started and not a.keep_up:
            env.cmd_down(c)


if __name__ == "__main__":
    main()
