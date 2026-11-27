"""Thăm dò tất định của kit v3.1 (21/11, báo cáo "Cải thiện kiểm thử API tự động", dòng 2-9). Không dùng LLM.

    kit partition   [--minutes 3]   # phân hoạch theo trường phân loại, đọc lại sau ghi, biến thể theo giá trị enum
    kit actiondiff  [--minutes 2]   # chạy hành động con (POST .../<action>/) rồi so danh sách: action nào sinh object gì
    kit filterprobe [--minutes 3]   # nhận diện cú pháp lọc của service rồi quét phép so sánh x giá trị sai kiểu
    kit sessionprobe                # đăng nhập bằng phiên (cookie) rồi thao tác trên tài khoản khác, xem phiên có bị xoay

Mọi kết quả ghi /work/out/probes/<tên>.json và .md; bất thường là ỨNG VIÊN (cần đối chiếu nguồn) trừ 5xx.
Kỹ thuật phát biểu theo quy ước chung (OPTIONS/choices của DRF, quy ước lọc của framework, cookie phiên HTTP), không
chứa tên trường hay giá trị riêng của service nào. Nguồn gốc: thiết kế sau khi đọc lỗi tập tune, xem
bench/DEV_DERIVED.md; tắt từng phần bằng cách bỏ stage tương ứng trong variant.

Chốt an toàn chung: không sửa tài khoản đang dùng (`/me`), không sửa trường đăng nhập (username, password) trừ
sessionprobe trên tài khoản KHÁC, mỗi lệnh có trần thời gian và trần request.
"""
import json
import random
import re
import time

import conv
from kitcore import BENCH_DIR, OUT, account_headers, accounts, base_url, load_spec, session, write_json

PDIR = OUT / "probes"
CRED_FIELDS = {"username", "password", "email", "is_superuser", "is_system_auditor", "is_staff", "is_active"}
SEEDS = [  # thư viện giá trị mẫu theo tên trường hoặc format (dòng 4): định dạng phổ biến, không theo service
    (re.compile(r"rrule|recurrence", re.I), "DTSTART:20300101T000000Z RRULE:FREQ=DAILY;INTERVAL=1;COUNT=1"),
    (re.compile(r"cron", re.I), "0 3 * * *"),
    (re.compile(r"(^|_)url$|_uri$|^url|webhook", re.I), "https://example.com/hook"),
    (re.compile(r"email", re.I), "probe@example.com"),
    (re.compile(r"(^|_)host(name)?$", re.I), "probe.example.com"),
    (re.compile(r"(^|_)port$", re.I), 8443),
    (re.compile(r"(extra_vars|variables|vars|yaml|config(uration)?)$", re.I), "---\nprobe: 1\n"),
    (re.compile(r"(^|_)(ip|address)$", re.I), "192.0.2.10"),
    (re.compile(r"mac", re.I), "02:00:00:00:00:01"),
    (re.compile(r"(^|_)(sender|recipients?|to)$", re.I), "probe@example.com"),
    (re.compile(r"channel", re.I), "#probe"),
    (re.compile(r"token|secret|password|key$", re.I), "probe-secret-123"),
]


def seed_for(name, meta=None):
    meta = meta or {}
    for rx, v in SEEDS:
        if rx.search(name):
            if meta.get("type") == "list":
                return [v] if not isinstance(v, list) else v
            return v
    t = meta.get("type")
    if t == "integer":
        return 1
    if t == "boolean":
        return True
    if t in ("list",):
        return []
    if t in ("json", "dict", "nested object"):
        return {}
    return f"probe-{random.randint(1000, 9999)}"


class Client:
    def __init__(self, tool, account, max_req, minutes):
        self.tool = tool
        self.s = session(tool, account_headers(account))
        self.base = base_url().rstrip("/")
        self.n, self.max_req = 0, max_req
        self.t_end = time.time() + minutes * 60
        self.anoms = []

    def left(self):
        # chạy nền song song với stage khác: chỉ tôn trọng hạn cả lượt (/bench/deadline), không theo hạn stage
        try:
            rm = (float((BENCH_DIR / "deadline").read_text().strip()) - time.time()) / 60
        except (OSError, ValueError):
            rm = None
        return self.n < self.max_req and time.time() < self.t_end and (rm is None or rm > 1.5)

    def call(self, m, path, body=None, params=None):
        if not self.left():
            raise TimeoutError
        self.n += 1
        try:
            r = self.s.request(m, self.base + path, json=body, params=params, timeout=30)
        except Exception as e:  # noqa: BLE001
            return 0, None, str(e)
        try:
            js = r.json()
        except ValueError:
            js = None
        if r.status_code >= 500:
            self.anoms.append({"kind": "5xx", "method": m, "path": path, "body": body, "params": params,
                               "status": r.status_code, "response": r.text[:200]})
        if self.n % 100 == 0:  # ghi dần: probe chạy nền có thể bị dừng khi pipeline kết thúc
            PDIR.mkdir(parents=True, exist_ok=True)
            write_json(PDIR / f"{self.tool}.json", {"partial": True, "requests": self.n, "anomalies": self.anoms})
        return r.status_code, js, r.text


SENSITIVE_RE = re.compile(r"/(users?|tokens?|permissions?|groups?|roles?|sessions?|keys?|credentials?|accounts?)/?$", re.I)
DESTRUCTIVE_RE = re.compile(r"(delete|destroy|remove|purge|stop|kill|reset|revoke|disable|shutdown|wipe|flush|sync)", re.I)
PROFILE = {}
PAGE_KEYS = ("page_size", "limit", "per_page", "perPage", "size", "pageSize", "page[size]")  # v3.4: thêm perPage


def profile(c, spec):
    """v3.2: hồ sơ giao thức của service, học một lần (khoảng 10 request), thay cho hằng số kiểu một service:
    tham số cỡ trang (từ link `next`), tham số sắp xếp (thử ordering/order_by/sort), endpoint "tôi là ai"."""
    if PROFILE:
        return PROFILE
    paths = spec.get("paths") or {}
    PROFILE.update({"page": "page_size", "order": None, "me": set()})
    lists = [p for p, it in paths.items() if "get" in it and "{" not in p]
    for col in lists[:15]:
        st, js, _ = c.call("GET", col)
        nxt = js.get("next") if isinstance(js, dict) else None
        if isinstance(nxt, str) and "?" in nxt:
            keys = re.findall(r"[?&]([^=&]+)=", nxt)
            PROFILE["page"] = next((k for k in keys if k in PAGE_KEYS),
                                   PROFILE["page"])
            for o in ("ordering", "order_by", "sort"):
                s1, j1, _ = c.call("GET", col, params={PROFILE["page"]: 1, o: "-id"})
                s2, j2, _ = c.call("GET", col, params={PROFILE["page"]: 1, o: "id"})
                r1, r2 = _results(j1), _results(j2)
                if s1 == 200 and r1 and r2 and _oid(r1[0]) != _oid(r2[0]):
                    PROFILE["order"] = o
                    break
            break
    if PROFILE["page"] == "page_size":  # chưa học được từ link `next` (dữ liệu ít): đọc tham số trang từ spec
        names = {x.get("name") for p in lists[:30] for x in ((paths[p].get("get") or {}).get("parameters") or [])
                 if isinstance(x, dict) and x.get("in") == "query"}
        PROFILE["page"] = next((k for k in PAGE_KEYS if k in names),
                               PROFILE["page"])
        if PROFILE["order"] is None:
            PROFILE["order"] = next((k for k in ("ordering", "order_by", "sort") if k in names), None)
    cands = [p for p in paths if re.search(r"/(me|whoami|current|authentication-check|self)/?$", p) and "{" not in p]
    for p in cands + ["/api/me/", "/api/users/me/", "/api/v2/me/", "/api/user/", "/api/authentication-check/"]:
        st, js, _ = c.call("GET", p)
        if st == 200 and js:
            for x in _results(js) or [js]:
                if isinstance(x, dict):
                    PROFILE["me"] |= {v for v in (x.get("url"), x.get("id")) if v is not None}
                    tok = x.get("token") if isinstance(x.get("token"), dict) else None
                    if tok:
                        PROFILE["me"] |= {v for v in (tok.get("url"), tok.get("id")) if v is not None}
            break
    return PROFILE


def _ref_value(v):
    """Giá trị gửi lại được cho trường tham chiếu/lựa chọn đọc từ GET: object lồng {id,...} -> id, {value,label} ->
    value, danh sách object lồng -> danh sách id."""
    if isinstance(v, dict):
        if "id" in v:
            return v["id"]
        if "value" in v:
            return v["value"]
        return None
    if isinstance(v, list) and v and all(isinstance(x, dict) and "id" in x for x in v):
        return [x["id"] for x in v]
    return v


def _admin():
    acc = accounts()
    for a in acc:
        if a.get("role") in ("admin", "superuser", "owner"):
            return a["name"]
    return acc[0]["name"] if acc else None


def _results(js):
    return conv.items(js)  # v3.4: mọi khóa danh sách phổ biến, không chỉ results/data/items


def _collections(spec):
    paths = spec.get("paths") or {}
    out = []
    for p, item in paths.items():
        if "{" in p or "post" not in item or "get" not in item:
            continue
        pre = p.rstrip("/") + "/{"
        det = [q for q in paths if q.startswith(pre) and q[len(pre) - 1:].count("/") <= 2 and q.count("{") == 1
               and ("patch" in paths[q] or "put" in paths[q])]
        if det:
            out.append((p, det[0]))
    return out


def _detail(det_tpl, oid):
    return re.sub(r"\{[^}]+\}", str(oid), det_tpl, count=1)


def _oid(x, tpl=None):
    """v3.4: định danh theo tham số path của template (`{slug}`, `{item_id}`...), không chỉ khóa `id`."""
    return conv.ident(x, tpl)


def _norm(v):
    if isinstance(v, dict) and "value" in v:
        v = v["value"]
    return v.lower() if isinstance(v, str) else v


def _me(c):
    ids = set()
    for p in ("me", "users/me", "user", "users/current"):
        for pre in ("", "/api", "/api/v1", "/api/v2"):
            try:
                st, js, _ = c.call("GET", f"{pre}/{p}/")
            except TimeoutError:
                return ids
            if st == 200 and js:
                for x in _results(js) or [js]:
                    if isinstance(x, dict) and x.get("id") is not None:
                        ids.add(x.get("url") or x.get("id"))
                return ids
    return ids


def _new_value(meta, cur, choices):
    t = meta.get("type")
    if choices:
        alt = [ch for ch in choices if _norm(ch) != _norm(cur)]
        return alt[0] if alt else None
    if t == "boolean":
        return not bool(cur)
    if t == "integer":
        return (cur + 7) if isinstance(cur, int) and not isinstance(cur, bool) else 7
    if t in ("string", "field"):
        return f"probe-{random.randint(1000, 9999)}"
    return None


CTYPE_RE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")


def _poly(f, meta, puts):
    """Cặp tham chiếu đa hình (quy ước content type của Django: `<x>_type` có lựa chọn dạng `app.model` và `<x>_id`).
    v3.3: không đổi trên object có sẵn: đổi rồi đổi lại vẫn để trạng thái phụ (đường nối, cache) sai."""
    ch = [x[0] if isinstance(x, list) else x.get("value") if isinstance(x, dict) else x for x in meta.get("choices") or []]
    if ch and all(isinstance(v, str) and CTYPE_RE.match(v) for v in ch):
        return True
    return f.endswith("_id") and (f[:-3] + "_type") in puts


def _ref_lists(obj):
    """List của các object mà object này trỏ tới (object lồng có `url`): điểm canh riêng cho object."""
    out = []
    for v in obj.values():
        for x in (v if isinstance(v, list) else [v]):
            if isinstance(x, dict) and isinstance(x.get("url"), str):
                m = re.search(r"https?://[^/]+(/.*?/)\d+/?$", x["url"])
                if m and m.group(1) not in out:
                    out.append(m.group(1))
    return out[:4]


def _roundtrip(c, det, obj, puts, res, touched=None):
    """PATCH từng trường ghi được sang giá trị mới cùng kiểu rồi GET: 2xx mà không đổi = bị bỏ qua âm thầm.
    v3.3: trường PATCH 2xx ghi vào `touched` để khôi phục giá trị gốc sau đó."""
    for f, meta in puts.items():
        if meta.get("read_only") or f not in obj or f in CRED_FIELDS or meta.get("type") in ("nested object", "list"):
            continue
        if touched is not None and _poly(f, meta, puts):
            continue
        if re.search(r"_(unit|units|type)$", f) and obj.get(re.sub(r"_(unit|units|type)$", "", f)) in (None, ""):
            continue  # trường đơn vị/kiểu đi kèm một trường gốc đang rỗng: server thường xóa theo
        v = _new_value(meta, obj.get(f), [x[0] if isinstance(x, list) else x.get("value") if isinstance(x, dict) else x
                                          for x in meta.get("choices") or []])
        if v is None:
            continue
        st, _, txt = c.call("PATCH", det, {f: v})
        res["patches"] += 1
        if 200 <= st < 300 and touched is not None:
            touched.add(f)
        if 200 <= st < 300:
            st2, back, _ = c.call("GET", det)
            if isinstance(back, dict) and f in back and _norm(back.get(f)) != _norm(v):
                st3, _, _ = c.call("PATCH", det, {f: v})  # phát lại một lần trước khi báo
                st4, back2, _ = c.call("GET", det)
                if 200 <= st3 < 300 and isinstance(back2, dict) and _norm(back2.get(f)) != _norm(v):
                    c.anoms.append({"kind": "ignored", "path": det, "field": f, "sent": v, "got": back2.get(f),
                                    "patch_status": st, "replayed": True})


def _restore(c, det, orig, touched, res):
    """v3.3 (an toàn fixture): trả các trường đã đổi của object CÓ SẴN về giá trị gốc (đọc từ GET trước khi thử)."""
    if touched and not c.left():  # khôi phục không bị cắt bởi trần thời gian/request
        c.max_req = c.n + len(touched) + 2
        c.t_end = max(c.t_end, time.time() + 30)
    for f in sorted(touched):
        if f not in orig:
            continue
        try:
            st, _, _ = c.call("PATCH", det, {f: _ref_value(orig[f])})
        except TimeoutError:
            res.setdefault("restore_skipped", []).append(det)
            return
        res["restored"] = res.get("restored", 0) + 1
        if not 200 <= st < 300:
            res.setdefault("restore_failed", []).append({"path": det, "field": f, "status": st})


def _canary(c, canaries, pg):
    """Danh sách đang 200 mà chuyển sang 5xx sau khi probe ghi = probe làm hỏng trạng thái dùng chung."""
    bad = []
    for col in canaries:
        st, _, txt = c.call("GET", col, params={pg: 50})
        if st >= 500:
            bad.append({"path": col, "status": st, "response": txt[:160]})
    return bad


def partition(a):
    """Dòng 2, 3, 8: lấy đại diện cho mỗi (trường phân loại, giá trị) trong dữ liệu sẵn có, đọc lại sau ghi; đổi loại;
    dựng biến thể cho giá trị enum chưa có (clone đại diện, học trường thiếu từ lỗi 400, điền giá trị mẫu)."""
    c = Client("partition", a.account or _admin(), a.max_requests, a.minutes)
    res = {"collections": {}, "patches": 0, "created": 0}
    created = []
    try:
        spec = load_spec()
        prof = profile(c, spec)
        me = prof["me"] or _me(c)
        res["profile"] = {k: (sorted(map(str, v)) if isinstance(v, set) else v) for k, v in prof.items()}
        # v3.3: điểm canh = các list GET đang 200 (cỡ trang lớn); kiểm lại sau mỗi collection đã sửa object có sẵn
        canaries = []
        for p in [p for p, it in (spec.get("paths") or {}).items() if "get" in it and "{" not in p]:
            if len(canaries) >= a.canaries or not c.left():
                break
            st, _, _ = c.call("GET", p, params={prof["page"]: 50})
            if st == 200:
                canaries.append(p)
        res["canaries"] = len(canaries)
        frozen = False  # True: đã thấy dấu hiệu hỏng trạng thái, thôi sửa object có sẵn
        for col, det_tpl in _collections(spec):
            if not c.left():
                break
            st, opt, _ = c.call("OPTIONS", col)
            post = conv.write_meta(spec, opt, col, "POST")  # v3.4: không có OPTIONS actions thì suy từ OpenAPI
            if not post:
                continue
            st, lst, _ = c.call("GET", col, params={prof["page"]: 50})
            sensitive = bool(SENSITIVE_RE.search(col)) or frozen  # không sửa object có sẵn của tài khoản/quyền/token
            if st == 200 and col not in canaries:
                canaries.append(col)
            items = [x for x in _results(lst) if isinstance(x, dict) and _oid(x, det_tpl) is not None]
            part = {f: [x[0] if isinstance(x, list) else x.get("value") for x in m.get("choices") or []]
                    for f, m in post.items() if not m.get("read_only") and 2 <= len(m.get("choices") or []) <= 12
                    and f not in ("name", "description")}
            refs = [f for f, m in post.items() if (m.get("type") in ("id", "field", "nested object", "related field")
                    or any(isinstance(it.get(f), dict) and "id" in it.get(f) for it in items[:3]))
                    and not m.get("required") and not m.get("read_only") and not m.get("choices")]
            reps = {}
            for it in items:
                for f in part:
                    reps.setdefault((f, _norm(it.get(f))), it)
                for f in refs:
                    reps.setdefault((f, "null" if it.get(f) is None else "set"), it)
            if items and not reps:
                reps[("_any", None)] = items[0]
            info = res["collections"].setdefault(col, {"items": len(items), "partitions": len(reps), "variants": []})
            done = set()
            wrote_existing = False
            for (f, val), it in list(reps.items())[: a.max_partitions]:
                det = _detail(det_tpl, _oid(it, det_tpl))
                if it.get("url") in me or it.get("id") in me or sensitive or not c.left():
                    continue
                st, dopt, _ = c.call("OPTIONS", det)
                puts = conv.write_meta(spec, dopt, det_tpl, "PUT")
                touched = set()
                wrote_existing = True
                own = []  # điểm canh riêng: list của object được tham chiếu, phải đang 200 trước khi thử
                for p in _ref_lists(it):
                    st0, _, _ = c.call("GET", p, params={prof["page"]: 50})
                    if st0 == 200:
                        own.append(p)
                if _oid(it, det_tpl) not in done:
                    done.add(_oid(it, det_tpl))
                    try:
                        _roundtrip(c, det, it, puts, res, touched)
                    except TimeoutError:
                        _restore(c, det, it, touched, res)
                        raise
                if f in part and not _poly(f, post.get(f) or {}, puts):  # đổi loại: thông báo lỗi phải giải thích
                    for v in part[f]:
                        if _norm(v) != val:
                            st, _, txt = c.call("PATCH", det, {f: v})
                            if 200 <= st < 300:
                                touched.add(f)
                            # 405 trên PATCH dù OPTIONS của detail cho PUT: mâu thuẫn với Allow, thông báo không nói lý do
                            if st == 405:
                                c.anoms.append({"kind": "change-class-rejected", "path": det, "field": f, "to": v,
                                                "status": st, "response": txt[:200]})
                            break
                _restore(c, det, it, touched, res)
                bad = _canary(c, own, prof["page"]) if touched else []
                if bad:
                    frozen = sensitive = True
                    c.anoms.append({"kind": "probe-damage", "path": det, "broken": bad,
                                    "note": "list của object được tham chiếu chuyển sang 5xx sau khi probe sửa rồi khôi phục object"})
            if wrote_existing and not frozen:
                bad = _canary(c, canaries, prof["page"])
                if bad:
                    frozen = True
                    c.anoms.append({"kind": "probe-damage", "path": col, "broken": bad,
                                    "note": "sau khi probe sửa (rồi khôi phục) object có sẵn của collection này, các list "
                                            "trên chuyển sang 5xx; ngừng sửa object có sẵn"})
            # biến thể cho giá trị chưa có trong dữ liệu (kể cả khi collection rỗng: dựng từ OPTIONS + giá trị mẫu)
            tmpl = items[0] if items else {}
            base = {k: _ref_value(tmpl[k]) for k, m in post.items() if not m.get("read_only") and k in tmpl
                    and tmpl[k] not in (None, "", [], {}) and _ref_value(tmpl[k]) is not None
                    and k not in ("custom_fields", "tags")}
            for k, m in post.items():
                if m.get("required") and k not in base and not m.get("read_only"):
                    ch = m.get("choices") or []
                    base[k] = (ch[0][0] if isinstance(ch[0], list) else ch[0].get("value")) if ch else seed_for(k, m)
            variants = [(f, v) for f, ch in part.items() for v in ch if (f, _norm(v)) not in reps][: a.max_variants]
            variants += [(f, None) for f in refs if (f, "null") not in reps and tmpl][:2]
            for f, v in variants:
                if not c.left():
                    break
                body = {**base, f: v, "name": f"probe-{f}-{random.randint(10000, 99999)}"} if "name" in post else \
                    {**base, f: v}
                for _ in range(3):  # học trường thiếu/sai từ lỗi 400 (kể cả trường lồng: {"cfg": {"x": [..]}})
                    st, js, txt = c.call("POST", col, body)
                    js = conv.errors_by_field(js) if st in (400, 422) else js  # v3.4: lỗi kiểu FastAPI/pydantic
                    if st not in (400, 422) or not isinstance(js, dict):
                        break
                    fixed = False
                    for k, err in js.items():
                        if isinstance(err, dict) and isinstance(body.get(k), (dict, type(None))):
                            body[k] = {**(body.get(k) or {}), **{k2: seed_for(k2) for k2 in err}}
                            fixed = True
                        elif k in post and k != f:
                            body[k] = seed_for(k, post[k]) if body.get(k) != seed_for(k, post[k]) else None
                            fixed = True
                        names = re.findall(r"\b([a-z][a-z0-9_]{2,})\b", " ".join(map(str, err if isinstance(err, list) else [err])))
                        for nm in names:  # thông báo dạng "Missing required fields: host, port"
                            if nm in (post.get(k, {}).get("help_text") or "") or (k in body and isinstance(body[k], dict)):
                                body[k] = {**(body.get(k) or {}), nm: seed_for(nm)}
                                fixed = True
                    if not fixed:
                        break
                info["variants"].append({"field": f, "value": v, "status": st})
                new_id = _oid(js, det_tpl) if isinstance(js, dict) else js if isinstance(js, str) and js else None
                if 200 <= st < 300 and new_id is not None:
                    res["created"] += 1
                    det = _detail(det_tpl, new_id)
                    created.append(det)
                    st2, dopt, _ = c.call("OPTIONS", det)
                    puts = conv.write_meta(spec, dopt, det_tpl, "PUT")
                    if not isinstance(js, dict):
                        st2, js, _ = c.call("GET", det)
                    _roundtrip(c, det, js, puts, res)
            # v3.3: dọn biến thể của collection này ngay (object tạo mới gắn vào cha có sẵn có thể làm hỏng list khác)
            while created:  # TimeoutError: phần còn lại được dọn ở cuối hàm
                c.call("DELETE", created[-1])
                created.pop()
    except TimeoutError:
        res["stopped"] = "hết thời gian hoặc trần request"
    c.max_req += len(created) + 5
    c.t_end = time.time() + 60
    for det in reversed(created):  # dọn object do probe tạo (không để lại rác cho stage sau)
        try:
            c.call("DELETE", det)
        except TimeoutError:
            break
    _write("partition", c, res)


def actiondiff(a):
    """Dòng 5: với mỗi hành động con chỉ có POST (launch, copy, update, approve...) trên một object đại diện, so số
    lượng và id lớn nhất của mọi collection trước/sau: biết action nào sinh object loại nào (object phụ sinh).
    Object phụ sinh mà collection của nó không có POST thì thử tiếp các hành động con và DELETE trên nó."""
    c = Client("actiondiff", a.account or _admin(), a.max_requests, a.minutes)
    spec = load_spec()
    paths = spec.get("paths") or {}
    from collections import Counter
    depth = (Counter(p.rstrip("/").count("/") for p, it in paths.items() if "get" in it and "{" not in p)
             .most_common(1) or [(3, 0)])[0][0]  # độ sâu phổ biến nhất của path danh sách = cấp collection chính
    lists = [p for p, it in paths.items() if "get" in it and "{" not in p and p.rstrip("/").count("/") == depth][:60]
    # hành động = path con có POST, tên cuối không phải danh từ số nhiều (collection con), không có PUT/PATCH/DELETE
    actions = [p for p, it in paths.items() if "post" in it and not set(it) & {"put", "patch", "delete"}
               and p.count("{") == 1 and re.search(r"\}/[a-z_-]+/?$", p)
               and not p.rstrip("/").rsplit("/", 1)[-1].endswith("s")
               and not DESTRUCTIVE_RE.search(p.rstrip("/").rsplit("/", 1)[-1])]  # không chạy action phá hủy
    res = {"actions": [], "spawned": {}}

    prof = profile(c, spec)

    def snap():
        out = {}
        for p in lists:
            st, js, _ = c.call("GET", p, params={prof["page"]: 1, **({prof["order"]: "-id"} if prof["order"] else {})})
            if st == 200 and isinstance(js, dict):
                r = _results(js)
                out[p] = (conv.total(js), _oid(r[0]) if r and isinstance(r[0], dict) else None)
        return out

    try:
        before = snap()
        tried = 0
        name_ok = {}  # tên action đã chạy thành công trên 2 collection thì bỏ qua các collection khác (đỡ tốn snapshot)
        for ap in actions:
            if not c.left() or tried >= a.max_actions:
                break
            nm = ap.rstrip("/").rsplit("/", 1)[-1]
            if name_ok.get(nm, 0) >= 2:
                continue
            col = ap.split("{")[0]
            st, lst, _ = c.call("GET", col, params={prof["page"]: 3})
            r = [x for x in _results(lst) if isinstance(x, dict) and _oid(x, ap) is not None]
            if not r:
                continue
            st = 0
            for obj in r:  # thử vài object; 400 có tên trường thì điền giá trị mẫu một lần
                path = _detail(ap, _oid(obj, ap))
                body = {}
                st, js, txt = c.call("POST", path, body)
                if st == 400 and isinstance(js, dict) and all(isinstance(v, list) for v in js.values()):
                    body = {k: seed_for(k) for k in js}
                    st, js, txt = c.call("POST", path, body)
                if 200 <= st < 300:
                    break
            tried += 1
            rec = {"action": ap, "path": path, "status": st, "response": txt[:200], "new": {}}
            if 200 <= st < 300:
                name_ok[nm] = name_ok.get(nm, 0) + 1
                time.sleep(a.wait)
                after = snap()
                for p, (cnt, mx) in after.items():
                    b = before.get(p, (None, None))
                    if (cnt or 0) > (b[0] or 0) or (mx and b[1] and mx > b[1]):
                        rec["new"][p] = {"count_before": b[0], "count_after": cnt, "max_id": mx}
                        res["spawned"].setdefault(p, set()).add(ap)
                before = after
            res["actions"].append(rec)
        # object phụ sinh (collection không có POST nhưng detail có DELETE, hoặc vừa thấy sinh ra): thử hành động con
        # rồi DELETE, đọc lại
        side = [p for p, it in paths.items() if "{" not in p and "get" in it and "post" not in it
                and any(q.startswith(p.rstrip("/") + "/{") and "delete" in (paths.get(q) or {}) for q in paths)]
        for p in list(dict.fromkeys(side + list(res["spawned"]))):
            if "post" in (paths.get(p) or {}) or not c.left():
                continue
            st, lst, _ = c.call("GET", p, params={prof["page"]: 3, **({prof["order"]: "-id"} if prof["order"] else {})})
            for obj in [x for x in _results(lst) if isinstance(x, dict) and _oid(x) is not None][:2]:
                det_tpl = next((q for q in paths if q.startswith(p.rstrip("/") + "/{") and q.count("/") == p.count("/") + 1), None)
                if not det_tpl:
                    continue
                det = _detail(det_tpl, _oid(obj, det_tpl))
                subs = [q for q in actions if q.startswith(det_tpl.rstrip("/") + "/")]
                if SENSITIVE_RE.search(p):
                    continue
                for q in subs[:3]:
                    c.call("POST", _detail(q, _oid(obj, q)), {})
                time.sleep(2)
                for m in ("GET", "DELETE", "GET"):
                    if m == "DELETE" and "delete" not in (paths.get(det_tpl) or {}):
                        continue
                    c.call(m, det)
    except TimeoutError:
        res["stopped"] = "hết thời gian hoặc trần request"
    res["spawned"] = {k: sorted(v) for k, v in res["spawned"].items()}
    _write("actiondiff", c, res)


SYNTAX = {
    "plain": lambda f, v: {f: v},
    "django": lambda f, v: {f"{f}__exact": v},
    "jsonapi": lambda f, v: {f"filter[{f}]": v},
    "bracket": lambda f, v: {f"{f}[eq]": v},
    "postgrest": lambda f, v: {f: f"eq.{v}"},
}
OPS = {"django": ["exact", "iexact", "contains", "icontains", "startswith", "gt", "lte", "in", "isnull", "regex",
                  "range", "year"],
       "bracket": ["eq", "ne", "gt", "lt", "like", "in"], "postgrest": ["eq", "gt", "lt", "like", "in", "is"]}


def _wrong(v):
    if isinstance(v, bool):
        return ["maybe"]
    if isinstance(v, int):
        return ["abc", "2020-13-45"]
    return ["123", "2020-13-45"]


def filterprobe(a):
    """Dòng 7 (v3.2): (1) lookup khai trong spec (tham số query dạng `<trường>__<phép>` của từng list) được quét với
    giá trị đúng kiểu và sai kiểu; (2) nếu spec không khai, nhận diện cú pháp lọc (kiểu nào làm đổi số kết quả giữa
    giá trị khớp và không khớp) rồi quét phép so sánh phổ biến của kiểu đó; (3) ghi service có bỏ qua filter lạ không
    (khi bỏ qua, lookup không khai báo không cho tín hiệu)."""
    c = Client("filterprobe", a.account or _admin(), a.max_requests, a.minutes)
    spec = load_spec()
    paths = spec.get("paths") or {}
    cols = [p for p, it in paths.items() if "get" in it and "{" not in p][:200]
    res = {"votes": {}, "detected": [], "swept": 0, "spec_lookups": 0, "ignores_unknown": None}
    try:
        prof = profile(c, spec)
        pg = prof["page"]
        samples = {}
        for col in cols:
            st, js, _ = c.call("GET", col, params={pg: 1})
            r = _results(js)
            if st == 200 and r and isinstance(r[0], dict):
                total = conv.total(js)
                sc = {}
                for k, v in r[0].items():
                    v = _ref_value(v) if isinstance(v, dict) else v
                    if isinstance(v, (int, str, bool)) and k not in ("url", "display", "type"):
                        sc[k] = v
                samples[col] = (total, sc)
        if samples:
            col0, (tot0, _) = next(iter(samples.items()))
            st, js, _ = c.call("GET", col0, params={"zz_probe_unknown_filter": "1", pg: 1})
            res["ignores_unknown"] = bool(st == 200 and conv.total(js) is not None and conv.total(js) == tot0)
        # (1) lookup khai trong spec
        for col, (total, sc) in samples.items():
            prms = [x.get("name") for x in ((paths.get(col) or {}).get("get") or {}).get("parameters") or []
                    if isinstance(x, dict) and x.get("in") == "query" and "__" in str(x.get("name"))]
            if not prms:
                continue
            res["spec_lookups"] += len(prms)
            by_op = {}
            for nm in prms:
                f, op = nm.split("__", 1)
                if f in sc:
                    by_op.setdefault(op, []).append((nm, sc[f]))
            for op, lst in by_op.items():
                for nm, v in lst[: a.fields_per_type]:
                    for val in [str(v), *_wrong(v)]:
                        c.call("GET", col, params={nm: val, pg: 1})
                        res["swept"] += 1
        # (2) nhận diện cú pháp cho phần spec không khai
        votes = {k: 0 for k in SYNTAX}
        for col, (total, sc) in list(samples.items())[:8]:
            for f, v in [(f, v) for f, v in sc.items() if not isinstance(v, bool)][:3]:
                for name, mk in SYNTAX.items():
                    s1, j1, _ = c.call("GET", col, params={**mk(f, v), pg: 1})
                    s2, j2, _ = c.call("GET", col, params={**mk(f, f"zz-nomatch-{v}"), pg: 1})
                    n1, n2 = conv.total(j1), conv.total(j2)
                    if s1 == 200 and n1 is not None and n1 != n2 and (total is None or n1 < total or n2 == 0):
                        votes[name] += 1
        res["votes"] = votes
        res["detected"] = [k for k, n in votes.items() if n >= 2 and k in OPS]
        for name in res["detected"]:
            for col, (total, sc) in samples.items():
                by_type = {}
                for f, v in sc.items():
                    by_type.setdefault(type(v).__name__, []).append((f, v))
                for f, v in [x for lst in by_type.values() for x in lst[: a.fields_per_type]]:
                    for op in OPS[name]:
                        for val in [str(v), *_wrong(v)]:
                            p = {f"{f}__{op}": val} if name == "django" else {f"{f}[{op}]": val} if name == "bracket" \
                                else {f: f"{op}.{val}"}
                            c.call("GET", col, params={**p, pg: 1})
                            res["swept"] += 1
    except TimeoutError:
        res["stopped"] = "hết thời gian hoặc trần request"
    _write("filterprobe", c, res)


def _deref(spec, sch, depth=0):
    if not isinstance(sch, dict) or depth > 6:
        return {}
    if "$ref" in sch:
        node = spec
        for part in sch["$ref"].lstrip("#/").split("/"):
            node = node.get(part, {}) if isinstance(node, dict) else {}
        return _deref(spec, node, depth + 1)
    for k in ("allOf", "oneOf", "anyOf"):
        if k in sch and isinstance(sch[k], list):
            out = {"properties": {}}
            for sub in sch[k]:
                d = _deref(spec, sub, depth + 1)
                out["properties"].update(d.get("properties") or {})
                for kk, vv in d.items():
                    if kk != "properties":
                        out.setdefault(kk, vv)
            for kk, vv in sch.items():
                if kk not in (k, "properties"):
                    out.setdefault(kk, vv)
            return out
    return sch


def _body_props(spec, op):
    """Thuộc tính của body JSON trong requestBody của một operation (đã giải $ref). v3.4: `anyOf [X, null]` (OpenAPI 3.1,
    pydantic) tính là X nullable."""
    sch = conv.body_schema(spec, op)
    return {k: conv._deref(spec, v) for k, v in (sch.get("properties") or {}).items()}


def _untyped(meta):
    """Trường JSON tự do: không khai kiểu, không enum, không tham chiếu (spec ghi mọi kiểu đều nhận)."""
    return not any(k in meta for k in ("type", "enum", "$ref", "properties", "items", "format", "oneOf", "anyOf", "allOf"))


def schemaprobe(a):
    """v3.3 (phân tích lượt đo eval 21/11, hướng sửa 4): phép kiểm theo schema mà các probe khác không phủ. Quy ước chung của
    OpenAPI, không theo service:
    (1) trường khai `nullable: true` (kể cả enum có null): PATCH null, kỳ vọng 2xx và đọc lại null;
    (2) trường JSON tự do (không khai kiểu): PATCH "", 0, false, []: kỳ vọng 4xx hoặc đọc lại đúng giá trị đã gửi;
    (3) filter boolean khai trong spec: true và false phải phân hoạch collection (đếm true + false = tổng);
    (4) tham số tìm kiếm `q`: tìm theo tên object liên quan đang hiện trong object (ghi số kết quả; 0 là nghi vấn).
    Ghi object có sẵn thì khôi phục ngay và kiểm điểm canh như partition."""
    c = Client("schemaprobe", a.account or _admin(), a.max_requests, a.minutes)
    spec = load_spec()
    paths = spec.get("paths") or {}
    res = {"nullable": 0, "untyped": 0, "boolean_filters": 0, "search": 0, "restored": 0}
    try:
        prof = profile(c, spec)
        pg = prof["page"]
        me = prof["me"]
        canaries, frozen = [], False
        cols = _collections(spec)
        # (3), (4) chỉ đọc: làm trước
        for col, _ in [(p, None) for p, it in paths.items() if "get" in it and "{" not in p]:
            if not c.left():
                break
            prms = [x for x in ((paths[col].get("get") or {}).get("parameters") or []) if isinstance(x, dict)
                    and x.get("in") == "query"]
            bools = [x["name"] for x in prms if "__" not in x["name"]
                     and conv._deref(spec, x.get("schema") or {}).get("type") == "boolean"][: a.fields_per_type * 2]
            sq = conv.search_params(spec, col)  # v3.4: tên tham số tìm kiếm khai trong spec (q, search, query...)
            has_q = bool(sq)
            if not bools and not has_q:
                continue
            st, js, _ = c.call("GET", col, params={pg: 50})
            if st != 200 or not isinstance(js, (dict, list)):
                continue
            if len(canaries) < a.canaries:
                canaries.append(col)
            total = conv.total(js)
            for b in bools:
                s1, j1, t1 = c.call("GET", col, params={b: "true", pg: 1})
                s2, j2, t2 = c.call("GET", col, params={b: "false", pg: 1})
                res["boolean_filters"] += 1
                n1, n2 = conv.total(j1), conv.total(j2)
                if s1 == 200 and s2 == 200 and None not in (n1, n2, total) and n1 + n2 != total:
                    c.anoms.append({"kind": "filter-partition", "path": col, "field": b, "true": n1, "false": n2,
                                    "total": total})
            if has_q:
                rel = {}
                for it in _results(js):
                    if not isinstance(it, dict):
                        continue
                    for k, v in it.items():
                        if isinstance(v, dict) and k not in rel and isinstance(v.get("name") or v.get("display"), str) \
                                and k not in ("status", "type", "custom_fields"):
                            rel[k] = (_oid(it), v.get("name") or v.get("display"))
                for k, (oid, nm) in list(rel.items())[:4]:
                    st, j1, _ = c.call("GET", col, params={sq[0]: nm, pg: 50})
                    res["search"] += 1
                    ids = {_oid(x) for x in _results(j1) if isinstance(x, dict)}
                    if st == 200 and oid not in ids:
                        c.anoms.append({"kind": "search-miss", "path": col, "field": k, "q": nm, "object": oid,
                                        "count": conv.total(j1)})
        # (1), (2) ghi: trên object có sẵn, khôi phục ngay
        plan = []
        for col, det_tpl in cols:
            if SENSITIVE_RE.search(col):
                continue
            props = _body_props(spec, (paths.get(det_tpl) or {}).get("patch"))
            # enum cho phép null xếp trước (null là giá trị khai tường minh trong enum), rồi trường nullable khác
            nul = sorted((f for f, m in props.items() if m.get("nullable") and not m.get("readOnly") and f not in CRED_FIELDS),
                         key=lambda f: (None not in (props[f].get("enum") or []), f))
            unt = [f for f, m in props.items() if _untyped(m) and not m.get("readOnly") and f not in CRED_FIELDS]
            if nul or unt:
                prio = 0 if unt or any(None in (props[f].get("enum") or []) for f in nul) else 1
                plan.append((prio, col, det_tpl, nul, unt))
        plan.sort(key=lambda x: x[0])
        res["planned"] = len(plan)
        for _, col, det_tpl, nul, unt in plan:
            if not c.left() or frozen:
                break
            st, lst, _ = c.call("GET", col, params={pg: 5})
            items = [x for x in _results(lst) if isinstance(x, dict) and _oid(x, det_tpl) is not None
                     and x.get("url") not in me and x.get("id") not in me]
            if not items:
                continue
            it = items[0]
            det = _detail(det_tpl, _oid(it, det_tpl))
            touched = set()
            tests = [(f, None) for f in nul][: a.fields_per_type * 2]
            tests += [(f, v) for f in unt[: a.fields_per_type] for v in ("", 0, False, [])]
            for f, v in tests:
                if not c.left():
                    break
                st, js, txt = c.call("PATCH", det, {f: v})
                res["nullable" if v is None and f in nul else "untyped"] += 1
                if 200 <= st < 300:
                    touched.add(f)
                    st2, back, _ = c.call("GET", det)
                    if isinstance(back, dict) and f in back and back.get(f) != v and _ref_value(back.get(f)) != v:
                        c.anoms.append({"kind": "ignored", "path": det, "field": f, "sent": v, "got": back.get(f),
                                        "patch_status": st})
                elif f in nul and v is None and 400 <= st < 500:
                    c.anoms.append({"kind": "null-rejected", "method": "PATCH", "path": det, "field": f,
                                    "status": st, "response": txt[:200]})
            _restore(c, det, it, touched, res)
            if touched:
                bad = _canary(c, canaries, pg)
                if bad:
                    frozen = True
                    c.anoms.append({"kind": "probe-damage", "path": col, "broken": bad})
    except TimeoutError:
        res["stopped"] = "hết thời gian hoặc trần request"
    _write("schemaprobe", c, res)


def sessionprobe(a):
    """Dòng 9: đăng nhập phiên (form login của framework, lấy từ path có 'login' trong spec), rồi PATCH một trường
    vô hại và trường mật khẩu trên tài khoản KHÁC; phiên của người gọi (cookie) không được bị đặt lại."""
    import base64
    import requests
    res = {"login": None, "checks": []}
    adm = a.account or _admin()
    h = account_headers(adm).get("Authorization", "")
    if not h.startswith("Basic "):
        res["login"] = "bỏ qua: tài khoản không dùng Basic (không có mật khẩu để đăng nhập phiên)"
        return _write("sessionprobe", None, res)
    user, _, pw = base64.b64decode(h[6:]).decode().partition(":")
    spec = load_spec()
    logins = [p for p in (spec.get("paths") or {}) if re.search(r"log_?in/?$", p)] + \
        ["/api/login/", "/api-auth/login/", "/login/", "/accounts/login/"]  # đường login quen thuộc của Django/DRF
    s = requests.Session()
    s.headers["User-Agent"] = session("sessionprobe").headers["User-Agent"]
    base = base_url().rstrip("/")
    ok = False
    for lp in logins:
        try:
            r = s.get(base + lp, timeout=30)
            tok = s.cookies.get("csrftoken")
            r = s.post(base + lp, data={"username": user, "password": pw, "next": "/"},
                       headers={"X-CSRFToken": tok or "", "Referer": base + lp}, timeout=30, allow_redirects=False)
        except Exception:  # noqa: BLE001
            continue
        if any("session" in k.lower() for k in s.cookies.keys()):
            ok = True
            res["login"] = lp
            break
    if not ok:
        res["login"] = "không đăng nhập phiên được"
        return _write("sessionprobe", None, res)
    # xác định người gọi trong chính phiên này (endpoint "tôi là ai"), để chắc tài khoản bị sửa là tài khoản KHÁC
    who = [p for p in (spec.get("paths") or {}) if re.search(r"/(me|whoami|current|authentication-check|self)/?$", p)
           and "{" not in p] + ["/api/me/", "/api/users/me/", "/api/v2/me/", "/api/user/"]
    for wp in who:
        try:
            r = s.get(base + wp, timeout=30)
        except Exception:  # noqa: BLE001
            continue
        if r.status_code == 200:
            res["whoami"] = wp
            break
    users = [p for p in (spec.get("paths") or {}) if re.search(r"/users/?$", p) and "{" not in p]
    anoms = []
    for up in users[:1]:
        r = s.get(base + up, timeout=30)
        known = {}  # mật khẩu đã biết của tài khoản test (Basic): đổi rồi phải trả lại để các bước sau còn đăng nhập
        for acc in accounts():
            hh = (acc.get("headers") or {}).get("Authorization", "")
            if hh.startswith("Basic "):
                u2, _, p2 = base64.b64decode(hh[6:]).decode().partition(":")
                known[u2] = p2
        others = [x for x in _results(r.json() if r.ok else {}) if isinstance(x, dict) and x.get("username") != user]
        if all(x.get("username") in known for x in others):  # chỉ còn tài khoản test: tạo tài khoản tạm để thử
            nu = f"probe{random.randint(10000, 99999)}"
            rr = s.post(base + up, json={"username": nu, "password": f"Probe#{random.randint(10000, 99999)}x",
                                         "first_name": "probe"},
                        headers={"X-CSRFToken": s.cookies.get("csrftoken") or "", "Referer": base + up}, timeout=30)
            if rr.ok:
                others = [rr.json()] + others
        free = [x for x in others if x.get("username") not in known]  # ưu tiên tài khoản ngoài danh sách test
        others = free[:2] if free else others[:1]
        for o in others:
            det = up.rstrip("/") + f"/{o['id']}/"
            for body in ({"first_name": "probe"}, {"password": f"Probe#{random.randint(10000, 99999)}x"}):
                before = {k: v for k, v in s.cookies.items() if "session" in k.lower()}
                r = s.patch(base + det, json=body, headers={"X-CSRFToken": s.cookies.get("csrftoken") or "",
                                                            "Referer": base + det}, timeout=30)
                after = {k: v for k, v in s.cookies.items() if "session" in k.lower()}
                chk = {"path": det, "fields": list(body), "status": r.status_code,
                       "rotated": any(before.get(k) != after.get(k) for k in before)}
                res["checks"].append(chk)
                if chk["rotated"] and res.get("whoami"):  # phiên cũ còn dùng được không (cookie cũ, gửi tay)
                    try:
                        old_c = "; ".join(f"{k}={v}" for k, v in {**dict(s.cookies.items()), **before}.items())
                        r2 = requests.get(base + res["whoami"], headers={"Cookie": old_c}, timeout=30)
                        chk["old_session_status"] = r2.status_code
                    except Exception:  # noqa: BLE001
                        pass
                if chk["rotated"]:
                    anoms.append({"kind": "caller-session-rotated", **chk})
                if "password" in body and o.get("username") in known:
                    rr = requests.patch(base + det, json={"password": known[o["username"]]},
                                        headers={"Authorization": h, "User-Agent": s.headers["User-Agent"]}, timeout=30)
                    chk["restored"] = rr.status_code
    res["anomalies"] = anoms
    _write("sessionprobe", None, res, anoms)


def _write(name, c, res, anoms=None):
    PDIR.mkdir(parents=True, exist_ok=True)
    an = anoms if anoms is not None else (c.anoms if c else [])
    res = {**res, "requests": c.n if c else None, "anomalies": an}
    write_json(PDIR / f"{name}.json", res)
    lines = [f"# kit {name}", "", f"request: {res['requests']}, bất thường: {len(an)} (ứng viên; 5xx là lỗi theo quy ước HTTP, "
             "loại khác cần đối chiếu nguồn)", ""]
    groups = {}
    for x in an:
        k = (x["kind"], x.get("method", ""), re.sub(r"/\d+/", "/{id}/", x.get("path", "")), x.get("field", ""))
        groups.setdefault(k, []).append(x)
    for (kind, m, p, f), xs in sorted(groups.items()):
        ex = xs[0]
        lines.append(f"- [{kind}] {m} {p} {f} x{len(xs)}: " + json.dumps({k: ex[k] for k in ex if k not in ('kind',)},
                                                                         ensure_ascii=False, default=str)[:260])
    for k in ("votes", "detected", "spawned", "login"):
        if k in res:
            lines.append(f"- {k}: {json.dumps(res[k], ensure_ascii=False, default=str)[:400]}")
    (PDIR / f"{name}.md").write_text("\n".join(lines) + "\n")
    print(f"kit {name}: {res['requests']} request, {len(an)} bất thường -> {PDIR / (name + '.md')}")
