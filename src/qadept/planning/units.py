"""Sinh skeleton unit cho một area (docs/arch/05-work-and-state.md mục 1, docs/features/F04-skeleton-units.md).

K3 (quyền theo vai trò), K5 (vòng đời) từ W0; K1 (hợp đồng), K2 (kiểm tra dữ liệu), K4 (cô lập phạm vi), K6 (quan hệ và
toàn vẹn) từ F12 (docs/features/F12-areas-aspects.md mục 2.3). K7 do Analyst sinh.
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


SCOPE_SUFFIXES = ("groupid", "orgid", "organizationid", "tenantid", "workspaceid", "teamid",
                  "accountid", "projectid", "ownerid", "userid", "createdby")


def _norm(name):
    return name.replace("_", "").replace("-", "").lower()


def scope_fields(fields):
    return sorted({f for f in fields if _norm(f).endswith(SCOPE_SUFFIXES)})


def ref_fields(fields):
    out = set()
    for f in fields:
        n = _norm(f)
        if n not in ("id", "ids") and n.endswith(("id", "ids")) and not n.endswith(SCOPE_SUFFIXES):
            out.add(f)
    return sorted(out)


def _resource_fields(r, ops):
    """Trường của resource: response của GET chi tiết, body của POST collection và của PUT/PATCH chi tiết."""
    resp, body = set(), set()
    for o in ops:
        if o.path == r["detail"] and o.method == "GET":
            resp.update(o.response_fields)
        if (o.path == r["collection"] and o.method == "POST") or (o.path == r["detail"] and o.method in ("PUT", "PATCH")):
            body.update(o.body_fields)
            resp.update(o.response_fields)
    return resp, body


def skeleton(department, area_id, ops, aspects=("K3", "K5")):
    """List payload `unit.created` cho các operation của một area."""
    units = []

    def op_unit(o, aspect, basis=None):
        u = {"id": unit_id(department, "operation", o.subject, aspect), "area": area_id, "subject_kind": "operation",
             "subject": o.subject, "aspect": aspect, "origin": "skeleton"}
        return {**u, "basis": basis} if basis else u

    def res_unit(r, aspect, basis):
        return {"id": unit_id(department, "resource", r["collection"], aspect), "area": area_id,
                "subject_kind": "resource", "subject": r["collection"], "aspect": aspect, "origin": "skeleton",
                "basis": {"detail": r["detail"], "methods": r["methods"], **basis}}
    if "K1" in aspects:
        units += [op_unit(o, "K1", {"owner": "scanner"}) for o in ops]
    if "K2" in aspects:
        units += [op_unit(o, "K2", {"fields": list(o.body_fields)}) for o in ops if o.body_fields]
    if "K3" in aspects:
        for o in ops:
            if o.secured:
                units.append({"id": unit_id(department, "operation", o.subject, "K3"), "area": area_id,
                              "subject_kind": "operation", "subject": o.subject, "aspect": "K3", "origin": "skeleton"})
    res = resources(ops)
    if "K5" in aspects:
        units += [res_unit(r, "K5", {}) for r in res]
    for r in res:
        resp, body = _resource_fields(r, ops)
        if "K4" in aspects and scope_fields(resp | body):
            units.append(res_unit(r, "K4", {"scope_fields": scope_fields(resp | body)}))
        if "K6" in aspects and ref_fields(body):
            units.append(res_unit(r, "K6", {"ref_fields": ref_fields(body)}))
    return units
