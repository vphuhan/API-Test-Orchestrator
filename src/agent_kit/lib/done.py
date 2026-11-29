"""`kit done`: cổng kết thúc của Mode 2. In CHƯA XONG kèm danh sách thiếu (thoát 1) hoặc XONG.

Kiểm: todo.md đủ bước và mỗi bước đã đóng; decisions.tsv đúng 6 cột và mọi tham chiếu bằng chứng tồn tại
(audit); mỗi phát hiện có test chạy lại được và đã xác minh, hoặc ghi chú vì sao không.
"""
import json
import re
import sys

from kitcore import OUT

STEP = re.compile(r"^- \[( |x|-)\] (B\d+)\b(.*)$")
REF = re.compile(r"(test:[\w.-]+|scenario:[\w.-]+|req:\d+|\bF\d{3}\b|/work/out/[\w./-]+|code:[\w./@+-]+:\d+)")


def check_todo():
    f = OUT / "todo.md"
    if not f.exists():
        return ["chưa có out/todo.md: chép các bước của playbook vào đó trước khi làm"]
    out, n = [], 0
    for line in f.read_text(errors="replace").splitlines():
        m = STEP.match(line.strip())
        if not m:
            continue
        n += 1
        if m.group(1) == " ":
            out.append(f"bước chưa xong: {m.group(2)}{m.group(3)}")
        elif m.group(1) == "-" and "skip:" not in line:
            out.append(f"bước bỏ phải ghi lý do `skip: ...`: {m.group(2)}")
    if n == 0:
        out.append("todo.md không có dòng bước nào dạng `- [ ] B<n> <tên>`")
    return out


def _refs_exist(ref):
    if ref.startswith("test:"):
        return (OUT / "tests" / f"{ref[5:]}.json").exists()
    if ref.startswith("scenario:"):
        return (OUT / "scenarios" / f"{ref[9:]}.json").exists()
    if ref.startswith("/work/out/"):
        return (OUT / ref[len("/work/out/"):]).exists()
    if re.fullmatch(r"F\d{3}", ref):
        import findings
        return ref in {r["id"] for r in findings.load()}
    return True  # req:<id> và code: không kiểm được ở đây


def check_decisions():
    f = OUT / "decisions.tsv"
    if not f.exists():
        return ["chưa có out/decisions.tsv: ghi quyết định ở mỗi điểm rẽ (xem router.md)"]
    out = []
    for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
        if not line.strip() or line.startswith("ts\t"):
            continue
        cols = line.split("\t")
        if len(cols) != 6:
            out.append(f"decisions.tsv dòng {i}: có {len(cols)} cột, cần 6 (ts, bước, quyết định, lý do, bằng chứng, kết quả)")
            continue
        if cols[1].strip() == "start":
            continue
        refs = REF.findall(cols[4])
        if not refs:
            out.append(f"decisions.tsv dòng {i}: cột bằng chứng không có tham chiếu nhận dạng được ('{cols[4][:50]}')")
        out += [f"decisions.tsv dòng {i}: tham chiếu không tồn tại: {r}" for r in refs if not _refs_exist(r)]
    return out


def _test_file(ref):
    """Tham chiếu test của finding: `<tên>`, `test:<tên>` hoặc `scenario:<tên>`. Trả (loại, đường dẫn) khi file có,
    ngược lại (None, None). Scenario là test tái hiện hợp lệ: nó tự dựng tiền đề nên chạy lại được (F14)."""
    if not ref:
        return None, None
    kind, _, name = ref.partition(":") if ref.startswith(("test:", "scenario:")) else ("", "", ref)
    for k, sub in (("test", "tests"), ("scenario", "scenarios")):
        if kind in ("", k) and (OUT / sub / f"{name}.json").exists():
            return k, OUT / sub / f"{name}.json"
    return None, None


def check_findings():
    import findings
    out = []
    for r in findings.load():
        if _test_file(r.get("test"))[0] is None:
            out.append(f"{r['id']}: chưa có test tái hiện chạy lại được (--test <tên kit test hoặc kit scenario>)")
        elif not r.get("verified") and not r.get("note"):
            out.append(f"{r['id']}: chưa xác minh; chạy lại test rồi `kit finding update {r['id']} --verified`, hoặc ghi --note vì sao chưa")
    return out


def _last_results():
    last = {}
    for kind, d in (("test", OUT / "tests"), ("scenario", OUT / "scenarios")):
        f = d / "results.jsonl"
        for line in (f.read_text(errors="replace").splitlines() if f.exists() else []):
            try:
                r = json.loads(line)
                last[(kind, r["name"])] = r.get("result")
            except (ValueError, KeyError):
                pass
    return last


def check_replayable():
    """Test của phát hiện phải chạy lại được sau reset dữ liệu (lib/selfcontained.py): không nhắc object do lượt này tạo
    mà chính nó không tạo; và lần chạy gần nhất phải là FAIL (test mô tả hành vi đúng, FAIL nghĩa là lỗi còn đó)."""
    import findings
    import selfcontained
    import traffic
    rows = [r for r in findings.load() if r.get("test")]
    if not rows:
        return []
    try:
        created = selfcontained.created_values(traffic.load())
    except Exception:  # noqa: BLE001  (chưa có traffic: không kiểm được phụ thuộc)
        created = {}
    last = _last_results()
    out = []
    for r in rows:
        kind, path = _test_file(r["test"])
        if kind is None:
            continue  # check_findings đã báo thiếu file
        name = path.stem
        try:
            spec = json.loads(path.read_text())
        except (OSError, ValueError):
            continue  # check_findings đã báo thiếu file
        check = selfcontained.test_dependencies if kind == "test" else selfcontained.scenario_dependencies
        used = check(spec, created)
        if used:
            out.append(f"{r['id']}: {kind} {name} dựa vào object tạo ngoài nó ({', '.join(repr(x) for x in used[:3])}): "
                       "chạy lại trên dữ liệu gốc sẽ hỏng. Viết lại thành kịch bản tự dựng tiền đề (`kit scenario add`: "
                       "bước POST có `save`, dùng {{biến}}, tên object thêm {{uniq}}) rồi xóa file cũ")
        elif last.get((kind, name)) not in (None, "FAIL"):
            out.append(f"{r['id']}: lần chạy gần nhất của {kind} {name} là {last[(kind, name)]}, không phải FAIL: lỗi không còn "
                       "tái hiện, hoặc test không đo đúng điều cần đo")
    return out


def run(a):
    if getattr(a, "task", False):
        import task
        # làm theo task: thay todo.md bằng kết luận của từng unit; decisions.tsv chỉ kiểm khi có
        todo = task.check_task() + ((OUT / "decisions.tsv").exists() and check_decisions() or [])
        todo += check_findings() + check_replayable()
    else:
        todo = check_todo() + check_decisions() + check_findings() + check_replayable()
    if todo:
        print("CHƯA XONG:")
        for t in todo:
            print("- " + t)
        sys.exit(1)
    print("XONG: đủ điều kiện dừng. Kết thúc phiên ngay.")
