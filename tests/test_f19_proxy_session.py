"""L0 cho F19: gắn session theo IP, giới hạn tốc độ mỗi session (docs/features/F19-proxy-sessions.md mục 3)."""
import json

from qadept.proxy import server as px

from test_f31_proxy import Clock, _accounts


def test_resolver_theo_ten_container_va_cache():
    calls = []
    names = {"172.20.0.5": "qa-mealie-s0007.m2-mealie-edge", "172.20.0.6": "m2-mealie-sut-1.m2-mealie-edge"}
    clk = Clock(0)

    def lookup(ip):
        calls.append(ip)
        if ip not in names:
            raise OSError("không có tên")
        return names[ip]
    r = px.SessionResolver(ttl=30, lookup=lookup, clock=clk)
    assert r("172.20.0.5") == "s0007" and r("172.20.0.5") == "s0007" and calls == ["172.20.0.5"]
    assert r("172.20.0.6") is None and r("10.0.0.1") is None and r(None) is None
    clk.t = 31
    names["172.20.0.5"] = "qa-mealie-s0009.net"     # IP được dùng lại cho container khác
    assert r("172.20.0.5") == "s0009"


def test_session_limiter_rieng_moi_session():
    clk, slept = Clock(0), []
    lim = px.SessionLimiter(2.0, clock=clk, sleep=slept.append)
    lim.acquire("s1")
    lim.acquire("s2")          # session khác: không chờ
    lim.acquire("s1")          # cùng session: chờ 0,5 giây
    lim.acquire(None)          # không biết session: không giới hạn riêng
    assert slept == [0.5]


def test_forward_ghi_session_vao_traffic_va_registry(tmp_path):
    g = px.Guard({"write_scope": "any"})
    p = px.Proxy("http://up.test", _accounts(Clock(), []), g, px.RateLimiter(0), log_dir=str(tmp_path),
                 send=lambda m, path, h, b: (201, [], json.dumps({"id": "n-1"}).encode()),
                 resolver=lambda ip: {"1.2.3.4": "s0003"}.get(ip))
    p.forward("POST", "/api/items", {"X-QA-Account": "admin"}, b"{}", client="1.2.3.4")
    p.forward("GET", "/api/items", {}, b"", client="9.9.9.9")
    e = [json.loads(x) for x in (tmp_path / "traffic.jsonl").read_text().splitlines()]
    assert e[0]["session"] == "s0003" and e[1]["session"] is None
    assert json.loads((tmp_path / "registry.jsonl").read_text().splitlines()[0])["session"] == "s0003"
