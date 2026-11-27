"""`kit build <collection>`: dựng một object hợp lệ tối thiểu cho collection, kèm chuỗi object tiền đề.

    kit build /api/circuits/circuits/ [--set cid=X --set status=active] [--new-parents] [--dry-run]

- Đọc schema body của POST: điền trường bắt buộc (enum lấy giá trị đầu, chuỗi có tiền tố stage, slug, số nhỏ nhất).
- Trường tham chiếu object khác (schema `Brief<X>Request`, `<X>Request`, hoặc tên trường như `provider`, `device_type`,
  `organization`): tìm collection tương ứng; mặc định dùng object có sẵn đầu tiên (đọc, không sửa), không có thì dựng
  đệ quy. `--new-parents` luôn tạo tiền đề mới (khi rule cần object cha của riêng mình).
- `--with <trường>` dựng cả trường tham chiếu không bắt buộc theo schema (ví dụ `--with device_type` cho template,
  `--with parent`).
- `--set k=v` ghi đè hoặc thêm trường (v là JSON nếu parse được, ví dụ `--set tags=[]`, `--set provider=3`).
- In id object vừa tạo, payload đã gửi và chuỗi tiền đề; ghi `/work/out/built.jsonl`. Server trả 400 thì in lỗi để sửa
  bằng `--set`.
"""
import json
import os
import re

import conv


def _key(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _singulars(seg):
    k = _key(seg)
    out = {k}
    for suf, rep in (("ies", "y"), ("ses", "s"), ("es", ""), ("s", "")):
        if k.endswith(suf) and len(k) - len(suf) >= 3:
            out.add(k[: -len(suf)] + rep)
    return {x for x in out if len(x) >= 4}
from kitcore import OUT, account_headers, accounts, base_url, load_spec, session
from surface import Resolver

STAGE = os.environ.get("KIT_STAGE", "kit")
# Hậu tố riêng cho mỗi lần gọi: các lần `kit build` khác nhau không sinh trùng tên, slug, địa chỉ (lượt 19/11: trùng
# giữa các lần gọi làm nhiều tiền đề bị 400 "already exists").
RUN = os.urandom(3).hex()
BUILT = OUT / "built.jsonl"


def _collections(spec):
    out = {}
    for path, item in (spec.get("paths") or {}).items():
        if "{" in path or not isinstance(item, dict) or "post" not in item:
            continue
        segs = [s for s in path.strip("/").split("/") if s]
        if segs:
            for n in _singulars(segs[-1]):
                out.setdefault(n, []).append(path)
    return out


def _ref_name(node):
    ref = None
    if isinstance(node, dict):
        ref = node.get("$ref")
        for k in ("allOf", "oneOf", "anyOf"):
            for sub in node.get(k) or []:
                ref = ref or (sub.get("$ref") if isinstance(sub, dict) else None)
    if not ref:
        return None
    name = ref.rsplit("/", 1)[-1]
    name = re.sub(r"^(Brief|Nested|Writable)", "", name)
    name = re.sub(r"(Request|Serializer)$", "", name)
    return _key(name)


class Builder:
    def __init__(self, spec, account=None, new_parents=False):
        self.spec, self.R = spec, Resolver(spec)
        self.cols = _collections(spec)
        self.base = base_url().rstrip("/")
        acc = account or (accounts()[0]["name"] if accounts() else None)
        self.s = session("build", account_headers(acc))
        self.new_parents = new_parents
        self.chain, self.n = [], 0
        self._opts = {}

    def options(self, path):
        """Metadata runtime kiểu DRF (OPTIONS -> actions.POST): {trường: {choices, required, type}}. Spec có thể lệch
        version với runtime (lượt lifecycle 20/11: enum đầu tiên của spec bị runtime từ chối), nên ưu tiên nguồn này."""
        if path not in self._opts:
            meta = {}
            try:
                js = self.s.options(self.base + path, timeout=20).json()
                for k, v in ((js.get("actions") or {}).get("POST") or {}).items():
                    if isinstance(v, dict):
                        meta[k] = {"choices": [c.get("value") for c in v.get("choices") or [] if isinstance(c, dict)
                                               and c.get("value") not in (None, "")],
                                   "required": bool(v.get("required")), "type": v.get("type")}
            except Exception:  # noqa: BLE001
                pass
            self._opts[path] = meta
        return self._opts[path]

    def target(self, field, node, here):
        keys = [k for k in (_ref_name(node), _key(field)) if k]
        for k in keys:
            cands = self.cols.get(k, [])
            if cands:
                # cùng nhóm path với collection đang dựng thì ưu tiên (ví dụ /api/dcim/...)
                pre = here.strip("/").split("/")[:2]
                cands = sorted(cands, key=lambda p: (p.strip("/").split("/")[:2] != pre, len(p)))
                return cands[0]
        return None

    def body_schema(self, path):
        op = (self.spec["paths"].get(path) or {}).get("post") or {}
        for prm in op.get("parameters") or []:  # Swagger 2: body là một tham số
            prm = self.R.deref(prm)
            if prm.get("in") == "body":
                return self.R.deref(prm.get("schema") or {})
        rb = self.R.deref(op.get("requestBody") or {})
        content = rb.get("content") or {}
        sch = (content.get("application/json") or next(iter(content.values()), {})).get("schema") or {}
        return self.R.deref(sch)

    def existing(self, path):
        try:
            r = self.s.get(self.base + path, params={"limit": 1}, timeout=20)
            js = r.json()
        except Exception:  # noqa: BLE001
            return None
        items = conv.items(js)  # v3.4: mọi khóa danh sách phổ biến (results, items, data...)
        if items and isinstance(items[0], dict):
            return conv.ident(items[0])
        return None

    def value(self, name, p, here, depth):
        p = self.R.deref(p) if "$ref" in p else p
        if p.get("enum"):
            return next((e for e in p["enum"] if e not in (None, "")), p["enum"][0])
        t = p.get("type")
        if t == "array":
            return []
        if t in ("integer", "number"):
            return max(p.get("minimum", 1) or 1, 1)
        if t == "boolean":
            return False
        if t == "string":
            self.n += 1
            if p.get("format") in ("date-time",):
                return "2026-01-01T00:00:00Z"
            if p.get("format") == "date":
                return "2026-01-01"
            toks = name.lower().split("_")
            # MAC xét trước IP: tên như mac_address chứa "address" từng rơi vào nhánh IP (review overfit 20/11)
            if "mac" in toks or p.get("format") == "mac":
                return f"02:{RUN[:2]}:{RUN[2:4]}:{RUN[4:6]}:{self.n // 256 % 256:02x}:{self.n % 256:02x}"
            if p.get("format") == "email" or "email" in toks:
                return f"{STAGE}-{RUN}{self.n}@example.invalid"
            if p.get("format") in ("ipv4", "ip") or "ip" in toks or name in ("address", "prefix"):
                a, b = int(RUN[:2], 16), (int(RUN[2:4], 16) + self.n) % 256
                return f"10.{a}.{b}.0/24" if "prefix" in toks else f"10.{a}.{b}.{1 + depth}/24"
            if p.get("format") in ("uri", "url"):
                return "http://example.invalid/" + STAGE
            v = f"{STAGE}-{name}-{RUN}{self.n}"
            if "slug" in name or (p.get("pattern") or "").startswith("^[-a-zA-Z0-9_]"):
                v = re.sub(r"[^a-z0-9_-]", "-", v.lower())
            return v[: p.get("maxLength", 200)]
        return None

    def build(self, path, overrides=None, depth=0, with_fields=()):
        if depth > 5:
            raise SystemExit(f"chuỗi tiền đề quá sâu tại {path}")
        sch = self.body_schema(path)
        props = {}
        for sub in [sch] + [self.R.deref(x) for x in sch.get("allOf", [])]:
            props.update(sub.get("properties") or {})
        required = set(sch.get("required") or []) | {r for x in sch.get("allOf", []) for r in self.R.deref(x).get("required", [])}
        body = {}
        for name in sorted(required | set(with_fields if depth == 0 else ())):
            if overrides and name in overrides:
                continue
            node = props.get(name, {})
            d = self.R.deref(node)
            tgt = self.target(name, node, path) if (_ref_name(node) or d.get("type") in ("integer", None, "object")) else None
            if tgt and tgt != path and d.get("type") != "string":
                ref_id = None if self.new_parents else self.existing(tgt)
                if ref_id is None:
                    ref_id = self.build(tgt, depth=depth + 1)["id"]
                body[name] = ref_id
                continue
            ch = (self.options(path).get(name) or {}).get("choices")
            body[name] = ch[0] if ch else self.value(name, d, path, depth)
        body.update(overrides or {})
        tried = {k: {body[k]} for k in body if not isinstance(body[k], (dict, list))}
        for _ in range(6):
            r = self.s.post(self.base + path, json=body, timeout=30)
            try:
                js = r.json()
            except ValueError:
                js = {"text": r.text[:400]}
            # Lỗi kiểu DRF {"field": ["This field is required."]}: điền đúng các trường đó rồi gửi lại (spec thiếu schema).
            # v3.4: lỗi kiểu FastAPI/pydantic (422 {"detail": [{"loc": [...], "msg": ...}]}) đổi về cùng dạng
            errs = list(conv.errors_by_field(js).items()) if isinstance(js, dict) and r.status_code in (400, 422) else []
            miss = [k for k, v in errs
                    if k not in body and isinstance(v, list) and any("required" in str(x).lower() for x in v)]
            if r.status_code in (400, 422) and not miss:
                # Lỗi dạng văn bản ngoài DRF (ví dụ Dolibarr "Bad Request: name field missing", "field 'x' is required")
                txt = json.dumps(js, ensure_ascii=False) if isinstance(js, (dict, list)) else str(js)
                for pat in (r"(\w+) field (?:is )?(?:missing|required)", r"field '?(\w+)'? (?:is )?(?:missing|required)",
                            r"missing (?:required )?(?:field|parameter)s? '?(\w+)'?", r"'?(\w+)'? is (?:a )?required"):
                    miss += [m for m in re.findall(pat, txt, re.I) if m not in body and m not in miss and m.lower() not in ("this", "field")]
            # Trường tham chiếu server đòi mà schema không ghi bắt buộc (20/11, replay log: {"project": ["... must have a
            # project assigned."]}, "Missing 'user', 'team', or 'organization'."): điền bằng object có sẵn hoặc tự dựng.
            if r.status_code in (400, 422):
                def _is_ref(n):
                    try:
                        t = self.target(n, {}, path)
                    except Exception:  # noqa: BLE001
                        return False
                    return bool(t) and t != path
                miss += [k for k, _ in errs if k not in body and k not in miss and _is_ref(k)]
                txt = json.dumps(js, ensure_ascii=False) if isinstance(js, (dict, list)) else str(js)
                quoted = [q for q in re.findall(r"'(\w+)'", txt) if q not in body and _is_ref(q)]
                if quoted and not any(q in miss for q in quoted):
                    miss.append(quoted[0])  # "một trong các trường" thì điền trường đầu dựng được
            fixed = False
            for k, v in errs:
                msg = " ".join(map(str, v)) if isinstance(v, list) else str(v)
                if k in body and k not in (overrides or {}) and re.search(r"valid choice|Must be ", msg):
                    # giá trị lựa chọn bị từ chối: thử lựa chọn khác (OPTIONS, spec enum, giá trị nêu trong thông báo)
                    cands = list((self.options(path).get(k) or {}).get("choices") or [])
                    cands += list(self.R.deref(self.body_schema(path).get("properties", {}).get(k, {})).get("enum") or [])
                    cands += re.findall(r"'([^']+)'", msg)
                    nxt = next((c for c in cands if c not in tried.setdefault(k, set())), None)
                    if nxt is not None:
                        tried[k].add(nxt)
                        body[k], fixed = nxt, True
                elif k in body and k not in (overrides or {}) and "pk value" in msg:
                    tgt = self.target(k, {}, path)  # trường là khóa ngoại mà bị điền chuỗi
                    if tgt and tgt != path:
                        ref_id = None if self.new_parents else self.existing(tgt)
                        body[k] = ref_id if ref_id is not None else self.build(tgt, depth=depth + 1)["id"]
                        fixed = True
            if not miss and not fixed:
                break
            for name in miss:
                tgt = self.target(name, {}, path)
                if tgt and tgt != path:
                    ref_id = None if self.new_parents else self.existing(tgt)
                    body[name] = ref_id if ref_id is not None else self.build(tgt, depth=depth + 1)["id"]
                else:
                    body[name] = self.value(name, {"type": "string"}, path, depth)
        if r.status_code >= 300:
            raise SystemExit(f"POST {path} -> {r.status_code}: {json.dumps(js, ensure_ascii=False)[:600]}\n"
                             f"payload: {json.dumps(body, ensure_ascii=False)[:600]}\n"
                             f"sửa bằng --set <trường>=<giá trị> (cho collection gốc) hoặc dựng tiền đề riêng rồi --set <trường>=<id>")
        # Id mới: trường id của object trả về, hoặc chính body nếu server trả số/chuỗi trơn (Dolibarr trả id dạng số).
        oid = conv.ident(js) if isinstance(js, dict) else js if isinstance(js, int) and not isinstance(js, bool) else \
            int(js) if isinstance(js, str) and js.isdigit() else js if isinstance(js, str) and js.strip() else None
        if oid is None and isinstance(js, dict) and "text" in js and js["text"].strip().isdigit():
            oid = int(js["text"].strip())
        # v3.4: định danh cho path detail theo tên tham số (`{slug}`, `{item_id}`); server trả chuỗi trơn (slug) thì
        # đọc lại object qua detail để lấy id.
        det = next((q for q in self.spec.get("paths", {}) if q.startswith(path.rstrip("/") + "/{")
                    and q.count("/") <= path.rstrip("/").count("/") + 1), None)
        ref = conv.ident(js, det) if isinstance(js, dict) else oid
        if det and not isinstance(js, dict) and oid is not None:
            try:
                r2 = self.s.get(self.base + conv.fill(det, oid), timeout=20)
                full = r2.json() if r2.ok else None
                if isinstance(full, dict):
                    oid = full.get("id", oid)
            except Exception:  # noqa: BLE001
                pass
        rec = {"collection": path, "id": oid, "ref": ref, "detail": det, "payload": body, "depth": depth, "stage": STAGE}
        self.chain.append(rec)
        BUILT.parent.mkdir(parents=True, exist_ok=True)
        with BUILT.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec


def _parse_set(items):
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        try:
            out[k.strip()] = json.loads(v)
        except ValueError:
            out[k.strip()] = v
    return out


def resolve_collection(spec, name):
    """Path collection trong spec từ path đầy đủ hoặc tên ngắn (`inventories`, `/inventories`). Lượt dt5-2 (20/11):
    agent gọi `kit build inventories`, kit báo "không có path /inventories" và agent hiểu là resource không tồn tại,
    rồi đánh dấu chặn hàng loạt kỳ vọng. Giờ tên ngắn được nối với collection có POST trùng tên đoạn cuối."""
    paths = spec.get("paths", {})
    path = name if name.startswith("/") else "/" + name
    for p in (path, path.rstrip("/") + "/", path.rstrip("/")):
        if p in paths:
            return p
    last = path.strip("/").split("/")[-1]
    cands = [p for p, it in paths.items() if "{" not in p and isinstance(it, dict) and "post" in it
             and p.strip("/").split("/")[-1] == last]
    if len(cands) == 1:
        print(f"(dùng path đầy đủ {cands[0]})")
        return cands[0]
    if len(cands) > 1:
        raise SystemExit(f"tên '{name}' khớp nhiều collection, chọn một path đầy đủ: {', '.join(sorted(cands))}")
    import difflib
    pool = [p for p, it in paths.items() if "{" not in p and isinstance(it, dict) and "post" in it]
    near = difflib.get_close_matches(path, pool, n=5, cutoff=0.4) or \
        [p for p in pool if last.rstrip("s") in p][:5]
    raise SystemExit(f"không có collection có POST nào ứng với '{name}' trong spec. Đây là lỗi cách gọi, KHÔNG có nghĩa "
                     f"resource không tồn tại: dùng path đầy đủ như trong spec (xem `rg -n '{last}' input/$SPEC_NAME` hoặc "
                     f"surface-map)." + (f" Gần nhất: {', '.join(near)}" if near else ""))


def run(a):
    spec = load_spec()
    path = resolve_collection(spec, a.collection)
    b = Builder(spec, a.account, a.new_parents)
    if a.dry_run:
        sch = b.body_schema(path)
        print(json.dumps({"required": sch.get("required"), "properties": sorted((sch.get("properties") or {}))[:60]},
                         ensure_ascii=False))
        return
    sets = _parse_set(a.set)
    if getattr(a, "name", None):
        sets.setdefault("name", a.name)
    rec = b.build(path, sets, with_fields=tuple(a.with_ or ()))
    for c in b.chain[:-1]:
        print(f"tiền đề: {c['collection']} id={c['id']}")
    print(f"đã tạo {path} id={rec['id']}\npayload: {json.dumps(rec['payload'], ensure_ascii=False)[:800]}")
