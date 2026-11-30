"""Role Reviewer: lô finding đã verified, context sạch (docs/features/F15-reviewer.md, docs/arch/09-quality.md mục 2).

- `make_review_tasks`: gom finding `verified` chưa thuộc task Reviewer nào thành lô tối đa `batch` finding cùng area.
  `tasks.units` của task Reviewer chứa id finding.
- `build_review_task`: task.json mang đủ bằng chứng (finding, test, lần chạy lại của Verifier, phép kiểm), không mang
  ghi chú của Tester.
- `ingest_reviewer`: kiểm `review.json` toàn bộ trước khi ghi, áp trần độ tin theo bằng chứng, ghi `finding.reviewed`.
"""
import hashlib
import json
from pathlib import Path

from .. import contracts
from ..ledger.ids import last_task_seq

ROLE = "reviewer"
VERDICTS = ("accept", "reject", "return")
UNIT_VERDICTS = ("ok", "weak")
CLASSES = ("api_bug", "test_error", "environment", "docs_unclear")
LEVELS = ("low", "medium", "high")


# ---- gom lô
def _reviewed_or_queued(ledger, campaign):
    used = set()
    for t in ledger.query("SELECT units, status, attempt FROM tasks WHERE campaign = ? AND role = ?", (campaign, ROLE)):
        used.update(json.loads(t["units"] or "[]"))
    return used


def _area_of(ledger, finding):
    units = json.loads(finding["units"] or "[]")
    u = units and ledger.one("SELECT area FROM units WHERE id = ?", (units[0],))
    return (u and u["area"]) or "-"


def pending(ledger, campaign):
    used = _reviewed_or_queued(ledger, campaign)
    return [f for f in ledger.query("SELECT * FROM findings WHERE status = 'verified' ORDER BY id")
            if f["id"] not in used and _origin(f) != "scanner"]  # F17: finding thẳng của Scanner không qua LLM


def _origin(f):
    try:
        return (json.loads(f["detail"] or "{}") or {}).get("origin")
    except ValueError:
        return None


def pending_passed(ledger, campaign, sample):
    """Mẫu unit `passed` chưa từng vào task Reviewer, theo area: ceil(sample * số passed của area), chọn ổn định theo
    mã unit (arch/09 mục 3.3). Trả {area: [unit id]}."""
    if not sample:
        return {}
    used = _reviewed_or_queued(ledger, campaign)
    by_area = {}
    for u in ledger.query("SELECT id, area FROM units WHERE status = 'passed' ORDER BY id"):
        by_area.setdefault(u["area"], []).append(u["id"])
    out = {}
    for area, ids in by_area.items():
        if any(i in used for i in ids):
            continue  # area này đã được lấy mẫu
        k = max(1, -(-int(len(ids) * sample * 100) // 100))
        out[area] = sorted(ids, key=lambda i: hashlib.sha1(i.encode()).hexdigest())[:k]
    return out


def make_review_tasks(ledger, campaign, budget, batch=10, actor="dispatcher", sample=0.0):
    by_area = {}
    for f in pending(ledger, campaign):
        by_area.setdefault(_area_of(ledger, f), []).append(f["id"])
    extra = pending_passed(ledger, campaign, sample)
    n = last_task_seq(ledger)
    new = []
    for area in sorted(set(by_area) | set(extra)):
        ids = by_area.get(area, [])
        chunks = [ids[i:i + batch] for i in range(0, len(ids), batch)] or [[]]
        chunks[0] = chunks[0] + extra.get(area, [])  # mẫu passed đi cùng lô đầu của area
        for chunk in chunks:
            n += 1
            tid = f"t{n:04d}"
            ledger.append("task.created", actor, {"id": tid, "campaign": campaign, "role": ROLE,
                                                  "units": chunk, "budget": budget}, campaign=campaign)
            new.append(tid)
    return new


# ---- task.json
def _container_path(path, mounts):
    if not path:
        return None
    p = Path(path).resolve()
    for host, target in mounts:
        if host:
            h = Path(host).resolve()
            if p == h or h in p.parents:
                return str(Path(target) / p.relative_to(h))
    return None


def _verifier_payload(ledger, fid):
    rows = ledger.query("SELECT payload FROM events WHERE kind = 'finding.verified' AND ref = ? ORDER BY seq DESC "
                        "LIMIT 1", (fid,))
    return json.loads(rows[0]["payload"]) if rows else {}


def build_review_task(ledger, task_id, mounts=()):
    """`mounts`: [(thư mục host, đường dẫn trong container)] để đổi `quote_file` sang đường dẫn Reviewer mở được."""
    t = ledger.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None or t["role"] != ROLE:
        raise ValueError(f"không có task reviewer {task_id}")
    items, passed = [], []
    for fid in json.loads(t["units"] or "[]"):
        f = ledger.one("SELECT * FROM findings WHERE id = ?", (fid,))
        if f is None:
            u = ledger.one("SELECT * FROM units WHERE id = ?", (fid,))
            if u is None:
                raise ValueError(f"task {task_id} trỏ tới finding hoặc unit không có: {fid}")
            passed.append(_passed_item(ledger, u))
            continue
        d = json.loads(f["detail"] or "{}")
        v = _verifier_payload(ledger, fid)
        checks = v.get("checks") or {}
        test_name = v.get("test") or (json.loads(f["tests"] or "[]") or [None])[0]
        trow = test_name and ledger.one("SELECT kind, spec FROM tests WHERE name = ?", (test_name,))
        units = [ledger.one("SELECT subject, aspect FROM units WHERE id = ?", (u,))
                 for u in json.loads(f["units"] or "[]")]
        items.append({
            "id": fid, "title": f["title"], "expected": d.get("expected"), "observed": f["observed"],
            "expect_from": d.get("expect_from"), "quote": d.get("quote"), "code": d.get("code"),
            "quote_file": _container_path((checks.get("quote") or {}).get("file"), mounts),
            "units": [f"{u['aspect']} {u['subject']}" for u in units if u],
            "test": {"name": test_name, "kind": trow and trow["kind"], "spec": json.loads(trow["spec"]) if trow and trow["spec"] else None},
            "rerun": v.get("rerun_record"), "checks": checks})
    out = {"task_id": task_id, "attempt": t["attempt"], "role": ROLE, "campaign": t["campaign"],
           "budget": json.loads(t["budget"] or "{}"), "findings": items, "passed_sample": passed,
           "outputs": ["review.json"]}
    from .. import runs as runmod  # F45: từ run thứ hai, finding đã có trên cùng operation
    run = runmod.current(ledger, t["campaign"])
    if run and run["id"] != "r01":
        from ..report.summary import reviewer_history
        ops = {u.split(" ", 1)[1] for it in items for u in it["units"] if " " in u}
        hist = reviewer_history(ledger, t["campaign"], ops, run["seq"], exclude={it["id"] for it in items})
        out["run"] = run["id"]
        if hist:
            out["history"] = hist
    return out


def _passed_item(ledger, u):
    concl = json.loads(u["conclusion"] or "{}")
    tests = []
    for name in concl.get("tests") or []:
        r = ledger.one("SELECT kind, spec, last_result FROM tests WHERE name = ?", (name,))
        if r:
            tests.append({"name": name, "kind": r["kind"], "last_result": r["last_result"],
                          "spec": json.loads(r["spec"]) if r["spec"] else None})
    ex = u["expectation"] and ledger.one("SELECT quote, source_path, kind FROM expectations WHERE id = ?",
                                         (u["expectation"],))
    return {"unit": u["id"], "subject": u["subject"], "aspect": u["aspect"],
            "expectation": dict(ex) if ex else None, "note": concl.get("note"), "tests": tests}


# ---- ingest
def ceiling(checks, expect_from):
    """Độ tin cao nhất bằng chứng cho phép (F15 mục 2.3)."""
    if (checks.get("rerun") or {}).get("result") not in (None, "ok") or \
            (checks.get("status") or {}).get("result") == "mismatch":
        return "low"
    q = (checks.get("quote") or {}).get("result")
    if expect_from in ("docs", "spec") and q == "found":
        return "high"
    if q == "near":  # câu trích lệch chữ so với nguồn: Reviewer phải đọc nguồn, không lên high
        return "medium"
    if expect_from == "rfc":
        return "high"
    if expect_from in ("tests", "common-sense", "standard") or q in ("found", "unchecked", None):
        return "medium"
    return "low"


def validate_units(rows, unit_ids):
    errs, seen = [], set()
    for r in rows:
        if r["unit"] not in unit_ids:
            errs.append(f"unit {r['unit']}: không thuộc mẫu")
        elif r.get("verdict") not in UNIT_VERDICTS:
            errs.append(f"unit {r['unit']}: verdict phải thuộc {UNIT_VERDICTS}")
        elif not (r.get("reason") or "").strip():
            errs.append(f"unit {r['unit']}: thiếu reason")
        seen.add(r["unit"])
    return errs + [f"unit {u}: chưa có phán quyết" for u in unit_ids if u not in seen]


def validate_review(rows, ids):
    if not isinstance(rows, list):
        return ["review.json phải là một list"]
    errs, seen = [], {}
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or not r.get("id"):
            errs.append(f"mục {i}: thiếu id")
            continue
        if r["id"] not in ids:
            errs.append(f"{r['id']}: không thuộc lô")
            continue
        if r["id"] in seen:
            errs.append(f"{r['id']}: có hai mục")
        seen[r["id"]] = r
        if r.get("verdict") not in VERDICTS:
            errs.append(f"{r['id']}: verdict phải thuộc {VERDICTS}")
        if not (r.get("reason") or "").strip():
            errs.append(f"{r['id']}: thiếu reason")
        if r.get("classification") not in CLASSES:
            errs.append(f"{r['id']}: classification phải thuộc {CLASSES}")
        if r.get("confidence") not in LEVELS:
            errs.append(f"{r['id']}: confidence phải thuộc {LEVELS}")
        for m in r.get("merge_with") or []:
            if m not in ids or m == r["id"]:
                errs.append(f"{r['id']}: merge_with {m} không thuộc lô")
    errs += [f"{i}: chưa có phán quyết" for i in ids if i not in seen]
    return errs


def ingest_reviewer(ledger, task, out_dir, actor="ingest", reopen_weak=True):
    tid, att = task["task_id"], task["attempt"]
    row = ledger.one("SELECT attempt FROM tasks WHERE id = ?", (tid,))
    if row is None:
        return {"ok": False, "errors": [f"không có task {tid}"]}
    if row["attempt"] != att:
        return {"ok": False, "stale": True, "errors": [f"attempt {att} đã cũ (hiện tại {row['attempt']})"]}
    rows, err = contracts.read_json(Path(out_dir) / "review.json")
    if err:
        return {"ok": False, "errors": [err]}
    by_id = {f["id"]: f for f in task["findings"]}
    if not isinstance(rows, list):
        return {"ok": False, "errors": ["review.json phải là một list"]}
    unit_rows = [r for r in rows if isinstance(r, dict) and r.get("unit") and not r.get("id")]
    rows = [r for r in rows if r not in unit_rows]
    errs = validate_review(rows, set(by_id))
    errs += validate_units(unit_rows, {p["unit"] for p in task.get("passed_sample") or []})
    if errs:
        return {"ok": False, "errors": errs}
    counts = {v: 0 for v in VERDICTS}
    with ledger.transaction():
        for r in rows:
            f = by_id[r["id"]]
            cap = ceiling(f.get("checks") or {}, f.get("expect_from"))
            final = min(r["confidence"], cap, key=LEVELS.index)
            ledger.append("finding.reviewed", actor, {
                "id": r["id"], "task": tid, "verdict": r["verdict"], "classification": r["classification"],
                "confidence": final, "confidence_reviewer": r["confidence"], "confidence_cap": cap,
                "reason": r["reason"].strip(), "merge_with": r.get("merge_with") or []}, campaign=task.get("campaign"))
            counts[r["verdict"]] += 1
        weak = 0
        for r in unit_rows:
            ledger.append("unit.reviewed", actor, {"id": r["unit"], "task": tid, "verdict": r["verdict"],
                                                   "reason": r["reason"].strip()}, campaign=task.get("campaign"))
            if r["verdict"] == "weak":
                weak += 1
                if reopen_weak:  # test yếu: unit về ready để Tester làm lại (arch/09 mục 3.3)
                    ledger.append("unit.status", actor, {"id": r["unit"], "status": "ready"},
                                  campaign=task.get("campaign"))
    return {"ok": True, "errors": [], "units": len(unit_rows), "tests": 0, "findings": len(rows), "verdicts": counts,
            "weak_passed": weak}
