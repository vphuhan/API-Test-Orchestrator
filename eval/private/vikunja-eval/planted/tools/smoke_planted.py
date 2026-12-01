#!/usr/bin/env python3
"""Grader (02/12/2026): chạy eval/harness/smoke.py của vikunja-eval trên stack riêng `grader-vkpl-smoke` (cổng 19057).

Stack `m2-vikunja-eval` có thể đang chạy (của session khác, image cũ): smoke.py sẽ dùng lại stack đó nếu đang chạy, nên
không kiểm được image mới. Wrapper đổi tên project, proxy, cổng và đặt env.RESULTS vào planted/check/smoke, rồi gọi
smoke.main() không sửa harness. Image lấy theo mặc định của env/compose.yml (không đặt VIKUNJA_IMAGE).

    python3 eval/private/vikunja-eval/planted/tools/smoke_planted.py [--keep-up]
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "eval" / "harness"))
sys.path.insert(0, str(ROOT / "src" / "pipeline"))
import env  # noqa: E402

os.environ.pop("VIKUNJA_IMAGE", None)
os.environ.pop("BENCH_COMPOSE", None)
env.RESULTS = ROOT / "eval/private/vikunja-eval/planted/check/smoke"
env.RESULTS.mkdir(parents=True, exist_ok=True)
_orig = env.load_case


def load_case(cid):
    c = _orig(cid)
    c["id"] = "grader-vkpl-smoke"
    c["project"], c["edge_net"], c["proxy_name"] = c["id"], c["id"] + "-edge", c["id"] + "-proxy"
    c["proxy_port"] = 19057
    return c


env.load_case = load_case
import smoke  # noqa: E402

fx = ROOT / "eval/cases/vikunja-eval/env/.fixture-out.json"
saved = fx.read_bytes() if fx.exists() else None
sys.argv = ["smoke.py", "--case", "vikunja-eval", *sys.argv[1:]]
try:
    smoke.main()
finally:
    if saved is not None:
        fx.write_bytes(saved)
