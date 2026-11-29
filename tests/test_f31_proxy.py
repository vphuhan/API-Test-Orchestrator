"""F31: proxy cho target thật (docs/features/F31-target-proxy.md)."""
import json

import pytest

from qadept import cli
from qadept.proxy import launch, server as px


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def _accounts(clock, calls, run=None):
    def post_form(url, form):
        calls.append(form)
        return 200, json.dumps({"access_token": f"tok{len(calls)}", "expires_in": 600}).encode()

    accs = [{"name": "admin", "auth": {"type": "static", "headers": {"Authorization": "Bearer static-secret-1"}}},
            {"name": "svc", "auth": {"type": "oauth", "token_url": "https://id.test/token", "client_id": "c1",
                                     "client_secret": {"env": "SVC_SECRET"}, "scope": "api"}},
            {"name": "portal", "auth": {"type": "command", "command": "login.sh"}}]
    return px.Accounts(accs, env={"SVC_SECRET": "s3cret-value"}, allow_hosts={"id.test"}, clock=clock,
                       post_form=post_form, run=run)


def test_oauth_dung_lai_va_lam_moi():
    clock, calls = Clock(), []
    a = _accounts(clock, calls)
    assert a.headers("svc") == {"Authorization": "Bearer tok1"}
    assert calls[0] == {"grant_type": "client_credentials", "client_id": "c1", "client_secret": "s3cret-value",
                        "scope": "api"}
    clock.t += 500
    assert a.headers("svc")["Authorization"] == "Bearer tok1" and len(calls) == 1  # còn hạn
    clock.t += 50  # còn dưới 60 giây
    assert a.headers("svc")["Authorization"] == "Bearer tok2"
    assert a.headers("svc", force=True)["Authorization"] == "Bearer tok3"
    assert a.headers("admin") == {"Authorization": "Bearer static-secret-1"}


def test_oauth_token_url_ngoai_allow_hosts():
    with pytest.raises(px.AuthError):
        px.Accounts([{"name": "x", "auth": {"type": "oauth", "token_url": "https://evil.test/t", "client_id": "c"}}],
                    allow_hosts={"id.test"})


def test_command_va_loi_lenh():
    clock, outs = Clock(), []

    def run(cmd, env):
        outs.append(env["QA_ACCOUNT"])
        return 'log\n{"headers": {"Cookie": "app_sid=abcdef123", "X-CSRF-Token": "csrf-12345678"}, "expires_in": 900}\n'

    a = _accounts(clock, [], run=run)
    assert a.headers("portal") == {"Cookie": "app_sid=abcdef123", "X-CSRF-Token": "csrf-12345678"}
    assert outs == ["portal"]

    def bad(cmd, env):
        raise px.AuthError("lệnh đăng nhập thoát 1: sai mật khẩu")

    a2 = _accounts(clock, [], run=bad)
    p = px.Proxy("https://up.test", a2, px.Guard({"write_scope": "any"}), px.RateLimiter(0),
                 send=lambda *a: (200, [], b"{}"))
    st, _, body = p.forward("GET", "/x", {"X-QA-Account": "portal"}, b"")
    assert st == 502 and json.loads(body)["qa_proxy"] == "auth_error"


def test_forward_chen_header_401_gui_lai_va_khong_lo_token(tmp_path):
    clock, calls, sent = Clock(), [], []

    def send(method, path, headers, body):
        sent.append(dict(headers))
        if len(sent) == 1:
            return 401, [], b'{"error": "expired"}'
        return 200, [("Content-Type", "application/json")], json.dumps(
            {"echo": headers.get("Authorization")}).encode()

    a = _accounts(clock, calls)
    p = px.Proxy("https://up.test/base", a, px.Guard({"write_scope": "any"}), px.RateLimiter(0),
                 log_dir=str(tmp_path), send=send)
    st, _, _ = p.forward("GET", "/items", {"X-QA-Account": "svc", "Accept": "application/json"}, b"")
    assert st == 200 and len(sent) == 2
    assert sent[0]["Authorization"] == "Bearer tok1" and sent[1]["Authorization"] == "Bearer tok2"
    assert all("X-QA-Account" not in h and "x-qa-account" not in h for h in sent) and sent[0]["Host"] == "up.test"
    line = (tmp_path / "traffic.jsonl").read_text()
    e = json.loads(line)
    assert e["account"] == "svc" and "Authorization" not in e["req_headers"]
    assert "tok2" not in line and "<redacted>" in line  # upstream phản hồi lại token: bị lọc
    # không có X-QA-Account: không chèn gì
    sent.clear()
    p.forward("GET", "/public", {}, b"")
    assert "Authorization" not in sent[0]


SPEC_PATHS = ["/api/items", "/api/items/{id}", "/api/items/{id}/archive", "/api/items/me", "/api/admin/backups/{name}"]


def test_guard_write_scope_own():
    g = px.Guard({"write_scope": "own", "allow_ids": ["org-seed-0001"], "block": [r"^DELETE /api/users"]},
                 spec_paths=SPEC_PATHS)
    assert g.check("GET", "/api/items/42") is None
    assert "không do department tạo" in g.check("PATCH", "/api/items/42")
    assert "không do department tạo" in g.check("POST", "/api/items/42/archive")
    assert g.check("POST", "/api/items") is None  # tạo mới trong collection
    assert g.record("POST", 201, {}, json.dumps({"data": {"id": 42, "owner_id": "u1", "name": "x"}})) == ["42", "u1"]
    assert g.check("PATCH", "/api/items/42") is None and g.check("DELETE", "/api/items/42?force=1") is None
    assert g.record("POST", 201, {"Location": "/api/items/abc-777"}, b"") == ["abc-777"]
    assert g.check("DELETE", "/api/items/abc-777") is None
    assert g.record("GET", 200, {}, json.dumps({"id": 99})) == []  # chỉ request ghi
    assert g.record("POST", 400, {}, json.dumps({"id": 98})) == []  # chỉ 2xx
    assert g.check("PUT", "/api/items/org-seed-0001") is None  # allow_ids
    assert g.check("PUT", "/api/items/me") is None  # path cụ thể khớp trước `{id}`
    assert g.check("POST", "/api/admin/backups/x/restore") == "system operation"
    assert "bị chặn theo cấu hình" in g.check("DELETE", "/api/users/5")
    # path không có trong spec: đoán đoạn trông như id
    assert g.check("PUT", "/api/other/12345") and g.check("PUT", "/api/other/profile-page") is None
    assert px.Guard({"write_scope": "any"}, SPEC_PATHS).check("PATCH", "/api/items/42") is None


def test_forward_bi_chan_va_ghi_registry(tmp_path):
    g = px.Guard({"write_scope": "own"}, spec_paths=SPEC_PATHS)
    sent = []
    p = px.Proxy("http://up.test", _accounts(Clock(), []), g, px.RateLimiter(0), log_dir=str(tmp_path),
                 send=lambda m, path, h, b: (sent.append(path) or (201, [], json.dumps({"id": "n-1"}).encode())))
    st, _, body = p.forward("DELETE", "/api/items/7", {}, b"")
    assert st == 403 and json.loads(body)["qa_proxy"] == "blocked" and sent == []
    p.forward("POST", "/api/items", {"X-QA-Account": "admin"}, b'{"name": "a"}')
    assert (tmp_path / "registry.jsonl").read_text().count('"n-1"') == 1
    assert px.load_registry(str(tmp_path)) == ["n-1"]
    entries = [json.loads(x) for x in (tmp_path / "traffic.jsonl").read_text().splitlines()]
    assert entries[0]["blocked"] and entries[1]["registered"] == ["n-1"]


def test_rate_limiter():
    t = [0.0]
    slept = []

    def sleep(d):
        slept.append(d)
        t[0] += d

    rl = px.RateLimiter(per_sec=5, concurrency=4, clock=lambda: t[0], sleep=sleep)
    for _ in range(20):
        rl.acquire()
        rl.release()
    assert abs(t[0] - 19 * 0.2) < 1e-6  # 20 request trong 3,8 giây: đúng 5 request mỗi giây


def test_accounts_cho_agent_khong_co_bi_mat(tmp_path):
    f = tmp_path / "secret" / "a.json"
    f.parent.mkdir()
    f.write_text(json.dumps({"accounts": [
        {"name": "admin", "role": "ORG_ADMIN", "org": "A", "auth": {"type": "static",
                                                                    "headers": {"Authorization": "Bearer zzz-secret"}}},
        {"name": "b", "role": "ORG_ADMIN", "org": "B", "auth": {"type": "command", "command": "x"}}]}))
    inp = tmp_path / "in"
    inp.mkdir()
    acc = launch.write_agent_accounts(inp, f)
    text = (inp / "accounts.json").read_text()
    assert "zzz-secret" not in text and "command" not in text
    assert acc[0]["headers"] == {"X-QA-Account": "admin"} and acc[1]["org"] == "B"
    launch.write_agent_accounts(inp, f)  # file do qadept sinh: ghi lại được
    (inp / "accounts.json").write_text(json.dumps([{"name": "x", "headers": {"Authorization": "real"}}]))
    with pytest.raises(launch.ProxyError):
        launch.write_agent_accounts(inp, f)  # không ghi đè file người dùng viết


def test_cau_hinh_target(tmp_path):
    f = tmp_path / "q.json"
    base = {"department": "d", "workspace": "ws", "spec": "s.json",
            "sandbox": {"image": "i", "input_dir": "in", "kit_dir": "k"},
            "target": {"upstream": "https://gw.test", "accounts_file": "sec/a.json"}}
    f.write_text(json.dumps(base))
    cfg = cli.load_config(f)  # full mode có target: không cần network, base_url
    assert cfg["target"]["accounts_file"] == str(tmp_path / "sec" / "a.json")
    for bad in ({"upstream": "gw.test"}, {"upstream": "https://gw.test", "guard": {"write_scope": "all"}}):
        f.write_text(json.dumps(base | {"target": bad}))
        with pytest.raises(cli.ConfigError):
            cli.load_config(f)
    f.write_text(json.dumps(base | {"environment": {"reset_cmd": "x"}}))
    with pytest.raises(cli.ConfigError):
        cli.load_config(f)


def test_auth_check_khong_tra_gia_tri():
    p = px.Proxy("https://up.test", _accounts(Clock(), []), px.Guard({}), px.RateLimiter(0),
                 send=lambda *a: (200, [], b""))
    r = p.auth_check("admin")
    assert r == {"account": "admin", "ok": True, "headers": ["Authorization"]} and "static-secret-1" not in str(r)
    assert p.auth_check("nobody")["ok"] is False


def test_registry_id_tran_va_slug():
    from qadept.proxy.server import Guard
    g = Guard({"write_scope": "own"}, spec_paths=["/items/{slug}"])
    assert g.record("POST", 201, {}, json.dumps("t9-item-abc")) == ["t9-item-abc"]
    assert g.record("POST", 201, {}, json.dumps({"slug": "t9-other", "name": "x"})) == ["t9-other"]
    assert g.record("POST", 201, {}, "true") == []
