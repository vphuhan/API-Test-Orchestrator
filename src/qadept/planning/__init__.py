"""Planning bằng code, 0 token: area và skeleton unit (docs/features/F04-skeleton-units.md)."""
from collections import Counter

from . import areas as _areas
from . import spec as _spec
from . import units as _units


def plan_skeleton(ledger, department, spec, area_ids=None, aspects=("K3", "K5"), actor="planning", sizing=False):
    """Ghi area và skeleton unit còn thiếu vào ledger, chuyển unit mới sang `ready`.

    `area_ids`: chỉ lập cho các area này (None: mọi area). Chạy lại không sinh event thừa.
    `sizing`: gộp hoặc tách area cho vừa 5 đến 15 operation (F12); `area_ids` khi đó nhận cả id area theo tag.
    Trả {"areas": [...], "new_units": n, "counts": {(area, aspect): n}}.
    """
    ops = _spec.operations(spec)
    built = _areas.build(ops)
    if sizing:
        built = _areas.size(built, ops)
        if area_ids is not None:  # id theo tag cũ thành area chứa nó
            alias = {}
            for aid, a in built.items():
                for p in a.get("parts", []):
                    alias.setdefault(p, []).append(aid)  # area theo tag bị tách thì gồm mọi phần
            area_ids = list(dict.fromkeys(x for a in area_ids for x in ([a] if a in built else alias.get(a, [a]))))
    if area_ids is not None:
        unknown = set(area_ids) - set(built)
        if unknown:
            raise ValueError(f"area không có trong spec: {sorted(unknown)}; có: {sorted(built)}")
    have_areas = {r["id"] for r in ledger.query("SELECT id FROM areas")}
    have_units = {r["id"] for r in ledger.query("SELECT id FROM units")}
    counts, new = Counter(), 0
    chosen = [a for a in built.values() if area_ids is None or a["id"] in area_ids]
    for a in chosen:
        if a["id"] not in have_areas:
            ledger.append("area.created", actor, a)
        aops = [o for o in ops if o.subject in set(a["operations"])]
        for u in _units.skeleton(department, a["id"], aops, aspects):
            counts[(a["id"], u["aspect"])] += 1
            if u["id"] in have_units:
                continue
            ledger.append("unit.created", actor, u)
            ledger.append("unit.status", actor, {"id": u["id"], "status": "ready"})
            have_units.add(u["id"])
            new += 1
    return {"areas": [a["id"] for a in chosen], "new_units": new, "counts": dict(counts)}
