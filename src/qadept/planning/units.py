"""Sinh skeleton unit cho một area (docs/arch/05-work-and-state.md mục 1, docs/features/F04-skeleton-units.md).

W0 chỉ có K3 (quyền theo vai trò) và K5 (vòng đời). Các aspect khác thêm ở F12.
"""
import re

from ..ledger.ids import unit_id

DETAIL_RE = re.compile(r"^(?P<coll>.+)/\{[^/}]+\}$")


def resources(ops):
    """Collection có POST, và path chi tiết collection/{x} có GET cùng PUT, PATCH hoặc DELETE."""
    by_path = {}
    for o in ops:
        by_path.setdefault(o.path, set()).add(o.method)
    out = []
    for path, methods in by_path.items():
        m = DETAIL_RE.match(path)
        if not m or "GET" not in methods or not methods & {"PUT", "PATCH", "DELETE"}:
            continue
        coll = m.group("coll")
        if "POST" in by_path.get(coll, set()):
            out.append({"collection": coll, "detail": path,
                        "methods": sorted(by_path[coll] | methods)})
    return sorted(out, key=lambda r: r["collection"])


def skeleton(department, area_id, ops, aspects=("K3", "K5")):
    """List payload `unit.created` cho các operation của một area."""
    units = []
    if "K3" in aspects:
        for o in ops:
            if o.secured:
                units.append({"id": unit_id(department, "operation", o.subject, "K3"), "area": area_id,
                              "subject_kind": "operation", "subject": o.subject, "aspect": "K3", "origin": "skeleton"})
    if "K5" in aspects:
        for r in resources(ops):
            units.append({"id": unit_id(department, "resource", r["collection"], "K5"), "area": area_id,
                          "subject_kind": "resource", "subject": r["collection"], "aspect": "K5", "origin": "skeleton",
                          "basis": {"detail": r["detail"], "methods": r["methods"]}})
    return units
