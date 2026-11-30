#!/usr/bin/env python3
"""F47 phần E (grader session, 01/12): kiểm `repro.spec` của card lỗi upstream chưa ai tìm ra. 0 token.

Mỗi spec (scenario theo định dạng kit) chạy 2 lần (reset nóng trước mỗi lần) trên hai stack riêng của grader:
- `grader-ctl`: image gốc của case (v3.0.0), cổng 19051. Spec phải FAIL cả hai lần.
- `grader-up`: image v3.31.0, cổng 19052; DB fixture được Mealie nâng schema lúc khởi động rồi chép làm template
  (như `upstream_check.freeze_template`). Spec phải PASS cả hai lần.
Dùng lại `upstream_check.variant`, `freeze_template`, `env`, `backend_docker`, `Verifier._run` của harness; không đụng
stack `m2-mealie-multi-eval`.

    python3 eval/private/mealie-multi-eval/tools/upstream_repro_check.py up            # dựng hai stack, giữ lại
    python3 eval/private/mealie-multi-eval/tools/upstream_repro_check.py run [--only id,...] [--times 2]
    python3 eval/private/mealie-multi-eval/tools/upstream_repro_check.py down
    python3 eval/private/mealie-multi-eval/tools/upstream_repro_check.py write        # ghi upstream-cards.json

Đầu vào: catalog/upstream-candidates.json (mảng card, mỗi card có `repro.spec`). Kết quả: catalog/upstream-check.json.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HARNESS = ROOT / "eval" / "harness"
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(ROOT / "src"))

import backend_docker  # noqa: E402
import env  # noqa: E402
import upstream_check as uc  # noqa: E402
from qadept.verify.verifier import Verifier  # noqa: E402

# Proxy chỉ ghi log trong eval/results; thư mục làm việc của grader nằm ở scratchpad nên không bật log traffic.
env.proxy_admin_logfile = lambda c, rel: None

CASE = "mealie-multi-eval"
CAT = ROOT / "eval" / "private" / CASE / "catalog"
WORK = Path("/private/tmp/claude-501/-path-to-mode2-explore/"
            "b8ed8cc5-4910-4363-8e8d-2fff5ede528c/scratchpad/upstream-check")
PHASES = {"ctl": ("ghcr.io/mealie-recipes/mealie:v3.0.0", "grader-ctl", 19051, False),
          "up": ("ghcr.io/mealie-recipes/mealie:v3.31.0", "grader-up", 19052, True)}


def stack(c, key):
    image, suffix, port, upgrade = PHASES[key]
    return uc.variant(c, image, suffix, port), upgrade


def cmd_up(c, keys):
    for k in keys:
        v, upgrade = stack(c, k)
        env.cmd_down(v)
        env.cmd_up(v)
        if upgrade:
            uc.freeze_template(v)
        env.log(f"{v['id']}: sẵn sàng ở cổng {v['proxy_port']}")


def cmd_down(c, keys):
    for k in keys:
        v, _ = stack(c, k)
        env.cmd_down(v)


def run_specs(c, key, items, times):
    v, _ = stack(c, key)
    res = {}
    with backend_docker.DockerBackend(v, WORK / f"tool-{key}", kit_dir=ROOT / "src" / "agent_kit",
                                      service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md",
                                      auth=False) as tool:
        ver = Verifier(None, tool, None)
        for it in items:
            runs = []
            for _ in range(times):
                ok = tool.reset(warm=True)
                r, rec = ver._run("gr-" + it["id"].lower(), it["repro"]["spec"], "scenario")
                runs.append({"result": r, "reset": ok, "reason": (rec or {}).get("reason"),
                             "steps": [{k: s.get(k) for k in ("step", "method", "path", "status", "ok")}
                                       | {"body": str(s.get("body") or "")[:300]}
                                       for s in (rec or {}).get("steps", [])]})
            res[it["id"]] = runs
            print(f"{key} {it['id']}: {[x['result'] for x in runs]} {runs[0]['reason'] or ''}"[:300], flush=True)
    return res


def verdict(ctl, up, times):
    rc = [x["result"] for x in ctl or []]
    ru = [x["result"] for x in up or []]
    if rc == ["FAIL"] * times and ru == ["PASS"] * times:
        return "pass"
    if "BLOCKED" in rc + ru or "ERROR" in rc + ru:
        return "blocked"
    if rc != ["FAIL"] * times:
        return "no_fail_on_old"
    return "no_pass_on_new"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["up", "down", "run", "write"])
    ap.add_argument("--only", default="")
    ap.add_argument("--times", type=int, default=2)
    ap.add_argument("--stack", default="ctl,up")
    a = ap.parse_args()
    c = env.load_case(CASE)
    keys = [k for k in a.stack.split(",") if k]
    if a.cmd == "up":
        return cmd_up(c, keys)
    if a.cmd == "down":
        return cmd_down(c, keys)
    cands = json.loads((CAT / "upstream-candidates.json").read_text())
    out_f = CAT / "upstream-check.json"
    prev = json.loads(out_f.read_text()) if out_f.exists() else {}
    if a.cmd == "run":
        only = {x for x in a.only.split(",") if x}
        items = [x for x in cands if not only or x["id"] in only]
        WORK.mkdir(parents=True, exist_ok=True)
        got = {k: run_specs(c, k, items, a.times) for k in keys}
        for it in items:
            p = prev.get(it["id"], {})
            for k in keys:
                p[k] = got[k][it["id"]]
            p["verdict"] = verdict(p.get("ctl"), p.get("up"), a.times)
            prev[it["id"]] = p
        out_f.write_text(json.dumps(prev, ensure_ascii=False, indent=1) + "\n")
        for it in items:
            print(it["id"], prev[it["id"]]["verdict"])
        return
    # write: chỉ card qua kiểm, bỏ card trùng (operation, aspect) với pool
    pool = json.loads((CAT / "pool-cards.json").read_text())
    taken = {(o, p["aspect"]) for p in pool for o in p["operations"]}
    keep, dropped = [], {}
    for x in cands:
        v = (prev.get(x["id"]) or {}).get("verdict", "not_run")
        if v == "pass" and x.get("manual_reject"):
            v = "manual_reject"
        if v != "pass":
            dropped[x["id"]] = v
            continue
        if any((o, x["aspect"]) in taken for o in x["operations"]):
            dropped[x["id"]] = "dup_pool"
            continue
        keep.append(x)
    (CAT / "upstream-cards.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1) + "\n")
    from collections import Counter
    print(f"upstream-cards: {len(keep)}; loại: {dict(Counter(dropped.values()))}")


if __name__ == "__main__":
    main()
