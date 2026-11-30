"""Cost ledger (docs/features/F24-progress-coverage-cost.md mục 2.2). Code, 0 token.

Chi phí theo role, theo area, cho mỗi unit đã kết luận, mỗi finding được chấp nhận, và phần mất vào session lỗi
(`docs/arch/10-observability-eval.md` mục 3). Session của task nhiều area chia đều theo số unit mỗi area."""
import json
from collections import Counter, defaultdict

CONCLUDED = ("passed", "defect", "inconclusive")
ACCEPTED = ("accepted", "verified")


def cost(led, campaign=None):
    where, args = ("WHERE t.campaign = ?", (campaign,)) if campaign else ("", ())
    rows = led.query("SELECT s.id, s.cost_usd, s.exit_code, s.role AS srole, t.role, t.units, t.status AS tstatus "
                     f"FROM sessions s JOIN tasks t ON s.task = t.id {where}", args)
    # `units` của task: id unit (Tester), id area (Analyst, vòng hai, clarify), hoặc id finding (Reviewer).
    unit_area = {u["id"]: u["area"] for u in led.query("SELECT id, area FROM units")}
    unit_area.update({a["id"]: a["id"] for a in led.query("SELECT id FROM areas")})
    for f in led.query("SELECT id, units FROM findings"):
        us = [unit_area[u] for u in json.loads(f["units"] or "[]") if u in unit_area]
        if us:
            unit_area[f["id"]] = us[0]
    by_role, by_area = Counter(), Counter()
    failed = 0.0
    total = 0.0
    for r in rows:
        usd = r["cost_usd"] or 0.0
        total += usd
        by_role[r["role"] or r["srole"] or "?"] += usd
        areas = Counter(unit_area.get(u) for u in json.loads(r["units"] or "[]") if unit_area.get(u))
        n = sum(areas.values())
        if n:
            for a, k in areas.items():
                by_area[a] += usd * k / n
        else:
            by_area["(không gắn area)"] += usd
        if r["exit_code"] not in (0, None):
            failed += usd
    concluded = led.one("SELECT COUNT(*) AS n FROM units WHERE status IN ('passed', 'defect', 'inconclusive')")["n"]
    accepted = led.one("SELECT COUNT(*) AS n FROM findings WHERE status IN ('accepted', 'verified')")["n"]
    r2 = lambda x: round(x, 3)  # noqa: E731
    return {
        "total_usd": r2(total), "sessions": len(rows),
        "by_role": {k: r2(v) for k, v in by_role.most_common()},
        "by_area": {k: r2(v) for k, v in by_area.most_common()},
        "failed_sessions_usd": r2(failed),
        "per_concluded_unit": r2(total / concluded) if concluded else None,
        "per_accepted_finding": r2(total / accepted) if accepted else None,
        "concluded_units": concluded, "accepted_findings": accepted,
    }


def format_cost(c):
    L = [f"Tổng: {c['total_usd']:.2f} USD, {c['sessions']} session. Mất vào session lỗi: {c['failed_sessions_usd']:.2f} USD.",
         f"Mỗi unit đã kết luận: {c['per_concluded_unit'] if c['per_concluded_unit'] is not None else '-'} USD "
         f"({c['concluded_units']} unit); mỗi finding được chấp nhận: "
         f"{c['per_accepted_finding'] if c['per_accepted_finding'] is not None else '-'} USD ({c['accepted_findings']} finding).",
         "", "| Role | USD |", "| --- | --- |"] + [f"| {k} | {v:.2f} |" for k, v in c["by_role"].items()]
    L += ["", "| Area | USD |", "| --- | --- |"] + [f"| {k} | {v:.2f} |" for k, v in c["by_area"].items()]
    return "\n".join(L)
