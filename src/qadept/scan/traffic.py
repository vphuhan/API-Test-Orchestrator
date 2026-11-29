"""Rà traffic tất định (docs/features/F18-traffic-review.md): 5xx đã lộ mà chưa ai báo thành triage unit."""
import json
from pathlib import Path

from ..ledger.ids import unit_id
from ..report.repro import repro_steps
from .common import TRIAGE_PRIORITY, WRITES, OpMatcher, account_by_header, area_of_ops

ACTOR = "traffic"
PROXY_MARKERS = ("qa_proxy", "bench-proxy")


def _entries(path):
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def _covered_ops(led, matcher):
    """Operation đã có finding (mọi trạng thái) với bước hỏng 5xx, hoặc đã có unit của Scanner hay traffic."""
    ops = set()
    for f in led.query("SELECT * FROM findings"):
        for s in repro_steps(led, f):
            if s["status"] is not None and int(s["status"]) >= 500:
                op = matcher.match(s["method"], s["actual_path"] or s["path"])
                ops.add(op or f"{s['method']} {s['path']}")
    for u in led.query("SELECT subject FROM units WHERE origin IN ('scanner', 'traffic')"):
        ops.add(u["subject"])
    return ops


def review_traffic(led, campaign, department, traffic_path, areas=None, accounts=None, base_path="", max_units=10):
    """Trả số triage unit mới; None khi campaign đã rà."""
    if led.one("SELECT 1 AS x FROM events WHERE kind = 'traffic.reviewed' AND json_extract(payload, '$.campaign') = ?",
               (campaign,)):
        return None
    op_area = area_of_ops(led, areas)
    matcher = OpMatcher(op_area, base_path)
    covered = _covered_ops(led, matcher)
    groups = {}
    for e in _entries(traffic_path):
        st = e.get("status")
        if e.get("internal") or not isinstance(st, int) or st < 500:
            continue
        body = str(e.get("resp_body") or "")
        if any(m in body[:200] for m in PROXY_MARKERS):
            continue
        method = (e.get("method") or "").upper()
        op = matcher.match(method, e.get("target") or "")
        if op is None or op not in op_area:
            continue
        key = (op, st)
        req = str(e.get("req_body") or "")
        size = len(e.get("target") or "") + len(req)
        g = groups.get(key)
        if g is None or size < g["_size"]:
            acc = e.get("account") or account_by_header(accounts, e.get("req_headers"))
            groups[key] = {**(g or {"count": 0}), "_size": size, "example": {
                "method": method, "path": e.get("target"), "body": req[:300], "account": acc, "status": st,
                "response": body[:300]}}
        groups[key]["count"] = groups[key].get("count", 0) + 1
    new, skipped = [], {"covered": 0, "over_cap": 0}
    with led.transaction():
        for (op, st), g in sorted(groups.items(), key=lambda kv: -kv[1]["count"]):
            if op in covered:
                skipped["covered"] += 1
                continue
            if len(new) >= max_units:
                skipped["over_cap"] += 1
                continue
            ex = g["example"]
            aspect = "K2" if ex["method"] in WRITES and ex["body"] else "K1"
            uid = unit_id(department, "operation", op, aspect, f"traffic:{st}")
            if led.one("SELECT 1 AS x FROM units WHERE id = ?", (uid,)):
                skipped["covered"] += 1
                continue
            led.append("unit.created", ACTOR, {"id": uid, "area": op_area[op], "subject_kind": "operation",
                                               "subject": op, "aspect": aspect, "origin": "traffic",
                                               "priority": TRIAGE_PRIORITY,
                                               "basis": {"traffic": {"count": g["count"], "example": ex}}},
                       campaign=campaign)
            led.append("unit.status", ACTOR, {"id": uid, "status": "ready"}, campaign=campaign)
            covered.add(op)
            new.append(uid)
        led.append("traffic.reviewed", ACTOR, {"campaign": campaign, "path": str(traffic_path), "groups": len(groups),
                                               "units": new, **skipped}, campaign=campaign)
    return len(new)
