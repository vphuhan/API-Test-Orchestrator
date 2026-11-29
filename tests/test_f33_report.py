"""F33: lỗi logic lên đầu, 5xx gom theo nhóm và độ khó với tool quét (docs/features/F33-report-logic-first.md)."""
from qadept.report import campaign_report
from qadept.report.html import campaign_html
from qadept.report.kind import classify
from qadept.report.repro import repro_steps

from test_f32_report import _ledger


def _ledger33(tmp_path):
    led = _ledger(tmp_path)
    u = [x["id"] for x in led.query("SELECT id FROM units ORDER BY subject")]
    led.append("test.added", "ingest", {"name": "t1/chain", "kind": "scenario", "units": [u[0]], "spec": {
        "name": "chain", "account": "alice", "steps": [
            {"request": "POST /api/items", "expect": ["status == 201"], "save": {"id": "body.id"}},
            {"request": "GET /api/items/{{id}}", "expect": ["status == 200"]}]}})
    led.append("test.added", "ingest", {"name": "t1/logic", "units": [u[1]], "spec": {
        "name": "logic", "account": "bob", "request": "GET /api/items?mine=1", "expect": ["len(body) == 0"]}})
    for fid, test, obs in (("t1.a1.F003", "t1/chain", "500"), ("t1.a1.F004", "t1/logic", "200, trả cả item của alice")):
        led.append("finding.drafted", "ingest", {"id": fid, "title": f"finding {fid}", "units": [u[0]], "tests": [test],
                                                 "observed": obs, "expected": "x"})
    led.append("finding.verified", "verifier", {"id": "t1.a1.F003", "reason": "ok", "rerun_record": {
        "result": "FAIL", "steps": [{"step": 1, "method": "POST", "path": "/api/items", "status": 201, "ok": True},
                                    {"step": 2, "method": "GET", "path": "/api/items/7", "status": 500, "ok": False}]}})
    led.append("finding.verified", "verifier", {"id": "t1.a1.F004", "reason": "ok", "rerun_record": {
        "result": "FAIL", "account": "bob", "request": "GET /api/items?mine=1", "response": {"status": 200}}})
    led.append("finding.reviewed", "reviewer", {"id": "t1.a1.F002", "verdict": "accept", "confidence": "high",
                                                "merge_with": ["t1.a1.F003"], "reason": "cùng gốc"})
    return led


def test_phan_loai_kind_va_reach(tmp_path):
    led = _ledger33(tmp_path)
    got = {f["id"]: classify(f, repro_steps(led, f)) for f in led.query("SELECT * FROM findings ORDER BY id")}
    assert got["t1.a1.F001"] == {"kind": "robustness", "reach": "multi_account"}
    assert got["t1.a1.F002"] == {"kind": "robustness", "reach": "single"}
    assert got["t1.a1.F003"] == {"kind": "robustness", "reach": "chain"}
    assert got["t1.a1.F004"] == {"kind": "logic", "reach": "single"}


def test_markdown_logic_truoc_5xx_gom_nhom(tmp_path):
    md = campaign_report(_ledger33(tmp_path), "c1")
    logic, rest = md.split("## 3. Lỗi logic")[1].split("## 4. Lỗi 5xx (độ bền)")
    r5 = rest.split("## 5.")[0]
    assert "t1.a1.F004" in logic and "F001" not in logic
    assert "Đã xác minh: 1 lỗi logic; 3 finding 5xx trong 2 nhóm cùng gốc" in md
    # nhóm nhiều tài khoản trước; F002 và F003 cùng gốc: một ticket, một dòng "Cùng gốc"
    assert r5.index("Nhóm 5xx 1 (nhiều tài khoản, 1 finding)") < r5.index("Nhóm 5xx 2")
    assert r5.count("**Lệnh tái hiện:**") == 2 and "| t1.a1.F00" in r5.split("Cùng gốc:")[1]


def test_html_hai_phan_va_nhan_reach(tmp_path):
    h = campaign_html(_ledger33(tmp_path), "c1")
    assert h.index("<b>Lỗi logic</b>") < h.index("<b>Lỗi 5xx (độ bền)</b>")
    assert "class='reach multi_account'" in h and "class='reach chain'" in h
