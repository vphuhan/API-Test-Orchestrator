"""Hợp đồng file giữa Dispatcher và session (docs/tech/03-contracts.md, docs/features/F05-task-contract.md).

Kiểm bằng hàm Python thay cho JSON Schema. Hằng số khai báo lại trong `src/agent_kit/lib/task.py` vì kit chạy trong
container và không import được qadept; tests/test_contracts.py kiểm hai bên khớp.
"""
import json
from pathlib import Path

STATUSES = ("passed", "defect", "inconclusive", "blocked")
REASON_CODES = ("env_error", "ambiguous_expectation", "missing_data", "missing_permission", "needs_system_operation",
                "other_service", "out_of_budget", "session_error")


def read_json(path):
    try:
        return json.loads(Path(path).read_text()), None
    except FileNotFoundError:
        return None, f"thiếu file {Path(path).name}"
    except ValueError as e:
        return None, f"{Path(path).name} không phải JSON hợp lệ: {e}"


def test_file(out_dir, name):
    for sub in ("tests", "scenarios"):
        f = Path(out_dir) / sub / f"{name}.json"
        if f.exists():
            return f, ("test" if sub == "tests" else "scenario")
    return None, None


def validate_task_result(result, task, out_dir, finding_ids):
    """Lỗi của task-result.json so với task.json và output thật trong out_dir. Rỗng là hợp lệ."""
    errs = []
    if not isinstance(result, dict) or not isinstance(result.get("units"), list):
        return ["task-result.json phải là object có danh sách `units`"]
    if result.get("task_id") != task["task_id"]:
        errs.append(f"task_id {result.get('task_id')!r} khác {task['task_id']!r}")
    if result.get("attempt") != task["attempt"]:
        errs.append(f"attempt {result.get('attempt')!r} khác {task['attempt']!r}")
    ids = {u["id"] for u in task["units"]}
    seen = set()
    for u in result["units"]:
        uid, st = u.get("id"), u.get("status")
        tests, finds = u.get("tests") or [], u.get("findings") or []
        if uid not in ids:
            errs.append(f"unit {uid!r} không thuộc task")
        if uid in seen:
            errs.append(f"unit {uid!r} có hai kết luận")
        seen.add(uid)
        if st not in STATUSES:
            errs.append(f"{uid}: trạng thái {st!r} không hợp lệ")
        if st == "passed" and not tests:
            errs.append(f"{uid}: passed cần test")
        if st == "defect" and (not tests or not finds):
            errs.append(f"{uid}: defect cần test và finding")
        if st in ("inconclusive", "blocked") and u.get("reason_code") not in REASON_CODES:
            errs.append(f"{uid}: {st} cần reason_code hợp lệ")
        q = u.get("question")
        if q is not None:  # F46: câu hỏi khi expectation mơ hồ
            if u.get("reason_code") != "ambiguous_expectation":
                errs.append(f"{uid}: question chỉ dùng với inconclusive ambiguous_expectation")
            elif not isinstance(q, dict) or not str(q.get("ask") or "").strip() or \
                    not isinstance(q.get("searched") or [], list):
                errs.append(f"{uid}: question phải có `ask` (chuỗi) và `searched` (danh sách)")
        errs += [f"{uid}: không có file test {t}" for t in tests if test_file(out_dir, t)[0] is None]
        errs += [f"{uid}: không có finding {f}" for f in finds if f not in finding_ids]
    return errs
