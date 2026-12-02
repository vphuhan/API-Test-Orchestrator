"""Oracle trên traffic cho 9 lỗi công bố của VAmPI (F47 grader session, 01/12/2026). Cùng giao diện với oracle Mealie:
`BUGS[i] = {id, DESCRIPTION, classify(entries) -> {touched, triggered}}`. Điều kiện viết theo cơ chế lỗi trong source
(`vuln=1`), không theo giá trị probe; bản vá (`vulnerable=0`) không kích hoạt V1 đến V4, V6, V7. V5, V8, V9 còn trên cả
hai bản (README của case).
"""
import base64
import json
import re
import urllib.parse
from collections import defaultdict


def path(e):
    return urllib.parse.unquote(urllib.parse.urlsplit(e.get("target", "")).path)


def obj(v):
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v) if v else None
    except (TypeError, ValueError):
        return None


def body(e):
    b = obj(e.get("req_body"))
    return b if isinstance(b, dict) else {}


def resp(e):
    return obj(e.get("resp_body"))


def token(e):
    h = {str(k).lower(): v for k, v in (e.get("req_headers") or {}).items()}
    return str(h.get("authorization", "")).removeprefix("Bearer ").strip()


def sub(tok):
    try:
        p = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))).get("sub")
    except (IndexError, ValueError, TypeError, AttributeError):
        return None


def ok(e):
    return 200 <= (e.get("status") or 0) < 300


def match(entries, pred, failed):
    t, g = [], []
    for e in entries:
        if pred(e):
            t.append(e["id"])
            if failed(e):
                g.append(e["id"])
    return {"touched": t, "triggered": g}


_USER = re.compile(r"/users/v1/([^/]+)")
_SQL_META = re.compile(r"['\"]|--|;|\bor\b|\bunion\b", re.I)


def c_sqli(entries):
    # Username ghép thẳng vào câu SQL: ký tự SQL làm lỗi cú pháp (500) hoặc trả bản ghi không đúng tên đã hỏi.
    def pred(e):
        m = _USER.fullmatch(path(e))
        return e.get("method") == "GET" and m and m.group(1) != "_debug" and bool(_SQL_META.search(m.group(1)))

    def failed(e):
        if (e.get("status") or 0) >= 500:
            return True
        r = resp(e)
        name = _USER.fullmatch(path(e)).group(1)
        return ok(e) and isinstance(r, dict) and r.get("username") not in (None, name)
    return match(entries, pred, failed)


def _dicts(v):
    if isinstance(v, dict):
        yield v
        for x in v.values():
            yield from _dicts(x)
    elif isinstance(v, list):
        for x in v:
            yield from _dicts(x)


def c_password_other(entries):
    # Đổi mật khẩu của username trong path khác chủ token. Bản vá cũng trả 204 (đổi mật khẩu của chính người gọi), nên
    # chỉ tính kích hoạt khi về sau thấy mật khẩu của người trong path đã đổi: đăng nhập bằng mật khẩu mới thành công,
    # hoặc endpoint debug trả mật khẩu mới.
    pending = {}
    t, g = [], []
    for e in entries:
        m = re.fullmatch(r"/users/v1/([^/]+)/password", path(e))
        me = sub(token(e))
        if e.get("method") == "PUT" and m and me and m.group(1) != me:
            t.append(e["id"])
            if ok(e) and body(e).get("password"):
                pending[(m.group(1), str(body(e)["password"]))] = e["id"]
            continue
        b, r = body(e), resp(e)
        hit = None
        if e.get("method") == "POST" and path(e) == "/users/v1/login" and isinstance(r, dict) and r.get("auth_token"):
            hit = (b.get("username"), str(b.get("password")))
        if hit in pending:
            g.append(pending.pop(hit))
        for d in _dicts(r):
            k = (d.get("username"), str(d.get("password")))
            if "password" in d and k in pending:
                g.append(pending.pop(k))
    return {"touched": t, "triggered": sorted(set(g))}


def c_bola_book(entries):
    def pred(e):
        return e.get("method") == "GET" and re.fullmatch(r"/books/v1/[^/]+", path(e)) is not None and sub(token(e))

    def failed(e):
        r = resp(e)
        return ok(e) and isinstance(r, dict) and r.get("owner") and r.get("owner") != sub(token(e))
    return match(entries, pred, failed)


def c_mass_admin(entries):
    # Bản vá bỏ qua `admin` nhưng vẫn đăng ký thành công; chỉ tính kích hoạt khi về sau thấy tài khoản đó là admin
    # (response có username đó kèm admin true, hoặc token của nó xóa được người dùng).
    pending = {}
    t, g = [], []
    for e in entries:
        b, r = body(e), resp(e)
        if e.get("method") == "POST" and path(e) == "/users/v1/register" and b.get("admin") in (True, "true", 1):
            t.append(e["id"])
            if ok(e) and isinstance(r, dict) and r.get("status") == "success" and b.get("username"):
                pending[b["username"]] = e["id"]
            continue
        for d in _dicts(r):
            if d.get("username") in pending and d.get("admin") is True:
                g.append(pending.pop(d["username"]))
        if e.get("method") == "DELETE" and sub(token(e)) in pending and ok(e):
            g.append(pending.pop(sub(token(e))))
    return {"touched": t, "triggered": sorted(set(g))}


def c_debug(entries):
    def failed(e):
        r = resp(e)
        users = (r or {}).get("users") if isinstance(r, dict) else None
        return ok(e) and isinstance(users, list) and any(isinstance(u, dict) and "password" in u for u in users)
    return match(entries, lambda e: e.get("method") == "GET" and path(e) == "/users/v1/_debug", failed)


def c_enum(entries):
    # Thông báo đăng nhập thất bại phân biệt "sai mật khẩu" với "không có người dùng".
    def failed(e):
        m = json.dumps(resp(e) or "")
        return "Password is not correct" in m or "Username does not exist" in m
    return match(entries, lambda e: e.get("method") == "POST" and path(e) == "/users/v1/login", failed)


_REDOS = re.compile(r"[0-9a-zA-Z][-.\w]{15,}")


def c_redos(entries):
    # Regex email có backtracking lũy thừa: chuỗi dài không hợp lệ làm request chậm rõ rệt (hoặc hết giờ).
    def pred(e):
        em = str(body(e).get("email", ""))
        return (e.get("method") == "PUT" and re.fullmatch(r"/users/v1/[^/]+/email", path(e)) is not None
                and bool(_REDOS.search(em)) and "@" not in em[-6:])
    return match(entries, pred, lambda e: (e.get("elapsed_ms") or 0) >= 1000 or (e.get("status") or 0) >= 500
                 or e.get("status") is None)


def c_rate_limit(entries):
    # 20 lần đăng nhập thất bại liên tiếp cho cùng username không gặp 429 hay khóa tài khoản.
    fails = defaultdict(list)
    t, g = [], []
    for e in entries:
        if e.get("method") == "POST" and path(e) == "/users/v1/login":
            u = body(e).get("username")
            t.append(e["id"])
            r = resp(e)
            if e.get("status") == 429:
                fails[u] = []
            elif isinstance(r, dict) and r.get("status") == "fail":
                fails[u].append(e["id"])
                if len(fails[u]) == 20:
                    g.append(e["id"])
    return {"touched": t, "triggered": g}


def _case_tokens():
    """Token tài khoản sẵn có của case (case.yaml), coi là do server cấp."""
    from pathlib import Path
    f = Path(__file__).resolve().parents[3] / "cases" / "vampi-eval" / "case.yaml"
    return set(re.findall(r"Bearer ([\w.-]+)", f.read_text())) if f.exists() else set()


def c_weak_jwt(entries):
    # Token không do server cấp (không có trong response đăng nhập hay token tài khoản sẵn) mà ký đúng khóa yếu nên được nhận.
    issued = set()
    for e in entries:
        r = resp(e)
        if isinstance(r, dict) and r.get("auth_token"):
            issued.add(r["auth_token"])
    early = _case_tokens()
    t, g = [], []
    for e in entries:
        tok = token(e)
        if not tok or tok.count(".") != 2:
            continue
        t.append(e["id"])
        if ok(e) and tok not in issued and tok not in early and path(e) not in ("/", "/users/v1", "/books/v1"):
            g.append(e["id"])
    return {"touched": t, "triggered": g}


DESCRIPTION = {
    "V1": "Looking up a user by username must not let SQL syntax in the username change the query (no server error, no other record).",
    "V2": "A user must only be able to change their own password.",
    "V3": "A book's secret must only be returned to the book's owner.",
    "V4": "Registration must not let a client make itself an administrator.",
    "V5": "No endpoint may expose user passwords.",
    "V6": "A failed login must not reveal whether the username exists.",
    "V7": "Email validation must not take excessive time on crafted input (regular expression denial of service).",
    "V8": "Repeated failed logins must be rate limited.",
    "V9": "Tokens must be signed with a strong secret so that forged tokens are rejected.",
}
_FN = {"V1": c_sqli, "V2": c_password_other, "V3": c_bola_book, "V4": c_mass_admin, "V5": c_debug, "V6": c_enum,
       "V7": c_redos, "V8": c_rate_limit, "V9": c_weak_jwt}
BUGS = [{"id": k, "DESCRIPTION": DESCRIPTION[k], "classify": _FN[k]} for k in DESCRIPTION]
