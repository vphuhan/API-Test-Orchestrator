"""F32: bước tái hiện trong report, report HTML (docs/features/F32-report-html.md)."""
import re

from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.report import campaign_report
from qadept.report.html import campaign_html
from qadept.report.repro import repro_steps

from test_dispatcher import SPEC

XSS = "<script>alert(1)</script>"


def _ledger(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "mục tiêu " + XSS})
    plan_skeleton(led, "d", SPEC)
    u = [x["id"] for x in led.query("SELECT id FROM units ORDER BY subject")]
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": u})
    led.append("test.added", "ingest", {"name": "t1/sc", "kind": "scenario", "units": [u[0]], "spec": {
        "name": "sc", "account": "alice", "steps": [
            {"request": "POST /api/items", "expect": ["status == 201"], "save": {"id": "body.id"}},
            {"request": "DELETE /api/items/{{id}}", "account": "bob", "expect": ["status == 403"]},
            {"request": "GET /api/items/{{id}}", "expect": ["status == 200"]}]}})
    led.append("test.added", "ingest", {"name": "t1/one", "units": [u[1]], "spec": {
        "name": "one", "account": "bob", "request": "GET /api/items?x=1", "expect": ["status == 400"]}})
    led.append("finding.drafted", "ingest", {"id": "t1.a1.F001", "title": "xóa của người khác trả 500 " + XSS,
                                             "units": [u[0]], "tests": ["t1/sc"], "observed": "500",
                                             "quote": XSS, "expected": "403"})
    led.append("finding.drafted", "ingest", {"id": "t1.a1.F002", "title": "query sai trả 500", "units": [u[1]],
                                             "tests": ["t1/one"], "observed": "500"})
    led.append("finding.verified", "verifier", {"id": "t1.a1.F001", "reason": "rerun: ok", "checks": {
        "rerun": {"result": "ok", "runs": ["FAIL", "FAIL"]}}, "rerun_record": {"result": "FAIL", "steps": [
            {"step": 1, "method": "POST", "path": "/api/items", "status": 201, "ok": True},
            {"step": 2, "method": "DELETE", "path": "/api/items/42", "status": 500, "ok": False}]}})
    led.append("finding.verified", "verifier", {"id": "t1.a1.F002", "reason": "rerun: ok", "rerun_record": {
        "result": "FAIL", "account": "bob", "request": "GET /api/items?x=1", "response": {"status": 500}}})
    return led


def test_buoc_tai_hien_scenario_va_test_don(tmp_path):
    led = _ledger(tmp_path)
    f1, f2 = led.query("SELECT * FROM findings ORDER BY id")
    s = repro_steps(led, f1)
    assert [(x["n"], x["account"], x["method"], x["status"], x["failing"], x["ran"]) for x in s] == [
        (1, "alice", "POST", 201, False, True), (2, "bob", "DELETE", 500, True, True),
        (3, "alice", "GET", None, False, False)]
    assert s[1]["actual_path"] == "/api/items/42"
    s2 = repro_steps(led, f2)
    assert len(s2) == 1 and s2[0]["failing"] and s2[0]["status"] == 500 and s2[0]["account"] == "bob"


def test_markdown_co_bang_tai_hien(tmp_path):
    md = campaign_report(_ledger(tmp_path), "c1")
    assert "Request: (không có)" not in md
    assert "| **2** | **bob** | **`DELETE /api/items/42`** | **status == 403** | **500** |" in md
    assert "| 3 | alice | `GET /api/items/{{id}}` | status == 200 | không chạy |" in md


def test_html_tu_chua_va_escape(tmp_path):
    h = campaign_html(_ledger(tmp_path), "c1")
    assert XSS not in h and "&lt;script&gt;alert(1)&lt;/script&gt;" in h
    assert h.count("<script>") == 1  # chỉ script lọc của trang
    assert not re.search(r"(src|href)=['\"]?https?:", h)
    assert "DELETE /api/items/42" in h and "class='fail'" in h
    for part in ("Finding đã xác minh", "Độ phủ theo area và aspect", "Unit không kết luận được", "Session"):
        assert part in h


def test_markdown_dang_bug_ticket_va_lenh_tai_hien(tmp_path):
    import subprocess
    from qadept.report.repro import repro_script
    led = _ledger(tmp_path)
    f1, f2 = led.query("SELECT * FROM findings ORDER BY id")
    sc = repro_script(led, f1)
    assert "-H 'X-QA-Account: alice'" in sc and "-H 'X-QA-Account: bob'" in sc
    assert "ID=$(jq -r .id <<<\"$R\")" in sc and '"$BASE/api/items/${ID}"' in sc
    assert "{{" not in sc.split("# test")[1].split("step 3")[0]  # biến đã thành biến shell
    assert subprocess.run(["bash", "-n"], input=sc, text=True).returncode == 0
    sc2 = repro_script(led, f2)
    assert '"$BASE/api/items?x=1"' in sc2 and subprocess.run(["bash", "-n"], input=sc2, text=True).returncode == 0
    md = campaign_report(led, "c1")
    assert "| Người báo | Tester (task t1) |" in md and "**Lệnh tái hiện:**" in md and "```bash" in md


def test_html_co_lenh_tai_hien(tmp_path):
    h = campaign_html(_ledger(tmp_path), "c1")
    assert h.count("class=script") == 2 and "X-QA-Account: alice" in h and "class=copy" in h
    assert "<<<" not in h.split("<script>")[0] and "&lt;&lt;&lt;" in h  # lệnh đã escape
