"""F52: work unit cho các trường tham chiếu trong request body."""
import re
from collections import defaultdict

from ..ledger.ids import unit_id
from .areas import _tok
from .units import DETAIL_RE, ref_fields

ORIGIN = "relation"
DEFAULT_MAX_PER_AREA = 4
REF_SUFFIX = re.compile(r"(?i)[_-]?ids?$")

# Aspect K4 và K6 của cùng biến thể có thể dùng chung một phép thử.
VARIANTS = (
    ("nonexistent", "K6", ("reference_integrity",),
     "A relationship that requires an existing target must not store a dangling reference.",
     ("RESTler InvalidDynamicObject", "RFC 9110 §15.5.10, §15.5.21 and §15.6")),
    ("other_scope", "K6", ("reference_integrity", "object_ownership"),
     "A reference must respect the target object's access policy and documented sharing exceptions.",
     ("OWASP API1:2023 (S09)", "RESTler NameSpaceRule (S16)")),
    ("deleted", "K6", ("reference_integrity",),
     "A deleted target must not be reused where the relationship requires a live target.",
     ("RESTler UseAfterFree (S13)",)),
    ("other_scope", "K4", ("reference_integrity", "object_ownership"),
     "A reference must respect the target object's access policy and documented sharing exceptions.",
     ("OWASP API1:2023 (S09)", "RESTler NameSpaceRule (S16)")),
)


def _collection_names(collection):
    """Tên đoạn cuối và tên ghép các đoạn liên tiếp của collection."""
    names, tail = set(), ""
    for segment in reversed(collection.strip("/").split("/")):
        if segment.startswith("{"):
            break
        tail = segment + tail
        names.add(_tok(tail))
    return names


def targets(ops):
    """Lập chỉ mục theo tên resource. Ưu tiên collection tạo được, rồi đường dẫn ngắn hơn."""
    creates = {op.path for op in ops if op.method == "POST"}
    candidates = defaultdict(list)
    for op in ops:
        match = DETAIL_RE.fullmatch(op.path) if op.method == "GET" else None
        if not match:
            continue
        collection = match["coll"]
        rank = (collection not in creates, collection.count("/"))
        for name in _collection_names(collection):
            candidates[name].append((rank, collection, op.subject))

    result = {}
    for name, matches in candidates.items():
        ranked = sorted(matches)
        if len(ranked) == 1 or ranked[0][0] != ranked[1][0]:
            _, collection, read = ranked[0]
            result[name] = (collection, read)
    return result


def units(department, area, ops, target_index, aspects):
    """Candidate theo thứ tự ổn định. Trần do planner áp dụng cùng các unit đã lưu."""
    for op in sorted(ops, key=lambda o: (o.path.count("/"), o.path, o.method)):
        if op.method == "GET":
            continue
        for field in ref_fields(op.body_fields):
            target = target_index.get(_tok(REF_SUFFIX.sub("", field)))
            if target is None:
                continue
            collection, read = target
            if op.path in (collection, read.split(" ", 1)[1]):
                continue
            for variant, aspect, classes, expectation, sources in VARIANTS:
                if aspect not in aspects:
                    continue
                yield {
                    "id": unit_id(department, "operation", op.subject, aspect,
                                  f"{ORIGIN}:{field}:{collection}:{variant}"),
                    "area": area,
                    "subject_kind": "operation",
                    "subject": op.subject,
                    "aspect": aspect,
                    "origin": ORIGIN,
                    "basis": {"relation": {"field": field, "target_collection": collection,
                                           "target_read": read, "variant": variant, "defect_classes": classes,
                                           "expectation": expectation, "standard_sources": sources}},
                }
