"""Planning bằng code, 0 token: area và skeleton unit (docs/features/F04-skeleton-units.md)."""
from collections import Counter

from . import areas as _areas
from . import boundaries as _boundaries
from . import relations as _relations
from . import spec as _spec
from . import units as _units


def plan_skeleton(ledger, department, spec, area_ids=None, aspects=("K3", "K5"), actor="planning", sizing=False,
                  relation_limit=0, boundary_limit=0):
    """Ghi area và skeleton unit còn thiếu vào ledger, chuyển unit mới sang `ready`.

    `area_ids`: chỉ lập cho các area này (None: mọi area). Chạy lại không sinh event thừa.
    `sizing`: gộp hoặc tách area cho vừa 5 đến 15 operation (F12); `area_ids` khi đó nhận cả id area theo tag.
    `relation_limit`: trần số unit quan hệ mỗi area (F52); 0 là tắt.
    `boundary_limit`: trần số unit giá trị biên mỗi area (F53); 0 là tắt.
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
    existing = ledger.query("SELECT id, area, aspect, origin FROM units")
    have_units = {r["id"] for r in existing}
    relation_counts = Counter(r["area"] for r in existing if r["origin"] == _relations.ORIGIN)
    targets = _relations.targets(ops) if relation_limit else {}
    counts, new = Counter(), 0
    chosen = [a for a in built.values() if area_ids is None or a["id"] in area_ids]
    if relation_limit:
        chosen_ids = {a["id"] for a in chosen}
        counts.update((r["area"], r["aspect"]) for r in existing if r["origin"] == _relations.ORIGIN
                      and r["area"] in chosen_ids and r["aspect"] in aspects)
    for a in chosen:
        if a["id"] not in have_areas:
            ledger.append("area.created", actor, a)
        aops = [o for o in ops if o.subject in set(a["operations"])]
        units = _units.skeleton(department, a["id"], aops, aspects)
        if targets and relation_counts[a["id"]] < relation_limit:
            for unit in _relations.units(department, a["id"], aops, targets, aspects):
                if unit["id"] not in have_units:
                    units.append(unit)
                    relation_counts[a["id"]] += 1
                    if relation_counts[a["id"]] >= relation_limit:
                        break
        if boundary_limit:  # F53
            have_b = sum(1 for r in existing if r["origin"] == _boundaries.ORIGIN and r["area"] == a["id"])
            for unit in _boundaries.units(department, a["id"], aops, spec, aspects, boundary_limit - have_b):
                if unit["id"] not in have_units:
                    units.append(unit)
        for u in units:
            counts[(a["id"], u["aspect"])] += 1
            if u["id"] in have_units:
                continue
            with ledger.transaction():
                ledger.append("unit.created", actor, u)
                ledger.append("unit.status", actor, {"id": u["id"], "status": "ready"})
            have_units.add(u["id"])
            new += 1
    return {"areas": [a["id"] for a in chosen], "new_units": new, "counts": dict(counts)}
