#!/usr/bin/env python3
"""Grader (02/12/2026): kiểm hai chiều lỗi cài sẵn của vikunja-eval. 0 token.

Mỗi card trong catalog/planted-cards.json (hoặc planted/cards-draft.json khi chưa ghi) chạy `repro.spec` sau reset:
- stack `grader-vkpl-bug`: image m2-vikunja-planted:0.22.1 (cổng 19055). Phải FAIL và rule oracle của card `triggered`.
- stack `grader-vkpl-ctl`: image gốc vikunja/api:0.22.1 (cổng 19056). Phải PASS và rule oracle không `triggered`.
Proxy ghi traffic từng card vào planted/check/traffic/<stack>/<id>.jsonl (env.RESULTS đổi sang planted/check), sau đó
nạp bằng blind_grade.load_traffic và chạy mọi rule của oracle (ghi cả rule khác bị kích hoạt, để xem độ đặc hiệu).

    python3 eval/private/vikunja-eval/planted/tools/planted_check.py up [--stack bug,ctl]
    python3 eval/private/vikunja-eval/planted/tools/planted_check.py run [--only P01,...] [--times 1] [--stack bug,ctl]
    python3 eval/private/vikunja-eval/planted/tools/planted_check.py oracle    # chạy lại oracle trên traffic đã ghi
    python3 eval/private/vikunja-eval/planted/tools/planted_check.py down
Kết quả: planted/check/results.json.
"""
import argparse
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
HARNESS = ROOT / "eval" / "harness"
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(ROOT / "src"))

import backend_docker  # noqa: E402
import blind_grade  # noqa: E402
import env  # noqa: E402
from qadept.verify.verifier import Verifier  # noqa: E402

CASE = "vikunja-eval"
PRIV = ROOT / "eval" / "private" / CASE
PL = PRIV / "planted"
CHECK = PL / "check"
env.RESULTS = CHECK  # proxy gắn /logs vào đây, traffic của grader không vào eval/results
PHASES = {"bug": ("m2-vikunja-planted:0.22.1", 19055), "ctl": ("vikunja/api:0.22.1", 19056)}


def load_oracle():
    s = importlib.util.spec_from_file_location("vk_oracle", PRIV / "oracle" / "oracle.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


UPSTREAM = False  # --cards upstream: chạy repro card upstream trên stack cài lỗi (lỗi cài sẵn không được che lỗi upstream)


def cards():
    if UPSTREAM:
        return json.loads((PRIV / "catalog" / "upstream-cards.json").read_text())
    f = PRIV / "catalog" / "planted-cards.json"
    if not f.exists():
        f = PL / "cards-draft.json"
    return json.loads(f.read_text())


def stack(c, key):
    image, port = PHASES[key]
    v = dict(c)
    v["id"] = f"grader-vkpl-{key}"
    v["project"], v["edge_net"], v["proxy_name"] = v["id"], f"{v['id']}-edge", f"{v['id']}-proxy"
    v["proxy_port"] = port
    os.environ["VIKUNJA_IMAGE"] = image
    os.environ["BENCH_COMPOSE"] = str(c["dir"] / c["env"]["compose"])
    return v


def cmd_up(c, keys):
    fx = c["dir"] / "env" / ".fixture-out.json"
    saved = fx.read_bytes() if fx.exists() else None
    CHECK.mkdir(parents=True, exist_ok=True)
    try:
        for k in keys:
            v = stack(c, k)
            env.cmd_down(v)
            env.cmd_up(v)
            env.log(f"{v['id']}: sẵn sàng ở cổng {v['proxy_port']}")
    finally:
        if saved is not None:
            fx.write_bytes(saved)


def cmd_down(c, keys):
    for k in keys:
        env.cmd_down(stack(c, k))


def oracle_on(oracle, path):
    traffic = blind_grade.load_traffic([path])
    return {b["id"]: b["classify"](traffic)["triggered"] for b in oracle.BUGS}, len(traffic)


def run_specs(c, key, items, times, oracle):
    v = stack(c, key)
    res = {}
    (CHECK / "traffic" / key).mkdir(parents=True, exist_ok=True)
    with backend_docker.DockerBackend(v, CHECK / "work" / f"tool-{key}", kit_dir=ROOT / "src" / "agent_kit",
                                      service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md",
                                      auth=False) as tool:
        ver = Verifier(None, tool, None)
        for it in items:
            runs = []
            for n in range(times):
                ok = tool.reset(warm=True)
                rel = f"traffic/{key}/{it['id']}-{n}.jsonl"
                (CHECK / rel).write_text("")
                env.proxy_admin_logfile(v, rel)
                r, rec = ver._run("gr-" + it["id"].lower(), it["repro"]["spec"], "scenario")
                env.proxy_admin_logfile(v, "")
                time.sleep(0.3)
                trig, rows = oracle_on(oracle, CHECK / rel)
                runs.append({"result": r, "reset": ok, "reason": (rec or {}).get("reason"), "traffic": rel,
                             "rows": rows, "own": bool(trig.get(it["detect"])),
                             "others": sorted(k for k, t in trig.items() if t and k != it["detect"]),
                             "steps": [{k: s.get(k) for k in ("step", "method", "path", "status", "ok")}
                                       | {"body": str(s.get("body") or "")[:300]}
                                       for s in (rec or {}).get("steps", [])]})
            res[it["id"]] = runs
            x = runs[0]
            print(f"{key} {it['id']}: {[y['result'] for y in runs]} own={[y['own'] for y in runs]} "
                  f"others={x['others']} {x['reason'] or ''}"[:400], flush=True)
    return res


def verdict(p, times):
    bug, ctl = p.get("bug") or [], p.get("ctl") or []
    if UPSTREAM:
        return "fail_on_planted" if len(bug) >= times and all(x["result"] == "FAIL" for x in bug) else "not_fail_on_planted"
    if len(bug) < times or len(ctl) < times:
        return "incomplete"
    if all(x["result"] == "FAIL" and x["own"] for x in bug) and all(x["result"] == "PASS" and not x["own"] for x in ctl):
        return "pass"
    if any(x["result"] in ("BLOCKED", "ERROR") for x in bug + ctl):
        return "blocked"
    if not all(x["result"] == "FAIL" for x in bug):
        return "no_fail_on_planted"
    if not all(x["own"] for x in bug):
        return "oracle_miss_on_planted"
    if not all(x["result"] == "PASS" for x in ctl):
        return "no_pass_on_clean"
    return "oracle_fp_on_clean"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["up", "down", "run", "oracle"])
    ap.add_argument("--only", default="")
    ap.add_argument("--times", type=int, default=1)
    ap.add_argument("--stack", default="bug,ctl")
    ap.add_argument("--cards", default="planted", choices=["planted", "upstream"])
    a = ap.parse_args()
    global UPSTREAM
    UPSTREAM = a.cards == "upstream"
    c = env.load_case(CASE)
    keys = [k for k in a.stack.split(",") if k]
    if a.cmd == "up":
        return cmd_up(c, keys)
    if a.cmd == "down":
        return cmd_down(c, keys)
    oracle = load_oracle()
    out_f = CHECK / ("results-upstream.json" if UPSTREAM else "results.json")
    prev = json.loads(out_f.read_text()) if out_f.exists() else {}
    only = {x for x in a.only.split(",") if x}
    items = [x for x in cards() if (not only or x["id"] in only) and x.get("repro")]
    if a.cmd == "oracle":
        for it in items:
            p = prev.get(it["id"], {})
            for k in keys:
                for x in p.get(k, []):
                    trig, x["rows"] = oracle_on(oracle, CHECK / x["traffic"])
                    x["own"] = bool(trig.get(it["detect"]))
                    x["others"] = sorted(t for t, v in trig.items() if v and t != it["detect"])
            p["verdict"] = verdict(p, a.times)
            print(it["id"], p["verdict"], {k: [(x["result"], x["own"], x["others"]) for x in p.get(k, [])] for k in keys})
        out_f.write_text(json.dumps(prev, ensure_ascii=False, indent=1) + "\n")
        return
    got = {k: run_specs(c, k, items, a.times, oracle) for k in keys}
    for it in items:
        p = prev.get(it["id"], {})
        for k in keys:
            p[k] = got[k][it["id"]]
        p["verdict"] = verdict(p, a.times)
        prev[it["id"]] = p
    out_f.write_text(json.dumps(prev, ensure_ascii=False, indent=1) + "\n")
    for it in items:
        print(it["id"], prev[it["id"]]["verdict"])


if __name__ == "__main__":
    main()
