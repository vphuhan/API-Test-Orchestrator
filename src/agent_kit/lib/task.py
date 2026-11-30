"""`kit task` và `kit unit`: làm việc theo task do Dispatcher giao (docs/tech/03-contracts.md, docs/features/F05).

Task nằm ở /work/task/task.json (chỉ đọc). Kết luận cho từng work unit ghi vào /work/out/task-result.json bằng
`kit unit set`, không viết tay. `kit done --task` chặn khi còn unit chưa có kết luận.

    kit task show
    kit unit set <unit> passed --test <tên>
    kit unit set <unit> defect --test <tên> --finding F001
    kit unit set <unit> blocked --reason missing_data --note "..."
    kit unit set <unit> inconclusive --reason ambiguous_expectation --note "..." --ask "<câu hỏi>" --searched <file>
"""
import json
import os
from pathlib import Path

from kitcore import OUT

TASK_DIR = Path(os.environ.get("KIT_TASK", "/work/task"))
RESULT = OUT / "task-result.json"

# Phải khớp src/qadept/contracts.py (tests/test_contracts.py kiểm hai bên).
STATUSES = ("passed", "defect", "inconclusive", "blocked")
REASON_CODES = ("env_error", "ambiguous_expectation", "missing_data", "missing_permission", "needs_system_operation",
                "other_service", "out_of_budget", "session_error")


def load_task():
    f = TASK_DIR / "task.json"
    if not f.exists():
        raise SystemExit(f"không có {f}: phiên này không chạy theo task")
    return json.loads(f.read_text())


def load_result(task):
    if RESULT.exists():
        r = json.loads(RESULT.read_text())
        if r.get("task_id") == task["task_id"] and r.get("attempt") == task["attempt"]:
            return r
    return {"task_id": task["task_id"], "attempt": task["attempt"], "units": []}


def _test_exists(name):
    return (OUT / "tests" / f"{name}.json").exists() or (OUT / "scenarios" / f"{name}.json").exists()


def _finding_ids():
    import findings
    return {r["id"] for r in findings.load()}


def check_entry(task, unit, status, tests, finds, reason, ask=None):
    """Danh sách lỗi của một kết luận (rỗng là hợp lệ)."""
    errs = []
    if ask is not None and (status != "inconclusive" or reason != "ambiguous_expectation"):
        errs.append("--ask chỉ dùng với inconclusive --reason ambiguous_expectation")
    if ask is not None and not ask.strip():
        errs.append("--ask rỗng")
    ids = {u["id"] for u in task["units"]}
    if unit not in ids:
        errs.append(f"unit {unit} không thuộc task {task['task_id']} (xem `kit task show`)")
    if status not in STATUSES:
        errs.append(f"trạng thái phải là một trong {STATUSES}")
    if status == "passed" and not tests:
        errs.append("passed cần ít nhất một --test chạy lại được")
    if status == "defect" and (not tests or not finds):
        errs.append("defect cần ít nhất một --test và một --finding")
    if status in ("inconclusive", "blocked"):
        if reason not in REASON_CODES:
            errs.append(f"{status} cần --reason thuộc {REASON_CODES}")
    errs += [f"test {t} chưa có file trong tests/ hoặc scenarios/" for t in tests if not _test_exists(t)]
    if finds:
        have = _finding_ids()
        errs += [f"finding {f} chưa có trong findings.jsonl" for f in finds if f not in have]
    return errs


def set_unit(a):
    task = load_task()
    tests, finds = a.test or [], a.finding or []
    ask = getattr(a, "ask", None)
    errs = check_entry(task, a.unit, a.status, tests, finds, a.reason, ask)
    if errs:
        raise SystemExit("không ghi:\n- " + "\n- ".join(errs))
    res = load_result(task)
    res["units"] = [u for u in res["units"] if u["id"] != a.unit]
    res["units"].append({"id": a.unit, "status": a.status, "tests": tests, "findings": finds,
                         "reason_code": a.reason if a.status in ("inconclusive", "blocked") else None,
                         "note": a.note,
                         **({"question": {"ask": ask.strip(), "searched": list(getattr(a, "searched", None) or [])}}
                            if ask else {})})
    OUT.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    left = len(task["units"]) - len(res["units"])
    print(f"ghi {a.unit}: {a.status}; còn {left} unit chưa kết luận")


def show(_a):
    task = load_task()
    done = {u["id"]: u["status"] for u in load_result(task)["units"]}
    b = task.get("budget") or {}
    print(f"task {task['task_id']} (attempt {task['attempt']}, role {task.get('role')}), budget "
          f"{b.get('usd', '?')} USD / {b.get('minutes', '?')} phút")
    if task.get("area"):
        print(f"area: {task['area'].get('id')}  (area map: {task['area'].get('map') or 'chưa có'})")
    for u in task["units"]:
        print(f"- {u['id']} [{done.get(u['id'], 'chưa kết luận')}] {u['aspect']} {u['subject']}")
        ex = u.get("expectation")
        if ex:
            print(f"    expectation ({ex.get('kind')}, {ex.get('source')}): {ex.get('quote')}")
        if u.get("notes"):
            print(f"    attempt trước: {u['notes']}")
        for c in u.get("clarification") or []:  # F46
            if c.get("status") == "answered":
                print(f"    Analyst trả lời {c['id']} ({c.get('kind')}, {c.get('source')}): {c.get('rule')}")
            else:
                print(f"    Analyst gợi ý {c['id']} (lead, chưa phải luật): {c.get('rule')}")
    zone = task.get("data_zone") or {}
    if zone:
        print(f"data zone: tiền tố {zone.get('prefix')!r}, tài khoản {zone.get('accounts')}")


def check_task():
    """Dùng trong `kit done --task`: unit chưa có kết luận, hoặc kết luận không còn hợp lệ."""
    task = load_task()
    res = load_result(task)
    have = {u["id"]: u for u in res["units"]}
    out = [f"unit chưa kết luận: {u['id']} {u['aspect']} {u['subject']} (`kit unit set ...`)"
           for u in task["units"] if u["id"] not in have]
    for u in have.values():
        out += [f"{u['id']}: {e}" for e in check_entry(task, u["id"], u["status"], u.get("tests") or [],
                                                         u.get("findings") or [], u.get("reason_code"),
                                                         (u.get("question") or {}).get("ask"))]
    return out
