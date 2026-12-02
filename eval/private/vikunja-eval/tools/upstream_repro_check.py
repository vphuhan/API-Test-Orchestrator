#!/usr/bin/env python3
"""F47 (grader session, 01/12): kiểm `repro.spec` của card lỗi upstream cho vikunja-eval. 0 token.

Mỗi spec (scenario theo định dạng kit) chạy 2 lần (reset trước mỗi lần) trên hai stack riêng của grader:
- `grader-vikunja-ctl`: bản lỗi vikunja/api:0.22.1, cổng 19051. Spec phải FAIL cả hai lần.
- `grader-vikunja-up`: bản vá vikunja/vikunja:0.24.6, cổng 19052. Fixture nạp qua API của chính bản vá (init.sh),
  sau đó `freeze_script` chép DB làm template. Spec phải PASS cả hai lần. Stack này dùng `compose.grader-up.yml`
  (compose của case thêm tmpfs cho /app/vikunja/files: image 0.24.6 chạy uid 1000, không có volume thì export và
  attachment trả 500).
Dùng lại `env`, `backend_docker`, `Verifier._run` của harness; tên project, mạng, proxy bắt đầu bằng `grader-`, không đụng
stack `m2-vikunja-eval`. init.sh ghi đè `env/.fixture-out.json` của case: công cụ giữ bản cũ và trả lại sau khi dựng.

    python3 eval/private/vikunja-eval/tools/upstream_repro_check.py up [--stack ctl,up]
    python3 eval/private/vikunja-eval/tools/upstream_repro_check.py run [--only UP-01,...] [--times 2]
    python3 eval/private/vikunja-eval/tools/upstream_repro_check.py down
    python3 eval/private/vikunja-eval/tools/upstream_repro_check.py write     # ghi upstream-cards.json

Đầu vào: catalog/upstream-candidates.json. Kết quả: catalog/upstream-check.json.
"""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HARNESS = ROOT / "eval" / "harness"
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(ROOT / "src"))

import backend_docker  # noqa: E402
import env  # noqa: E402
from qadept.verify.verifier import Verifier  # noqa: E402

# Proxy chỉ ghi log trong eval/results; grader không bật log traffic.
env.proxy_admin_logfile = lambda c, rel: None

CASE = "vikunja-eval"
CAT = ROOT / "eval" / "private" / CASE / "catalog"
WORK = Path(os.environ.get("GRADER_WORK", "/private/tmp/claude-501/-path-to-mode2-explore/"
                                          "51622b11-abb0-4830-ba5f-d07726d02c6f/scratchpad/upstream-check"))
PHASES = {"ctl": ("vikunja/api:0.22.1", 19051, False),
          "up": ("vikunja/vikunja:0.24.6", 19052, True)}


def stack(c, key):
    image, port, upgrade = PHASES[key]
    uc = c.get("upstream_check") or {}
    compose_file = uc.get("compose", "env/compose.yml")
    if key == "up":  # bản vá cần thư mục files ghi được (export, attachment): compose riêng của grader
        compose_file = str(Path(__file__).resolve().parent / "compose.grader-up.yml")
    v = dict(c)
    v["env"] = {**c["env"], "compose": compose_file}
    v["id"] = f"grader-vikunja-{key}"
    v["project"], v["edge_net"], v["proxy_name"] = v["id"], f"{v['id']}-edge", f"{v['id']}-proxy"
    v["proxy_port"] = port
    os.environ[uc.get("image_var", "VIKUNJA_IMAGE")] = image
    os.environ["BENCH_COMPOSE"] = str(c["dir"] / compose_file)
    return v, upgrade


def cmd_up(c, keys):
    fx = c["dir"] / "env" / ".fixture-out.json"
    saved = fx.read_bytes() if fx.exists() else None
    try:
        for k in keys:
            v, upgrade = stack(c, k)
            env.cmd_down(v)
            env.cmd_up(v)
            if upgrade:
                v["env"] = {**v["env"], "freeze": c["upstream_check"]["freeze_script"]}
                env.run_hook(v, "freeze")
                env.wait_healthy(v)
            env.log(f"{v['id']}: sẵn sàng ở cổng {v['proxy_port']}")
    finally:
        if saved is not None:
            fx.write_bytes(saved)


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
        items = [x for x in cands if (not only or x["id"] in only) and x.get("repro")]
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
    keep, dropped = [], {}
    for x in cands:
        v = "skipped" if x.get("skip_reason") else (prev.get(x["id"]) or {}).get("verdict", "not_run")
        if v == "pass" and x.get("manual_reject"):
            v = "manual_reject"
        if v != "pass":
            dropped[x["id"]] = v
            continue
        keep.append({k: val for k, val in x.items() if k not in ("manual_reject", "skip_reason")})
    (CAT / "upstream-cards.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1) + "\n")
    print(f"upstream-cards: {len(keep)}; loại: {dict(Counter(dropped.values()))}")
    print("theo area:", dict(Counter(x["area"] for x in keep)))


if __name__ == "__main__":
    main()
