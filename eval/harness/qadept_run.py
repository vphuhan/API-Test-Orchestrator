#!/usr/bin/env python3
"""Chạy qadept trên một case eval (docs/features/F11-qadept-run.md). Phần riêng của eval nằm ở đây, qadept không biết eval.

Chuẩn bị: dựng stack nếu chưa có, chép service.md (đã thay tên proxy), accounts.json, spec chụp qua proxy vào input/,
bật ghi traffic của proxy vào thư mục lượt, lấy biến relay (mode claude), viết qadept.json, rồi gọi `qadept run`.

    python3 eval/harness/qadept_run.py --case mealie-multi-eval --run-id w0-l2 --areas organizer-tags --new "mục tiêu"
    python3 eval/harness/qadept_run.py --case mealie-multi-eval --run-id w0-l2            # chạy tiếp
    python3 eval/harness/qadept_run.py ... --mode fake [--fake-delay 3]                    # fake tester, 0 token
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "pipeline"))

import backend_docker  # noqa: E402
import claude_local  # noqa: E402
import env  # noqa: E402
from qadept.planning.relations import DEFAULT_MAX_PER_AREA  # noqa: E402


def prepare_input(c, d):
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(c["dir"] / c.get("agent_input", "agent_input") / "service.md", d / "service.md")
    env.neutralize_input(d, c)
    (d / "accounts.json").write_text(json.dumps(c.get("accounts", []), ensure_ascii=False, indent=2))
    url = f"http://127.0.0.1:{c['proxy_port']}{env.spec_url_path(c)}"
    h = {"X-Bench-Internal": "1", **((c.get("accounts") or [{}])[0].get("headers") or {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
            (d / c["spec"]).write_bytes(r.read())
    except OSError:
        local = c["dir"] / c.get("agent_input", "agent_input") / c["spec"]
        if not local.exists():
            raise
        shutil.copy(local, d / c["spec"])  # service không phục vụ spec ở path đó: dùng bản chụp của case


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--areas", default="organizer-tags")
    ap.add_argument("--new", help="mục tiêu của campaign mới; bỏ trống để chạy tiếp")
    ap.add_argument("--request", help="F45: yêu cầu cho run mới của campaign đã có (intake ra run brief, tự duyệt)")
    ap.add_argument("--mode", default="claude", choices=["claude", "fake"])
    ap.add_argument("--auth", default="relay", choices=["relay", "subscription"],
                    help="subscription: token của gói cá nhân, lấy từ CLAUDE_CODE_OAUTH_TOKEN hoặc Keychain "
                         "`claude-subscription-token` (tạo bằng `claude setup-token`)")
    ap.add_argument("--fake-delay", type=float, default=0)
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--review-model", help="model của Reviewer (F15); mặc định dùng --model")
    ap.add_argument("--no-review", action="store_true")
    ap.add_argument("--rework", action="store_true", help="finding bị trả về: unit về Tester một lần")
    ap.add_argument("--review-usd", type=float, default=1.0)
    ap.add_argument("--analyst", action=argparse.BooleanOptionalAction, default=True, help="F13: Analyst lập area map trước Tester")
    ap.add_argument("--analyst-model", help="model của Analyst; mặc định dùng --model")
    ap.add_argument("--analyst-usd", type=float, default=2.0)
    ap.add_argument("--analyst-followup", action=argparse.BooleanOptionalAction, default=True, help="F40: Analyst vòng hai sau khi Tester xong area")
    ap.add_argument("--clarify", action="store_true", help="F46: Tester hỏi, Analyst trả lời câu hỏi về expectation mơ hồ")
    ap.add_argument("--manager", action="store_true", help="F22: Manager LLM ở mốc 50%%, 75%% ngân sách")
    ap.add_argument("--cross-area", action="store_true", help="F29: Analyst xuyên area khi mọi area đã có area map")
    ap.add_argument("--health-url", help="F20: URL kiểm sức khỏe (gọi từ máy chạy qadept); bật circuit breaker")
    ap.add_argument("--fake-ask", action="store_true", help="F46, mode fake: Tester giả hỏi cho unit K3")
    ap.add_argument("--aspects", default="K2,K3,K4,K5,K6", help="aspect sinh skeleton unit (F12), ví dụ K2,K3,K4,K5,K6")
    ap.add_argument("--sequence-units", action=argparse.BooleanOptionalAction, default=True, help="F55: Analyst viết unit K5 dạng chuỗi trạng thái, Tester nạp skill state_transition")
    ap.add_argument("--boundary-units", action=argparse.BooleanOptionalAction, default=True, help="F53: sinh unit giá trị biên theo schema (aspect K2)")
    ap.add_argument("--boundary-max-per-area", type=int, default=8, help="F53: trần số unit giá trị biên mỗi area")
    ap.add_argument("--relation-units", action="store_true", help="F52: sinh unit quan hệ cho aspect K4 và K6 đang bật")
    ap.add_argument("--relation-max-per-area", type=int, default=DEFAULT_MAX_PER_AREA,
                    help="F52: trần số unit quan hệ mỗi area (mặc định %(default)s)")
    ap.add_argument("--sizing", action="store_true", help="gộp hoặc tách area cho vừa 5 đến 15 operation (F12)")
    ap.add_argument("--task-usd", type=float, default=3.0)
    ap.add_argument("--task-minutes", type=float, default=20)
    ap.add_argument("--hard-usd", type=float, default=5.0)
    ap.add_argument("--soft-usd", type=float, help="F22: soft cap; chạm thì báo người, chỉ làm tiếp unit rủi ro cao")
    ap.add_argument("--keep-up", action="store_true")
    ap.add_argument("--scanner", action=argparse.BooleanOptionalAction, default=True, help="F17: Scanner quét các area trước Tester")
    ap.add_argument("--standards", action="store_true", help="F43: bật standard invariant trong prompt và kit")
    ap.add_argument("--parallel", type=int, default=1, help="F21: số session chạy cùng lúc")
    ap.add_argument("--scan-minutes", type=float, default=2, help="F17: phút quét mỗi area")
    ap.add_argument("--scan-stateful-minutes", type=float, default=2, help="F42: phút pha stateful mỗi area, 0 là tắt")
    ap.add_argument("--scan-no-real-ids", action="store_true", help="F42: không điền id thật lấy từ GET")
    ap.add_argument("--scan-foreground", action="store_true", help="F50: quét xong mới giao task (hành vi cũ)")
    ap.add_argument("--traffic-review", action="store_true", help="F18: rà traffic cuối campaign (mặc định bật, giữ cho tương thích)")
    ap.add_argument("--no-traffic-review", action="store_true", help="F18: tắt rà traffic")
    a = ap.parse_args()
    if a.relation_max_per_area <= 0:
        ap.error("--relation-max-per-area phải là số nguyên dương")
    c = env.load_case(a.case)
    _lock = env.case_lock(c, a.run_id)  # F44: giữ tới khi tiến trình kết thúc
    started = not env.is_up(c)
    if started:
        env.cmd_up(c)
    run_dir = env.RESULTS / a.run_id / a.case
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        prepare_input(c, run_dir / "input")
        env.ensure_target_alias(c)
        env.proxy_admin_logfile(c, os.path.relpath(run_dir / "traffic.jsonl", env.RESULTS))
        auth = {"mode": "none"}
        if a.mode == "claude" and a.auth == "subscription":
            if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
                tok = subprocess.run(["security", "find-generic-password", "-s", "claude-subscription-token", "-w"],
                                     capture_output=True, text=True).stdout.strip()
                if not tok:
                    raise SystemExit("thiếu token subscription: chạy `claude setup-token` rồi lưu vào Keychain "
                                     "`claude-subscription-token`, hoặc đặt CLAUDE_CODE_OAUTH_TOKEN")
                os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = tok
            for k in claude_local.RELAY_VARS:  # không để biến relay lẫn vào container
                os.environ.pop(k, None)
            auth = {"mode": "env", "vars": ["CLAUDE_CODE_OAUTH_TOKEN"]}
        elif a.mode == "claude":
            r = claude_local.relay(a.model)
            for m in (a.review_model, a.analyst_model):
                if r and m:
                    claude_local.relay_check(r, m)
            if r:
                os.environ.update(r)
                auth = {"mode": "env", "vars": list(claude_local.RELAY_VARS)}
            else:
                auth = {"mode": "env", "vars": list(claude_local.AUTH_VARS)}
        cfg = {
            "department": c["id"], "workspace": "ws", "spec": f"input/{c['spec']}", "areas": a.areas.split(","),
            "aspects": a.aspects.split(","), "area_sizing": a.sizing,
            "relation_units": {"enabled": a.relation_units, "max_per_area": a.relation_max_per_area},
            "boundary_units": {"enabled": a.boundary_units, "max_per_area": a.boundary_max_per_area},
            "sequence_units": {"enabled": a.sequence_units},
            "sandbox": {"image": backend_docker.AGENT_IMAGE, "network": c["edge_net"],
                        "base_url": f"http://{env.TARGET_HOST}:8000",
                        "api_url": f"http://{env.TARGET_HOST}:8000{c.get('base_path', '')}", "spec_name": c["spec"],
                        "input_dir": "input", "kit_dir": str(ROOT / "src" / "agent_kit"),
                        "repo_dir": str(c["dir"] / "source"), "mode": a.mode, "model": a.model, "effort": "high",
                        "extra_env": {**({"QA_FAKE_DELAY": str(a.fake_delay)} if a.fake_delay else {}),
                                      **({"QA_FAKE_ASK": "1"} if a.fake_ask else {})}},
            "auth": auth, "review": not a.no_review,
            "role_models": {k: v for k, v in (("reviewer", a.review_model), ("analyst", a.analyst_model)) if v},
            "analyst": a.analyst, "analyst_followup": a.analyst_followup, "cross_area": a.cross_area, "manager": a.manager, "standards": a.standards,
            "run_brief_auto_approve": bool(a.request), "reopen_returned": a.rework, "clarify": a.clarify, **({"health": {"url": a.health_url, "interval_seconds": 5, "retry_seconds": 10}} if a.health_url else {}),
            "environment": {"reset_cmd": f"{sys.executable} {HERE / 'reset_case.py'} --case {a.case}"},
            "budget": {"task": {"usd": a.task_usd, "minutes": a.task_minutes}, "hard_usd": a.hard_usd, **({"soft_usd": a.soft_usd} if a.soft_usd else {}),
                       "task_units": 8, "poll_seconds": 2, "max_parallel": a.parallel, "review": {"usd": a.review_usd, "minutes": 10},
                       "analyst": {"usd": a.analyst_usd, "minutes": 15}},
            "scanner": {"enabled": a.scanner, "minutes_per_area": a.scan_minutes,
                        "stateful_minutes": a.scan_stateful_minutes, "real_ids": not a.scan_no_real_ids,
                        "background": not a.scan_foreground},
            "traffic_review": {"enabled": not a.no_traffic_review, "path": "traffic.jsonl"},
        }
        (run_dir / "qadept.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
        from qadept.cli import main as qmain
        args = (["run", "--config", str(run_dir / "qadept.json")] + (["--new", a.new] if a.new else [])
                + (["--request", a.request] if a.request else []))
        return qmain(args)
    finally:
        env.proxy_admin_logfile(c, "")
        if started and not a.keep_up:
            env.cmd_down(c)


if __name__ == "__main__":
    sys.exit(main())
