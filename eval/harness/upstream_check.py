#!/usr/bin/env python3
"""Chạy test của finding trên Mealie bản mới hơn để có bằng chứng lỗi thật ngoài bộ lỗi cài sẵn (0 token).

    python3 eval/harness/upstream_check.py --case mealie-multi-eval --image ghcr.io/mealie-recipes/mealie:v3.31.0 \
        --label v3.31.0 --run w1-l2c-rework --run w1-l2e

Mỗi finding có test trong ledger được chạy (reset trước mỗi lần) trên hai stack dựng lần lượt:
- `control`: image gốc của case, một lần. Test phải FAIL như lúc Verifier chạy, nếu không thì finding bị loại khỏi đo.
- `upstream`: image `--image`, hai lần. DB fixture của bản gốc được Mealie nâng schema lúc khởi động; bản đã nâng
  được chép làm template để reset nóng.

Xếp loại: `fixed_upstream` (control FAIL, upstream PASS cả hai lần: hành vi đã được sửa ở bản sau, bằng chứng lỗi thật),
`still_fails` (FAIL cả hai bản: lỗi chưa sửa, finding sai, hoặc API đổi), `drift` (upstream PASS nhưng có bước trả 404/405
mà control trả 2xx: route hoặc API đổi, không kết luận), `no_repro` (control không FAIL), `unstable`, `error`.
Kết quả ở `eval/results/upstream-<nhãn>/<lượt>.json`, thêm thư mục ID thực thi nếu case có `grade_as` khác ID.
Cờ khớp lỗi cài sẵn lấy từ `blind-summary.json` của lượt.
"""
import argparse
import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import backend_docker  # noqa: E402
import env  # noqa: E402
from qadept.verify.verifier import Verifier, kit_name  # noqa: E402


def load_findings(run_dir):
    c = sqlite3.connect(run_dir / "ws" / "ledger.db")
    c.row_factory = sqlite3.Row
    tests = {r["name"]: r for r in c.execute("SELECT name, kind, spec FROM tests WHERE spec IS NOT NULL")}
    out = []
    for f in c.execute("SELECT id, status, tests FROM findings ORDER BY id"):
        t = next((tests[n] for n in json.loads(f["tests"] or "[]") if n in tests), None)
        if t:
            spec = json.loads(t["spec"])
            kind = "scenario" if isinstance(spec.get("steps"), list) else (t["kind"] or "test")
            out.append({"id": f["id"], "status": f["status"], "test": t["name"], "spec": spec, "kind": kind})
    return out


def steps(rec):
    if not isinstance(rec, dict):
        return []
    if isinstance(rec.get("steps"), list):
        return [s.get("status") for s in rec["steps"] if isinstance(s, dict)]
    r = rec.get("response")
    return [r.get("status")] if isinstance(r, dict) else []


def variant(c, image, suffix, port):
    """Case khai `upstream_check: {compose, image_var, freeze}` trong case.yaml; không khai thì như Mealie."""
    uc = c.get("upstream_check") or {}
    compose_file = uc.get("compose", "env/compose.upstream.yml")
    v = dict(c)
    v["env"] = {**c["env"], "compose": compose_file}
    v["id"] = f"{c['id']}-{suffix}"
    v["project"], v["edge_net"], v["proxy_name"] = f"m2-{v['id']}", f"m2-{v['id']}-edge", f"m2-{v['id']}-proxy"
    v["proxy_port"] = port
    os.environ[uc.get("image_var", "MEALIE_IMAGE")] = image
    os.environ["BENCH_COMPOSE"] = str(c["dir"] / compose_file)
    return v


def freeze_template(v):
    """Chép DB đã nâng schema làm template, để reset nóng không trả về schema cũ. Case khai
    `upstream_check.freeze_script` thì chạy script đó (DB không phải của Mealie)."""
    script = (v.get("upstream_check") or {}).get("freeze_script")
    if script:
        v["env"] = {**v["env"], "freeze": script}
        env.run_hook(v, "freeze")
        env.wait_healthy(v)
        return
    env.compose(v, "stop", "sut", capture=True)
    env.compose(v, "exec", "-T", "db", "psql", "-U", "mealie", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-qc",
                "DROP DATABASE IF EXISTS mealie_fixture WITH (FORCE);", "-c",
                "CREATE DATABASE mealie_fixture TEMPLATE mealie OWNER mealie;", capture=True)
    env.compose(v, "start", "sut", capture=True)
    env.wait_healthy(v)


def run_phase(c, image, suffix, port, items, times, out_dir, upgrade):
    v = variant(c, image, suffix, port)
    env.cmd_down(v)
    env.cmd_up(v)
    res = {}
    try:
        if upgrade and (c.get("upstream_check") or {}).get("freeze", True):
            freeze_template(v)
        with backend_docker.DockerBackend(v, out_dir / f"tool-{suffix}", kit_dir=ROOT / "src" / "agent_kit",
                                          service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md",
                                          auth=False) as tool:
            ver = Verifier(None, tool, None)
            for i, it in enumerate(items, 1):
                runs = []
                for _ in range(times):
                    ok = tool.reset(warm=True)
                    r, rec = ver._run(kit_name(it["key"]), it["spec"], it["kind"])
                    runs.append({"result": r, "steps": steps(rec), "reset": ok})
                res[it["key"]] = runs
                if i % 10 == 0:
                    env.log(f"{suffix}: {i}/{len(items)}")
    finally:
        env.cmd_down(v)
    return res


def classify(ctrl, up):
    if not ctrl or ctrl[0]["result"] != "FAIL":
        return "no_repro"
    rs = {r["result"] for r in up}
    if rs == {"PASS"}:
        cs = ctrl[0]["steps"]
        for r in up:
            for a, b in zip(cs, r["steps"]):
                if isinstance(a, int) and isinstance(b, int) and 200 <= a < 300 and b in (404, 405):
                    return "drift"
        return "fixed_upstream"
    if rs == {"FAIL"}:
        return "still_fails"
    if "ERROR" in rs:
        return "error"
    return "unstable"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--run", action="append", required=True)
    ap.add_argument("--control-image", default="ghcr.io/mealie-recipes/mealie:v3.0.0")
    ap.add_argument("--port-offset", type=int, help="cộng vào cổng 19031, 19032 (mặc định theo case, hoặc 0)")
    a = ap.parse_args()
    c = env.load_case(a.case)
    offset = a.port_offset if a.port_offset is not None else c.get("grading_port_offset", 0)
    out_dir = env.evidence_dir(env.RESULTS, f"upstream-{a.label}", a.case)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = []
    for run in a.run:
        for f in load_findings(env.RESULTS / run / a.case):
            items.append({**f, "run": run, "key": f"{run}.{f['id']}"})
    env.log(f"{len(items)} finding có test")
    up = run_phase(c, a.image, "upstream", 19032 + offset, items, 2, out_dir, upgrade=True)  # trước: bản mới hỏng thì dừng sớm
    ctrl = run_phase(c, a.control_image, "control", 19031 + offset, items, 1, out_dir, upgrade=False)
    table = {}
    for run in a.run:
        blind = env.RESULTS / run / a.case / "blind-summary.json"
        planted = {p["id"]: p["matched"] for p in json.loads(blind.read_text())["per_finding"]} if blind.exists() else {}
        rows = []
        for it in (x for x in items if x["run"] == run):
            k = it["key"]
            rows.append({"id": it["id"], "status": it["status"], "test": it["test"], "planted": planted.get(it["id"]),
                         "class": classify(ctrl.get(k), up.get(k)), "control": ctrl.get(k), "upstream": up.get(k)})
        (out_dir / f"{run}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
        t = {}
        for r in rows:
            t.setdefault(r["status"], Counter())[r["class"]] += 1
        table[run] = {s: dict(v) for s, v in t.items()}
        table[run]["planted_matched"] = dict(Counter(r["class"] for r in rows if r["planted"]))
    (out_dir / "summary.json").write_text(json.dumps({"image": a.image, "control": a.control_image, "table": table},
                                                     ensure_ascii=False, indent=1))
    print(json.dumps(table, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
