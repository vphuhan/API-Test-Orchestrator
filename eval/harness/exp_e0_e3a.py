#!/usr/bin/env python3
"""Thí nghiệm E0 và E3a (docs/arch/11-experiments.md), 0 token: không gọi model.

E0: chạy `kit st-scan` hai lần từ trạng thái reset, lần đầu như cũ, lần sau loại các path sao lưu, khôi phục, nhập;
    đếm request chậm (> 20 giây), 502 và lời gọi restore trong traffic của từng lần.
E3a: phát lại các GET đã trả 200 ở một lượt trước (mặc định t3) với 1, 2, 4, 8 luồng từ trong container agent;
     đo p50, p95 và tỷ lệ lỗi.

    python3 eval/harness/exp_e0_e3a.py --case mealie-multi-eval [--from-run t3] [--keep-up]
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

import env  # noqa: E402

EXCLUDE = r"/backups|/restore|/import|/migrations"
SLOW_MS = 20000
SKIP_REPLAY = ("/backups", "/media", "/restore", "/import", "/export", "/download")

LOAD = r'''
import json, sys, time, threading, urllib.request
targets = json.load(open("/work/out/e3a-targets.json"))
acc = {a["name"]: a for a in json.load(open("/work/input/accounts.json"))}
hdr = acc.get("admin", next(iter(acc.values())))["headers"]
res = {}
for n in (1, 2, 4, 8):
    lat, err, lock = [], [0], threading.Lock()
    work = list(targets) * 2
    def worker(items):
        for t in items:
            t0 = time.time()
            try:
                req = urllib.request.Request("http://bench-target:8000" + t, headers=hdr)
                with urllib.request.urlopen(req, timeout=30) as r:
                    r.read()
                    ok = r.status < 500
            except urllib.error.HTTPError as e:
                ok = e.code < 500
            except Exception:
                ok = False
            with lock:
                lat.append((time.time() - t0) * 1000)
                if not ok:
                    err[0] += 1
    parts = [work[i::n] for i in range(n)]
    th = [threading.Thread(target=worker, args=(p,)) for p in parts]
    t0 = time.time()
    [t.start() for t in th]
    [t.join() for t in th]
    wall = time.time() - t0
    lat.sort()
    q = lambda p: round(lat[min(len(lat) - 1, int(p * len(lat)))], 1)
    res[n] = {"requests": len(lat), "errors": err[0], "p50_ms": q(0.5), "p95_ms": q(0.95), "rps": round(len(lat) / wall, 1)}
    print(n, res[n], flush=True)
json.dump(res, open("/work/out/e3a.json", "w"), indent=1)
'''


def rows(run_dir, start=0):
    f = run_dir / "traffic.jsonl"
    out = []
    if f.exists():
        for i, line in enumerate(f.read_text(errors="replace").splitlines()):
            if i < start or not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if str(r.get("internal")) not in ("True", "true"):
                out.append(r)
    return out


def n_lines(run_dir):
    f = run_dir / "traffic.jsonl"
    return sum(1 for _ in f.open()) if f.exists() else 0


def summarize(rs):
    el = lambda r: float(r.get("elapsed_ms") or 0)
    return {"requests": len(rs),
            "slow_over_20s": sum(1 for r in rs if el(r) > SLOW_MS),
            "status_502": sum(1 for r in rs if str(r.get("status")) == "502"),
            "status_5xx": sum(1 for r in rs if str(r.get("status", "")).startswith("5")),
            "restore_calls": sum(1 for r in rs if "/restore" in r.get("target", "")),
            "max_elapsed_s": round(max([el(r) for r in rs] or [0]) / 1000, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--from-run", default="t3", help="lượt cũ lấy GET để phát lại (eval/results/<id>)")
    ap.add_argument("--keep-up", action="store_true")
    a = ap.parse_args()
    c = env.load_case(a.case)
    import backend_docker
    started = not env.is_up(c)
    if started:
        env.cmd_up(c)
    run_dir = env.RESULTS / ("e0-e3a-" + time.strftime("%H%M%S")) / a.case
    result = {"case": a.case}
    try:
        with backend_docker.DockerBackend(c, run_dir, kit_dir=ROOT / "src" / "agent_kit", repo_dir=c["dir"] / "source",
                                          service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md",
                                          auth=False) as be:
            rc, _ = be.sh("kit surface", timeout=600)
            print(f"kit surface rc={rc}", flush=True)
            for name, extra in (("e0-base", ""), ("e0-excl", f"--exclude '{EXCLUDE}'")):
                print(f"reset: {be.reset(warm=True)}", flush=True)
                n0, t0 = n_lines(run_dir), time.time()
                rc, out = be.sh(f"kit st-scan --minutes 3 --name {name} {extra}", timeout=1200)
                s = summarize(rows(run_dir, n0))
                rc2, o2 = be.sh("curl -s -m 60 -o /dev/null -w '%{http_code} %{time_total}' http://bench-target:8000/api/app/about")
                s.update({"rc": rc, "wall_s": round(time.time() - t0), "health_after": o2.strip()})
                result[name] = s
                print(name, s, flush=True)
            # E3a
            print(f"reset: {be.reset(warm=True)}", flush=True)
            src = env.RESULTS / a.from_run / a.case
            gets = sorted({r["target"] for r in rows(src) if r.get("method") == "GET" and str(r.get("status")) == "200"
                           and not any(k in r["target"] for k in SKIP_REPLAY)})[:150]
            (be.out_dir / "e3a-targets.json").write_text(json.dumps(gets))
            (be.out_dir / "e3a_load.py").write_text(LOAD)
            rc, out = be.sh("python3 /work/out/e3a_load.py", timeout=1800)
            print(out[-1500:], flush=True)
            try:
                result["e3a"] = json.loads((be.out_dir / "e3a.json").read_text())
            except (OSError, ValueError):
                result["e3a"] = {"error": out[-500:]}
            result["e3a_targets"] = len(gets)
    finally:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print(f"kết quả: {run_dir / 'result.json'}")
        if started and not a.keep_up:
            env.cmd_down(c)


if __name__ == "__main__":
    main()
