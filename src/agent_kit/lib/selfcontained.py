"""Test chạy lại được sau reset dữ liệu: không dựa vào object tạo trong lượt mà chính nó không tạo (v4, 26/11).

Lượt đo 26/11: phát lại 153 test của v4 trên dữ liệu gốc, chỉ 92 test cho lại kết quả cũ, chủ yếu vì test trỏ tới
object agent tạo trước bằng lệnh khác. Cổng `kit done --mode scoped` dùng module này để chặn.

Cách nhận ra giá trị "do lượt này tạo", không phụ thuộc service: giá trị id, slug, uuid, name, token, code ở cấp đầu
response của một POST 2xx mà trước đó chưa xuất hiện trong response 2xx nào (và không nằm trong path của chính request
đó). `kit test` hoặc kịch bản nhắc giá trị như vậy dưới dạng chữ cố định là phụ thuộc, trừ khi chính nó đã gửi giá trị
đó như một giá trị tự chọn (tên, mã) trong body của request ghi. Trường tham chiếu (khóa kết thúc bằng id, ids, hoặc
giá trị UUID) trong body thì vẫn tính là phụ thuộc. Kịch bản lấy id bằng `save` rồi dùng `{{biến}}` nên không bị bắt.

Giới hạn: không thấy được phụ thuộc vào thay đổi trạng thái trên object có sẵn (ví dụ test đọc một cấu hình mà bước
khác vừa đổi); test POST gửi lại đúng tên do test khác tạo (kiểm trùng tên) cũng không bị bắt.
"""
import json
import re
import urllib.parse

KEYS = ("id", "slug", "uuid", "name", "token", "code")
WRAPPERS = ("data", "result")
MIN_LEN = 4  # chuỗi ngắn hơn trùng ngẫu nhiên quá nhiều
IN_TEXT_LEN = 8  # trong biểu thức assertion chỉ tìm giá trị đủ dài, tránh khớp một phần chữ khác
VAR = re.compile(r"\{\{\s*\w+\s*\}\}")
UUID = re.compile(r"^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$", re.I)
WRITES = ("POST", "PUT", "PATCH")


def leaves(obj, key=""):
    """Mọi giá trị lá kèm khóa chứa nó."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from leaves(v, str(k))
    elif isinstance(obj, list):
        for v in obj:
            yield from leaves(v, key)
    else:
        yield key, obj


def path_tokens(target):
    u = urllib.parse.urlsplit(target or "")
    return [urllib.parse.unquote(x) for x in u.path.split("/") if x] + [v for _, v in urllib.parse.parse_qsl(u.query)]


def _json(text):
    if not isinstance(text, str):
        return text
    try:
        return json.loads(text)
    except ValueError:
        return None


def _own_fields(body):
    """Giá trị định danh của chính object trong response (không đi vào object lồng bên trong)."""
    if isinstance(body, str):
        yield "slug", body  # có service trả thẳng slug hoặc id của object vừa tạo
        return
    if isinstance(body, list):
        for x in body:
            if isinstance(x, dict):
                yield from _own_fields(x)
        return
    if not isinstance(body, dict):
        return
    for k, v in body.items():
        if k.lower() in KEYS and isinstance(v, (str, int)) and not isinstance(v, bool):
            yield k.lower(), v
        elif k.lower() in WRAPPERS and isinstance(v, (dict, list)):
            yield from _own_fields(v)


def created_values(rows):
    """rows: traffic theo thứ tự (traffic.load()). Trả {giá trị: id request tạo ra nó}."""
    seen, created = set(), {}
    for r in rows:
        status = r.get("status") or 0
        if not 200 <= status < 300:
            continue
        body = _json(r.get("resp_body"))
        if str(r.get("method")).upper() == "POST":
            mine = set(path_tokens(r.get("target")))
            for _, v in _own_fields(body):
                s = str(v)
                long_enough = len(s) >= MIN_LEN or isinstance(v, int)
                if long_enough and s not in seen and s not in mine:
                    created.setdefault(v if isinstance(v, int) else s, r.get("id"))
        seen.update(str(v) for _, v in leaves(body))
        seen.update(path_tokens(r.get("target")))
    return created


def _request_parts(request, body):
    """(method, path và query, body) từ chuỗi 'METHOD /path [json]' hoặc dạng JSON."""
    s = str(request or "").strip()
    if s.startswith("{"):
        o = _json(s) or {}
        return str(o.get("method", "")).upper(), o.get("path", ""), body if body is not None else o.get("body")
    parts = s.split(None, 2)
    method = parts[0].upper() if parts else ""
    path = parts[1] if len(parts) > 1 else ""
    if body is None and len(parts) > 2:
        body = _json(parts[2])
    return method, path, body


def _is_ref(key, value):
    """Giá trị trỏ tới object có sẵn (id), khác với giá trị người gửi tự chọn (tên, mã)."""
    return key.lower().endswith(("id", "ids")) or bool(isinstance(value, str) and UUID.match(value))


def _split_body(method, body, form):
    """(giá trị phải kiểm phụ thuộc, tập giá trị request này tự chọn)."""
    pairs = [*leaves(body), *leaves(form or {})]
    if method not in WRITES:
        return pairs, set()
    return ([(k, v) for k, v in pairs if _is_ref(k, v)], {str(v) for k, v in pairs if not _is_ref(k, v)})


def _used(path, pairs, expects, created):
    """Các giá trị do lượt tạo mà một request nhắc tới bằng chữ cố định."""
    strs = {k for k in created if isinstance(k, str)}
    ints = {k for k in created if isinstance(k, int)}
    hit = [t for t in path_tokens(path) if t in strs or (t.isdigit() and int(t) in ints)]
    for key, v in pairs:
        if isinstance(v, str) and v in strs:
            hit.append(v)
        elif isinstance(v, int) and not isinstance(v, bool) and v in ints and _is_ref(key, v):
            hit.append(str(v))
    text = " ".join(str(e) for e in expects or [])
    hit += sorted(s for s in strs if len(s) >= IN_TEXT_LEN and s in text)
    return list(dict.fromkeys(hit))


def test_dependencies(spec, created):
    """spec: nội dung out/tests/<tên>.json."""
    method, path, body = _request_parts(spec.get("request"), None)
    pairs, own = _split_body(method, body, spec.get("form"))
    return [x for x in _used(path, pairs, spec.get("expect"), created) if x not in own]


def scenario_dependencies(spec, created):
    """spec: nội dung out/scenarios/<tên>.json. Giá trị kịch bản tự chọn ở bước ghi hoặc bước build thì được dùng lại."""
    own, hit = set(), []
    for st in spec.get("steps") or []:
        if st.get("build"):
            own |= {str(v) for k, v in leaves(st.get("set") or {}) if not _is_ref(k, v)}
            continue
        method, path, body = _request_parts(st.get("request"), st.get("body"))
        pairs, mine = _split_body(method, body, st.get("form"))
        own |= mine
        expects = [*(st.get("expect") or []), (st.get("wait") or {}).get("until", "")]
        hit += _used(VAR.sub("", path), pairs, expects, created)
    return [x for x in dict.fromkeys(hit) if x not in own]
