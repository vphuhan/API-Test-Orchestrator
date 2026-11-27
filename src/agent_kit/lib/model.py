"""`kit model`: đồ thị object của service, tất định, làm nguyên liệu cho bước mô hình hóa hệ thống (agent).

    kit model [--max-objects 60]   # -> /work/out/object-graph.json và object-graph.md

Từ spec, surface-map.json, snapshot dữ liệu (values.json, snapshot/) và lifecycle.json (nếu có):
- loại object: cặp collection `/x/` và detail `/x/{id}/`, thao tác có trên mỗi bên;
- trường của object (schema body POST và object mẫu trong snapshot), trường bắt buộc;
- quan hệ: trường trỏ tới loại object khác (theo tên schema hoặc tên trường, như `kit build`);
- path con dưới detail: collection con (GET trả danh sách), hành động (chỉ POST: chuyển trạng thái, sinh object khác),
  thuộc tính phụ (GET/PUT/PATCH object nhỏ);
- trường dạng trạng thái/phân loại (status, state, kind, type, enabled, ...) kèm giá trị đang thấy trong dữ liệu;
- object kit tạo được hay không (từ lifecycle.json): chỗ không tạo được thường là chỗ cần tiền đề nghiệp vụ.
Phần không suy được thì ghi "chưa rõ" để agent tự quyết; đồ thị là gợi ý, không phải sự thật.
"""
import json
import re

from kitcore import OUT, load_spec, write_json

STATE_RE = re.compile(r"(^|_)(status|state|kind|type|enabled|active|is_\w+|phase|mode|role|stage)($|_)", re.I)
ID_RE = re.compile(r"\{[^}/]+\}")


def _items(col):
    """Object trong snapshot của collection (gộp các tài khoản, tối đa 200)."""
    snap = OUT / "snapshot"
    if not snap.exists():
        return []
    safe = re.sub(r"[^A-Za-z0-9]+", "_", col).strip("_")
    out = []
    for acc in sorted(snap.iterdir()):
        f = acc / f"{safe}.json"
        if not f.exists():
            continue
        try:
            js = json.loads(f.read_text())
        except ValueError:
            continue
        import conv
        items = conv.items(js)
        if isinstance(items, list):
            out += [x for x in items if isinstance(x, dict)]
        if len(out) >= 200:
            break
    return out[:200]


def run(a):
    import build
    smf = OUT / "surface-map.json"
    if not smf.exists():
        raise SystemExit("chưa có surface-map.json, chạy `kit surface` trước")
    sm = json.loads(smf.read_text())
    spec = load_spec()
    ops = {(o["method"], o["path"]) for o in sm.get("operations", [])}
    created, failed = set(), {}
    lf = OUT / "lifecycle.json"
    if lf.exists():
        for s in json.loads(lf.read_text()).get("steps", []):
            if s.get("step") == "create":
                failed[s["collection"]] = (s.get("note") or "")[:160]
            else:
                created.add(s["collection"])
    b = build.Builder.__new__(build.Builder)  # chỉ dùng phần suy collection đích, không gọi mạng
    b.spec, b.R, b.cols = spec, build.Resolver(spec), build._collections(spec)
    objects = []
    for c in [c for c in sm.get("collections", []) if c.get("detail")][: a.max_objects]:
        p, d = c["path"], c.get("detail")
        o = {"collection": p, "detail": d,
             "ops": sorted(f"{m} {x}" for (m, x) in ops if x in (p, d)), "fields": [], "required": [], "relations": {},
             "state_fields": {}, "children": {"collections": [], "actions": [], "attributes": []}}
        try:
            sch = b.body_schema(p) if ("POST", p) in ops else {}
        except Exception:  # noqa: BLE001
            sch = {}
        props = dict((sch or {}).get("properties") or {})
        o["required"] = sorted((sch or {}).get("required") or [])
        items = _items(p)
        sample = items[0] if items else {}
        names = sorted(set(props) | {k for k in sample if k not in ("related", "summary_fields", "url")})
        o["fields"] = names[:80]
        for n in names:
            node = props.get(n, {})
            tgt = None
            try:
                tgt = b.target(n, node, p)
            except Exception:  # noqa: BLE001
                tgt = None
            if tgt and tgt != p:
                o["relations"][n] = tgt
            if STATE_RE.search(n):
                seen = sorted({str(x[n].get("value", x[n].get("id")) if isinstance(x.get(n), dict) else x.get(n))
                               for x in items if n in x and not isinstance(x.get(n), list)})[:12]
                o["state_fields"][n] = seen or (b.R.deref(node).get("enum") or [])[:12] or "chưa rõ (không có dữ liệu)"
        base = d.rstrip("/") + "/"
        for (m, x) in sorted(ops):
            if not x.startswith(base) or x == d or x.count("{") != d.count("{"):
                continue
            ms = {mm for (mm, xx) in ops if xx == x}
            plural = x.rstrip("/").split("/")[-1].endswith("s")
            kind = "collections" if "GET" in ms and plural else "actions" if "POST" in ms else "attributes"
            if x not in o["children"][kind]:
                o["children"][kind].append(x)
        o["kit_can_create"] = True if p in created else (False if p in failed else "chưa thử")
        if p in failed:
            o["create_error"] = failed[p]
        objects.append(o)
    write_json(OUT / "object-graph.json", {"objects": objects})
    lines = ["# Đồ thị object (kit model, tất định; phần 'chưa rõ' để agent quyết)", ""]
    for o in objects:
        lines.append(f"## {o['collection']}  ({', '.join(sorted({x.split()[0] for x in o['ops']}))})")
        if o["required"]:
            lines.append(f"- bắt buộc khi tạo: {', '.join(o['required'][:12])}")
        if o["relations"]:
            lines.append("- trỏ tới: " + ", ".join(f"{k} -> {v}" for k, v in list(o["relations"].items())[:12]))
        if o["state_fields"]:
            lines.append("- trạng thái/phân loại: " + "; ".join(
                f"{k}={v if isinstance(v, str) else '|'.join(map(str, v))}" for k, v in list(o["state_fields"].items())[:8]))
        for k, label in (("actions", "hành động"), ("collections", "collection con"), ("attributes", "thuộc tính phụ")):
            if o["children"][k]:
                lines.append(f"- {label}: " + ", ".join(x[len(o['detail'].rstrip('/')):] for x in o["children"][k][:12]))
        lines.append(f"- kit tạo được: {o['kit_can_create']}" + (f" ({o['create_error'][:120]})" if o.get("create_error") else ""))
        lines.append("")
    (OUT / "object-graph.md").write_text("\n".join(lines))
    print(f"kit model: {len(objects)} loại object -> {OUT / 'object-graph.md'}")
