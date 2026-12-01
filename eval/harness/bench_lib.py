"""Phần chung của bench v2 (docs/features/F41-bench-v2.md): đọc lượt, tính bug key, pool, chấm. 0 token.

Một lượt gồm ledger `eval/results/<lượt>/<case>/ws/ledger.db` và kết quả `upstream_check.py`
`eval/results/upstream-<nhãn>/<lượt>.json`. Bug key là (operation, aspect):
- operation: bước gây lỗi trong test của finding. Bước hỏng là bước đầu tiên có status khác giữa bản gốc và bản vá;
  nếu status giống nhau thì là bước cuối của lần chạy trên bản gốc (test dừng ở bước FAIL). Nếu bước hỏng là GET
  và trước nó có bước ghi thì lấy bước ghi gần nhất (GET chỉ đọc lại kết quả của bước ghi). Request được khớp vào
  template operation của các area trong ledger; không khớp hoặc không có test thì dùng `subject` của unit.
- aspect: aspect của unit đầu tiên của finding.
"""
import json
import random
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

import env

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "eval" / "results"
REPORTED = ("accepted", "verified")   # trạng thái department báo cho người
CORE_SHARE = 0.75


def _segments(path):
    return [s for s in path.split("?")[0].strip("/").split("/") if s]


def _is_param(seg):
    return seg.startswith("{") and seg.endswith("}")


def match_operation(request, operations):
    """Khớp request cụ thể (`PUT /a/{{x}}/b`, `GET /a/12`) vào template trong `operations`. Trả None nếu không khớp."""
    try:
        method, path = request.split(" ", 1)
    except ValueError:
        return None
    segs = _segments(path)
    best, best_score = None, -1
    for op in operations:
        m, p = op.split(" ", 1)
        if m.upper() != method.upper():
            continue
        tsegs = _segments(p)
        if len(tsegs) != len(segs):
            continue
        score, ok = 0, True
        for t, s in zip(tsegs, segs):
            if _is_param(t):
                continue
            if t == s:
                score += 1
            else:
                ok = False
                break
        if ok and score > best_score:
            best, best_score = op, score
    return best


def failing_step(spec, control_steps, upstream_steps):
    """Chỉ số bước gây lỗi trong `spec['steps']` theo quy tắc ở đầu file; None nếu không xác định được."""
    steps = spec.get("steps") or []
    if not steps or not control_steps:
        return None
    idx = None
    for i, (a, b) in enumerate(zip(control_steps, upstream_steps or [])):
        if a != b:
            idx = i
            break
    if idx is None:
        idx = len(control_steps) - 1
    idx = min(idx, len(steps) - 1)
    if steps[idx].get("request", "").split(" ", 1)[0].upper() == "GET":
        for j in range(idx - 1, -1, -1):
            if steps[j].get("request", "").split(" ", 1)[0].upper() != "GET":
                return j
    return idx


def load_run(run, case, upstream_label="v3.31.0"):
    """Danh sách bản ghi finding của một lượt, mỗi bản ghi có bug key. Lượt chưa có upstream_check thì class None."""
    run_dir = RESULTS / run / case / "ws"
    c = sqlite3.connect(run_dir / "ledger.db")
    c.row_factory = sqlite3.Row
    areas = {r["id"]: json.loads(r["operations"] or "[]") for r in c.execute("SELECT id, operations FROM areas")}
    all_ops = [op for ops in areas.values() for op in ops]
    units = {r["id"]: dict(r) for r in c.execute("SELECT id, area, subject, aspect, origin, basis FROM units")}
    tests = {r["name"]: json.loads(r["spec"]) for r in c.execute("SELECT name, spec FROM tests WHERE spec IS NOT NULL")}
    up_path = env.evidence_dir(RESULTS, f"upstream-{upstream_label}", case) / f"{run}.json"
    upstream = {x["id"]: x for x in json.loads(up_path.read_text())} if up_path.exists() else {}
    out = []
    for f in c.execute("SELECT id, units, tests, status FROM findings ORDER BY id"):
        uids = json.loads(f["units"] or "[]")
        u = units.get(uids[0]) if uids else None
        up = upstream.get(f["id"])
        op = None
        if up and up.get("test") in tests and up.get("control"):
            spec = tests[up["test"]]
            ups = (up.get("upstream") or [{}])[0].get("steps") or []
            i = failing_step(spec, up["control"][0].get("steps") or [], ups)
            if i is not None:
                op = match_operation(spec["steps"][i].get("request", ""), all_ops)
        if op is None and u:
            op = u["subject"]   # subject là operation, hoặc resource (path không method)
        basis = {}
        if u and u.get("basis"):
            try:
                basis = json.loads(u["basis"])
            except (TypeError, ValueError):
                basis = {}
        area = None
        if op:
            area = next((a for a, ops in areas.items() if op in ops), None)
        if area is None and u:
            area = u["area"]
        source = "skeleton"
        if u and u["origin"] == "analyst":
            source = "analyst_r2" if basis.get("round") == 2 else "analyst"
        elif u:
            source = u["origin"] or "skeleton"
        out.append({
            "run": run, "finding": f["id"], "status": f["status"],
            "class": up["class"] if up else None,
            "key": f"{op} | {u['aspect']}" if (op and u) else None,
            "operation": op, "aspect": u["aspect"] if u else None,
            "area": area, "source": source, "test": up.get("test") if up else None,
        })
    run_areas = sorted(areas)
    return out, run_areas


def apply_merges(key, merges):
    seen = set()
    while key in merges and key not in seen:
        seen.add(key)
        key = merges[key]
    return key


def build_pool(runs, case, upstream_label="v3.31.0", old=None):
    """Pool từ các lượt; giữ mục và `merges` của pool cũ. Mục là bug key có ít nhất một finding `fixed_upstream`."""
    old = old or {}
    merges = dict(old.get("merges", {}))
    bugs = {b["key"]: b for b in old.get("bugs", [])}
    coverage = {k: set(v) for k, v in old.get("coverage", {}).items()}   # area -> các lượt có area đó
    for run in runs:
        recs, run_areas = load_run(run, case, upstream_label)
        for a in run_areas:
            coverage.setdefault(a, set()).add(run)
        for r in recs:
            if r["class"] != "fixed_upstream" or not r["key"]:
                continue
            key = apply_merges(r["key"], merges)
            b = bugs.setdefault(key, {"key": key, "area": r["area"], "aspect": r["aspect"], "operation": r["operation"],
                                      "evidence": [], "found_by": []})
            ev = {"run": run, "finding": r["finding"], "test": r["test"], "status": r["status"]}
            if ev not in b["evidence"]:
                b["evidence"].append(ev)
            if r["status"] in REPORTED and run not in b["found_by"]:
                b["found_by"].append(run)
    for b in bugs.values():
        cov = coverage.get(b["area"], set())
        b["found_by"] = sorted(b["found_by"])
        b["covering_runs"] = len(cov)
        b["tier"] = "core" if len(cov) >= 2 and len(b["found_by"]) >= CORE_SHARE * len(cov) else "tail"
    return {
        "case": case, "upstream": upstream_label, "core_share": CORE_SHARE,
        "runs": sorted(set(old.get("runs", [])) | set(runs)),
        "coverage": {a: sorted(v) for a, v in sorted(coverage.items())},
        "merges": merges,
        "bugs": sorted(bugs.values(), key=lambda b: (b["area"] or "", -len(b["found_by"]), b["key"])),
    }


def score_run(run, case, pool, upstream_label="v3.31.0", areas=None):
    """Chấm một lượt theo pool: bug key khác nhau đã báo, core, tail, mới (chưa có trong pool), nghi vấn."""
    recs, run_areas = load_run(run, case, upstream_label)
    if areas:
        recs = [r for r in recs if r["area"] in areas]
    merges = pool.get("merges", {})
    tiers = {b["key"]: b["tier"] for b in pool.get("bugs", [])}
    keys, suspect, missed = {}, set(), set()
    no_check = 0
    upstream_fixed = 0   # độ đo chính (docs/METRICS.md): mỗi reported finding `fixed_upstream` là một bug, không gộp
    upstream_fixed_area = defaultdict(int)
    for r in recs:
        if not r["key"]:
            continue
        k = apply_merges(r["key"], merges)
        if r["status"] in REPORTED:
            if r["class"] is None:
                no_check += 1
            elif r["class"] == "fixed_upstream":
                keys.setdefault(k, r)
                upstream_fixed += 1
                upstream_fixed_area[r["area"]] += 1
            elif r["class"] == "still_fails":
                suspect.add(k)
        elif r["class"] == "fixed_upstream":
            missed.add(k)
    suspect -= set(keys)
    missed -= set(keys)
    per_area = defaultdict(int)
    per_source = defaultdict(int)
    for k, r in keys.items():
        per_area[r["area"]] += 1
        per_source[r["source"]] += 1
    core_total = sum(1 for b in pool.get("bugs", []) if b["tier"] == "core" and (not areas or b["area"] in areas)
                     and b["area"] in run_areas)
    return {
        "run": run,
        "upstream_fixed": upstream_fixed,
        "upstream_fixed_per_area": dict(sorted(upstream_fixed_area.items(), key=lambda x: str(x[0]))),
        "bugs": len(keys),
        "core": sum(1 for k in keys if tiers.get(k) == "core"),
        "core_total": core_total,
        "tail": sum(1 for k in keys if tiers.get(k) == "tail"),
        "new": sorted(k for k in keys if k not in tiers),
        "suspect": len(suspect),
        "missed_by_review": len(missed),
        "reported_without_upstream_check": no_check,
        "per_area": dict(sorted(per_area.items())),
        "per_source": dict(sorted(per_source.items())),
        "keys": sorted(keys),
    }


def bootstrap_diff(a, b, n=5000, seed=0, level=0.90):
    """Khoảng tin `level` của hiệu trung bình b - a, lấy mẫu lại các lượt mỗi bên."""
    if not a or not b:
        return None
    rng = random.Random(seed)
    diffs = []
    for _ in range(n):
        sa = [rng.choice(a) for _ in a]
        sb = [rng.choice(b) for _ in b]
        diffs.append(sum(sb) / len(sb) - sum(sa) / len(sa))
    diffs.sort()
    lo = diffs[int((1 - level) / 2 * n)]
    hi = diffs[int((1 + level) / 2 * n) - 1]
    return lo, hi


def paired_area_diff(scores_a, scores_b):
    """Hiệu trung bình theo area (b - a), chỉ trên area cả hai bên đều có."""
    def mean_per_area(scores):
        acc = defaultdict(list)
        for s in scores:
            for area, n in s["per_area"].items():
                acc[area].append(n)
        return acc
    pa, pb = mean_per_area(scores_a), mean_per_area(scores_b)
    out = {}
    for area in sorted(set(pa) | set(pb)):
        va = pa.get(area, [])
        vb = pb.get(area, [])
        ma = sum(va) / len(scores_a) if scores_a else 0
        mb = sum(vb) / len(scores_b) if scores_b else 0
        out[area] = round(mb - ma, 2)
    return out
