"""Campaign summary và lịch sử theo role (docs/features/F45-continuation.md mục 2.3, 2.4). Code, 0 token.

`before`: chỉ tính unit, finding, test tạo trước seq này (thường là seq bắt đầu run hiện tại), để role thấy những gì
các run trước đã làm, không lẫn việc của run đang chạy."""
import json
from pathlib import Path

from .. import runs as runmod

STATUSES = ("passed", "defect", "inconclusive", "blocked")
OPEN = ("inconclusive", "blocked")
TEXT = 240
HISTORY_CHARS = 12000


def _cut(s, n=TEXT):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _created(led, kind):
    """{ref: seq tạo} cho một loại event tạo."""
    return {r["ref"]: r["s"] for r in led.query(f"SELECT ref, MIN(seq) AS s FROM events WHERE kind = ? GROUP BY ref",
                                                (kind,))}


def _before(seqs, ref, before):
    s = seqs.get(ref)
    return before is None or (s is not None and s < before)


def _finding_reason(led, fid):
    """Lý do gần nhất khi finding bị trả về, bị Reviewer loại, hoặc người quyết."""
    r = led.one("SELECT kind, payload FROM events WHERE ref = ? AND kind IN ('finding.returned', 'finding.reviewed') "
                "ORDER BY seq DESC LIMIT 1", (fid,))
    if not r:
        return None
    p = json.loads(r["payload"])
    v = p.get("verdict")
    return _cut(f"{v + ': ' if v else ''}{p.get('reason') or ''}")


def _unit_rows(led, before):
    seqs = _created(led, "unit.created")
    return [u for u in led.query("SELECT * FROM units ORDER BY area, subject, aspect") if _before(seqs, u["id"], before)]


def _finding_rows(led, before):
    seqs = _created(led, "finding.drafted")
    return [f for f in led.query("SELECT * FROM findings ORDER BY id") if _before(seqs, f["id"], before)]


def _finding_item(led, f, units_by_id):
    us = [units_by_id[u] for u in json.loads(f["units"] or "[]") if u in units_by_id]
    item = {"id": f["id"], "title": _cut(f["title"], 160), "status": f["status"],
            "operations": sorted({u["subject"] for u in us}), "aspects": sorted({u["aspect"] for u in us}),
            "tests": json.loads(f["tests"] or "[]")[:3]}
    reason = _finding_reason(led, f["id"])
    if reason:
        item["reason"] = reason
    return item


def campaign_summary(led, campaign, before=None, areas=None):
    """Tóm tắt theo area. `areas`: chỉ các area này (None: mọi area có unit)."""
    units = _unit_rows(led, before)
    by_id = {u["id"]: u for u in units}
    findings = _finding_rows(led, before)
    area_rows = {a["id"]: a for a in led.query("SELECT * FROM areas")}
    out = {}
    for u in units:
        if areas is not None and u["area"] not in areas:
            continue
        a = out.setdefault(u["area"], {"operations": json.loads((area_rows.get(u["area"]) or {}).get("operations") or "[]"),
                                       "matrix": {}, "findings": [], "hypotheses": [], "open_units": [],
                                       "map_path": (area_rows.get(u["area"]) or {}).get("map_path")})
        st = u["status"] if u["status"] in STATUSES else "not_done"
        cell = a["matrix"].setdefault(u["aspect"], {})
        cell[st] = cell.get(st, 0) + 1
        concl = json.loads(u["conclusion"] or "{}")
        basis = json.loads(u["basis"] or "{}") if u["basis"] else {}
        if u["origin"] == "analyst" and basis.get("hypothesis"):
            a["hypotheses"].append({"unit": u["id"], "operation": u["subject"], "aspect": u["aspect"],
                                    "hypothesis": _cut(basis["hypothesis"]), "status": u["status"],
                                    **({"note": _cut(concl.get("note"))} if concl.get("note") else {})})
        if u["status"] in OPEN:
            a["open_units"].append({"unit": u["id"], "operation": u["subject"], "aspect": u["aspect"],
                                    "status": u["status"], "reason": concl.get("reason_code"),
                                    "note": _cut(concl.get("note"))})
    for f in findings:
        item = _finding_item(led, f, by_id)
        for aid in {by_id[x]["area"] for x in json.loads(f["units"] or "[]") if x in by_id}:
            if aid in out:
                out[aid]["findings"].append(item)
    for aid, a in out.items():
        done = {u["subject"] for u in units if u["area"] == aid and u["status"] in STATUSES}
        a["untouched_operations"] = [o for o in a["operations"] if o not in done]
    rs = runmod.runs(led, campaign)
    cost = led.one("SELECT COALESCE(SUM(cost_usd), 0) AS usd FROM sessions")["usd"]
    return {"campaign": campaign, "runs": [{"id": r["id"], "request": _cut(r["request"]), "brief": r["brief"]}
                                           for r in rs if before is None or r["seq"] < before],
            "cost_usd": round(cost or 0, 2), "areas": out}


def format_summary(s):
    """Bản cho người: một bảng ma trận mỗi area, rồi finding và unit dở."""
    L = [f"# Campaign {s['campaign']}: tóm tắt", "",
         "Run: " + "; ".join(f"{r['id']} ({r['request']})" for r in s["runs"]) + f". Chi phí {s['cost_usd']} USD.", ""]
    for aid, a in sorted(s["areas"].items()):
        L.append(f"## {aid}")
        aspects = sorted(a["matrix"])
        L.append("| Aspect | " + " | ".join(STATUSES + ("not_done",)) + " |")
        L.append("| --- " * (len(STATUSES) + 2) + "|")
        for asp in aspects:
            c = a["matrix"][asp]
            L.append(f"| {asp} | " + " | ".join(str(c.get(k, 0)) for k in STATUSES + ("not_done",)) + " |")
        if a["findings"]:
            L.append("")
            L.append("Finding: " + "; ".join(f"{f['id']} [{f['status']}] {f['title']}" for f in a["findings"]))
        if a["open_units"]:
            L.append("")
            L.append("Unit dở: " + "; ".join(f"{u['aspect']} {u['operation']} ({u['status']}, {u['reason']})"
                                            for u in a["open_units"]))
        if a["untouched_operations"]:
            L.append("")
            L.append("Operation chưa có kết luận: " + ", ".join(a["untouched_operations"]))
        L.append("")
    return "\n".join(L)


def _fit(obj, limit=HISTORY_CHARS):
    """Cắt các danh sách dài nhất cho tới khi JSON vừa trần ký tự; ghi tên danh sách bị cắt vào `truncated`."""
    cut = []
    while len(json.dumps(obj, ensure_ascii=False)) > limit:
        lists = [(k, v) for k, v in obj.items() if k != "truncated" and isinstance(v, list) and v]
        if not lists:
            break
        k, v = max(lists, key=lambda kv: len(json.dumps(kv[1], ensure_ascii=False)))
        obj[k] = v[: len(v) * 2 // 3]
        if k not in cut:
            cut.append(k)
    if cut:
        obj["truncated"] = cut
    return obj


def analyst_history(led, campaign, area_id, before):
    """Lịch sử của một area cho Analyst; area map run trước đọc ở `history/area-map.prev.md`."""
    a = campaign_summary(led, campaign, before, areas={area_id})["areas"].get(area_id)
    if not a:
        return None, {}
    files = {}
    if a.get("map_path") and Path(a["map_path"]).exists():
        files["history/area-map.prev.md"] = Path(a["map_path"]).read_text(errors="replace")[:8000]
    h = {"matrix": a["matrix"], "findings": a["findings"], "hypotheses": a["hypotheses"],
         "open_units": a["open_units"], "untouched_operations": a["untouched_operations"],
         **({"previous_map": "/work/task/history/area-map.prev.md"} if files else {})}
    return _fit(h), files


def _tests_for(led, ops, before, limit=8):
    seqs = _created(led, "test.added")
    out = []
    for t in led.query("SELECT name, units, kind, spec, last_result FROM tests ORDER BY name"):
        if not _before(seqs, t["name"], before) or not t["spec"]:
            continue
        subj = {r["subject"] for u in json.loads(t["units"] or "[]")
                for r in led.query("SELECT subject FROM units WHERE id = ?", (u,))}
        if subj & ops:
            out.append({"name": t["name"], "kind": t["kind"], "last_result": t["last_result"],
                        "spec": json.loads(t["spec"])})
        if len(out) >= limit:
            break
    return out


def tester_history(led, campaign, ops, before):
    """Theo operation của task: finding đã có, test đã chạy được (cách dựng dữ liệu), unit dở và note."""
    ops = set(ops)
    s = campaign_summary(led, campaign, before)
    findings = [f for a in s["areas"].values() for f in a["findings"] if set(f["operations"]) & ops]
    open_units = [u for a in s["areas"].values() for u in a["open_units"] if u["operation"] in ops]
    seen, uniq = set(), []
    for f in findings:
        if f["id"] not in seen:
            seen.add(f["id"])
            uniq.append(f)
    h = {"findings": uniq, "tests": _tests_for(led, ops, before), "open_units": open_units}
    return _fit(h) if any(h.values()) else None


def reviewer_history(led, campaign, ops, before, exclude=()):
    """Theo operation của lô: finding đã có (trạng thái, lý do trả về hoặc loại)."""
    ops, exclude = set(ops), set(exclude)
    s = campaign_summary(led, campaign, before)
    seen, items = set(), []
    for a in s["areas"].values():
        for f in a["findings"]:
            if f["id"] in seen or f["id"] in exclude or not (set(f["operations"]) & ops):
                continue
            seen.add(f["id"])
            items.append(f)
    return _fit({"findings": items}) if items else None
