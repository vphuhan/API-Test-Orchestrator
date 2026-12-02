"""Role Tester: dựng task.json từ ledger (docs/tech/03-contracts.md mục 2, docs/features/F05)."""
import json
from pathlib import Path

from ..planning.boundaries import ORIGIN as BOUNDARY_ORIGIN
from ..planning.relations import ORIGIN as RELATION_ORIGIN

MAP_CHARS = 8000
SKILL_DIR = Path(__file__).parent / "skills"
RELATION_SKILLS = ("reference_integrity", "object_ownership")


def build_task(ledger, task_id, data_zone=None, area_map=None, knowledge=None):
    t = ledger.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None:
        raise ValueError(f"không có task {task_id}")
    unit_ids = json.loads(t["units"] or "[]")
    units = []
    files = {}
    for uid in unit_ids:
        u = ledger.one("SELECT * FROM units WHERE id = ?", (uid,))
        if u is None:
            raise ValueError(f"task {task_id} trỏ tới unit không có: {uid}")
        item = {"id": uid, "subject_kind": u["subject_kind"], "subject": u["subject"], "aspect": u["aspect"]}
        if u["basis"]:
            item["basis"] = json.loads(u["basis"])
        if u["origin"] == RELATION_ORIGIN:
            relation = item["basis"]["relation"]
            skill_paths = []
            for name in RELATION_SKILLS:
                if name in relation["defect_classes"]:
                    path = f"skills/{name}.md"
                    if path not in files:
                        files[path] = (SKILL_DIR / f"{name}.md").read_text()
                    skill_paths.append(f"/work/task/{path}")
            relation["read_before_testing"] = skill_paths
        if u["origin"] == BOUNDARY_ORIGIN:  # F53
            path = "skills/validation_missing.md"
            files.setdefault(path, (SKILL_DIR / "validation_missing.md").read_text())
            item["basis"]["boundary"]["read_before_testing"] = [f"/work/task/{path}"]
        if (item.get("basis") or {}).get("sequence"):  # F55
            path = "skills/state_transition.md"
            files.setdefault(path, (SKILL_DIR / "state_transition.md").read_text())
            item["basis"]["sequence"]["read_before_testing"] = [f"/work/task/{path}"]
        if u["expectation"]:
            ex = ledger.one("SELECT * FROM expectations WHERE id = ?", (u["expectation"],))
            if ex:
                item["expectation"] = {"id": ex["id"], "quote": ex["quote"], "kind": ex["kind"],
                                       "source": f"{ex['source_path']}:{ex['source_line'] or ''}".rstrip(":")}
        from ..human import human_answers  # F23
        answers = human_answers(ledger, uid)
        if answers:
            item["human_answer"] = answers
        from .clarify import answers_for  # F46
        cl = answers_for(ledger, uid)
        if cl:
            item["clarification"] = cl
        notes = _previous_notes(ledger, uid)
        if notes:
            item["notes"] = notes
        units.append(item)
    area = units and ledger.one("SELECT area FROM units WHERE id = ?", (unit_ids[0],))["area"]
    if area_map is None and area:
        row = ledger.one("SELECT map_path FROM areas WHERE id = ?", (area,))
        if row and row["map_path"] and Path(row["map_path"]).exists():  # F13: area map của Analyst
            files["area-map.md"] = Path(row["map_path"]).read_text(errors="replace")[:MAP_CHARS]
            area_map = "/work/task/area-map.md"
    out = {"task_id": task_id, "attempt": t["attempt"], "role": t["role"], "campaign": t["campaign"],
           "budget": json.loads(t["budget"] or "{}"), "area": {"id": area, "map": area_map},
           "units": units, "knowledge": knowledge or [], "data_zone": data_zone or {},
           **({"brief": _brief(ledger, t["campaign"])} if _brief(ledger, t["campaign"]) else {}),
           **_run_context(ledger, t["campaign"], {u["subject"] for u in units}),
           "outputs": ["task-result.json", "findings.jsonl", "tests/"]}
    if files:
        out["_files"] = files
    return out


def _run_context(ledger, campaign, ops):
    """F45: từ run thứ hai, task có `run`, `run_brief` và `history` theo operation của task."""
    from .. import runs as runmod
    from ..report.summary import tester_history
    from .intake import run_brief
    run = runmod.current(ledger, campaign)
    if not run or run["id"] == "r01":
        return {}
    rb = run_brief(ledger, campaign)
    hist = tester_history(ledger, campaign, ops, run["seq"])
    return {"run": run["id"], **({"run_brief": rb} if rb else {}), **({"history": hist} if hist else {})}


def _previous_notes(ledger, uid):
    """Kết luận chưa xong của các attempt trước (inconclusive, blocked) và lý do finding bị trả về (unit.reopened),
    để attempt mới không lặp lại."""
    back = [json.loads(r["payload"]) for r in ledger.query(
        "SELECT payload FROM events WHERE kind = 'unit.reopened' AND ref = ? ORDER BY seq", (uid,))]
    rows = ledger.query("SELECT payload, attempt FROM events WHERE kind = 'unit.concluded' AND ref = ? ORDER BY seq",
                        (uid,))
    notes = []
    for r in rows:
        p = json.loads(r["payload"])
        if p.get("status") in ("inconclusive", "blocked"):
            notes.append(f"attempt {r['attempt']}: {p['status']} ({p.get('reason_code')}) {p.get('note') or ''}".strip())
    notes += [f"{b.get('by', 'review')} returned finding {b['finding']}: {b['reason']}" for b in back]
    return "; ".join(notes)


def _brief(ledger, campaign):
    from .intake import task_brief  # F22
    return task_brief(ledger, campaign)


def write_task_dir(path, task):
    """Ghi task.json; file kèm (`_files`, ví dụ area map) ghi cạnh nó và không nằm trong task.json."""
    d = Path(path)
    d.mkdir(parents=True, exist_ok=True)
    task = dict(task)
    for name, text in (task.pop("_files", None) or {}).items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    (d / "task.json").write_text(json.dumps(task, ensure_ascii=False, indent=1))
    return d / "task.json"
