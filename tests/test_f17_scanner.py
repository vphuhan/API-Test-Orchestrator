"""F17 Scanner và F18 rà traffic (docs/features/F17-scanner.md, F18-traffic-review.md)."""
import json

from qadept.dispatch.queue import next_task
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.report import campaign_report
from qadept.roles import reviewer
from qadept.scan import ingest_triage, review_traffic
from qadept.scan.common import OpMatcher

from test_dispatcher import SPEC

API = "http://bench-target:8000"


def _ledger(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    return led


def _g(gid, kind, op, method, url, body="", status=500, code="ST101", detail="boom", has_auth=True):
    return {"id": gid, "code": code, "title": "t", "operation": op, "aspect": "x", "kind": kind, "detail": detail,
            "count": 3, "operations": [op], "example": {"method": method, "url": API + url, "body": body,
                                                        "status": status, "response": "Internal Server Error",
                                                        "message": "m", "has_auth": has_auth}}


GROUPS = [
    _g("T001", "5xx", "POST /api/items", "POST", "/api/items", '{"name": 1}'),
    _g("T002", "5xx", "GET /api/items/{id}", "GET", "/api/items/abc?x=1", detail="other"),
    _g("T003", "5xx", "POST /api/items", "POST", "/api/items", '{"name": "cắt', detail="cut"),  # body bị cắt
    _g("T004", "input", "PATCH /api/items/{id}", "PATCH", "/api/items/1", '{"x": -1}', status=200, code="ST202"),
    _g("T005", "doc", "GET /api/other", "GET", "/api/other", status=418, code="ST103"),  # ngoài area
    _g("T006", "authz", "GET /api/items", "GET", "/api/items", status=200, code="ST401"),
]


def test_ingest_5xx_thanh_finding_con_lai_thanh_triage(tmp_path):
    led = _ledger(tmp_path)
    out = ingest_triage(led, "c1", GROUPS, "d", account="alice", api_url=API, max_triage=2)
    assert out["findings"] == 2 and out["triage_units"] == 2 and out["skipped"] == 2 and out["over_cap"] == ["T006"]
    fs = led.query("SELECT * FROM findings ORDER BY id")
    assert [f["id"] for f in fs] == ["scan.c1.T001", "scan.c1.T002"] and all(f["status"] == "draft" for f in fs)
    assert json.loads(fs[0]["detail"])["origin"] == "scanner"
    t1 = json.loads(led.one("SELECT spec FROM tests WHERE name = 'scanner/c1-T001'")["spec"])
    assert t1["request"] == 'POST /api/items {"name": 1}' and t1["account"] == "alice" and t1["expect"] == ["status < 500"]
    t2 = json.loads(led.one("SELECT spec FROM tests WHERE name = 'scanner/c1-T002'")["spec"])
    assert t2["request"] == "GET /api/items/abc?x=1"
    units = {u["id"]: u for u in led.query("SELECT * FROM units WHERE origin = 'scanner'")}
    assert sorted((u["aspect"], u["status"]) for u in units.values()) == [
        ("K1", "defect"), ("K1", "ready"), ("K2", "defect"), ("K2", "ready")]
    tri = [u for u in units.values() if u["status"] == "ready"]
    assert all(json.loads(u["basis"])["scanner"]["example"]["url"].startswith(API) and u["priority"] == 4 for u in tri)
    # task scanner đã xong, không được giao cho session; Reviewer bỏ qua finding của Scanner
    t = led.one("SELECT * FROM tasks WHERE role = 'scanner'")
    assert t["status"] == "done" and (next_task(led, "c1", 3) or {}).get("role") != "scanner"
    led.append("finding.verified", "verifier", {"id": "scan.c1.T001", "reason": "ok"})
    assert reviewer.pending(led, "c1") == []
    assert "Scanner (Schemathesis), Verifier chạy lại" in campaign_report(led, "c1")
    # chạy lại không tạo trùng
    again = ingest_triage(led, "c1", GROUPS, "d", account="alice", api_url=API, max_triage=2)
    assert again["findings"] == 0 and again["triage_units"] == 0


def test_op_matcher():
    m = OpMatcher(["GET /api/items/{id}", "GET /api/items/mine", "POST /api/items"], base_path="/v1")
    assert m.match("GET", "/v1/api/items/mine?x=1") == "GET /api/items/mine"
    assert m.match("GET", "/api/items/42") == "GET /api/items/{id}"
    assert m.match("DELETE", "/api/items/42") is None


def _traffic(tmp_path, rows):
    p = tmp_path / "traffic.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return p


def test_ra_traffic(tmp_path):
    led = _ledger(tmp_path)
    # finding sẵn có: GET /api/items/{id} trả 500 ở bước hỏng
    led.append("test.added", "ingest", {"name": "t1/a", "units": [], "spec": {
        "name": "a", "account": "alice", "request": "GET /api/items/9", "expect": ["status == 200"]}})
    led.append("finding.drafted", "ingest", {"id": "t1.a1.F001", "title": "x", "units": [], "tests": ["t1/a"],
                                             "observed": "500"})
    led.append("finding.verified", "verifier", {"id": "t1.a1.F001", "reason": "ok", "rerun_record": {
        "result": "FAIL", "account": "alice", "request": "GET /api/items/9", "response": {"status": 500}}})
    accounts = [{"name": "bob", "headers": {"Authorization": "Bearer b"}}]
    rows = [
        {"method": "GET", "target": "/api/items/1", "status": 500, "resp_body": "boom"},  # đã có finding
        {"method": "POST", "target": "/api/items", "status": 500, "req_body": '{"name": [1, 2, 3]}',
         "req_headers": {"Authorization": "Bearer b"}, "resp_body": "boom"},
        {"method": "POST", "target": "/api/items", "status": 502, "req_body": "{}", "resp_body": "x"},
        {"method": "POST", "target": "/api/items", "status": 500, "req_body": "{}", "resp_body": "boom"},
        {"method": "PATCH", "target": "/api/items/5", "status": 502, "resp_body": '{"qa_proxy": "blocked"}'},
        {"method": "GET", "target": "/api/items", "status": 503, "internal": True, "resp_body": ""},
    ]
    n = review_traffic(led, "c1", "d", _traffic(tmp_path, rows), accounts=accounts)
    us = led.query("SELECT * FROM units WHERE origin = 'traffic'")
    assert n == 1 and len(us) == 1 and us[0]["subject"] == "POST /api/items" and us[0]["status"] == "ready"
    b = json.loads(us[0]["basis"])["traffic"]
    assert b["count"] == 2 and b["example"]["body"] == "{}"  # request ngắn nhất trong nhóm (POST, 500)
    assert review_traffic(led, "c1", "d", _traffic(tmp_path, rows), accounts=accounts) is None  # chỉ một lần


def test_ra_traffic_doan_tai_khoan_theo_header(tmp_path):
    led = _ledger(tmp_path)
    rows = [{"method": "POST", "target": "/api/items", "status": 500, "req_body": '{"a": 1}',
             "req_headers": {"Authorization": "Bearer b"}, "resp_body": "boom"}]
    review_traffic(led, "c1", "d", _traffic(tmp_path, rows),
                   accounts=[{"name": "bob", "headers": {"Authorization": "Bearer b"}}])
    u = led.one("SELECT basis FROM units WHERE origin = 'traffic'")
    assert json.loads(u["basis"])["traffic"]["example"]["account"] == "bob"


def test_ra_traffic_khong_co_file_thi_khong_loi(tmp_path):
    # F18 mặc định bật: campaign không có proxy (không có file traffic) vẫn chạy bình thường
    led = _ledger(tmp_path)
    assert review_traffic(led, "c1", "d", str(tmp_path / "khong-co.jsonl")) == 0
    assert review_traffic(led, "c1", "d", str(tmp_path / "khong-co.jsonl")) is None
