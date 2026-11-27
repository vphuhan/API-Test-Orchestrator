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
            out.append(Operation(m.upper(), path, tuple(op.get("tags") or ()), secured))
    return out
