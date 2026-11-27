"""`kit lifecycle`: kiểm vòng đời ghi/sửa/xóa trên object do chính kit tạo (tất định, không cần LLM).

    kit lifecycle [--collections /a/,/b/] [--minutes 3] [--max-fields 12] [--account <tên>]

Với mỗi collection có POST và detail có PATCH/PUT/DELETE (theo surface-map.json):
1. Tạo object bằng `kit build` (tiền đề dùng object có sẵn hoặc dựng mới), GET lại, so trường đã gửi.
2. Danh mục trường: OPTIONS (metadata kiểu DRF: type, read_only, choices) nếu server hỗ trợ, nếu không thì schema.
   - Trường ghi được: PATCH giá trị hợp lệ khác giá trị hiện tại, đọc lại; 2xx mà giá trị không đổi là **bỏ qua âm thầm**.
   - PATCH giá trị sai kiểu (chuỗi cho số/bool, chuỗi cho object, object cho chuỗi): kỳ vọng 4xx.
   - Trường read-only: PATCH giá trị khác, kỳ vọng bị bỏ qua hoặc 400, không được đổi.
3. PUT lại toàn bộ trường ghi được (đọc từ GET), kỳ vọng 2xx.
4. Hành động con của object (path dưới detail): GET rồi POST `{}`, kỳ vọng không 5xx.
5. DELETE, GET (kỳ vọng 404 hoặc trạng thái chờ xóa), DELETE lần hai và PATCH object đã xóa (kỳ vọng 404/4xx).
Chỉ ghi lên object tự tạo. Kết quả: /work/out/lifecycle.json (mọi bước) và lifecycle.md (bất thường).
Bất thường là ứng viên: 5xx là lỗi theo quy ước HTTP; các loại khác cần đối chiếu nguồn trước khi báo là lỗi.
"""
import json
import re
import time

from kitcore import OUT, account_headers, accounts, base_url, load_spec, remaining_minutes, session, system_op, write_json

DETAIL_ID = re.compile(r"\{[^}/]+\}")


def _jget(r):
    try:
        return r.json()
    except ValueError:
        return None


def _ops(smap):
    return {(o["method"], o["path"]) for o in smap.get("operations", [])}


def targets(smap, only=None):
    ops = _ops(smap)
    out = []
    for c in smap.get("collections", []):
        p, d = c["path"], c.get("detail")
        if not d or ("POST", p) not in ops or system_op("POST", p):
            continue
        if not any((m, d) in ops for m in ("PATCH", "PUT", "DELETE")):
            continue
        if only and p not in only:
            continue
        kids = sorted({path for (m, path) in ops if path.startswith(d.rstrip("/") + "/") and path != d
                       and path.count("{") == d.count("{")})
        out.append({"path": p, "detail": d, "children": kids,
                    "methods": sorted(m for m in ("GET", "PATCH", "PUT", "DELETE") if (m, d) in ops)})
    return out


def field_catalog(s, base, path, obj, spec_fields):
    """{tên: {type, read_only, choices}} từ OPTIONS (DRF), bổ sung trường thấy trong object/schema."""
    cat = {}
    try:
        r = s.options(base + path, timeout=20)
        meta = (_jget(r) or {}).get("actions") or {}
        for verb in ("PUT", "POST"):
            for k, v in (meta.get(verb) or {}).items():
                if isinstance(v, dict):
                    cat.setdefault(k, {"type": v.get("type"), "read_only": bool(v.get("read_only")),
                                       "choices": [c.get("value") for c in v.get("choices") or [] if isinstance(c, dict)],
                                       "src": "options"})
    except Exception:  # noqa: BLE001
        pass
    has_meta = bool(cat)
    for k, v in (spec_fields or {}).items():
        # Có metadata runtime mà trường không nằm trong đó: runtime không nhận ghi trường này (AWX bỏ trường read-only
        # khỏi actions), coi là read-only thay vì tin spec (spec có thể lệch version).
        cat.setdefault(k, {"type": v.get("type"), "read_only": True if has_meta else bool(v.get("readOnly")),
                           "choices": v.get("enum") or [], "src": "spec"})
    for k, v in (obj or {}).items():
        if k not in cat and k not in ("related", "summary_fields", "url", "type", "id"):
            cat[k] = {"type": {bool: "boolean", int: "integer", str: "string", dict: "object", list: "array"}.get(type(v)),
                      "read_only": True if has_meta else None, "choices": [], "src": "object"}
    return cat


SKIP = re.compile(r"^(id|url|created|modified|last_updated|related|summary_fields|type|display|password|.*_secret|.*token.*)$")


def alt_value(f, cur, n):
    """Giá trị hợp lệ khác giá trị hiện tại, hoặc None nếu không đoán được."""
    t, ch = f.get("type"), [c for c in (f.get("choices") or []) if c not in (None, "")]
    if ch:
        others = [c for c in ch if c != cur]
        return others[0] if others else None
    if t == "boolean" or isinstance(cur, bool):
        return not bool(cur)
    if t in ("integer", "number") or (isinstance(cur, int) and not isinstance(cur, bool)):
        return (cur or 0) + 1 if isinstance(cur, (int, float)) else 1
    if t in ("string", "choice", "field", None) and (cur is None or isinstance(cur, str)):
        return f"lc-{n}-{int(time.time()) % 100000}"
    return None


def wrong_value(f, cur):
    t = f.get("type")
    if t in ("integer", "number", "boolean") or isinstance(cur, (bool, int, float)):
        return "not-a-number"
    if t in ("object", "json", "dict") or isinstance(cur, dict):
        return "not-an-object"
    if t in ("string", None) and isinstance(cur, str):
        return {"unexpected": ["object"]}
    return None


def _norm(v):
    """So giá trị sau khi bỏ khác biệt trình bày: trường lựa chọn đọc lại dạng {"value", "label"} (NetBox), khác hoa thường
    (MAC đọc lại chữ hoa). Lượt 20/11 trên NetBox: 29/40 bất thường là do hai kiểu trình bày này."""
    if isinstance(v, dict) and "value" in v and set(v) <= {"value", "label", "id", "color", "description"}:
        v = v["value"]
    if isinstance(v, (dict, list)):
        return json.dumps(v, sort_keys=True)
    return str(v).lower()


def run(a):
    import build
    smap = json.loads((OUT / "surface-map.json").read_text()) if (OUT / "surface-map.json").exists() else None
    if not smap:
        raise SystemExit("chưa có surface-map.json, chạy `kit surface` trước")
    spec = load_spec()
    only = {x.strip() for x in a.collections.split(",")} if a.collections else None
    tg = targets(smap, only)
    acc = a.account or (accounts()[0]["name"] if accounts() else None)
    s = session("lifecycle", account_headers(acc))
    base = base_url().rstrip("/")
    b = build.Builder(spec, acc)
    t_end = time.time() + a.minutes * 60
    left = remaining_minutes()
    if left is not None:
        t_end = min(t_end, time.time() + max(0.2, left - 0.3) * 60)
    steps, anomalies = [], []

    def rec(col, step, method, url, body, r, verdict, note=""):
        st = r.status_code if r is not None else None
        row = {"collection": col, "step": step, "method": method, "url": url[len(base):] if url.startswith(base) else url,
               "body": body, "status": st, "verdict": verdict, "note": note}
        steps.append(row)
        if verdict != "ok":
            anomalies.append(row)
        return row

    def call(method, url, body=None):
        try:
            return s.request(method, url, json=body, timeout=30)
        except Exception:  # noqa: BLE001
            return None

    done = 0
    for t in tg:
        if time.time() > t_end:
            break
        col = t["path"]
        try:
            built = b.build(col)
        except SystemExit as e:
            steps.append({"collection": col, "step": "create", "verdict": "skip", "note": str(e)[:200]})
            continue
        oid = built.get("ref") if built.get("ref") is not None else built.get("id")  # v3.4: {slug}/{item_id}
        if oid is None:
            continue
        durl = base + DETAIL_ID.sub(str(oid), t["detail"], count=1)
        r = call("GET", durl)
        obj = _jget(r) if r is not None and r.ok else {}
        for k, v in built["payload"].items():
            if k in (obj or {}) and not isinstance(v, (dict, list)) and _norm(obj[k]) != _norm(v) and not isinstance(obj[k], dict):
                rec(col, "readback-create", "GET", durl, None, r, "readback-mismatch", f"{k}: gửi {v!r}, đọc lại {obj[k]!r}")
        sch = b.body_schema(col)
        cat = field_catalog(s, base, durl[len(base):], obj, (sch or {}).get("properties"))
        n = 0
        for name, f in sorted(cat.items()):
            if time.time() > t_end or n >= a.max_fields or SKIP.match(name):
                continue
            if obj and name not in obj:
                continue  # trường chỉ có trong spec/metadata mà object thật không có (spec lệch version): bỏ, tránh báo nhầm
            cur = (obj or {}).get(name)
            if isinstance(cur, dict) and "id" in cur:
                continue  # khóa ngoại dạng lồng: không đoán id khác
            if f.get("read_only"):
                v = alt_value({**f, "choices": []}, cur, n) if cur is not None else None
                if v is None:
                    continue
                n += 1
                r = call("PATCH", durl, {name: v})
                after = _jget(call("GET", durl)) or {}
                if r is not None and r.status_code >= 500:
                    rec(col, "patch-readonly", "PATCH", durl, {name: v}, r, "5xx")
                elif r is not None and r.ok and _norm(after.get(name)) == _norm(v) and _norm(cur) != _norm(v):
                    rec(col, "patch-readonly", "PATCH", durl, {name: v}, r, "readonly-changed", f"{name}: {cur!r} -> {v!r}")
                else:
                    rec(col, "patch-readonly", "PATCH", durl, {name: v}, r, "ok")
                continue
            v = alt_value(f, cur, n)
            if v is not None and "PATCH" in t["methods"]:
                n += 1
                r = call("PATCH", durl, {name: v})
                if r is not None and r.status_code >= 500:
                    rec(col, "patch-field", "PATCH", durl, {name: v}, r, "5xx")
                elif r is not None and r.ok:
                    after = _jget(call("GET", durl)) or {}
                    if name in after and _norm(after.get(name)) != _norm(v):
                        rec(col, "patch-field", "PATCH", durl, {name: v}, r, "silently-ignored",
                            f"{name}: gửi {v!r}, 2xx nhưng đọc lại {after.get(name)!r}")
                    else:
                        rec(col, "patch-field", "PATCH", durl, {name: v}, r, "ok")
                        obj = after or obj
                else:
                    rec(col, "patch-field", "PATCH", durl, {name: v}, r, "ok", "4xx")
            w = wrong_value(f, cur)
            if w is not None and "PATCH" in t["methods"]:
                r = call("PATCH", durl, {name: w})
                if r is not None and r.status_code >= 500:
                    rec(col, "patch-wrong-type", "PATCH", durl, {name: w}, r, "5xx")
                elif r is not None and r.ok:
                    after = _jget(call("GET", durl)) or {}
                    rec(col, "patch-wrong-type", "PATCH", durl, {name: w}, r, "wrong-type-accepted",
                        f"{name}: nhận {w!r}, đọc lại {after.get(name)!r}")
                else:
                    rec(col, "patch-wrong-type", "PATCH", durl, {name: w}, r, "ok")
        if "PUT" in t["methods"] and time.time() < t_end:
            cur = _jget(call("GET", durl)) or {}
            body = {k: v for k, v in cur.items() if k in cat and not cat[k].get("read_only") and not SKIP.match(k)
                    and not isinstance(v, dict)}
            r = call("PUT", durl, body)
            rec(col, "put", "PUT", durl, body, r, "5xx" if r is not None and r.status_code >= 500 else "ok")
        for kid in t["children"]:
            if time.time() > t_end:
                break
            kurl = base + DETAIL_ID.sub(str(oid), kid, count=1)
            for m in ("GET", "POST"):
                if (m, kid) not in _ops(smap):
                    continue
                r = call(m, kurl, {} if m == "POST" else None)
                rec(col, f"child-{m.lower()}", m, kurl, {} if m == "POST" else None, r,
                    "5xx" if r is not None and r.status_code >= 500 else "ok")
        if "DELETE" in t["methods"]:
            r = call("DELETE", durl)
            rec(col, "delete", "DELETE", durl, None, r, "5xx" if r is not None and r.status_code >= 500 else "ok")
            deleted = r is not None and r.ok
            if deleted:
                time.sleep(1)
                g = call("GET", durl)
                js = _jget(g) if g is not None else None
                pending = isinstance(js, dict) and (js.get("pending_deletion") or js.get("pending_delete"))
                rec(col, "get-after-delete", "GET", durl, None, g,
                    "5xx" if g is not None and g.status_code >= 500 else
                    "still-readable" if g is not None and g.ok and not pending else "ok")
                for m, bd in (("DELETE", None), ("PATCH", {"description": "after-delete"})):
                    r2 = call(m, durl, bd)
                    rec(col, f"{m.lower()}-after-delete", m, durl, bd, r2,
                        "5xx" if r2 is not None and r2.status_code >= 500 else
                        "write-after-delete" if (m == "PATCH" and r2 is not None and r2.ok and not pending) else "ok")
        done += 1
    write_json(OUT / "lifecycle.json", {"collections": done, "steps": steps})
    lines = ["# Vòng đời object tự tạo (kit lifecycle)", "",
             f"{done} collection, {len(steps)} bước, {len(anomalies)} bất thường. Bất thường là ứng viên: 5xx là lỗi "
             "theo quy ước HTTP; loại khác cần đối chiếu nguồn (spec, tài liệu) trước khi báo là lỗi.", ""]
    for x in anomalies:
        lines.append(f"- [{x['verdict']}] {x['method']} {x['url']} -> {x['status']} ({x['collection']}, {x['step']})"
                     + (f": {x['note']}" if x.get("note") else "") + (f" body={json.dumps(x['body'], ensure_ascii=False)[:120]}" if x.get("body") is not None else ""))
    (OUT / "lifecycle.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:40]))
