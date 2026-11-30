"""Manager ở budget checkpoint (docs/features/F22-budget-checkpoint.md mục 2, phần Manager).

Ở mốc 50% và 75% (`arch/06` mục 5), một session Manager đọc progress report (F24) và campaign summary (F45), rồi đề xuất
thứ tự ưu tiên area cho phần ngân sách còn lại: `continue`, `deprioritize` (làm sau), `pause` (không giao thêm Tester
cho tới khi người cho chạy lại), mỗi area có lý do. Code kiểm (area phải có trong campaign), ghi event
`manager.planned`; Dispatcher giao task Tester theo kế hoạch mới nhất. Mức C: kế hoạch áp ngay, ghi vào report."""
import json
from pathlib import Path

from ..ledger.ids import last_task_seq

ROLE = "manager"
ACTIONS = ("continue", "deprioritize", "pause")
PCTS = (0.5, 0.75)


def _j(s, d=None):
    try:
        return json.loads(s) if s else d
    except ValueError:
        return d


def make_manager_task(ledger, campaign, pct, budget, actor="dispatcher"):
    if pct not in PCTS:
        return None
    key = f"checkpoint:{pct}"
    for t in ledger.query("SELECT units FROM tasks WHERE campaign = ? AND role = ?", (campaign, ROLE)):
        if key in _j(t["units"], []):
            return None
    tid = f"t{last_task_seq(ledger) + 1:04d}"
    ledger.append("task.created", actor, {"id": tid, "campaign": campaign, "role": ROLE, "units": [key],
                                          "budget": budget}, campaign=campaign)
    return tid


def latest_plan(ledger, campaign):
    r = ledger.one("SELECT payload FROM events WHERE kind = 'manager.planned' AND campaign = ? ORDER BY seq DESC LIMIT 1",
                   (campaign,))
    return _j(r["payload"], {}) if r else None


def build_manager_task(ledger, task_id, ws, hard_usd=None, soft_usd=None):
    from ..report.progress import progress_report
    from ..report.summary import campaign_summary, format_summary
    t = ledger.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None or t["role"] != ROLE:
        raise ValueError(f"không có task Manager {task_id}")
    cid = t["campaign"]
    text, data = progress_report(ledger, cid, ws=ws, record=False)
    areas = []
    for a in ledger.query("SELECT id, name FROM areas ORDER BY id"):
        st = {r["status"]: r["n"] for r in ledger.query("SELECT status, COUNT(*) AS n FROM units WHERE area = ? "
                                                         "GROUP BY status", (a["id"],))}
        if not st:
            continue
        areas.append({"id": a["id"], "name": a["name"], "units": st,
                      "cost_usd": data["cost"]["by_area"].get(a["id"], 0.0)})
    task = {"task_id": task_id, "attempt": t["attempt"], "role": ROLE, "campaign": cid,
            "budget": _j(t["budget"], {}), "checkpoint": _j(t["units"], [""])[0],
            "spent_usd": data["cost"]["total_usd"], "hard_usd": hard_usd, "soft_usd": soft_usd,
            "areas": areas, "actions": list(ACTIONS), "outputs": ["plan.json"],
            "_files": {"progress.md": text, "summary.md": format_summary(campaign_summary(ledger, cid))[:20000]}}
    return task


def ingest_manager(ledger, task, out_dir, actor="ingest"):
    tid, att = task["task_id"], task["attempt"]
    row = ledger.one("SELECT attempt FROM tasks WHERE id = ?", (tid,))
    if row is None or row["attempt"] != att:
        return {"ok": False, "stale": row is not None, "errors": ["task cũ hoặc không có"]}
    p = Path(out_dir) / "plan.json"
    try:
        plan = json.loads(p.read_text())
    except (OSError, ValueError) as e:
        return {"ok": False, "errors": [f"plan.json đọc không được: {e}"]}
    known = {a["id"] for a in task["areas"]}
    kept, dropped = [], []
    for x in plan.get("areas") or []:
        if not isinstance(x, dict) or x.get("id") not in known or x.get("action") not in ACTIONS:
            dropped.append(x if isinstance(x, dict) else {"raw": str(x)[:100]})
            continue
        kept.append({"id": x["id"], "action": x["action"], "priority": int(x.get("priority") or 3),
                     "reason": str(x.get("reason") or "")[:400]})
    ledger.append("manager.planned", actor, {"campaign": task["campaign"], "task": tid, "checkpoint": task["checkpoint"],
                                             "areas": kept, "dropped": dropped,
                                             "note": str(plan.get("note") or "")[:1000]},
                  ref=task["campaign"], campaign=task["campaign"])
    return {"ok": True, "errors": [], "units": 0, "tests": 0, "findings": 0, "planned": len(kept)}


def order_key(ledger, plan, task_row):
    """Khóa sắp xếp task Tester theo kế hoạch: (bị pause, làm sau, -ưu tiên). Không có kế hoạch thì như cũ."""
    if not plan or task_row["role"] != "tester":
        return (0, 0, 0)
    by = {a["id"]: a for a in plan.get("areas") or []}
    ids = _j(task_row["units"], [])
    u = ids and ledger.one("SELECT area FROM units WHERE id = ?", (ids[0],))
    a = by.get(u["area"]) if u else None
    if not a:
        return (0, 0, -3)
    return (a["action"] == "pause", a["action"] == "deprioritize", -a["priority"])
