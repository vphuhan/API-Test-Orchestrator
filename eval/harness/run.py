#!/usr/bin/env python3
"""Chạy một lượt Mode 2 trên một case.

    python3 eval/harness/run.py --case mealie-multi-eval --run-id r1 [--no-source] [--no-kit] [--minutes 60]
                                [--model M] [--review-model M] [--max-usd 15] [--keep-up] [--dry-run]

Điều kiện đo (docs/DESIGN.md mục 3): mặc định = có source, có kit (C). `--no-kit` = không kit (B, hoặc A nếu thêm
`--no-source`): chỉ một phiên agent, không quét sẵn, cổng, quét sau, review. `--no-source` = không mount repo.
Kết quả ở eval/results/<run-id>/<case>/. `--dry-run` in kế hoạch, không chạm Docker.
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

import env  # noqa: E402
from pipeline import Config, Pipeline  # noqa: E402

INPUT_NOTE = ("Service details and accounts are in /work/input/service.md; the API spec the service serves is saved at "
              "/work/input/{spec} if it could be fetched (you may also fetch it yourself).")


def kickoff(kit, source, spec):
    if kit:
        text = (ROOT / "src" / "pipeline" / "prompts" / "kickoff.md").read_text()
        if not source:
            text = text.replace("The repository is at /work/repo. ", "There is no repository to read; work from the service and its API spec. ")
        return text
    parts = ["You are an API test engineer. Find bugs in the running service by calling its API.",
             INPUT_NOTE.format(spec=spec)]
    if source:
        parts.append("The project's repository is at /work/repo (read-only; you cannot run it).")
    parts.append("Write your findings to /work/out/report.md: each with the request that reproduces it, what you expected "
                 "and why, and what happened. Reply `DONE` when finished.")
    return "\n\n".join(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case", required=True)
    ap.add_argument("--run-id", default=dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--no-source", action="store_true")
    ap.add_argument("--no-kit", action="store_true")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--agent-minutes", type=float)
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--review-model", default="")
    ap.add_argument("--max-usd", type=float, default=15.0)
    ap.add_argument("--keep-up", action="store_true", help="giữ service chạy sau lượt")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    c = env.load_case(a.case)
    kit, source = not a.no_kit, not a.no_source
    repo = c["dir"] / "source"
    if source and not repo.exists():
        raise SystemExit(f"thiếu {repo}: chạy tools/fetch_source.sh")
    cfg = Config(total_minutes=a.minutes, agent_minutes=a.agent_minutes or max(5.0, a.minutes - 20), agent_model=a.model,
                 review_model=a.review_model, kit=kit, kickoff=kickoff(kit, source, c["spec"]))
    run_dir = env.RESULTS / a.run_id / a.case
    cond = ("C" if source and kit else "B" if source else "A") if not (kit and not source) else "C-nosource"
    plan = {"case": a.case, "run_dir": str(run_dir), "condition": cond, "source": source, "kit": kit,
            "minutes": a.minutes, "model": a.model, "max_usd": a.max_usd}
    print(json.dumps(plan, ensure_ascii=False, indent=1))
    if a.dry_run:
        print("--- kickoff ---\n" + cfg.kickoff)
        return
    import backend_docker
    if run_dir.exists():
        raise SystemExit(f"{run_dir} đã có; đổi --run-id")
    started_here = not env.is_up(c)
    if started_here:
        env.cmd_up(c)
    else:
        env.cmd_reset(c)
    t0 = time.time()
    with backend_docker.DockerBackend(c, run_dir, kit_dir=ROOT / "src" / "agent_kit" if kit else None,
                                      repo_dir=repo if source else None, model=a.model, max_usd=a.max_usd,
                                      service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md") as be:
        res = Pipeline(cfg, be).run()
    (run_dir / "meta.json").write_text(json.dumps({**plan, "result": res, "wall_s": round(time.time() - t0, 1)}, indent=1))
    print(json.dumps(res))
    if started_here and not a.keep_up:
        env.cmd_down(c)


if __name__ == "__main__":
    main()
