"""Dựng area từ tag của spec (docs/features/F04-skeleton-units.md). Gộp hoặc tách cho vừa cỡ là việc của F12."""
import os
import re


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "root"


def _fallback(path, prefix):
    rest = path[len(prefix):].strip("/") if path.startswith(prefix) else path.strip("/")
    first = rest.split("/", 1)[0] if rest else ""
    return "path-" + slug(first.strip("{}") or "root")


def build(ops):
    """{area_id: {"id", "name", "operations": ["METHOD /path", ...]}}; mỗi operation thuộc đúng một area."""
    # Phần chung của mọi path (ví dụ /api). Nếu chính nó là path của một operation thì nó là resource, không phải tiền tố.
    paths = {o.path for o in ops}
    prefix = os.path.commonpath(sorted(paths)) if len(paths) > 1 else ""
    if prefix in paths:
        prefix = prefix.rsplit("/", 1)[0]
    areas = {}
    for o in ops:
        name = o.tags[0] if o.tags else _fallback(o.path, prefix)
        aid = slug(name)
        a = areas.setdefault(aid, {"id": aid, "name": name, "operations": []})
        a["operations"].append(o.subject)
    return areas
