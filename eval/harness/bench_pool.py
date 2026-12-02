#!/usr/bin/env python3
"""Dựng hoặc cập nhật bug pool của bench v2 từ các lượt đã có upstream_check (docs/features/F41-bench-v2.md mục 2.1). 0 token.

    python3 eval/harness/bench_pool.py --case mealie-multi-eval --run f35-l2 --run f35-l2-rep ...

Pool ghi ở `eval/bench/<case>/pool.json`. Mục cũ và `merges` (gộp tay hai bug key cùng gốc, có lý do) được giữ.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bench_lib  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--run", action="append", required=True)
    ap.add_argument("--upstream", default="v3.31.0", help="nhãn của upstream_check")
    ap.add_argument("--out", help="mặc định eval/bench/<case>/pool.json")
    ap.add_argument("--fresh", action="store_true", help="bỏ pool cũ (vẫn giữ merges)")
    a = ap.parse_args()
    out = Path(a.out) if a.out else bench_lib.ROOT / "eval" / "bench" / a.case / "pool.json"
    old = json.loads(out.read_text()) if out.exists() else {}
    if a.fresh:
        old = {"merges": old.get("merges", {}), "merge_reasons": old.get("merge_reasons", {})}
    pool = bench_lib.build_pool(a.run, a.case, a.upstream, old)
    pool["merge_reasons"] = old.get("merge_reasons", {})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pool, ensure_ascii=False, indent=1) + "\n")
    bugs = pool["bugs"]
    core = [b for b in bugs if b["tier"] == "core"]
    print(f"{out}: {len(bugs)} bug key, core {len(core)}, tail {len(bugs) - len(core)}")
    for area, runs in pool["coverage"].items():
        ab = [b for b in bugs if b["area"] == area]
        if not ab:
            continue
        nc = sum(1 for b in ab if b["tier"] == "core")
        print(f"  {area}: {len(runs)} lượt, {len(ab)} bug key (core {nc})")


if __name__ == "__main__":
    main()
