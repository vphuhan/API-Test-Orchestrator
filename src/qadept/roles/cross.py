"""Bước tổng hợp xuyên area (docs/features/F29-cross-area.md, phương án 2).

Khi mọi area của campaign đã có area map, một task Analyst cấp campaign đọc các area map (ngắn hơn code nhiều) và cạnh
nối giữa area (F29 phần 1), rồi sinh unit cho hành vi trải qua nhiều area: tham chiếu sang resource của area khác, xóa
hoặc đổi trạng thái ở area này làm hỏng object ở area kia, chuỗi nhiều bước qua nhiều area. Mỗi unit gắn vào area sở
hữu operation của nó; `basis.cross` ghi các area liên quan. Ingest dùng lại `analyst.ingest_analyst`."""
import json
from pathlib import Path

from ..ledger.ids import last_task_seq
from ..planning import areas as pa
from .analyst import _brief

ROLE = "analyst_cross"
MAX_UNITS = 15
MAP_CHARS = 5000


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def make_cross_task(ledger, campaign, budget, scope=None, actor="dispatcher"):
    """Một task mỗi campaign, khi mọi area trong phạm vi (ít nhất hai) đã có area map."""
    if ledger.one("SELECT 1 AS x FROM tasks WHERE campaign = ? AND role = ?", (campaign, ROLE)):
        return []
    rows = ledger.query("SELECT id, map_path FROM areas ORDER BY id")
    rows = [r for r in rows if scope is None or r["id"] in scope]
    if len(rows) < 2 or any(not r["map_path"] for r in rows):
        return []
    tid = f"t{last_task_seq(ledger) + 1:04d}"
    ledger.append("task.created", actor, {"id": tid, "campaign": campaign, "role": ROLE,
                                          "units": [r["id"] for r in rows], "budget": budget}, campaign=campaign)
    return [tid]


def build_cross_task(ledger, task_id, aspects):
    t = ledger.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None or t["role"] != ROLE:
        raise ValueError(f"không có task xuyên area {task_id}")
    ids = _j(t["units"], [])
    areas, op_area, files = [], {}, {}
    built = {}
    for aid in ids:
        a = ledger.one("SELECT * FROM areas WHERE id = ?", (aid,))
        ops = _j(a["operations"], []) if a else []
        built[aid] = {"id": aid, "name": a["name"] if a else aid, "operations": ops}
        for o in ops:
            op_area.setdefault(o, aid)
        units = ledger.query("SELECT aspect, status, COUNT(*) AS n FROM units WHERE area = ? GROUP BY aspect, status",
                             (aid,))
        areas.append({"id": aid, "name": built[aid]["name"], "operations": ops, "map": f"/work/task/maps/{aid}.md",
                      "units": [{k: u[k] for k in ("aspect", "status", "n")} for u in units]})
        if a and a["map_path"] and Path(a["map_path"]).exists():
            files[f"maps/{aid}.md"] = Path(a["map_path"]).read_text(errors="replace")[:MAP_CHARS]
    # cạnh nối theo trường tham chiếu và path (F29 phần 1); không có thông tin trường thì chỉ theo path
    from ..planning.spec import Operation
    ops = [Operation(o.split(" ", 1)[0], o.split(" ", 1)[1], (aid,), True, (), ()) for aid, b in built.items()
           for o in b["operations"]]
    edges = [{"areas": list(k), "weight": n} for k, n in sorted(pa.edges(ops, built).items(), key=lambda kv: -kv[1])]
    task = {"task_id": task_id, "attempt": t["attempt"], "role": ROLE, "campaign": t["campaign"],
            "budget": _j(t["budget"], {}), "areas": areas, "edges": edges[:30],
            # `area` để dùng lại ingest_analyst: mọi operation của các area; `op_area` gắn unit về area sở hữu
            "area": {"id": "__cross__", "name": "cross-area", "operations": sorted(op_area)}, "op_area": op_area,
            "cross": True, "max_units": MAX_UNITS, "aspects": [a for a in aspects if a in ("K4", "K5", "K6", "K7")],
            **({"brief": _brief(ledger, t["campaign"])} if _brief(ledger, t["campaign"]) else {}),
            "outputs": ["expectations.jsonl", "units.jsonl", "followup.md"], "_files": files}
    return task
