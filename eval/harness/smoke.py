#!/usr/bin/env python3
"""Kiểm môi trường eval, không gọi model (0 token): dựng service, proxy, container agent rồi kiểm cô lập và kit.

    python3 eval/harness/smoke.py --case mealie-multi-eval [--keep-up]
"""
import argparse
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

import env  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--keep-up", action="store_true")
    a = ap.parse_args()
    c = env.load_case(a.case)
    import backend_docker
    started = not env.is_up(c)
    if started:
        env.cmd_up(c)
    run_dir = env.RESULTS / ("smoke-" + time.strftime("%H%M%S")) / a.case
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, ok))
        print(f"[{'OK ' if ok else 'LỖI'}] {name} {detail}", flush=True)

    try:
        with backend_docker.DockerBackend(c, run_dir, kit_dir=ROOT / "src" / "agent_kit", repo_dir=c["dir"] / "source",
                                          service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md", auth=False) as be:
            sh = be.sh
            hc = c["env"]["health"]
            hdr = " ".join(f"-H '{k}: {v}'" for k, v in (hc.get("headers") or {}).items())
            up = c["env"]["upstream"].rstrip("/")
            rc, o = sh(f"curl -s -m 10 -o /dev/null -w '%{{http_code}}' {hdr} http://bench-target:8000{hc['path']}")
            check("gọi service qua proxy", o.strip() == str(hc.get("expect", 200)), o.strip())
            rc, o = sh(f"curl -s -m 10 -o /dev/null -w '%{{http_code}}' {hdr} http://bench-target:8000{env.spec_url_path(c)}")
            check(f"proxy cho {env.spec_url_path(c)} đi qua", o.strip() == "200", o.strip())
            check("spec đã chụp vào input", (be.work / "input" / c["spec"]).exists())
            rc, o = sh(f"curl -s -m 5 -o /dev/null -w '%{{http_code}}' {hdr} {up}{hc['path']}; echo rc=$?")
            check("không gọi thẳng service", "200" not in o.split("rc=")[0], o.strip())
            rc, o = sh("curl -s -m 5 -o /dev/null -w '%{http_code}' http://db:5432; echo rc=$?")
            check("không thấy DB", "rc=0" not in o or o.startswith("000"), o.strip())
            rc, o = sh("ls /work/repo | head -3; test -w /work/repo && echo WRITABLE || echo ro")
            check("repo mount chỉ đọc", "ro" in o.split() and "WRITABLE" not in o, o.replace("\n", " "))
            rc, o = sh("ls / /work /work/input; ls /work/repo/../ 2>&1 | head")
            check("không có private, env, bản vá trong container",
                  not any(w in o for w in ("private", "overlay-fixed", "fixture", "fix-patches")), "")
            rc, o = sh("grep -rIl 'ml-' /work/repo --include=*.diff 2>/dev/null | head -1")
            check("source không chứa bản vá", o.strip() == "")
            rc, o = sh("kit doctor")
            check("kit doctor chạy", rc == 0, o.strip().splitlines()[-1][:80] if o.strip() else "")
            rc, o = sh("kit surface", timeout=300)
            check("kit surface chạy", rc == 0 and (be.out_dir / "surface.txt").exists() or rc == 0, f"rc={rc}")
            rc, o = sh("kit done")
            check("kit done chặn khi chưa làm gì", rc == 1 and "CHƯA XONG" in o)
            rc, o = sh("claude --version")
            check("claude có trong container", rc == 0, o.strip())
            n = sum(1 for _ in open(run_dir / "traffic.jsonl")) if (run_dir / "traffic.jsonl").exists() else 0
            print(f"traffic ghi được {n} dòng (request nội bộ của harness không tính)")
    finally:
        if started and not a.keep_up:
            env.cmd_down(c)
    bad = [n for n, ok in checks if not ok]
    print(f"\n{len(checks) - len(bad)}/{len(checks)} đạt" + (f"; lỗi: {bad}" if bad else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
