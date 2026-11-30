"""Mã ổn định cho work unit và expectation (docs/tech/02-ledger-schema.md mục 3)."""
import hashlib
import re


def _h(*parts):
    return hashlib.sha1("|".join("" if p is None else str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def normalize_quote(quote):
    """Chuẩn hóa khoảng trắng để câu trích chỉ khác xuống dòng hoặc dấu cách vẫn cho cùng mã."""
    return re.sub(r"\s+", " ", quote or "").strip()


def unit_id(department, subject_kind, subject, aspect, expectation=None):
    return _h(department, subject_kind, subject, aspect, expectation)


def expectation_id(source_path, quote):
    return _h(source_path, normalize_quote(quote))


def last_task_seq(ledger):
    """Số lớn nhất trong mã task `tNNNN` đã có (0 nếu chưa có). Dùng thay COUNT(*): ledger cắt bởi component run
    (F41) giữ task có mã không liền nhau, COUNT(*) + 1 sẽ trùng mã."""
    nums = [int(m.group(1)) for r in ledger.query("SELECT id FROM tasks") for m in [re.fullmatch(r"t(\d+)", r["id"])] if m]
    return max(nums, default=0)
