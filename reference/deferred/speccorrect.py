"""`kit spec-correct`: ghi lại một chỗ spec mô tả sai so với server (tên trường, định dạng giá trị) và dùng bản
đã hiệu chỉnh cho các bước sau.

Khi phản hồi của server (thông báo lỗi, response) cho thấy tên trường hoặc định dạng giá trị thật khác spec:
1. Lệnh này ghi hiệu chỉnh vào /work/out/spec-corrections.jsonl và **tự ghi một phát hiện `doc-mismatch`** vào sổ,
   nên mọi chỗ spec sai đều được báo trong report, không bị âm thầm sửa.
2. In toàn bộ tập giá trị enum của trường **đã đổi sang định dạng thật**, để thử từng giá trị.
3. `kit st-enrich` (có hoặc không có --value-sets) áp mọi hiệu chỉnh vào spec.enriched.json trước khi thêm enum.
"""
import json
import re

from kitcore import OUT, load_spec
from surface import Resolver, iter_ops

FILE = OUT / "spec-corrections.jsonl"
STYLES = ("camel", "pascal", "snake", "upper", "lower", "kebab")


def words(v):
    v = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(v))
    return [w for w in re.split(r"[\s_\-.]+", v) if w]


def restyle(v, style):
    w = [x.lower() for x in words(v)]
    if not w or not style:
        return v
    return {"camel": w[0] + "".join(x.capitalize() for x in w[1:]),
            "pascal": "".join(x.capitalize() for x in w),
            "snake": "_".join(w), "upper": "_".join(w).upper(), "lower": "".join(w),
            "kebab": "-".join(w)}[style]


def load():
    if not FILE.exists():
        return []
    out = []
    for line in FILE.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _schemas_with(spec, field):
    """Mọi schema (kể cả qua $ref, lồng trong mảng) có thuộc tính tên `field`, kèm operation dùng nó."""
    R = Resolver(spec)
    found = {}

    def visit(schema, where, depth=0, seen=()):
        s = R.deref(schema)
        if not s or depth > 8 or id(s) in seen:
            return
        seen = seen + (id(s),)
        for key in ("allOf", "oneOf", "anyOf"):
            for sub in s.get(key, []) or []:
                visit(sub, where, depth + 1, seen)
        if isinstance(s.get("items"), dict):
            visit(s["items"], where, depth + 1, seen)
        props = s.get("properties") or {}
        if field in props:
            found.setdefault(id(s), [s, set()])[1].add(where)
        for ps in props.values():
            visit(ps, where, depth + 1, seen)

    for m, path, op, common in iter_ops(spec):
        where = f"{m} {path}"
        for prm in list(common) + list(op.get("parameters", []) or []):
            prm = R.deref(prm)
            if prm.get("in") == "body":
                visit(prm.get("schema", {}), where)
        rb = R.deref(op.get("requestBody", {}))
        for media in (rb.get("content") or {}).values():
            visit(media.get("schema", {}), where)
    return R, list(found.values())


def apply(spec, corrections):
    """Áp hiệu chỉnh vào spec (đã deepcopy bởi bên gọi): đổi tên thuộc tính, đổi định dạng/ánh xạ giá trị enum."""
    for c in corrections:
        R, hits = _schemas_with(spec, c["field"])
        for s, _ops in hits:
            p = R.deref(s["properties"][c["field"]])
            prop = dict(p)
            if prop.get("enum"):
                mp = c.get("map") or {}
                prop["enum"] = [mp.get(str(v), restyle(v, c.get("value_style"))) for v in prop["enum"]]
            new = c.get("rename") or c["field"]
            del s["properties"][c["field"]]
            s["properties"][new] = prop
            if c["field"] in (s.get("required") or []):
                s["required"] = [new if r == c["field"] else r for r in s["required"]]
    return spec


def run(args):
    spec = load_spec()
    R, hits = _schemas_with(spec, args.field)
    if not hits:
        raise SystemExit(f"không có thuộc tính body nào tên '{args.field}' trong spec")
    mp = {}
    for m in args.map or []:
        k, _, v = m.partition("=")
        mp[k.strip()] = v.strip()
    if not (args.rename or args.value_style or mp):
        raise SystemExit("cần ít nhất một trong --rename, --value-style, --map")
    ops = sorted({o for _, w in hits for o in w})
    enum = []
    for s, _ in hits:
        enum += [v for v in (R.deref(s["properties"][args.field]).get("enum") or []) if v not in enum]
    rec = {"field": args.field, "rename": args.rename, "value_style": args.value_style, "map": mp,
           "evidence": args.evidence, "request_ids": args.request_ids or [], "operations": ops}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("a") as fh:
        fh.write(json.dumps({k: v for k, v in rec.items() if v not in (None, [], {}, "")}, ensure_ascii=False) + "\n")

    # Ghi phát hiện doc-mismatch: spec sai là một phát hiện phải báo, không âm thầm sửa.
    import findings
    from types import SimpleNamespace
    parts = []
    if args.rename:
        parts.append(f"tên trường thật là `{args.rename}` (spec ghi `{args.field}`)")
    if args.value_style or mp:
        parts.append(f"giá trị dạng {args.value_style or 'ánh xạ riêng'} (spec ghi dạng `{enum[0] if enum else '?'}`)")
    findings.add(SimpleNamespace(
        id=None, title=f"Spec mô tả sai trường `{args.field}`: " + "; ".join(parts),
        kind="doc-mismatch", oracle="schema",
        source=f"SOURCED: spec khai báo `{args.field}`; phản hồi server: {args.evidence}",
        severity="low", endpoint=", ".join(ops[:6]) + (" …" if len(ops) > 6 else ""), request=None,
        observed=args.evidence, expected=f"spec mô tả đúng trường `{args.field}`", evidence=None,
        request_ids=args.request_ids, verified=True, component=args.component))

    print(f"đã ghi hiệu chỉnh vào {FILE}; áp cho {len(ops)} operation: {', '.join(ops[:8])}" + (" …" if len(ops) > 8 else ""))
    if enum:
        new = [mp.get(str(v), restyle(v, args.value_style)) for v in enum]
        print(f"Tập giá trị theo định dạng thật ({len(new)}), thử TỪNG giá trị trên mọi operation trên:")
        print("  " + json.dumps(new, ensure_ascii=False))
    print("Spec đã hiệu chỉnh: `kit st-enrich` (không cần --value-sets) ghi /work/out/spec.enriched.json.")
