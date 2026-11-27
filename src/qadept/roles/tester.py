"""Role Tester: dựng task.json từ ledger (docs/tech/03-contracts.md mục 2, docs/features/F05)."""
import json
from pathlib import Path


def build_task(ledger, task_id, data_zone=None, area_map=None, knowledge=None):
    t = ledger.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None:
        raise ValueError(f"không có task {task_id}")
    unit_ids = json.loads(t["units"] or "[]")
    units = []
    for uid in unit_ids:
        u = ledger.one("SELECT * FROM units WHERE id = ?", (uid,))
        if u is None:
            raise ValueError(f"task {task_id} trỏ tới unit không có: {uid}")
        item = {"id": uid, "subject_kind": u["subject_kind"], "subject": u["subject"], "aspect": u["aspect"]}
        if u["basis"]:
            item["basis"] = json.loads(u["basis"])
        if u["expectation"]:
            ex = ledger.one("SELECT * FROM expectations WHERE id = ?", (u["expectation"],))
            if ex:
                item["expectation"] = {"id": ex["id"], "quote": ex["quote"], "kind": ex["kind"],
                                       "source": f"{ex['source_path']}:{ex['source_line'] or ''}".rstrip(":")}
        notes = _previous_notes(ledger, uid)
        if notes:
            item["notes"] = notes
        units.append(item)
    area = units and ledger.one("SELECT area FROM units WHERE id = ?", (unit_ids[0],))["area"]
    return {"task_id": task_id, "attempt": t["attempt"], "role": t["role"], "campaign": t["campaign"],
            "budget": json.loads(t["budget"] or "{}"), "area": {"id": area, "map": area_map},
            "units": units, "knowledge": knowledge or [], "data_zone": data_zone or {},
            "outputs": ["task-result.json", "findings.jsonl", "tests/"]}


def _previous_notes(ledger, uid):
    """Kết luận chưa xong của các attempt trước (inconclusive, blocked) để attempt mới không lặp lại."""
    rows = ledger.query("SELECT payload, attempt FROM events WHERE kind = 'unit.concluded' AND ref = ? ORDER BY seq",
                        (uid,))
    notes = []
    for r in rows:
        p = json.loads(r["payload"])
        if p.get("status") in ("inconclusive", "blocked"):
            notes.append(f"attempt {r['attempt']}: {p['status']} ({p.get('reason_code')}) {p.get('note') or ''}".strip())
    return "; ".join(notes)


def write_task_dir(path, task):
    d = Path(path)
    d.mkdir(parents=True, exist_ok=True)
    (d / "task.json").write_text(json.dumps(task, ensure_ascii=False, indent=1))
    return d / "task.json"
