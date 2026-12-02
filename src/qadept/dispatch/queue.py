"""Gom work unit thành task và chọn task tiếp theo (docs/features/F07-dispatcher.md)."""
import json
from ..ledger.ids import last_task_seq

OPEN = ("ready", "in_progress", "failed")


def _open_units(ledger, campaign, max_attempts):
    """Unit đang nằm trong task còn mở (chưa xong, chưa hết lượt)."""
    used = set()
    for t in ledger.query("SELECT units, status, attempt FROM tasks WHERE campaign = ?", (campaign,)):
        if t["status"] in ("ready", "in_progress") or (t["status"] == "failed" and t["attempt"] < max_attempts):
            used.update(json.loads(t["units"] or "[]"))
    return used


def make_tasks(ledger, campaign, task_units, budget, max_attempts, actor="dispatcher", areas=None):
    """Tạo task cho unit `ready` chưa thuộc task mở. `areas`: chỉ các area của campaign (None: mọi area; F30).
    Trả danh sách id task mới."""
    used = _open_units(ledger, campaign, max_attempts)
    rows = [r for r in ledger.query("SELECT id, area, priority, subject, aspect FROM units WHERE status = 'ready' "
                                    "ORDER BY area, priority DESC, subject, aspect")
            if r["id"] not in used and (areas is None or r["area"] in areas)]
    by_area = {}
    for r in rows:
        by_area.setdefault(r["area"], []).append(r)
    # F34: task gom unit cùng area, cắt theo hạng trong area; thứ tự tạo task (cũng là thứ tự chạy) theo hạng
    # cao nhất của task trên toàn campaign, để area nào cũng chạy phần tốt nhất trước khi hết ngân sách
    chunks = [(rs[i:i + task_units], area, i) for area, rs in by_area.items() for i in range(0, len(rs), task_units)]
    chunks.sort(key=lambda c: (-(c[0][0]["priority"] or 0), c[2], c[1]))
    n = last_task_seq(ledger)
    new = []
    for rs, _, _ in chunks:
        n += 1
        tid = f"t{n:04d}"
        ledger.append("task.created", actor, {"id": tid, "campaign": campaign, "role": "tester",
                                              "units": [r["id"] for r in rs], "budget": budget},
                      campaign=campaign)
        new.append(tid)
    return new


def next_task(ledger, campaign, max_attempts):
    """Task kế tiếp: Analyst trước (F13: area map có trước khi test), rồi Tester, rồi Reviewer; cùng role theo id."""
    rows = ledger.query("SELECT * FROM tasks WHERE campaign = ? AND (status = 'ready' OR "
                        "(status = 'failed' AND attempt < ?)) ORDER BY CASE role WHEN 'analyst' THEN 0 "
                        "WHEN 'tester' THEN 1 ELSE 2 END, id LIMIT 1", (campaign, max_attempts))
    return rows[0] if rows else None
