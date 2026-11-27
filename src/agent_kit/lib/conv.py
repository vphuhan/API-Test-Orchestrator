"""v3.4 (22/11, chỉ số quá trình trên Mealie/FastAPI): quy ước giao thức suy từ OpenAPI và response, thay cho giả định
Django REST (OPTIONS `actions`, khóa `results`/`count`, định danh `id`, tìm kiếm `q`).

Lượt v3.3 trên một service FastAPI: partition gửi 50 request, schemaprobe 30 (NetBox: khoảng 1.500 mỗi probe) vì không
có OPTIONS `actions`, danh sách nằm ở `items`, tổng ở `total`, detail định danh bằng `{slug}`/`{item_id}`. Module này
không chứa tên trường hay path của service nào.
"""
import re

ITEM_KEYS = ("results", "items", "data", "content", "value", "records", "rows", "list", "entries")
TOTAL_KEYS = ("count", "total", "totalCount", "total_count", "totalElements", "total_results", "totalItems")
ID_KEYS = ("id", "uuid", "pk", "slug", "key")
SEARCH_KEYS = ("q", "search", "query", "keyword", "term", "search_term", "filter")
PARAM_RE = re.compile(r"\{([^}/]+)\}")


def items(js):
    """Danh sách object trong response list: list trơn hoặc list dưới một khóa phổ biến."""
    if isinstance(js, list):
        return js
    if isinstance(js, dict):
        for k in ITEM_KEYS:
            if isinstance(js.get(k), list):
                return js[k]
    return []


def total(js):
    """Tổng số bản ghi trong response list (khóa phổ biến), None nếu không có."""
    if isinstance(js, dict):
        for k in TOTAL_KEYS:
            v = js.get(k)
            if isinstance(v, int) and not isinstance(v, bool):
                return v
    return None


def _scalar(v):
    return v if isinstance(v, (str, int)) and not isinstance(v, bool) and v != "" else None


def ident_keys(tpl=None):
    """Khóa của object dùng để điền vào tham số path đầu tiên của template detail, theo thứ tự thử.
    `{id}` -> id; `{item_id}`/`{recipeId}` -> id (đuôi id), rồi chính tên; `{slug}`/`{recipe_slug}` -> slug."""
    keys = []
    m = PARAM_RE.search(tpl or "")
    if m:
        p = m.group(1)
        low = re.sub(r"(?<!^)([A-Z])", r"_\1", p).lower()
        keys.append(p)
        last = low.rsplit("_", 1)[-1]
        if last in ("id", "pk", "uuid", "slug", "key", "name"):
            keys.append(last)
            if last in ("pk",):
                keys.append("id")
    for k in ID_KEYS:
        if k not in keys:
            keys.append(k)
    return keys


def ident(obj, tpl=None):
    """Giá trị định danh của object cho template detail `tpl` (None nếu không tìm được)."""
    if not isinstance(obj, dict):
        return _scalar(obj)
    for k in ident_keys(tpl):
        v = _scalar(obj.get(k))
        if v is not None:
            return v
    return None


def fill(tpl, value):
    """Điền giá trị vào tham số path đầu tiên."""
    return PARAM_RE.sub(str(value), tpl, count=1)


def _deref(spec, sch, depth=0):
    if not isinstance(sch, dict) or depth > 8:
        return {}
    if "$ref" in sch:
        node = spec
        for part in sch["$ref"].lstrip("#/").split("/"):
            node = node.get(part, {}) if isinstance(node, dict) else {}
        out = dict(_deref(spec, node, depth + 1))
        out.setdefault("x-ref", sch["$ref"].rsplit("/", 1)[-1])
        return out
    for k in ("allOf", "oneOf", "anyOf"):
        if k in sch and isinstance(sch[k], list):
            subs = [_deref(spec, s, depth + 1) for s in sch[k]]
            non_null = [s for s in subs if s.get("type") != "null"]
            if k != "allOf" and len(non_null) == 1:  # Optional[X] của pydantic: anyOf [X, null]
                out = {**non_null[0], "nullable": True if len(non_null) < len(subs) else non_null[0].get("nullable")}
            else:
                out = {"properties": {}, "required": []}
                for d in subs:
                    out["properties"].update(d.get("properties") or {})
                    out["required"] += d.get("required") or []
                    for kk, vv in d.items():
                        if kk not in ("properties", "required"):
                            out.setdefault(kk, vv)
            for kk, vv in sch.items():
                if kk != k:
                    out.setdefault(kk, vv)
            return out
    return sch


def body_schema(spec, op, ctype=None):
    """Schema body (đã giải $ref) của operation: JSON trước, rồi multipart/form nếu `ctype` cho phép."""
    op = op or {}
    for prm in op.get("parameters") or []:  # Swagger 2
        prm = _deref(spec, prm)
        if prm.get("in") == "body":
            return _deref(spec, prm.get("schema") or {})
    content = (_deref(spec, op.get("requestBody") or {}).get("content")) or {}
    order = [ctype] if ctype else ["application/json"]
    for ct in order + [c for c in content if c not in order]:
        if ct in content:
            return _deref(spec, (content[ct] or {}).get("schema") or {})
    return {}


def _kind(name, m):
    t = m.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    if m.get("enum"):
        return "choice"
    if t == "boolean":
        return "boolean"
    if t in ("integer", "number"):
        return "field" if re.search(r"(_id|Id)$", name) else "integer"
    if t == "array":
        return "list"
    if t == "object" or m.get("properties") or m.get("x-ref"):
        return "nested object"
    if t == "string":
        if m.get("format") in ("uuid",) and re.search(r"(_id|Id)$", name):
            return "field"
        return "string"
    return None


def schema_meta(spec, path, method):
    """Metadata ghi kiểu `{trường: {type, required, read_only, choices}}` từ requestBody của operation, dùng khi server
    không trả OPTIONS `actions` (mọi framework ngoài Django REST)."""
    op = ((spec.get("paths") or {}).get(path) or {}).get(method.lower())
    sch = body_schema(spec, op)
    req = set(sch.get("required") or [])
    out = {}
    for k, v in (sch.get("properties") or {}).items():
        m = _deref(spec, v)
        out[k] = {"type": _kind(k, m), "required": k in req, "read_only": bool(m.get("readOnly")),
                  "choices": [[e, str(e)] for e in m.get("enum") or [] if e not in (None, "")]}
    return out


def write_meta(spec, opts_js, path, verb):
    """OPTIONS `actions.<VERB>` nếu server có (Django REST), không thì suy từ OpenAPI (PUT dùng PATCH nếu thiếu)."""
    if isinstance(opts_js, dict):
        meta = (opts_js.get("actions") or {}).get(verb)
        if meta:
            return meta
    if verb == "PUT":
        return schema_meta(spec, path, "patch") or schema_meta(spec, path, "put")
    return schema_meta(spec, path, verb)


def search_params(spec, path):
    """Tham số tìm kiếm tự do khai trong spec cho list `path` (q, search, query...)."""
    prms = (((spec.get("paths") or {}).get(path) or {}).get("get") or {}).get("parameters") or []
    names = [p.get("name") for p in prms if isinstance(p, dict) and p.get("in") == "query"]
    return [k for k in SEARCH_KEYS if k in names]


def errors_by_field(js):
    """Lỗi xác thực về dạng `{trường: [thông báo]}`: giữ nguyên kiểu Django REST, đổi kiểu FastAPI/pydantic
    (`{"detail": [{"loc": ["body", "name"], "msg": ...}]}`) và kiểu danh sách lỗi `{"errors": [{"field": ...}]}`."""
    if not isinstance(js, dict):
        return js
    det = js.get("detail") if isinstance(js.get("detail"), list) else js.get("errors") if isinstance(js.get("errors"), list) else None
    if det is None:
        return js
    out = {}
    for e in det:
        if not isinstance(e, dict):
            continue
        loc = [x for x in (e.get("loc") or []) if x not in ("body", "query", "path")] if e.get("loc") else []
        f = str(loc[0]) if loc else e.get("field") or e.get("param")
        if f:
            msg = e.get("msg") or e.get("message") or e.get("type") or ""
            if len(loc) > 1:  # trường lồng: {"cfg": {"x": [...]}}
                out.setdefault(f, {}) if not isinstance(out.get(f), list) else None
                if isinstance(out.get(f), dict):
                    out[f][str(loc[1])] = [msg]
            else:
                out.setdefault(f, []).append(msg)
    return out or js
