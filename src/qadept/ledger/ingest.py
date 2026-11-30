"""Nạp output của session Tester vào ledger (docs/tech/03-contracts.md, docs/features/F05-task-contract.md).

Kiểm toàn bộ trước rồi mới ghi; sai thì không ghi gì. Tên trong ledger có tiền tố để không trùng giữa các task:
test `<task>/<tên>`, finding `<task>.a<attempt>.<id kit>`.
"""
import json
from pathlib import Path

from .. import contracts


def load_findings(out_dir):
    """findings.jsonl của kit: nhiều dòng cùng id, dòng sau ghi đè trường của dòng trước."""
    f = Path(out_dir) / "findings.jsonl"
    rows = {}
    if f.exists():
        for line in f.read_text(errors="replace").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("id"):
                rows[r["id"]] = {**rows.get(r["id"], {}), **{k: v for k, v in r.items() if v is not None}}
    return rows


def last_results(out_dir):
    last = {}
    for sub in ("tests", "scenarios"):
        f = Path(out_dir) / sub / "results.jsonl"
        for line in (f.read_text(errors="replace").splitlines() if f.exists() else []):
            try:
                r = json.loads(line)
                last[r["name"]] = r.get("result")
            except (ValueError, KeyError, TypeError):
                pass
    return last


def test_name(task_id, name):
    return f"{task_id}/{name}"


def finding_id(task_id, attempt, fid):
    return f"{task_id}.a{attempt}.{fid}"


def ingest_tester(ledger, task, out_dir, actor="ingest"):
    """Trả {"ok": bool, "errors": [...], "units": n, "tests": n, "findings": n}. `task` là nội dung task.json."""
    out_dir = Path(out_dir)
    tid, att = task["task_id"], task["attempt"]
    row = ledger.one("SELECT attempt FROM tasks WHERE id = ?", (tid,))
    if row is None:
        return {"ok": False, "errors": [f"không có task {tid} trong ledger"]}
    if row["attempt"] != att:
        # session của attempt cũ nộp muộn: không nạp gì (tech/03 mục 6); Dispatcher ghi lại việc này
        return {"ok": False, "stale": True, "errors": [f"attempt {att} đã cũ (hiện tại {row['attempt']})"]}
    result, err = contracts.read_json(out_dir / "task-result.json")
    if err:
        return {"ok": False, "errors": [err]}
    finds = load_findings(out_dir)
    errs = contracts.validate_task_result(result, task, out_dir, set(finds))
    for fid in {f for u in result.get("units", []) for f in (u.get("findings") or [])}:
        if fid in finds and not finds[fid].get("title"):
            errs.append(f"finding {fid} thiếu tiêu đề")
    if errs:
        return {"ok": False, "errors": errs}

    # gom test và finding được nhắc tới
    test_units, find_units, find_tests = {}, {}, {}
    for u in result["units"]:
        for t in u.get("tests") or []:
            test_units.setdefault(t, []).append(u["id"])
        for f in u.get("findings") or []:
            find_units.setdefault(f, []).append(u["id"])
            find_tests.setdefault(f, []).extend(u.get("tests") or [])
    for fid in find_units:
        own = finds[fid].get("test")
        if own:
            own = own.split(":", 1)[1] if own.startswith(("test:", "scenario:")) else own
            test_units.setdefault(own, [])
        # test của chính finding đứng đầu: Verifier chạy lại test này (F09); giữ thứ tự, bỏ trùng
        find_tests[fid] = list(dict.fromkeys(([own] if own else []) + find_tests[fid]))
    last = last_results(out_dir)
    with ledger.transaction():
        return _write(ledger, task, out_dir, result, finds, test_units, find_units, find_tests, last, actor)


def _write(ledger, task, out_dir, result, finds, test_units, find_units, find_tests, last, actor):
    tid, att = task["task_id"], task["attempt"]
    for name, units in sorted(test_units.items()):
        path, kind = contracts.test_file(out_dir, name)
        if path is None:
            continue  # test chỉ được finding nhắc tới mà không có file: Verifier sẽ trả finding về
        ledger.append("test.added", actor, {"name": test_name(tid, name), "units": units, "kind": kind,
                                           "spec_path": str(path.relative_to(out_dir)),
                                           "spec": json.loads(path.read_text())}, campaign=task.get("campaign"))
        if last.get(name):
            ledger.append("test.run", actor, {"name": test_name(tid, name), "result": last[name]},
                          campaign=task.get("campaign"))
    for fid, units in sorted(find_units.items()):
        f = finds[fid]
        detail = {k: f.get(k) for k in ("expect_from", "quote", "expected", "code", "verified", "note")}
        ledger.append("finding.drafted", actor,
                      {"id": finding_id(tid, att, fid), "title": f["title"], "units": units,
                       "tests": [test_name(tid, t) for t in find_tests[fid]], "observed": f.get("observed"),
                       "detail": detail}, campaign=task.get("campaign"))
    applied = 0
    for u in result["units"]:
        payload = {"id": u["id"], "task": tid, "status": u["status"], "reason_code": u.get("reason_code"),
                   "note": u.get("note"), "tests": [test_name(tid, t) for t in u.get("tests") or []],
                   "findings": [finding_id(tid, att, f) for f in u.get("findings") or []]}
        if u.get("question"):  # F46
            payload["question"] = u["question"]
        _, ok = ledger.append("unit.concluded", actor, payload, attempt=att, campaign=task.get("campaign"))
        applied += ok
    return {"ok": True, "errors": [], "units": applied, "tests": len(test_units), "findings": len(find_units)}
