"""`kit st-enrich`: ghi hiểu biết của agent ngược vào spec để Schemathesis dùng.

Đầu vào: file JSON {"<tên trường>": ["giá trị 1", "giá trị 2", ...]} gồm các giá trị agent đã xác nhận là hợp lệ
(ví dụ lấy từ endpoint liệt kê loại, dữ liệu có sẵn, thông báo lỗi). Kit thêm `enum` cho **mọi** tham số và
thuộc tính có cùng tên trên toàn spec (kể cả trong schema dùng chung qua $ref), rồi ghi
/work/out/spec.enriched.json. Sau đó chạy, ví dụ:

    kit st-scan --spec /work/out/spec.enriched.json --mode positive --phases coverage,fuzzing --ops '<regex>'

Pha coverage sẽ thử từng giá trị enum trên mọi operation có trường đó. Giá trị do agent suy ra là ASSUMED cho
tới khi có nguồn trong spec hoặc service.md.
"""
import copy
import json
from pathlib import Path

from kitcore import OUT, load_spec, write_json
from surface import Resolver, iter_ops


def _apply(schema, values, mode):
    if mode == "examples":
        schema["examples"] = list(values)
        schema.setdefault("example", values[0])
    else:
        schema["enum"] = list(values)
        schema.pop("pattern", None)
        if schema.get("type") not in ("string", None):
            schema["type"] = "string"


def enrich(spec, value_sets, mode="enum"):
    spec = copy.deepcopy(spec)
    R = Resolver(spec)
    touched = {}
    seen = set()

    def visit(schema, where, depth=0):
        s = R.deref(schema)
        if not s or depth > 6 or id(s) in seen:
            return
        seen.add(id(s))
        for key in ("allOf", "oneOf", "anyOf"):
            for sub in s.get(key, []) or []:
                visit(sub, where, depth + 1)
        if isinstance(s.get("items"), dict):
            visit(s["items"], where, depth + 1)
        for name, ps in (s.get("properties") or {}).items():
            p = R.deref(ps)
            if name in value_sets and p.get("type") in ("string", None, "integer") and not p.get("$ref"):
                _apply(p if "$ref" not in ps else p, value_sets[name], mode)
                touched.setdefault(name, set()).add(where)
            visit(ps, where, depth + 1)

    for m, path, op, common in iter_ops(spec):
        where = f"{m} {path}"
        for prm in list(common) + list(op.get("parameters", []) or []):
            prm = R.deref(prm)
            if prm.get("in") == "body":
                visit(prm.get("schema", {}), where)
            elif prm.get("name") in value_sets:
                target = R.deref(prm["schema"]) if "schema" in prm else prm
                _apply(target, value_sets[prm["name"]], mode)
                touched.setdefault(prm["name"], set()).add(where)
        rb = R.deref(op.get("requestBody", {}))
        for media in (rb.get("content") or {}).values():
            visit(media.get("schema", {}), where)
    return spec, {k: sorted(v) for k, v in touched.items()}


def run(args):
    import speccorrect
    vs = json.loads(Path(args.value_sets).read_text()) if args.value_sets else {}
    vs = {k: [str(x) for x in v] for k, v in vs.items() if v}
    base = copy.deepcopy(load_spec(args.spec) if args.spec else load_spec())
    corr = speccorrect.load()
    if corr:
        speccorrect.apply(base, corr)
        print(f"st-enrich: áp {len(corr)} hiệu chỉnh spec từ {speccorrect.FILE}")
    spec, touched = enrich(base, vs, args.mode)
    dest = Path(args.out) if args.out else OUT / "spec.enriched.json"
    write_json(dest, spec)
    ops = sorted({o for v in touched.values() for o in v})
    print(f"st-enrich: {len(vs)} trường, áp vào {len(ops)} operation -> {dest}")
    for k, v in touched.items():
        print(f"- {k}: {len(v)} operation, ví dụ {', '.join(v[:5])}")
    missing = [k for k in vs if k not in touched]
    if missing:
        print(f"- không tìm thấy trong spec: {', '.join(missing)}")
    if ops:
        import re
        rx = "^(" + "|".join(re.escape(o.split(' ', 1)[1]) for o in ops[:80]) + ")$"
        print(f"Gợi ý: kit st-scan --spec {dest} --mode positive --phases coverage,fuzzing --ops '{rx[:300]}'")
