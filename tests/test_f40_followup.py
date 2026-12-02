"""F40: Follow-up analysis, Analyst vòng hai (docs/features/F40-analyst-followup.md)."""
import json

from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.roles import analyst as an
from qadept.roles import followup as fu
from qadept.sessions import runner

from test_dispatcher import Clock, FakeBackend, Handle, conclude
from test_f13_analyst import _ledger, _roots, _write_out
from test_w0_parts import sandbox, spec as session_spec

OP = "PATCH /api/items/{id}"


def _analyst_done(led, tmp_path, roots):
    """Vòng một: area map và một unit K4 không có expectation trên OP."""
    tid = an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tid, an.ASPECTS)
    out = tmp_path / "out1"
    _write_out(out, [], [{"subject": OP, "aspect": "K4", "expectation": None, "hypothesis": "vòng một",
                          "risk": "high"}], amap="# items map vòng một\n")
    assert an.ingest_analyst(led, task, out, roots, "d", tmp_path / "maps")["ok"]
    led.append("task.completed", "d", {"id": tid}, attempt=1)


def _conclude_all(led, status="passed", note="ok"):
    ids = [u["id"] for u in led.query("SELECT id FROM units WHERE status IN ('ready', 'in_progress')")]
    led.append("task.created", "d", {"id": "tx", "campaign": "c1", "role": "tester", "units": ids, "budget": {}})
    led.append("task.leased", "d", {"id": "tx", "lease_until": "x"}, attempt=1)
    for uid in ids:
        led.append("unit.status", "d", {"id": uid, "status": "in_progress"})
    for uid in ids:
        led.append("unit.concluded", "ingest", {"id": uid, "task": "tx", "status": status, "note": note,
                                                 "reason_code": "missing_data" if status == "inconclusive" else None},
                   campaign="c1", attempt=1)
    led.append("task.completed", "d", {"id": "tx"}, attempt=1)


def test_tao_task_khi_tester_xong_area_va_chi_mot_lan(tmp_path):
    led = _ledger(tmp_path)
    roots = _roots(tmp_path)
    _analyst_done(led, tmp_path, roots)
    assert fu.make_followup_tasks(led, "c1", {"usd": 1}) == []  # còn unit ready
    _conclude_all(led)
    # task Tester còn mở giữ area: chưa tạo
    led.append("task.created", "d", {"id": "t0100", "campaign": "c1", "role": "tester",
                                     "units": [led.one("SELECT id FROM units LIMIT 1")["id"]], "budget": {}})
    assert fu.make_followup_tasks(led, "c1", {"usd": 1}) == []
    led.append("task.leased", "d", {"id": "t0100", "lease_until": "x"}, attempt=1)
    led.append("task.completed", "d", {"id": "t0100"}, attempt=1)
    assert fu.make_followup_tasks(led, "c1", {"usd": 1}, scope=("other",)) == []  # ngoài phạm vi campaign
    tids = fu.make_followup_tasks(led, "c1", {"usd": 1})
    assert len(tids) == 1 and fu.make_followup_tasks(led, "c1", {"usd": 1}) == []
    # campaign khác chưa có unit nào được Tester kết luận: không tạo
    led.append("campaign.created", "system", {"id": "c2", "goal": "g2"})
    assert fu.make_followup_tasks(led, "c2", {"usd": 1}) == []


def test_task_co_unit_finding_va_area_map(tmp_path):
    led = _ledger(tmp_path)
    roots = _roots(tmp_path)
    _analyst_done(led, tmp_path, roots)
    k4 = led.one("SELECT id FROM units WHERE aspect = 'K4' AND origin = 'analyst'")["id"]
    _conclude_all(led, "inconclusive", note="không dựng được object của household khác")
    led.append("test.added", "ingest", {"name": "t1/a", "units": [k4], "spec": {
        "name": "a", "account": "alice", "steps": [{"request": "POST /api/items", "expect": ["status == 201"]},
                                                    {"account": "bob", "request": "PATCH /api/items/1",
                                                     "expect": ["status == 403"]}]}})
    led.append("finding.drafted", "ingest", {"id": "t1.a1.F001", "title": "bob sửa item của alice", "units": [k4],
                                             "tests": ["t1/a"], "observed": "200"})
    led.append("finding.verified", "verifier", {"id": "t1.a1.F001", "reason": "ok", "rerun_record": {
        "result": "FAIL", "steps": [{"step": 1, "status": 201, "ok": True, "path": "/api/items"},
                                    {"step": 2, "status": 200, "ok": False, "path": "/api/items/1"}]}})
    tid = fu.make_followup_tasks(led, "c1", {"usd": 1})[0]
    task = fu.build_followup_task(led, tid, ("K3", "K4", "K5", "K6", "K7"))
    assert task["role"] == fu.ROLE and task["max_units"] == fu.MAX_UNITS
    assert "vòng một" in task["_files"]["area-map.md"] and task["area"]["map"] == "/work/task/area-map.md"
    u = next(x for x in task["units"] if x["id"] == k4)
    assert u["hypothesis"] == "vòng một" and u["status"] == "inconclusive" and u["reason_code"] == "missing_data"
    assert "household khác" in u["note"]
    f = task["findings"][0]
    assert f["id"] == "t1.a1.F001" and f["failing_request"]["account"] == "bob" and f["failing_request"]["status"] == 200


def test_ingest_vong_hai_khong_trung_ma_khong_ghi_de_map(tmp_path):
    led = _ledger(tmp_path)
    roots = _roots(tmp_path)
    _analyst_done(led, tmp_path, roots)
    _conclude_all(led)
    tid = fu.make_followup_tasks(led, "c1", {"usd": 1})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = fu.build_followup_task(led, tid, ("K3", "K4", "K5", "K6", "K7"))
    out = tmp_path / "out2"
    out.mkdir()
    (out / "expectations.jsonl").write_text("")
    (out / "units.jsonl").write_text("\n".join(json.dumps(u) for u in [
        {"subject": OP, "aspect": "K4", "expectation": None, "hypothesis": "vòng hai: qua bulk", "risk": "high",
         "followup_of": "t1.a1.F001"},
        {"subject": OP, "aspect": "K4", "expectation": None, "hypothesis": "vòng hai: qua bulk", "risk": "high"},
        {"subject": "GET /api/other", "aspect": "K4", "expectation": None, "hypothesis": "ngoài area"}]) + "\n")
    (out / "followup.md").write_text("# ghi chú vòng hai\n")
    before = led.one("SELECT map_path FROM areas WHERE id = 'items'")["map_path"]
    r = an.ingest_analyst(led, task, out, roots, "d", tmp_path / "maps", followup=True)
    assert r["ok"] and r["units"] == 1 and r["dropped_units"] == 2, r
    rows = led.query("SELECT * FROM units WHERE aspect = 'K4' AND origin = 'analyst' AND subject = ?", (OP,))
    assert len(rows) == 2  # vòng một và vòng hai cùng operation, aspect, không expectation
    b = json.loads(next(x for x in rows if x["status"] == "ready")["basis"])
    assert b == {"hypothesis": "vòng hai: qua bulk", "round": 2, "followup_of": "t1.a1.F001"}
    assert led.one("SELECT map_path FROM areas WHERE id = 'items'")["map_path"] == before
    assert "vòng một" in (tmp_path / "maps" / "items.md").read_text()
    assert (tmp_path / "maps" / "items.followup.md").exists()
    ev = json.loads(led.one("SELECT payload FROM events WHERE kind = 'area.followed_up'")["payload"])
    assert ev["id"] == "items" and len(ev["units"]) == 1


def _flow(tmp_path, followup_on):
    led = _ledger(tmp_path)
    roots = _roots(tmp_path)

    def analyst(s):
        _write_out(s.out_dir, [], [{"subject": OP, "aspect": "K4", "expectation": None, "hypothesis": "h1",
                                    "risk": "high"}], amap="# items map\n")
        return Handle(cost=0.2)

    def any_role(s):
        task = json.loads((s.task_dir / "task.json").read_text())
        if s.role == fu.ROLE:
            assert task["units"] and (s.task_dir / "area-map.md").exists()
            (s.out_dir / "expectations.jsonl").write_text("")
            (s.out_dir / "units.jsonl").write_text(json.dumps(
                {"subject": OP, "aspect": "K4", "expectation": None, "hypothesis": "h2", "risk": "high",
                 "followup_of": "gap"}) + "\n")
            return Handle(cost=0.1)
        conclude(s)
        return Handle()

    be = FakeBackend([analyst, any_role])
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws", analyst=True,
                                           analyst_followup=followup_on, analyst_roots=roots, department="d",
                                           role_models={"analyst": "sonnet"}, model="haiku"), clock=Clock())
    assert d.run(sleep=lambda s: None, max_steps=40)
    return led, be


def test_dispatcher_vong_hai_roi_tester(tmp_path):
    led, be = _flow(tmp_path, True)
    roles = [c.role for c in be.calls]
    assert roles.count(fu.ROLE) == 1 and roles[0] == "analyst"
    i = roles.index(fu.ROLE)
    assert "tester" in roles[1:i] and roles[i + 1:] and set(roles[i + 1:]) == {"tester"}
    assert be.calls[i].model == "sonnet"  # model của Analyst khi không cấu hình riêng
    r2 = [u for u in led.query("SELECT status, basis FROM units") if json.loads(u["basis"] or "{}").get("round") == 2]
    assert len(r2) == 1 and r2[0]["status"] == "passed"
    assert led.one("SELECT status FROM campaigns WHERE id = 'c1'")["status"] == "done"


def test_dispatcher_tat_thi_khong_co_vong_hai(tmp_path):
    _, be = _flow(tmp_path, False)
    assert fu.ROLE not in [c.role for c in be.calls]


def test_fake_analyst_followup(tmp_path):
    s = session_spec(tmp_path)
    s.role = fu.ROLE
    _, args = runner.build_command(sandbox(tmp_path, mode="fake"), s)
    assert "python3 /fake/fake_analyst_followup.py" in " ".join(args)
    assert (runner.FAKE_DIR / "fake_analyst_followup.py").exists()
