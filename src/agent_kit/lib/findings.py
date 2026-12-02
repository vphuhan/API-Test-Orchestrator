"""`kit finding`: sổ phát hiện của Mode 2 (/work/out/findings.jsonl), mỗi dòng một phát hiện.

Một phát hiện có: tiêu đề, vị trí trong code (`--code path:line`, tùy chọn), kỳ vọng kèm loại nguồn
(`--expect-from docs|tests|rfc|spec|standard|common-sense`) và trích dẫn, tên test tái hiện (`--test`), kết quả quan sát.
Code chỉ cho biết hệ thống đang làm gì, không cho biết nên làm gì: kỳ vọng phải đến từ nguồn khác (xem
principles/code-is-not-the-oracle.md). Chỉ ghi thêm; `update` ghi thêm một dòng cùng id, dòng sau thắng.
"""
import datetime as dt
import json
import re

from kitcore import OUT

FILE = OUT / "findings.jsonl"
SOURCES = ("docs", "tests", "rfc", "spec", "standard", "common-sense")
CODE_RE = re.compile(r"^[\w./@+-]+:\d+(-\d+)?$")


def load():
    """Trạng thái mới nhất của từng phát hiện (dòng sau thắng)."""
    rows = {}
    if FILE.exists():
        for line in FILE.read_text(errors="replace").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            rows[r["id"]] = {**rows.get(r["id"], {}), **r}
    return list(rows.values())


def _write(rec):
    OUT.mkdir(parents=True, exist_ok=True)
    with FILE.open("a") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def add(a):
    if a.expect_from not in SOURCES:
        raise SystemExit(f"--expect-from phải là một trong {SOURCES}")
    if a.code and not CODE_RE.match(a.code):
        raise SystemExit("--code có dạng path:dòng hoặc path:dòng-dòng, ví dụ app/routes/items.py:120")
    if len(a.quote or "") < 8:
        raise SystemExit("--quote: trích nguyên văn nguồn của kỳ vọng (docs, tests, RFC) hoặc lập luận ngắn nếu common-sense")
    rows = load()
    fid = a.id or f"F{len(rows) + 1:03d}"
    if any(r["id"] == fid for r in rows):
        raise SystemExit(f"id {fid} đã có")
    _write({"id": fid, "time": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z", "title": a.title,
            "code": a.code, "expect_from": a.expect_from, "quote": a.quote, "expected": a.expected,
            "observed": a.observed, "test": a.test, "verified": False, "note": None})
    print(f"ghi {fid}: {a.title}")


def update(a):
    rows = {r["id"]: r for r in load()}
    if a.id not in rows:
        raise SystemExit(f"không có phát hiện {a.id}")
    rec = {"id": a.id}
    if a.verified is not None:
        rec["verified"] = a.verified
    if a.note:
        rec["note"] = a.note
    if a.test:
        rec["test"] = a.test
    _write(rec)
    print(f"cập nhật {a.id}")


def listing(_a):
    for r in load():
        print(f"{r['id']} [{'đã xác minh' if r.get('verified') else 'chưa xác minh'}] {r['title']}"
              f" | code={r.get('code') or '-'} | nguồn={r['expect_from']} | test={r.get('test') or '-'}")
