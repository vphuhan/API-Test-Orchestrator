"""Dữ liệu JSON cho UI (F38): chỉ đọc ledger, dùng lại hàm của report; hai thao tác ghi gọi hàm của F22, F23."""
import json
from collections import Counter, defaultdict

from ..human import answer, open_decisions
from ..report.kind import REACH_LABEL, REACH_ORDER, classify, groups, last_review
from ..report.reporter import campaign_data
from ..report.repro import failing_response, failing_step, repro_script, repro_steps, step_request
from ..roles import intake

UNIT_ORDER = ("passed", "defect", "inconclusive", "blocked", "ready", "in_progress", "new", "dropped", "stale")


def _j(s, d=None):
    try:
        return json.loads(s) if s else d
    except ValueError:
        return d


def _brief_id(led, cid):
    row = led.one("SELECT payload FROM events WHERE kind = 'campaign.created' AND ref = ?", (cid,))
    return (_j(row["payload"], {}) or {}).get("brief") if row else None


def campaigns(led):
    out = []
    for c in led.query("SELECT * FROM campaigns ORDER BY started DESC"):
        _, sessions, units, findings = campaign_data(led, c["id"])
        st = Counter(u["status"] for u in units)
        ok = [f for f in findings if f["status"] in ("accepted", "verified")]
        kinds = Counter(classify(f, repro_steps(led, f))["kind"] for f in ok)
        out.append({"id": c["id"], "goal": c["goal"], "status": c["status"], "started": c["started"],
                    "ended": c["ended"], "brief": _brief_id(led, c["id"]),
                    "cost_usd": round(sum(s["cost_usd"] or 0 for s in sessions), 3), "units": len(units),
                    "unit_status": {k: st[k] for k in UNIT_ORDER if st[k]}, "findings": len(findings),
                    "verified": len(ok), "logic": kinds["logic"], "robustness": kinds["robustness"]})
    return out


def _finding(led, f, units_by_id):
    d = _j(f["detail"], {}) or {}
    steps = repro_steps(led, f)
    fs = failing_step(steps)
    cl = classify(f, steps)
    r = last_review(led, f["id"])
    v = led.one("SELECT payload FROM events WHERE kind = 'finding.verified' AND ref = ? ORDER BY seq DESC LIMIT 1",
                (f["id"],))
    subj = [units_by_id.get(u) for u in _j(f["units"], []) or []]
    subj = [u for u in subj if u]
    good = f["status"] in ("accepted", "verified")
    return {"id": f["id"], "title": f["title"], "status": f["status"], "confidence": r.get("confidence") or
            f["confidence"], "kind": cl["kind"], "reach": cl["reach"], "reach_label": REACH_LABEL[cl["reach"]],
            "reporter": "Scanner" if d.get("origin") == "scanner" else "Tester",
            "area": ", ".join(sorted({u["area"] for u in subj})), "aspect": ", ".join(sorted({u["aspect"] for u in subj})),
            "units": [f"{u['aspect']} {u['subject']}" for u in subj],
            "request": step_request(fs) if fs else "", "expected": d.get("expected"), "observed": f["observed"],
            "expect_from": d.get("expect_from"), "quote": d.get("quote"), "code": d.get("code"),
            "steps": steps, "response": failing_response(led, f, steps) if good else None,
            "script": repro_script(led, f) if good else "",
            "verifier": (_j(v["payload"], {}) or {}).get("reason") if v else None,
            "retest": _retest(led, f["id"]),
            "review": {k: r.get(k) for k in ("verdict", "classification", "confidence", "reason", "merge_with")} if r
            else None, "note": f["note"]}


def _retest(led, fid):
    from ..verify.retest import latest_retest  # F25
    r = latest_retest(led, fid)
    return {"result": r["result"], "label": r.get("label"), "runs": r.get("runs")} if r else None


def campaign(led, cid):
    c, sessions, units, findings = campaign_data(led, cid)
    units_by_id = {u["id"]: u for u in led.query("SELECT * FROM units")}
    fs = [_finding(led, f, units_by_id) for f in findings]
    by_id = {f["id"]: f for f in fs}
    reviews = {f["id"]: last_review(led, f["id"]) for f in findings}
    ok = ("accepted", "verified")
    gs = []
    for g in groups(findings, reviews):
        head = sorted(g, key=lambda f: (f["status"] not in ok, f["id"]))[0]
        gs.append({"ids": [x["id"] for x in sorted(g, key=lambda f: f["id"] != head["id"])],
                   "kind": by_id[head["id"]]["kind"], "reach": by_id[head["id"]]["reach"],
                   "verified": head["status"] in ok})
    sec = {"logic": [g for g in gs if g["verified"] and g["kind"] == "logic"],
           "robustness": sorted([g for g in gs if g["verified"] and g["kind"] == "robustness"],
                                key=lambda g: REACH_ORDER.index(g["reach"])),
           "other": [g for g in gs if not g["verified"]]}
    grid = defaultdict(Counter)
    for u in units:
        grid[(u["area"], u["aspect"])][u["status"]] += 1
    st = Counter(u["status"] for u in units)
    b = _brief_id(led, cid)
    return {"id": cid, "goal": c["goal"], "status": c["status"], "started": c["started"], "ended": c["ended"],
            "brief": ({"id": b, **intake.briefs(led)[b]["brief"]} if b and b in intake.briefs(led) else None),
            "cost_usd": round(sum(s["cost_usd"] or 0 for s in sessions), 3),
            "unit_status": {k: st[k] for k in UNIT_ORDER if st[k]},
            "coverage": [{"area": a, "aspect": asp, **dict(cnt)} for (a, asp), cnt in sorted(grid.items())],
            "units": [{"id": u["id"], "area": u["area"], "aspect": u["aspect"], "subject": u["subject"],
                       "status": u["status"], "origin": u["origin"], "priority": u["priority"],
                       "reason": (_j(u["conclusion"], {}) or {}).get("reason_code"),
                       "note": (_j(u["conclusion"], {}) or {}).get("note")} for u in units],
            "findings": by_id, "sections": sec,
            "sessions": [{k: s[k] for k in ("id", "role", "task", "cost_usd", "exit_code", "turns")
                          if k in s} for s in sessions]}


def queue(led):
    return [{k: d[k] for k in ("id", "status", "aspect", "resource", "question", "default", "resolution", "actor",
                               "units")} for d in open_decisions(led, True)]


def briefs(led):
    return [{"id": k, "status": b["status"], "request": b["request"], "approved_by": b.get("approved_by"),
             "cost_usd": b.get("cost_usd"), **b["brief"]} for k, b in intake.briefs(led).items()]


def decide(led, input_dir, body):
    did, text = (body or {}).get("id"), (body or {}).get("answer")
    if not did or not (text or "").strip():
        raise ValueError("cần id và answer")
    n = answer(led, did, text, input_dir, by=(body.get("by") or "ui"))
    return {"id": did, "reopened": n}


def approve_brief(led, body):
    bid = (body or {}).get("id")
    if not bid:
        raise ValueError("cần id")
    intake.approve(led, bid, (body.get("by") or "ui"))
    return {"id": bid, "status": "approved"}
