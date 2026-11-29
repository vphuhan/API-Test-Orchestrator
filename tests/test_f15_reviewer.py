"""F15: Reviewer theo lô (docs/features/F15-reviewer.md)."""
import json

from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.roles import reviewer as rv
from qadept.sessions import runner
from qadept.verify.verifier import Verifier

from test_dispatcher import SPEC, Clock, FakeBackend, Handle, conclude
from test_w0_parts import FakeTool, sandbox, spec as session_spec


def _verified_ledger(tmp_path, n=2):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    u = [x["id"] for x in led.query("SELECT id FROM units ORDER BY subject")]
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": u})
    for i in range(n):
        led.append("test.added", "ingest", {"name": f"t1/x{i}", "units": [u[i]], "kind": "scenario",
                                           "spec": {"name": f"x{i}", "steps": [{"request": "POST /api/items"}]}})
        led.append("finding.drafted", "ingest", {
            "id": f"F{i}", "title": f"lỗi {i}", "units": [u[i]], "tests": [f"t1/x{i}"], "observed": "returned 200",
            "detail": {"expect_from": "docs", "quote": "Members cannot edit items.", "expected": "403",
                       "code": "app/items.py:3", "note": "GHI CHU RIENG CUA TESTER"}})
        led.append("finding.verified", "verifier", {
            "id": f"F{i}", "test": f"t1/x{i}", "rerun_record": {"result": "FAIL", "steps": [{"status": 200}]},
            "checks": {"quote": {"result": "found", "file": str(tmp_path / "in" / "service.md")},
                       "rerun": {"result": "ok"}, "status": {"result": "ok"}}})
    return led


def test_build_review_task_du_bang_chung(tmp_path):
    led = _verified_ledger(tmp_path)
    assert [f["id"] for f in rv.pending(led, "c1")] == ["F0", "F1"]
    tids = rv.make_review_tasks(led, "c1", {"usd": 1, "minutes": 10}, batch=10)
    assert len(tids) == 1 and rv.pending(led, "c1") == []
    t = rv.build_review_task(led, tids[0], mounts=[(str(tmp_path / "in"), "/work/input")])
    f = t["findings"][0]
    for k in ("title", "expected", "observed", "expect_from", "quote", "code", "quote_file", "test", "rerun", "checks"):
        assert f.get(k) is not None, k
    assert f["quote_file"] == "/work/input/service.md"
    assert f["test"]["kind"] == "scenario" and f["rerun"]["steps"][0]["status"] == 200
    assert "GHI CHU RIENG" not in json.dumps(t, ensure_ascii=False)
    assert t["outputs"] == ["review.json"]


def _review_out(tmp_path, rows):
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    (out / "review.json").write_text(json.dumps(rows))
    return out


def _task(led, tmp_path):
    tid = rv.make_review_tasks(led, "c1", {"usd": 1, "minutes": 10})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    return rv.build_review_task(led, tid)


def test_ingest_reviewer_tu_choi_sai(tmp_path):
    led = _verified_ledger(tmp_path)
    task = _task(led, tmp_path)
    good = {"verdict": "accept", "classification": "api_bug", "confidence": "high", "merge_with": [], "reason": "ok"}
    cases = [
        ([{"id": "F0", **good}], "F1: chưa có phán quyết"),
        ([{"id": "F0", **good, "verdict": "maybe"}, {"id": "F1", **good}], "verdict phải thuộc"),
        ([{"id": "F0", **good, "merge_with": ["F9"]}, {"id": "F1", **good}], "merge_with F9"),
        ([{"id": "F0", **good, "classification": "bug"}, {"id": "F1", **good}], "classification phải thuộc"),
        ([{"id": "F0", **good}, {"id": "F1", **good}, {"id": "F7", **good}], "F7: không thuộc lô"),
    ]
    for rows, msg in cases:
        r = rv.ingest_reviewer(led, task, _review_out(tmp_path, rows))
        assert not r["ok"] and any(msg in e for e in r["errors"]), (msg, r)
    assert {f["status"] for f in led.query("SELECT status FROM findings")} == {"verified"}


def test_ingest_reviewer_ghi_va_ap_tran(tmp_path):
    led = _verified_ledger(tmp_path)
    task = _task(led, tmp_path)
    task["findings"][1]["checks"]["quote"] = {"result": "unchecked"}
    task["findings"][1]["expect_from"] = "common-sense"
    rows = [{"id": "F0", "verdict": "accept", "classification": "api_bug", "confidence": "high", "merge_with": ["F1"],
             "reason": "nguồn nói đúng"},
            {"id": "F1", "verdict": "accept", "classification": "api_bug", "confidence": "high", "merge_with": [],
             "reason": "lẽ thường"}]
    r = rv.ingest_reviewer(led, task, _review_out(tmp_path, rows))
    assert r["ok"] and r["verdicts"]["accept"] == 2
    st = {f["id"]: f for f in led.query("SELECT * FROM findings")}
    assert st["F0"]["status"] == "accepted" and st["F0"]["confidence"] == "high"
    assert st["F1"]["confidence"] == "medium"  # trần: common-sense không lên high
    assert st["F0"]["classification"] == "api_bug"


def test_tran_do_tin():
    ok = {"rerun": {"result": "ok"}, "status": {"result": "ok"}}
    assert rv.ceiling({**ok, "quote": {"result": "found"}}, "docs") == "high"
    assert rv.ceiling({**ok, "quote": {"result": "unchecked"}}, "rfc") == "high"
    assert rv.ceiling({**ok, "quote": {"result": "unchecked"}}, "common-sense") == "medium"
    assert rv.ceiling({**ok, "status": {"result": "mismatch"}}, "docs") == "low"


def test_prompt_theo_role_va_fake_reviewer(tmp_path):
    sb = sandbox(tmp_path, mode="fake")
    s = session_spec(tmp_path)
    s.role = "reviewer"
    _, args = runner.build_command(sb, s)
    assert "python3 /fake/fake_reviewer.py" in " ".join(args)
    assert (runner.FAKE_DIR / "fake_reviewer.py").exists()


def test_dispatcher_giao_reviewer_sau_tester(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)

    def tester(s):
        conclude(s, only={1, 2, 3, 4, 5, 6})
        task = json.loads((s.task_dir / "task.json").read_text())
        res = json.loads((s.out_dir / "task-result.json").read_text())
        name = f"t_{task['units'][0]['id']}"
        (s.out_dir / "tests" / f"{name}.json").write_text(json.dumps({"name": name, "request": "GET /api/items"}))
        (s.out_dir / "findings.jsonl").write_text(json.dumps({"id": "F001", "title": "lỗi", "test": name,
                                                              "expect_from": "rfc", "quote": "5xx là lỗi server"}) + "\n")
        res["units"].append({"id": task["units"][0]["id"], "status": "defect", "tests": [name], "findings": ["F001"]})
        (s.out_dir / "task-result.json").write_text(json.dumps(res))
        return Handle()

    def review(s):
        task = json.loads((s.task_dir / "task.json").read_text())
        assert s.role == "reviewer" and [f["id"] for f in task["findings"]] == ["t0001.a1.F001"]
        (s.out_dir / "review.json").write_text(json.dumps([
            {"id": "t0001.a1.F001", "verdict": "accept", "classification": "api_bug", "confidence": "high",
             "merge_with": [], "reason": "ok"}]))
        return Handle(cost=0.1)

    be = FakeBackend([tester, review])
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws", review=True), clock=Clock(),
                   verifier=Verifier(led, FakeTool(tmp_path / "tool", ["FAIL", "FAIL"]), "c1"))
    assert d.run(sleep=lambda s: None, max_steps=10)
    assert [c.role for c in be.calls] == ["tester", "reviewer"]
    f = led.one("SELECT status, confidence FROM findings")
    assert f["status"] == "accepted" and f["confidence"] == "high"
    assert led.one("SELECT status FROM campaigns")["status"] == "done"


def test_ra_mau_passed(tmp_path):
    led = _verified_ledger(tmp_path, n=1)
    us = [x["id"] for x in led.query("SELECT id FROM units ORDER BY subject")]
    for uid in us[1:]:
        led.append("test.added", "ingest", {"name": f"t1/p{uid}", "units": [uid], "spec": {"name": "p", "request": "GET /a"}})
        led.append("unit.concluded", "ingest", {"id": uid, "task": "t1", "status": "passed", "tests": [f"t1/p{uid}"]},
                   attempt=0)
    passed = [u["id"] for u in led.query("SELECT id FROM units WHERE status = 'passed'")]
    assert len(passed) == len(us) - 1
    samp = rv.pending_passed(led, "c1", 0.3)
    assert sum(len(v) for v in samp.values()) == -(-len(passed) * 3 // 10)
    assert rv.pending_passed(led, "c1", 0.3) == samp  # ổn định
    tid = rv.make_review_tasks(led, "c1", {"usd": 1}, sample=0.3)[0]
    assert rv.pending_passed(led, "c1", 0.3) == {}
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = rv.build_review_task(led, tid)
    assert [f["id"] for f in task["findings"]] == ["F0"] and task["passed_sample"][0]["tests"][0]["spec"]
    sampled = [p["unit"] for p in task["passed_sample"]]
    rows = [{"id": "F0", "verdict": "accept", "classification": "api_bug", "confidence": "high", "merge_with": [],
             "reason": "ok"}] + [{"unit": u, "verdict": "weak" if i == 0 else "ok", "reason": "r"}
                                 for i, u in enumerate(sampled)]
    r = rv.ingest_reviewer(led, task, _review_out(tmp_path, rows[:-1] if len(sampled) > 1 else rows[:1]))
    assert not r["ok"] and any("chưa có phán quyết" in e for e in r["errors"])
    r = rv.ingest_reviewer(led, task, _review_out(tmp_path, rows))
    assert r["ok"] and r["weak_passed"] == 1
    assert led.one("SELECT status FROM units WHERE id = ?", (sampled[0],))["status"] == "ready"


def test_finding_bi_tra_ve_quay_lai_tester_mot_lan(tmp_path):
    from qadept.dispatch import rework
    from qadept.roles.tester import build_task
    led = _verified_ledger(tmp_path, n=2)
    u0 = json.loads(led.one("SELECT units FROM findings WHERE id = 'F0'")["units"])[0]
    led.append("unit.concluded", "ingest", {"id": u0, "task": "t1", "status": "defect", "findings": ["F0"]}, attempt=0)
    led.append("finding.reviewed", "ingest", {"id": "F0", "verdict": "return", "classification": "api_bug",
                                              "confidence": "low", "reason": "lỗi bị lỗi khác che; cần cô lập"})
    assert rework.reopen_returned(led, "c1") == 1
    assert led.one("SELECT status FROM units WHERE id = ?", (u0,))["status"] == "ready"
    assert rework.reopen_returned(led, "c1") == 0  # không mở lại khi đang ready
    led.append("unit.concluded", "ingest", {"id": u0, "task": "t1", "status": "defect", "findings": ["F0"]}, attempt=0)
    assert rework.reopen_returned(led, "c1") == 0  # mỗi unit chỉ một lần
    led.append("task.created", "d", {"id": "t2", "campaign": "c1", "role": "tester", "units": [u0]})
    notes = build_task(led, "t2")["units"][0]["notes"]
    assert "Reviewer returned finding F0" in notes and "cô lập" in notes
