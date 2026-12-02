#!/usr/bin/env python3
"""Chấm lượt theo bug pool và so cấu hình (docs/features/F41-bench-v2.md mục 2.1). 0 token.

    python3 eval/harness/bench_score.py --case mealie-multi-eval --group base=f35-l2,f35-l2-rep \
        --group short=f36-mealie-short,f36-mealie-short-rep

Mỗi lượt: upstream fixed bug (độ đo chính, docs/METRICS.md: số reported finding `fixed_upstream`, không gộp), số bug key đã báo (finding accepted hoặc verified, fixed_upstream), core, tail, bug key mới (chưa có trong
pool: chạy bench_pool.py để thêm), nghi vấn (still_fails), lỗi thật bị Reviewer bỏ. Hai nhóm trở lên: trung bình,
khoảng, khoảng tin 90% (bootstrap) của hiệu so với nhóm đầu, hiệu theo area. `--json` ghi kết quả ra file.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bench_lib  # noqa: E402
from env import grade_case  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--group", action="append", required=True, help="nhãn=lượt1,lượt2,...")
    ap.add_argument("--pool", help="mặc định eval/bench/<grade_as hoặc case>/pool.json")
    ap.add_argument("--upstream", default="v3.31.0")
    ap.add_argument("--areas", help="chỉ chấm các area này, phân tách bằng dấu phẩy")
    ap.add_argument("--json")
    a = ap.parse_args()
    pool_path = Path(a.pool) if a.pool else bench_lib.ROOT / "eval" / "bench" / grade_case(a.case) / "pool.json"
    pool = json.loads(pool_path.read_text())
    areas = set(a.areas.split(",")) if a.areas else None
    groups = []
    for g in a.group:
        label, runs = g.split("=", 1)
        scores = [bench_lib.score_run(r, a.case, pool, a.upstream, areas) for r in runs.split(",") if r]
        groups.append((label, scores))
    print(f"{'lượt':28} {'upfix':>5} {'bug':>4} {'core':>9} {'tail':>5} {'mới':>4} {'nghi':>5} {'R bỏ':>5}  nguồn")
    for label, scores in groups:
        print(f"[{label}]")
        for s in scores:
            src = ", ".join(f"{k} {v}" for k, v in s["per_source"].items())
            print(f"  {s['run']:26} {s['upstream_fixed']:>5} {s['bugs']:>4} {s['core']:>4}/{s['core_total']:<4} {s['tail']:>5} {len(s['new']):>4}"
                  f" {s['suspect']:>5} {s['missed_by_review']:>5}  {src}")
            if s["reported_without_upstream_check"]:
                print(f"    {s['reported_without_upstream_check']} finding chưa qua upstream_check")
    summary = []
    base = groups[0][1]
    for label, scores in groups:
        vals = [s["bugs"] for s in scores]
        ufix = [s["upstream_fixed"] for s in scores]
        tails = [s["tail"] + len(s["new"]) for s in scores]
        row = {"group": label, "runs": [s["run"] for s in scores], "mean": round(sum(vals) / len(vals), 2),
               "range": [min(vals), max(vals)],
               "upstream_fixed_mean": round(sum(ufix) / len(ufix), 2), "upstream_fixed_range": [min(ufix), max(ufix)],
               "tail_mean": round(sum(tails) / len(tails), 2)}
        if scores is not base:
            ci = bench_lib.bootstrap_diff([s["bugs"] for s in base], vals)
            row["diff_vs_first"] = round(row["mean"] - summary[0]["mean"], 2)
            row["ci90"] = [round(ci[0], 2), round(ci[1], 2)] if ci else None
            row["per_area_diff"] = bench_lib.paired_area_diff(base, scores)
            uci = bench_lib.bootstrap_diff([s["upstream_fixed"] for s in base], ufix)
            row["upstream_fixed_diff_vs_first"] = round(row["upstream_fixed_mean"] - summary[0]["upstream_fixed_mean"], 2)
            row["upstream_fixed_ci90"] = [round(uci[0], 2), round(uci[1], 2)] if uci else None
        summary.append(row)
    print()
    for row in summary:
        uline = f"{row['group']}: upstream fixed bug trung bình {row['upstream_fixed_mean']} (khoảng {row['upstream_fixed_range'][0]} đến {row['upstream_fixed_range'][1]})"
        if "upstream_fixed_diff_vs_first" in row:
            uline += f"; hiệu {row['upstream_fixed_diff_vs_first']:+}, khoảng tin 90% {row['upstream_fixed_ci90']}"
        print(uline)
        line = f"  bug key: trung bình {row['mean']} (khoảng {row['range'][0]} đến {row['range'][1]}), tail và mới {row['tail_mean']}"
        if "diff_vs_first" in row:
            line += f"; hiệu {row['diff_vs_first']:+}, khoảng tin 90% {row['ci90']}"
        print(line)
        if "ci90" in row and min(len(base), len(row["runs"])) < 3:
            print("  (dưới 3 lượt mỗi bên: khoảng tin bootstrap quá hẹp, chỉ là tín hiệu)")
        if row.get("per_area_diff"):
            print("  theo area (bug key): " + ", ".join(f"{k} {v:+}" for k, v in row["per_area_diff"].items()))
    if a.json:
        Path(a.json).write_text(json.dumps({"groups": [{"label": l, "scores": s} for l, s in groups],
                                            "summary": summary}, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
