"""L0 cho F24: coverage ledger, cost ledger, progress report (docs/features/F24-progress-coverage-cost.md mục 3)."""
import json

from qadept.report.cost import cost
from qadept.report.coverage import coverage, format_coverage
from qadept.report.progress import progress_report
from qadept.report.reporter import campaign_report

from test_f13_analyst import _ledger, _roots
from test_f40_followup import OP, _analyst_done, _conclude_all
from test_f45_runs import _finding


def _setup(tmp_path):
    led = _ledger(tmp_path)
    _analyst_done(led, tmp_path, _roots(tmp_path))
    _conclude_all(led, "defect")
    k4 = led.one("SELECT id FROM units WHERE aspect = 'K4' AND origin = 'analyst'")["id"]
    _finding(led, k4)
    for sid, task, usd, rc in (("s1", "tx", 0.5, 0), ("s2", "tx", 0.25, 1)):
        led.append("session.started", "d", {"id": sid, "task": task, "role": "tester", "model": "m"}, attempt=1)
        led.append("session.ended", "d", {"id": sid, "cost_usd": usd, "exit_code": rc}, attempt=1)
    return led


def test_coverage_ma_tran_va_operation(tmp_path):
    led = _setup(tmp_path)
    m, _, p = OP.partition(" ")
    tr = tmp_path / "traffic.jsonl"
    tr.write_text("\n".join(json.dumps(r) for r in [
        {"method": m, "target": p.replace("{item_id}", "abc"), "status": 200, "req_headers": {"User-Agent": "curl/8"}},
        {"method": "GET", "target": "/api/items", "status": 200, "req_headers": {"User-Agent": "schemathesis/3"}},
    ]) + "\n")
    cv = coverage(led, "c1", tr)
    area = next(iter(cv["matrix"]))
    assert cv["matrix"][area]["K4"].get("defect", 0) >= 1
    assert cv["ops"][OP]["ok_2xx"] and cv["ops"][OP]["agent_calls"] == 1 and cv["ops"][OP]["concluded"]
    assert cv["ops"]["GET /api/items"]["ok_2xx"] and cv["ops"]["GET /api/items"]["agent_calls"] == 0
    assert "Operation có ít nhất một 2xx" in format_coverage(cv)
    assert coverage(led, "c1", None)["traffic"] is None


def test_cost_theo_role_area_va_session_loi(tmp_path):
    led = _setup(tmp_path)
    c = cost(led, "c1")
    assert c["total_usd"] == 0.75 and c["failed_sessions_usd"] == 0.25 and c["by_role"] == {"tester": 0.75}
    assert sum(c["by_area"].values()) == 0.75 and "(không gắn area)" not in c["by_area"]


def test_progress_chi_tinh_phan_moi(tmp_path):
    led = _setup(tmp_path)
    text, d = progress_report(led, "c1", ws=tmp_path)
    assert d["new_findings"] == 1 and "## 1. Độ phủ" in text
    text2, d2 = progress_report(led, "c1", ws=tmp_path)
    assert d2["new_findings"] == 0
    assert led.one("SELECT COUNT(*) AS n FROM events WHERE kind = 'progress.reported'")["n"] == 2
    led.rebuild()   # event mới áp lại được


def test_campaign_report_co_muc_do_phu_va_chi_phi(tmp_path):
    led = _setup(tmp_path)
    assert "## 10. Độ phủ operation và chi phí" in campaign_report(led, "c1")
