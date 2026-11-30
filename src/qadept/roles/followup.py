"""Follow-up analysis: Analyst vòng hai trên một area sau khi Tester xong area đó (docs/features/F40-analyst-followup.md).

- `make_followup_tasks`: area của campaign đã có area map, hết unit `ready`/`in_progress`, không còn task Tester mở,
  chưa có task follow-up trong campaign thì tạo một task; `tasks.units` chứa id area.
- `build_followup_task`: task.json gồm area map vòng một, unit của area kèm kết luận, finding của area.
- Ingest dùng `analyst.ingest_analyst(..., followup=True)`.
"""
import json
from pathlib import Path

from ..report.repro import failing_step, repro_steps
from .analyst import _brief
from ..ledger.ids import last_task_seq

ROLE = "analyst_followup"
MAX_UNITS = 20
MAP_CHARS = 12000
NOTE_CHARS = 400


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def _has_task(ledger, campaign, area):
    for t in ledger.query("SELECT units FROM tasks WHERE campaign = ? AND role = ?", (campaign, ROLE)):
        if area in _j(t["units"], []):
            return True
    return False


def _tester_busy(ledger, campaign, area, max_attempts):
    """Còn task Tester mở chứa unit của area (chưa xong, hoặc hỏng mà còn lượt)."""
    for t in ledger.query("SELECT units FROM tasks WHERE campaign = ? AND role = 'tester' AND (status IN "
                          "('ready', 'in_progress') OR (status = 'failed' AND attempt < ?))", (campaign, max_attempts)):
        for uid in _j(t["units"], []):
            u = ledger.one("SELECT area FROM units WHERE id = ?", (uid,))
            if u and u["area"] == area:
                return True
    return False


def make_followup_tasks(ledger, campaign, budget, scope=None, max_attempts=3, actor="dispatcher"):
    """Tạo task follow-up cho area đủ điều kiện. `scope`: các area của campaign (None: mọi area đã có map)."""
    rows = ledger.query("SELECT id, map_path FROM areas WHERE map_path IS NOT NULL AND map_path != '' ORDER BY id")
    n = last_task_seq(ledger)
    new = []
    for r in rows:
        a = r["id"]
        if scope is not None and a not in scope:
            continue
        if _has_task(ledger, campaign, a):
            continue
        if ledger.one("SELECT 1 AS x FROM units WHERE area = ? AND status IN ('ready', 'in_progress') LIMIT 1", (a,)):
            continue
        if _tester_busy(ledger, campaign, a, max_attempts):
            continue
        # chỉ khi Tester đã làm ít nhất một unit của area trong campaign này (có kết quả để đọc)
        done = ledger.one("SELECT 1 AS x FROM events e JOIN units u ON u.id = e.ref WHERE e.kind = 'unit.concluded' "
                          "AND e.campaign = ? AND u.area = ? LIMIT 1", (campaign, a))
        if not done:
            continue
        n += 1
        tid = f"t{n:04d}"
        ledger.append("task.created", actor, {"id": tid, "campaign": campaign, "role": ROLE, "units": [a],
                                              "budget": budget}, campaign=campaign)
        new.append(tid)
    return new


def _units(ledger, area):
    out = []
    for u in ledger.query("SELECT * FROM units WHERE area = ? ORDER BY aspect, subject, id", (area,)):
        c = _j(u["conclusion"], {}) or {}
        b = _j(u["basis"], {}) or {}
        item = {"id": u["id"], "subject": u["subject"], "aspect": u["aspect"], "origin": u["origin"],
                "status": u["status"]}
        if b.get("hypothesis"):
            item["hypothesis"] = b["hypothesis"]
        if b.get("round"):
            item["round"] = b["round"]
        if u["expectation"]:
            ex = ledger.one("SELECT quote, source_path FROM expectations WHERE id = ?", (u["expectation"],))
            if ex:
                item["expectation"] = {"quote": ex["quote"][:300], "source": ex["source_path"]}
        if c.get("reason_code"):
            item["reason_code"] = c["reason_code"]
        if c.get("note"):
            item["note"] = c["note"][:NOTE_CHARS]
        if c.get("findings"):
            item["findings"] = c["findings"]
        out.append(item)
    return out


def _findings(ledger, unit_ids):
    out = []
    for f in ledger.query("SELECT * FROM findings WHERE status != 'rejected' ORDER BY id"):
        fu = _j(f["units"], []) or []
        if not set(fu) & unit_ids:
            continue
        item = {"id": f["id"], "title": f["title"], "status": f["status"], "units": fu,
                "observed": (f["observed"] or "")[:NOTE_CHARS]}
        steps = repro_steps(ledger, dict(f))
        fs = failing_step(steps)
        if fs:
            item["failing_request"] = {"step": fs["n"], "account": fs["account"], "method": fs["method"],
                                       "path": fs["path"], "status": fs["status"]}
        out.append(item)
    return out


def build_followup_task(ledger, task_id, aspects):
    t = ledger.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None or t["role"] != ROLE:
        raise ValueError(f"không có task follow-up {task_id}")
    aid = _j(t["units"], [])[0]
    a = ledger.one("SELECT * FROM areas WHERE id = ?", (aid,))
    units = _units(ledger, aid)
    task = {"task_id": task_id, "attempt": t["attempt"], "role": ROLE, "campaign": t["campaign"],
            "budget": _j(t["budget"], {}),
            "area": {"id": aid, "name": a["name"] if a else aid, "operations": _j(a["operations"], []) if a else [],
                     "map": "/work/task/area-map.md"},
            "units": units, "findings": _findings(ledger, {u["id"] for u in units}),
            "max_units": MAX_UNITS, "aspects": list(aspects),
            **({"brief": _brief(ledger, t["campaign"])} if _brief(ledger, t["campaign"]) else {}),
            "outputs": ["expectations.jsonl", "units.jsonl", "followup.md"]}
    if a and a["map_path"] and Path(a["map_path"]).exists():
        task["_files"] = {"area-map.md": Path(a["map_path"]).read_text(errors="replace")[:MAP_CHARS]}
    return task
