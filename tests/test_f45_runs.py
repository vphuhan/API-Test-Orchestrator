"""F45: nhiều run trong một campaign, lịch sử theo role (docs/features/F45-continuation.md)."""
import json

from qadept import runs
from qadept.cli import _requeue
from qadept.flags import render
from qadept.report.summary import campaign_summary, format_summary
from qadept.roles import analyst as an
from qadept.roles import intake, reviewer
from qadept.roles.tester import build_task

from test_f13_analyst import _ledger, _roots, _write_out
from test_f40_followup import OP, _analyst_done, _conclude_all


def _finding(led, unit, fid="t1.a1.F001"):
    led.append("test.added", "ingest", {"name": "t1/a", "units": [unit], "kind": "scenario", "spec": {
        "name": "a", "account": "alice", "steps": [{"request": "POST /api/items", "expect": ["status == 201"]}]}})
    led.append("finding.drafted", "ingest", {"id": fid, "title": "bob sửa item của alice", "units": [unit],
                                             "tests": ["t1/a"], "observed": "200"})
    led.append("finding.returned", "verifier", {"id": fid, "reason": "không tái hiện"})


def _run1(led, tmp_path, status="inconclusive"):
    roots = _roots(tmp_path)
    _analyst_done(led, tmp_path, roots)
    _conclude_all(led, status, note="thiếu object của household khác")
    k4 = led.one("SELECT id FROM units WHERE aspect = 'K4' AND origin = 'analyst'")["id"]
    _finding(led, k4)
    led.append("campaign.ended", "dispatcher", {"id": "c1", "status": "done"})
    return roots, k4


def test_run_moi_mo_lai_campaign_da_xong(tmp_path):
    led = _ledger(tmp_path)
    _run1(led, tmp_path)
    assert [r["id"] for r in runs.runs(led, "c1")] == ["r01"] and not runs.multi(led, "c1")
    rid = runs.start_run(led, "c1", "kiểm thêm phần quyền", "B001")
    assert rid == "r02" and runs.multi(led, "c1")
    assert led.one("SELECT status FROM campaigns WHERE id = 'c1'")["status"] == "running"
    kinds = [r["kind"] for r in led.query("SELECT kind FROM events ORDER BY seq DESC LIMIT 2")]
    assert kinds == ["run.started", "campaign.reopened"]
    assert runs.current(led, "c1")["request"] == "kiểm thêm phần quyền"
    snap = led.dump_state()
    led.rebuild()
    assert led.dump_state() == snap  # projection dựng lại được


def test_summary_va_lich_su_chi_tinh_truoc_run(tmp_path):
    led = _ledger(tmp_path)
    _, k4 = _run1(led, tmp_path)
    runs.start_run(led, "c1", "kiểm thêm")
    seq = runs.current(led, "c1")["seq"]
    # unit tạo trong run 2 không vào lịch sử
    led.append("unit.created", "x", {"id": "new-u", "area": "items", "subject_kind": "operation", "subject": OP,
                                     "aspect": "K3", "origin": "analyst", "basis": {"hypothesis": "run hai"}})
    s = campaign_summary(led, "c1", before=seq)
    a = next(iter(s["areas"].values()))
    assert a["matrix"]["K4"]["inconclusive"] >= 1 and "new-u" not in json.dumps(a)
    assert a["findings"][0]["id"] == "t1.a1.F001" and a["findings"][0]["status"] == "returned"
    assert "không tái hiện" in a["findings"][0]["reason"]
    assert any(h["hypothesis"] == "vòng một" for h in a["hypotheses"])
    assert any(u["unit"] == k4 and u["reason"] == "missing_data" for u in a["open_units"])
    assert [r["id"] for r in s["runs"]] == ["r01"]
    assert "Unit dở" in format_summary(campaign_summary(led, "c1"))


def test_requeue_theo_run_brief(tmp_path):
    led = _ledger(tmp_path)
    _, k4 = _run1(led, tmp_path, status="passed")
    others = [u["id"] for u in led.query("SELECT id FROM units WHERE id != ?", (k4,))]
    _requeue(led, "c1", [{"id": "t1.a1.F001", "reason": "xem lại finding"}], "r02")
    assert led.one("SELECT status FROM units WHERE id = ?", (k4,))["status"] == "ready"
    assert all(led.one("SELECT status FROM units WHERE id = ?", (u,))["status"] == "passed" for u in others)
    ev = json.loads(led.one("SELECT payload FROM events WHERE kind = 'unit.requeued'")["payload"])
    assert ev["source"] == "t1.a1.F001" and ev["run"] == "r02"


def test_analyst_moi_run_mot_task_va_ma_unit_theo_hypothesis(tmp_path):
    led = _ledger(tmp_path)
    roots, k4 = _run1(led, tmp_path)
    assert an.make_analyst_tasks(led, "c1", {"usd": 1}) == []  # run đầu: area đã có map
    runs.start_run(led, "c1", "đào sâu")
    tids = an.make_analyst_tasks(led, "c1", {"usd": 1})
    assert len(tids) == 1 and an.make_analyst_tasks(led, "c1", {"usd": 1}) == []
    led.append("task.leased", "d", {"id": tids[0], "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tids[0], an.ASPECTS)
    assert task["run"] == "r02" and task["history"]["findings"][0]["id"] == "t1.a1.F001"
    assert "vòng một" in task["_files"]["history/area-map.prev.md"]
    out = tmp_path / "out2"
    _write_out(out, [], [{"subject": OP, "aspect": "K4", "expectation": None, "hypothesis": "góc khác", "risk": "high"},
                         {"subject": OP, "aspect": "K4", "expectation": None, "hypothesis": "góc khác", "risk": "low"}],
               amap="# items map run hai\n")
    res = an.ingest_analyst(led, task, out, roots, "d", tmp_path / "maps")
    assert res["ok"] and res["units"] == 1  # cùng hypothesis lặp lại thì bỏ
    new = led.one("SELECT id, basis FROM units WHERE id != ? AND aspect = 'K4' AND origin = 'analyst'", (k4,))
    assert json.loads(new["basis"])["run"] == "r02"
    assert led.one("SELECT map_path FROM areas WHERE map_path IS NOT NULL")["map_path"].endswith(".r02.md")


def test_tester_va_reviewer_nhan_lich_su_dung_pham_vi(tmp_path):
    led = _ledger(tmp_path)
    _, k4 = _run1(led, tmp_path)
    led.append("task.created", "d", {"id": "t0901", "campaign": "c1", "role": "tester", "units": [k4], "budget": {}})
    assert "history" not in build_task(led, "t0901")  # run đầu: không có lịch sử
    runs.start_run(led, "c1", "kiểm thêm")
    led.append("task.created", "d", {"id": "t0902", "campaign": "c1", "role": "tester", "units": [k4], "budget": {}})
    t = build_task(led, "t0902")
    assert t["run"] == "r02" and t["history"]["findings"][0]["id"] == "t1.a1.F001"
    assert t["history"]["tests"][0]["name"] == "t1/a"
    # Reviewer: finding mới cùng operation thấy finding cũ, không thấy chính nó
    led.append("finding.drafted", "ingest", {"id": "t9.a1.F001", "title": "mới", "units": [k4], "tests": ["t1/a"],
                                             "observed": "200"})
    led.append("finding.verified", "verifier", {"id": "t9.a1.F001", "reason": "ok"})
    led.append("task.created", "d", {"id": "t0903", "campaign": "c1", "role": "reviewer", "units": ["t9.a1.F001"],
                                     "budget": {}})
    r = reviewer.build_review_task(led, "t0903")
    assert [f["id"] for f in r["history"]["findings"]] == ["t1.a1.F001"]


def test_run_brief_hop_le_va_prompt_theo_co(tmp_path):
    areas = {"items": {"name": "items", "operations": [OP]}}
    raw = {"intent": "x", "scope": {"areas": ["items"]}, "focus": [{"text": "đào sâu", "reason": "F001"}, {"x": 1}],
           "reopen": [{"id": "u1", "reason": "lại"}, "khong-co"]}
    b, dropped = intake.validate_brief(raw, areas, known={"u1"})
    assert b["kind"] == "run" and b["reopen"] == [{"id": "u1", "reason": "lại"}] and len(b["focus"]) == 1
    assert "reopen khong-co" in dropped
    assert "kind" not in intake.validate_brief(raw, areas)[0]  # test brief thường giữ nguyên
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "src" / "qadept" / "roles" / "prompts"
    for f in ("analyst", "tester", "reviewer", "intake"):
        t = (root / f"{f}.md").read_text()
        assert "history" not in render(t, {"runs": False}) or f == "intake" and "`history`" not in render(t, {"runs": False})
        assert "`history`" in render(t, {"runs": True}) and "<!--" not in render(t, {"runs": True})


def test_tran_chi_phi_tinh_theo_run(tmp_path):
    from qadept.dispatch import DispatchConfig, Dispatcher
    from test_dispatcher import FakeBackend
    led = _ledger(tmp_path)
    _run1(led, tmp_path)
    led.append("task.created", "d", {"id": "t0950", "campaign": "c1", "role": "tester", "units": [], "budget": {}})
    led.append("session.started", "d", {"id": "s0950", "task": "t0950", "role": "tester"})
    led.append("session.ended", "d", {"id": "s0950", "cost_usd": 4.5})
    d = Dispatcher(led, FakeBackend({}), DispatchConfig(campaign="c1", workspace=tmp_path))
    assert d.spent_usd() == 4.5
    runs.start_run(led, "c1", "kiểm thêm")
    assert d.spent_usd() == 0  # run mới: trần tính lại từ đầu run
