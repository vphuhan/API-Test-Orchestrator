"""Đọc spec OpenAPI và liệt kê operation (docs/features/F04-skeleton-units.md)."""
import json
from dataclasses import dataclass, field
from pathlib import Path

METHODS = ("get", "post", "put", "patch", "delete")


@dataclass(frozen=True)
class Operation:
    method: str          # chữ hoa
    path: str
    tags: tuple = field(default_factory=tuple)
    secured: bool = False
    body_fields: tuple = field(default_factory=tuple)      # tên trường cấp đầu của request body (F12)
    response_fields: tuple = field(default_factory=tuple)  # tên trường cấp đầu của response 2xx đầu tiên (F12)

    @property
    def subject(self):
        return f"{self.method} {self.path}"


def load(path):
    p = Path(path)
    text = p.read_text()
    if p.suffix in (".yaml", ".yml"):
        import yaml  # chỉ cần khi spec là YAML
        return yaml.safe_load(text)
    return json.loads(text)


def operations(spec):
    default = spec.get("security")
    out = []
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for m in METHODS:
            op = item.get(m)
            if not isinstance(op, dict):
                continue
            # có bảo vệ khi operation khai báo security, hoặc spec có security chung mà operation không ghi đè bằng [].
            # Không suy từ việc spec có securitySchemes: nhiều framework (ví dụ FastAPI) bỏ trống security ở endpoint
            # công khai.
            secured = bool(op.get("security", default))
            out.append(Operation(m.upper(), path, tuple(op.get("tags") or ()), secured,
                                 tuple(_body_fields(spec, op)), tuple(_response_fields(spec, op))))
    return out


def _resolve(spec, node, depth=0):
    """Giải `$ref` nội bộ (`#/...`). Trả dict hoặc {}."""
    while isinstance(node, dict) and "$ref" in node and depth < 20:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            return {}
        cur = spec
        for part in ref[2:].split("/"):
            cur = cur.get(part.replace("~1", "/").replace("~0", "~"), {}) if isinstance(cur, dict) else {}
        node, depth = cur, depth + 1
    return node if isinstance(node, dict) else {}


def schema_fields(spec, schema, depth=0):
    """Tên trường cấp đầu của schema: gộp `allOf`, `anyOf`, `oneOf`; mảng thì lấy trường của phần tử."""
    s = _resolve(spec, schema)
    if depth > 6 or not s:
        return []
    out = list((s.get("properties") or {}).keys())
    for k in ("allOf", "anyOf", "oneOf"):
        for sub in s.get(k) or []:
            out += schema_fields(spec, sub, depth + 1)
    if s.get("type") == "array" and s.get("items"):
        out += schema_fields(spec, s["items"], depth + 1)
    return list(dict.fromkeys(out))


def _media_schema(content):
    for mt, v in (content or {}).items():
        if isinstance(v, dict) and "json" in mt and v.get("schema"):
            return v["schema"]
    for v in (content or {}).values():
        if isinstance(v, dict) and v.get("schema"):
            return v["schema"]
    return None


def _body_fields(spec, op):
    body = _resolve(spec, op.get("requestBody") or {})
    sch = _media_schema(body.get("content"))
    return schema_fields(spec, sch) if sch else []


def _response_fields(spec, op):
    for code, r in sorted((op.get("responses") or {}).items()):
        if str(code).startswith("2"):
            sch = _media_schema(_resolve(spec, r).get("content"))
            return schema_fields(spec, sch) if sch else []
    return []
