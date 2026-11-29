"""Đưa finding bị trả về lại cho Tester (việc còn mở của F09 và F15; docs/features/F15-reviewer.md mục 2.6b).

Finding `returned` (Verifier) hoặc `review_returned` (Reviewer): unit của nó về `ready` một lần, kèm event
`unit.reopened` mang lý do. Task Tester mới thấy lý do trong `notes` của unit (roles/tester.py `_previous_notes`).
Mỗi unit chỉ mở lại một lần, để một finding hỏng không làm campaign lặp mãi.
"""
import json

ACTOR = "dispatcher"


def _reopened(ledger):
    return {r["ref"] for r in ledger.query("SELECT ref FROM events WHERE kind = 'unit.reopened'")}


def reopen_returned(ledger, campaign):
    """Trả số unit được mở lại."""
    done, n = _reopened(ledger), 0
    for f in ledger.query("SELECT id, units, status, note FROM findings WHERE status IN ('returned', 'review_returned') "
                          "ORDER BY id"):
        who = "Verifier" if f["status"] == "returned" else "Reviewer"
        for uid in json.loads(f["units"] or "[]"):
            u = ledger.one("SELECT status FROM units WHERE id = ?", (uid,))
            if not u or uid in done or u["status"] in ("ready", "in_progress"):
                continue
            ledger.append("unit.reopened", ACTOR, {"id": uid, "finding": f["id"], "by": who,
                                                   "reason": (f["note"] or "")[:800]}, campaign=campaign)
            ledger.append("unit.status", ACTOR, {"id": uid, "status": "ready"}, campaign=campaign)
            done.add(uid)
            n += 1
    return n
