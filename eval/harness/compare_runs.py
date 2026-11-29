#!/usr/bin/env python3
"""So sánh các lượt `qadept run` theo số đo quá trình, chỉ đọc ledger, 0 token (docs/features/F13-analyst.md mục 5).

    python3 eval/harness/compare_runs.py eval/results/w1-l2b/mealie-multi-eval/ws eval/results/w1-l2c/mealie-multi-eval/ws

Số đo: unit theo trạng thái và nguồn (skeleton, analyst), finding theo tầng của quality funnel, số gốc sau gộp của
Reviewer, chi phí và turn theo role. Không đọc đáp án; độ chính xác thật cần chấm mù riêng.
"""
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path


def roots(findings, merges):
    """Số gốc: gộp finding theo `merge_with` của Reviewer (union-find), chỉ trên finding accepted."""
    parent = {f: f for f in findings}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, others in merges.items():
        for b in others:
            if a in parent and b in parent:
                parent[find(a)] = find(b)
    return len({find(f) for f in findings})


def measure(ws):
    c = sqlite3.connect(Path(ws) / "ledger.db")
    c.row_factory = sqlite3.Row
    q = lambda sql, *a: c.execute(sql, a).fetchall()  # noqa: E731
    units = Counter(f"{r['origin']}:{r['status']}" for r in q("SELECT origin, status FROM units"))
    fstat = Counter(r["status"] for r in q("SELECT status FROM findings"))
    accepted = [r["id"] for r in q("SELECT id FROM findings WHERE status = 'accepted'")]
    merges = {}
    for r in q("SELECT payload FROM events WHERE kind = 'finding.reviewed'"):
        p = json.loads(r["payload"])
        merges[p["id"]] = p.get("merge_with") or []
    conf = Counter(r["confidence"] for r in q("SELECT confidence FROM findings WHERE status = 'accepted'"))
    cls = Counter(r["classification"] for r in q("SELECT classification FROM findings WHERE classification IS NOT NULL"))
    cost = {}
    for r in q("SELECT role, COUNT(*) AS n, SUM(cost_usd) AS usd, SUM(turns) AS turns FROM sessions GROUP BY role"):
        cost[r["role"]] = {"sessions": r["n"], "usd": round(r["usd"] or 0, 3), "turns": r["turns"]}
    by_origin = Counter()
    for f in q("SELECT units, status FROM findings"):
        origins = {r["origin"] for u in json.loads(f["units"] or "[]")
                   for r in q("SELECT origin FROM units WHERE id = ?", u)}
        by_origin[f"{'+'.join(sorted(origins)) or '-'}:{f['status']}"] += 1
    aspects = Counter(f"{r['aspect']}:{r['status']}" for r in q("SELECT aspect, status FROM units"))
    drafted = sum(fstat.values())
    concluded = sum(v for k, v in units.items() if k.split(":")[1] in ("passed", "defect", "inconclusive", "blocked"))
    usd = sum(v["usd"] for v in cost.values())
    return {"units": dict(sorted(units.items())), "units_by_aspect": dict(sorted(aspects.items())),
            "units_concluded": concluded, "findings": dict(fstat), "findings_by_origin": dict(sorted(by_origin.items())),
            "drafted": drafted, "accepted": len(accepted), "root_causes": roots(accepted, merges),
            "accepted_confidence": dict(conf), "classification": dict(cls), "cost": cost, "usd": round(usd, 3),
            "units_per_usd": round(concluded / usd, 1) if usd else None,
            "accepted_per_usd": round(len(accepted) / usd, 1) if usd else None}


def main():
    rows = {Path(w).parent.parent.name + "/" + Path(w).name: measure(w) for w in sys.argv[1:]}
    print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
