"""`kit surface`: trinh sát tất định.

Ra ba file trong /work/out:
- surface-map.json: tóm tắt spec (operation, enum, chuỗi phân loại không có enum, cặp *_type + *_id,
  trường dùng chung giữa nhiều operation, collection, tài nguyên kiểu cấu hình, endpoint liệt kê loại).
- snapshot/<tài khoản>/...: body của mọi GET collection không tham số và vài GET chi tiết, theo từng tài khoản.
- values.json: giá trị thật lấy từ snapshot (id theo collection, giá trị đang dùng của các trường phân loại,
  phần tử của endpoint liệt kê loại). Dùng làm bộ nhớ giá trị cho các bước sau.

Mọi heuristic dựa trên tên chung (type, kind, operation, config...), không theo service cụ thể.
"""
import json
import re
from collections import defaultdict

from kitcore import OUT, accounts, base_url, load_spec, remaining_minutes, session, write_json
from traffic import as_json, item_ids, items_of

METHODS = ("get", "put", "post", "delete", "patch")
DISCRIM_NAME = re.compile(r"(^|_|[a-z])(type|kind|operation|operator|mode|format|category|scope|action|"
                          r"variableoperation|content_?type|media_?type)s?$", re.I)
DISCRIM_DESC = re.compile(r"one of|allowed values|supported|possible values|valid values|must be|either", re.I)
CONFIG_SEG = re.compile(r"custom|field|setting|config|template|definition|form|choice|propert|attribute|tag|"
                        r"extra|option|preference|rule|polic", re.I)
ENUM_SEG = re.compile(r"types?$|choices|content-types|object-types|enums|kinds|categories|dictionary", re.I)


class Resolver:
    def __init__(self, spec):
        self.spec = spec

    def deref(self, node, depth=0):
        while isinstance(node, dict) and "$ref" in node and depth < 20:
            ref = node["$ref"]
            if not ref.startswith("#/"):
                return {}
            cur = self.spec
            for part in ref[2:].split("/"):
                cur = cur.get(part.replace("~1", "/").replace("~0", "~"), {}) if isinstance(cur, dict) else {}
            node, depth = cur, depth + 1
        return node if isinstance(node, dict) else {}

    def props(self, schema, depth=0, prefix=""):
        """Liệt kê (tên, schema) của thuộc tính, đi qua allOf/oneOf/anyOf và object lồng tối đa 2 cấp."""
        out = []
        s = self.deref(schema)
        if depth > 3:
            return out
        for key in ("allOf", "oneOf", "anyOf"):
            for sub in s.get(key, []) or []:
                out += self.props(sub, depth + 1, prefix)
        if s.get("type") == "array" and isinstance(s.get("items"), dict):
            out += self.props(s["items"], depth + 1, prefix)
        for name, ps in (s.get("properties") or {}).items():
            p = self.deref(ps)
            out.append((prefix + name, p))
            items = self.deref(p.get("items")) if p.get("type") == "array" and isinstance(p.get("items"), dict) else {}
            if depth < 2 and (p.get("properties") or p.get("allOf") or items.get("properties") or items.get("allOf")):
                # đi cả vào mảng object (ví dụ danh sách điều kiện lọc trong body), không chỉ object lồng
                out += self.props(items or p, depth + 1, prefix + name + "[].") if items else \
                    self.props(p, depth + 1, prefix + name + ".")
        return out


def iter_ops(spec):
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        common = item.get("parameters", [])
        for m, op in item.items():
            if m.lower() in METHODS and isinstance(op, dict):
                yield m.upper(), path, op, common


def digest(spec):
    R = Resolver(spec)
    ops, enums, discrim, pairs, shared = [], defaultdict(set), {}, set(), defaultdict(set)
    qparams, hparams = set(), set()
    for m, path, op, common in iter_ops(spec):
        fields = []
        for prm in list(common) + list(op.get("parameters", []) or []):
            prm = R.deref(prm)
            loc = prm.get("in")
            if loc == "body":  # Swagger 2
                fields += [(n, s, "body") for n, s in R.props(prm.get("schema", {}))]
            elif loc in ("query", "path", "header", "formData"):
                if loc == "query":
                    qparams.add(prm.get("name", "?"))
                elif loc == "header":
                    hparams.add(prm.get("name", "?"))
                sch = R.deref(prm.get("schema", prm))
                fields.append((prm.get("name", "?"), {**sch, "description": prm.get("description", sch.get("description", ""))}, loc))
        rb = R.deref(op.get("requestBody", {}))
        for ct, media in (rb.get("content") or {}).items():
            fields += [(n, s, "body") for n, s in R.props(media.get("schema", {}))]
            break
        names = set()
        for name, sch, loc in fields:
            leaf = name.split(".")[-1]
            names.add(leaf)
            shared[leaf].add(f"{m} {path}")
            if sch.get("enum"):
                enums[leaf] |= {str(x) for x in sch["enum"]}
            elif sch.get("type") in ("string", None) and not sch.get("format") and (
                    DISCRIM_NAME.search(leaf) or DISCRIM_DESC.search(sch.get("description", "") or "")):
                d = discrim.setdefault(leaf, {"operations": set(), "locations": set(), "description": ""})
                d["operations"].add(f"{m} {path}")
                d["locations"].add(loc)
                if sch.get("description") and not d["description"]:
                    d["description"] = sch["description"][:300]
        for n in names:
            for suf in ("_type", "Type"):
                if n.endswith(suf):
                    base = n[: -len(suf)]
                    for idn in (base + "_id", base + "Id", base + "_ids"):
                        if idn in names:
                            pairs.add((n, idn, f"{m} {path}"))
        ops.append({"method": m, "path": path, "tags": op.get("tags", []), "secured": bool(op.get("security", spec.get("security"))),
                    "n_fields": len(fields)})
    return {
        "n_operations": len(ops),
        "operations": ops,
        "enums": {k: sorted(v) for k, v in sorted(enums.items())},
        "discriminators_without_enum": {k: {"operations": sorted(v["operations"]), "n_operations": len(v["operations"]),
                                            "locations": sorted(v["locations"]), "description": v["description"]}
                                        for k, v in sorted(discrim.items(), key=lambda kv: -len(kv[1]["operations"]))},
        "type_id_pairs": [{"type_field": a, "id_field": b, "operation": o} for a, b, o in sorted(pairs)],
        "shared_fields": {k: sorted(v) for k, v in sorted(shared.items()) if len(v) >= 3 and (k in discrim or k in enums)},
        "query_params": sorted(qparams),
        "header_params": sorted(hparams),
    }


def collections(spec):
    """GET path không có tham số path và không có query bắt buộc."""
    R = Resolver(spec)
    out = []
    paths = spec.get("paths") or {}
    for path, item in paths.items():
        if "{" in path or not isinstance(item, dict) or "get" not in item:
            continue
        prms = [R.deref(p) for p in list(item.get("parameters", [])) + list(item["get"].get("parameters", []) or [])]
        if any(p.get("required") and p.get("in") in ("query", "header") for p in prms):
            continue
        detail = next((p for p in paths if p.startswith(path.rstrip("/") + "/{") and p.count("{") == 1
                       and p.rstrip("/").endswith("}") and "get" in (paths[p] or {})), None)
        out.append({"path": path, "detail": detail})
    return out


def _safe(path):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", path.strip("/")) or "root"


def run(args):
    spec = load_spec()
    dg = digest(spec)
    cols = collections(spec)[: args.max_collections]
    accts = accounts() or [{"name": "anon", "headers": {}}]
    base = base_url()
    snap = OUT / "snapshot"
    summary = {}
    ids_by_col, field_values, enum_endpoints, config_cols = {}, defaultdict(set), {}, []
    discrim_names = set(dg["discriminators_without_enum"]) | set(dg["enums"])
    truncated = False
    # Bản sơ bộ chỉ từ spec, ghi ngay: stage bị cắt giữa chừng (một request treo tới 20 giây) vẫn để lại surface-map cho
    # authz-matrix, lifecycle, plan (lượt 2026-11-20-lc-3: surface hết giờ, cả chuỗi sau không chạy).
    if not (OUT / "surface-map.json").exists():
        write_json(OUT / "surface-map.json", {**dg, "truncated": True, "collections": cols, "config_collections_with_data": [],
                                              "enumeration_endpoints": [], "snapshot": {}, "preliminary": True})
    if not (OUT / "values.json").exists():
        write_json(OUT / "values.json", {"ids_by_collection": {}, "observed_field_values": {}, "enumeration_endpoints": {},
                                         "preliminary": True})

    def out_of_time():
        # Dừng sớm khi stage sắp hết trần để vẫn kịp ghi surface-map.json và values.json (lượt 19/11: AWX bị cắt
        # ở trần, không có values.json, authz-matrix không chạy được).
        m = remaining_minutes()
        return m is not None and m < 0.5

    for a in accts:
        s = session("surface", a["headers"])
        rows = []
        for col in cols:
            if out_of_time():
                truncated = True
                break
            url = base + col["path"]
            try:
                r = s.get(url, timeout=20)
                status, text = r.status_code, r.text
            except Exception as e:  # noqa: BLE001
                status, text = f"ERR {type(e).__name__}", ""
            body = as_json(text)
            items = items_of(body)
            rec = {"path": col["path"], "status": status, "n_items": len(items) if items is not None else None}
            (snap / a["name"]).mkdir(parents=True, exist_ok=True)
            (snap / a["name"] / (_safe(col["path"]) + ".json")).write_text(text[:300_000])
            if items:
                ids = sorted({i for it in items for i in item_ids(it)[:1]})[:50]
                ids_by_col.setdefault(col["path"], ids)
                for it in items:
                    for k, v in it.items():
                        if k in discrim_names and isinstance(v, (str, int)) and len(str(v)) < 100:
                            field_values[k].add(str(v))
                        elif k in discrim_names and isinstance(v, dict):
                            for kk in ("value", "id", "name", "label"):
                                if isinstance(v.get(kk), (str, int)):
                                    field_values[k].add(str(v[kk]))
                                    break
                last = col["path"].rstrip("/").split("/")[-1]
                if ENUM_SEG.search(last):
                    enum_endpoints[col["path"]] = [{k: v for k, v in it.items() if isinstance(v, (str, int, bool)) and len(str(v)) < 80}
                                                   for it in items[:300]]
                if CONFIG_SEG.search(col["path"]) and col["path"] not in config_cols:
                    config_cols.append(col["path"])
                if col["detail"] and isinstance(status, int) and status < 300:
                    for it in items[: args.details]:
                        ids = item_ids(it)
                        if not ids:
                            continue
                        durl = base + re.sub(r"\{[^}]+\}", ids[0], col["detail"])
                        try:
                            dr = s.get(durl, timeout=20)
                            rec.setdefault("details", []).append({"id": ids[0], "status": dr.status_code})
                            (snap / a["name"] / (_safe(col["path"]) + f"__{_safe(ids[0])}.json")).write_text(dr.text[:300_000])
                        except Exception:  # noqa: BLE001
                            pass
            rows.append(rec)
        summary[a["name"]] = rows
    if truncated:
        print("surface: sắp hết trần stage, dừng chụp snapshot sớm (dữ liệu chưa đủ mọi tài khoản/collection)")
    smap = {**dg, "truncated": truncated, "collections": cols, "config_collections_with_data": config_cols,
            "enumeration_endpoints": sorted(enum_endpoints), "snapshot": summary}
    write_json(OUT / "surface-map.json", smap)
    write_json(OUT / "values.json", {"ids_by_collection": ids_by_col,
                                     "observed_field_values": {k: sorted(v)[:100] for k, v in field_values.items()},
                                     "enumeration_endpoints": enum_endpoints})
    # tóm tắt ngắn
    print(f"surface: {dg['n_operations']} operation, {len(cols)} collection, {len(accts)} tài khoản -> {OUT/'surface-map.json'}")
    for a, rows in summary.items():
        ok = sum(1 for r in rows if isinstance(r["status"], int) and r["status"] < 300)
        nonempty = [r["path"] for r in rows if r.get("n_items")]
        print(f"- [{a}] {ok}/{len(rows)} collection 2xx; có dữ liệu: {len(nonempty)}: {', '.join(nonempty[:25])}{' …' if len(nonempty) > 25 else ''}")
    dw = dg["discriminators_without_enum"]
    print(f"- Chuỗi phân loại không có enum: {len(dw)} trường; nhiều operation nhất: " +
          "; ".join(f"{k} ({v['n_operations']} op)" for k, v in list(dw.items())[:12]))
    if dg["type_id_pairs"]:
        tp = sorted({(p["type_field"], p["id_field"]) for p in dg["type_id_pairs"]})
        print(f"- Cặp *_type + *_id: {len(tp)}: " + "; ".join(f"{a}+{b}" for a, b in tp[:12]))
    if config_cols:
        print(f"- Tài nguyên kiểu cấu hình có dữ liệu: {', '.join(config_cols[:15])}")
    if enum_endpoints:
        print(f"- Endpoint liệt kê loại có dữ liệu: {', '.join(list(enum_endpoints)[:10])}")
    if field_values:
        print("- Giá trị đang dùng của trường phân loại: " +
              "; ".join(f"{k}={sorted(v)[:5]}" for k, v in list(field_values.items())[:10]))
    print(f"(chi tiết: surface-map.json, values.json, snapshot/)")
