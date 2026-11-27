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
