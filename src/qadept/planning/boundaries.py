"""F53: work unit giá trị biên theo ràng buộc trong schema request body (docs/features/F53-boundary-units.md)."""
from ..ledger.ids import unit_id
from .spec import METHODS, _media_schema, _resolve

ORIGIN = "boundary"
DEFAULT_MAX_PER_AREA = 8
WRITE = ("post", "put", "patch")
EXPECT = ("A value that violates a constraint declared in the API specification must be rejected with a 4xx status "
          "and must not be stored; a valid value at the edge must be accepted and read back unchanged.")
SOURCES = ("RFC 9110 §15.5.1 (400 Bad Request)", "RFC 9110 §15.5.21 (422 Unprocessable Content)",
           "OWASP API8:2023 Security Misconfiguration (input validation)")
BAD_FORMAT = {"uuid": "not-a-uuid", "date": "2024-13-45", "date-time": "not-a-date", "email": "not-an-email",
              "uri": "not a uri"}
ORDER = ("required", "enum", "format", "minLength", "maxLength", "minimum", "maximum", "pattern")


def _props(spec, schema, depth=0):
    """(thuộc tính cấp đầu, danh sách required), gộp allOf."""
    s = _resolve(spec, schema)
    if depth > 6 or not s:
        return {}, []
    props = {k: _resolve(spec, v) or v for k, v in (s.get("properties") or {}).items()}
    req = list(s.get("required") or [])
    for sub in s.get("allOf") or []:
        p, r = _props(spec, sub, depth + 1)
        props.update(p)
        req += r
    return props, req


def _plain(spec, prop):
    """Schema của thuộc tính; `anyOf: [X, null]` lấy X."""
    for k in ("anyOf", "oneOf"):
        subs = [_resolve(spec, x) or x for x in prop.get(k) or []]
        subs = [x for x in subs if x.get("type") != "null"]
        if len(subs) == 1:
            return {**subs[0], **{a: b for a, b in prop.items() if a not in (k,)}}
    return prop


def probes(spec, raw_op):
    """List (trường, ràng buộc, quy tắc, giá trị thử, giá trị đối chứng) theo thứ tự ORDER."""
    body = _resolve(spec, raw_op.get("requestBody") or {})
    sch = _media_schema(body.get("content"))
    if not sch:  # Swagger 2.0: body là tham số `in: body` có `schema`
        for prm in raw_op.get("parameters") or []:
            prm = _resolve(spec, prm) or prm
            if isinstance(prm, dict) and prm.get("in") == "body" and prm.get("schema"):
                sch = prm["schema"]
                break
    if not sch:
        return []
    props, required = _props(spec, sch)
    out = []
    for name, prop in props.items():
        p = _plain(spec, prop)
        if p.get("readOnly"):
            continue
        if name in required:
            out.append((name, "required", "required field", "<omit the field>", "<send a valid value>"))
        if p.get("enum"):
            out.append((name, "enum", f"one of {p['enum'][:6]}", "<a value outside the enum>", repr(p["enum"][0])))
        if p.get("format") in BAD_FORMAT:
            out.append((name, "format", f"format {p['format']}", repr(BAD_FORMAT[p["format"]]), "<a valid value>"))
        if "minLength" in p:
            n = int(p["minLength"])
            out.append((name, "minLength", f"minLength {n}", f"<string of length {max(n - 1, 0)}>",
                        f"<string of length {n}>"))
        if "maxLength" in p:
            n = int(p["maxLength"])
            out.append((name, "maxLength", f"maxLength {n}", f"<string of length {n + 1}>", f"<string of length {n}>"))
        for k, d in (("minimum", -1), ("maximum", 1)):
            if k in p:
                out.append((name, k, f"{k} {p[k]}", repr(p[k] + d), repr(p[k])))
        if p.get("pattern"):
            out.append((name, "pattern", f"pattern {p['pattern'][:60]}", "<a value not matching the pattern>",
                        "<a matching value>"))
    return sorted(out, key=lambda x: ORDER.index(x[1]))


def units(department, area, ops, spec, aspects, limit):
    """Unit K2 `boundary` cho các operation ghi của area, xoay vòng giữa operation, tối đa `limit`."""
    if "K2" not in aspects or limit <= 0:
        return []
    paths = spec.get("paths") or {}
    per_op = []
    for op in sorted(ops, key=lambda o: (o.path, o.method)):
        if op.method.lower() not in WRITE:
            continue
        raw = (paths.get(op.path) or {}).get(op.method.lower())
        if isinstance(raw, dict):
            per_op.append((op, probes(spec, raw)))
    out, i = [], 0
    while len(out) < limit and any(i < len(p) for _, p in per_op):
        for op, ps in per_op:
            if i < len(ps) and len(out) < limit:
                field, kind, rule, bad, good = ps[i]
                out.append({
                    "id": unit_id(department, "operation", op.subject, "K2", f"{ORIGIN}:{field}:{kind}"),
                    "area": area, "subject_kind": "operation", "subject": op.subject, "aspect": "K2",
                    "origin": ORIGIN,
                    "basis": {"boundary": {"field": field, "constraint": kind, "spec_rule": rule, "try": bad,
                                           "control": good, "expectation": EXPECT, "standard_sources": SOURCES,
                                           "defect_classes": ["validation_missing"]}}})
        i += 1
    return out


__all__ = ["ORIGIN", "DEFAULT_MAX_PER_AREA", "units", "probes", "METHODS"]
