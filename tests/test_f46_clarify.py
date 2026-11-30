"""F46: clarification, Tester hỏi, Analyst trả lời có nguồn, phần còn lại lên người
(docs/features/F46-clarification.md)."""
import json

from qadept import contracts
from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.human import open_decisions, raise_decisions
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.report import campaign_report
from qadept.roles import clarify as cl
from qadept.roles.tester import build_task

from test_contracts import kit
from test_dispatcher import Clock, FakeBackend, Handle

SPEC = {"openapi": "3.0.0", "security": [{"b": []}], "paths": {
    "/api/items": {"get": {"tags": ["Items"]}, "post": {"tags": ["Items"]}},
    "/api/items/{id}": {"delete": {"tags": ["Items"]}},
    "/api/hooks": {"post": {"tags": ["Items"]}},
    "/api/hooks/{id}": {"delete": {"tags": ["Items"]}},
    "/api/tags/{id}": {"delete": {"tags": ["Items"]}},
}}
REST = "GET /api/items"  # unit Tester chưa làm: area chưa xong
TEST_QUOTE = "assert r.status_code == 403  # member cannot delete a hook"


def _roots(tmp_path):
    (tmp_path / "in").mkdir(exist_ok=True)
    (tmp_path / "in" / "service.md").write_text("# Roles\n\nMembers may read items; only admins may delete items.\n")
    (tmp_path / "repo" / "tests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "repo" / "tests" / "test_hooks.py").write_text(f"def test_member_delete_hook():\n    {TEST_QUOTE}\n")
    (tmp_path / "repo" / "app").mkdir(exist_ok=True)
    (tmp_path / "repo" / "app" / "handlers.py").write_text("def delete_item(user):\n    if not user.admin: raise Forbidden\n")
    return {"input": str(tmp_path / "in"), "repo": str(tmp_path / "repo")}


def _ledger(tmp_path, conclude_k3=True):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    if conclude_k3:
        _ambiguous(led, [u["id"] for u in led.query("SELECT id FROM units WHERE subject != ? ORDER BY subject",
                                                     (REST,))])
    return led


def _ambiguous(led, ids, tid="t0001", ask=True):
    led.append("task.created", "d", {"id": tid, "campaign": "c1", "role": "tester", "units": ids, "budget": {}})
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    for uid in ids:
        subj = led.one("SELECT subject FROM units WHERE id = ?", (uid,))["subject"]
        p = {"id": uid, "task": tid, "status": "inconclusive", "reason_code": "ambiguous_expectation",
             "note": f"không rõ role nào được gọi {subj}"}
        if ask:
            p["question"] = {"ask": f"member có được gọi {subj} không?", "searched": ["input/service.md"]}
        led.append("unit.concluded", "ingest", p, campaign="c1", attempt=1)
    led.append("task.completed", "d", {"id": tid}, attempt=1)


def _units(led, cid):
    return [r["unit"] for r in led.query("SELECT unit FROM clarification_units WHERE clarification = ?", (cid,))]


def _answer(led, tmp_path, rows, batch_min=1):
    tid = cl.make_clarify_tasks(led, "c1", {"usd": 1}, batch_min=batch_min)[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = cl.build_clarify_task(led, tid)
    out = tmp_path / f"out-{tid}"
    out.mkdir()
    (out / "answers.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return task, cl.ingest_clarify(led, task, out, _roots(tmp_path))


def test_kit_ask_va_hop_dong(tmp_path):
    work = tmp_path / "w"
    (work / "task").mkdir(parents=True)
    (work / "task" / "task.json").write_text(json.dumps(
        {"task_id": "t1", "attempt": 1, "units": [{"id": "u1", "aspect": "K3", "subject": "DELETE /api/x/{id}"}]}))
    rc, out = kit(work, "unit", "set", "u1", "inconclusive", "--reason", "missing_data", "--ask", "ai được xóa?")
    assert rc != 0 and "--ask chỉ dùng" in out
    rc, out = kit(work, "unit", "set", "u1", "inconclusive", "--reason", "ambiguous_expectation", "--note", "n",
                  "--ask", "member có được xóa x của team không?", "--searched", "input/service.md",
                  "--searched", "repo/README.md")
    assert rc == 0, out
    res = json.loads((work / "out" / "task-result.json").read_text())
    assert res["units"][0]["question"] == {"ask": "member có được xóa x của team không?",
                                           "searched": ["input/service.md", "repo/README.md"]}
    task = json.loads((work / "task" / "task.json").read_text())
    bad = {"task_id": "t1", "attempt": 1, "units": [{"id": "u1", "status": "inconclusive", "reason_code": "env_error",
                                                     "question": {"ask": "q"}}]}
    assert any("question chỉ dùng" in e for e in contracts.validate_task_result(bad, task, work / "out", set()))
    bad["units"][0].update(reason_code="ambiguous_expectation", question={"ask": " "})
    assert any("phải có `ask`" in e for e in contracts.validate_task_result(bad, task, work / "out", set()))


def test_gom_theo_resource_va_f23_bo_qua_cau_dang_mo(tmp_path):
    led = _ledger(tmp_path)
    new = cl.raise_clarifications(led, "c1")
    assert new == ["CL001", "CL002", "CL003"]  # /api/hooks, /api/items, /api/tags; cùng area, cùng K3
    c = led.one("SELECT * FROM clarifications WHERE id = 'CL002'")
    assert c["resource"] == "/api/items" and c["status"] == "open" and len(_units(led, "CL002")) == 2
    assert "member có được gọi DELETE /api/items/{id} không?" in c["question"]
    assert cl.raise_clarifications(led, "c1") == []  # không hỏi lại
    assert raise_decisions(led, "c1") == []  # F23 không gom unit đang chờ Analyst


def test_tao_task_khi_tester_xong_area_hoac_du_batch_min(tmp_path):
    led = _ledger(tmp_path)  # unit REST còn ready: area chưa xong
    cl.raise_clarifications(led, "c1")
    assert cl.make_clarify_tasks(led, "c1", {"usd": 1}) == []  # 3 câu < batch_min 6
    tids = cl.make_clarify_tasks(led, "c1", {"usd": 1}, batch_min=3)
    assert len(tids) == 1 and cl.make_clarify_tasks(led, "c1", {"usd": 1}, batch_min=1) == []
    t = led.one("SELECT * FROM tasks WHERE id = ?", (tids[0],))
    assert t["role"] == cl.ROLE and json.loads(t["units"]) == ["CL001", "CL002", "CL003"]
    # area xong (REST cũng có kết luận): tạo task dù chưa đủ batch_min
    led2 = _ledger(tmp_path / "b")
    k5 = led2.one("SELECT id FROM units WHERE subject = ?", (REST,))["id"]
    led2.append("task.created", "d", {"id": "t0002", "campaign": "c1", "role": "tester", "units": [k5], "budget": {}})
    led2.append("task.leased", "d", {"id": "t0002", "lease_until": "x"}, attempt=1)
    led2.append("unit.concluded", "ingest", {"id": k5, "task": "t0002", "status": "blocked",
                                             "reason_code": "missing_data"}, campaign="c1", attempt=1)
    led2.append("task.completed", "d", {"id": "t0002"}, attempt=1)
    cl.raise_clarifications(led2, "c1")
    assert len(cl.make_clarify_tasks(led2, "c1", {"usd": 1})) == 1


def test_nguon_khong_nhan_code_ung_dung():
    assert cl.source_problem("repo/tests/test_hooks.py:2", "tests") is None
    assert cl.source_problem("repo/web/src/hooks.spec.ts:9", "tests") is None
    assert cl.source_problem("repo/docs/permissions.md:4", "docs") is None
    assert cl.source_problem("input/service.md:3", "docs") is None
    assert "code ứng dụng" in cl.source_problem("repo/app/handlers.py:2", "tests")
    assert "code ứng dụng" in cl.source_problem("repo/app/handlers.py:2", "docs")
    assert "standard" in cl.source_problem("input/service.md:3", "standard")
    assert cl.source_problem("handlers.py", "docs").startswith("source phải")


def test_ingest_ba_ket_qua(tmp_path):
    led = _ledger(tmp_path)
    cl.raise_clarifications(led, "c1")
    task, r = _answer(led, tmp_path, [
        {"id": "CL001", "status": "answered", "rule": "Member không được xóa hook.", "quote": TEST_QUOTE,
         "source": "repo/tests/test_hooks.py:2", "kind": "tests"},
        {"id": "CL002", "status": "answered", "rule": "Chỉ admin được xóa item.", "quote": "if not user.admin",
         "source": "repo/app/handlers.py:2", "kind": "tests"},  # code ứng dụng: hạ thành unanswered
        {"id": "CL003", "status": "lead", "rule": "Thử member xóa tag: delete item có kiểm admin.",
         "lead": {"source": "repo/app/handlers.py:2", "note": "delete_item kiểm admin"}}])
    assert task["clarifications"][0]["units"][0]["ask"].startswith("member có được gọi")
    assert r["ok"] and r["answered"] == 1 and r["lead"] == 1 and r["escalated"] == 1, r
    assert r["downgraded"][0]["id"] == "CL002" and "code ứng dụng" in r["downgraded"][0]["reason"]
    st = {c["id"]: c["status"] for c in led.query("SELECT id, status FROM clarifications")}
    assert st == {"CL001": "answered", "CL002": "escalated", "CL003": "lead"}
    for cid in ("CL001", "CL003"):
        assert all(led.one("SELECT status FROM units WHERE id = ?", (u,))["status"] == "ready" for u in _units(led, cid))
    ex = led.one("SELECT * FROM expectations WHERE kind = 'tests'")
    assert ex["quote"] == TEST_QUOTE and ex["source_path"] == "repo/tests/test_hooks.py"
    # unit của CL002 lên người với câu hỏi gốc của Tester
    d = open_decisions(led)[0]
    assert sorted(d["units"]) == sorted(_units(led, "CL002")) and "member có được gọi" in d["question"]
    assert led.one("SELECT decision FROM clarifications WHERE id = 'CL002'")["decision"] == d["id"]
    # task Tester nhận câu trả lời
    led.append("task.created", "d", {"id": "t0100", "campaign": "c1", "role": "tester",
                                     "units": _units(led, "CL001") + _units(led, "CL003"), "budget": {}})
    items = build_task(led, "t0100")["units"]
    a = items[0]["clarification"][0]
    assert a["status"] == "answered" and a["kind"] == "tests" and a["source"] == "repo/tests/test_hooks.py:2"
    lead = items[-1]["clarification"][0]
    assert lead["status"] == "lead" and lead["lead"]["source"] == "repo/app/handlers.py:2" and "quote" not in lead


def test_unanswered_viet_lai_cau_hoi_va_cau_trich_sai(tmp_path):
    led = _ledger(tmp_path)
    cl.raise_clarifications(led, "c1")
    _, r = _answer(led, tmp_path, [
        {"id": "CL001", "status": "unanswered", "question": "Member có được xóa hook không, hay chỉ admin?",
         "searched": ["input/service.md", "repo/tests/"]},
        {"id": "CL002", "status": "answered", "rule": "Chỉ admin được xóa item.",
         "quote": "Only owners may delete items whatever their role.", "source": "input/service.md:3",
         "kind": "docs"}])  # CL003 không có dòng trả lời
    assert r["ok"] and r["escalated"] == 3 and r["answered"] == 0, r
    assert r["downgraded"] == [{"id": "CL002", "status": "answered", "reason": "không có nguyên văn trong file dẫn"}]
    qs = {d["question"].split("\n")[0]: d for d in open_decisions(led)}
    q = next(v for k, v in qs.items() if k.startswith("Member có được xóa hook"))
    assert "Analyst đã tìm: input/service.md, repo/tests/" in q["question"]
    assert len(open_decisions(led)) == 3
    reasons = {c["id"]: json.loads(c["answer"])["reason"] for c in led.query("SELECT id, answer FROM clarifications")}
    assert reasons["CL003"] == "không có dòng trả lời"


def test_moi_unit_hoi_mot_lan_moi_run(tmp_path):
    led = _ledger(tmp_path)
    cl.raise_clarifications(led, "c1")
    _answer(led, tmp_path, [{"id": c, "status": "answered", "rule": "x", "quote": TEST_QUOTE,
                             "source": "repo/tests/test_hooks.py:2", "kind": "tests"} for c in ("CL001", "CL002", "CL003")])
    units = [u["id"] for u in led.query("SELECT id FROM units WHERE status = 'ready' AND subject != ?", (REST,))]
    assert len(units) == 5
    _ambiguous(led, units, tid="t0200")  # Tester vẫn thấy mơ hồ sau câu trả lời
    assert cl.raise_clarifications(led, "c1") == []
    assert raise_decisions(led, "c1")  # lên người qua F23


def test_close_open_report_va_rebuild(tmp_path):
    led = _ledger(tmp_path)
    cl.raise_clarifications(led, "c1")
    _answer(led, tmp_path, [{"id": "CL001", "status": "answered", "rule": "Member không được xóa hook.",
                             "quote": TEST_QUOTE, "source": "repo/tests/test_hooks.py:2", "kind": "tests"},
                            {"id": "CL002", "status": "unanswered", "question": "Ai được xóa item?"},
                            {"id": "CL003", "status": "unanswered", "question": "Ai được xóa tag?"}], batch_min=1)
    _ambiguous(led, [led.one("SELECT id FROM units WHERE subject = ?", (REST,))["id"]], tid="t0300")
    assert cl.raise_clarifications(led, "c1") == ["CL004"]
    assert cl.close_open(led, "c1") == ["CL004"]
    assert led.one("SELECT status FROM clarifications WHERE id = 'CL004'")["status"] == "escalated"
    assert raise_decisions(led, "c1")  # unit của CL004 về F23
    rep = campaign_report(led, "c1")
    assert "## 9. Hỏi đáp nội bộ" in rep and "Tester hỏi 4 câu" in rep and "Analyst trả lời có nguồn 1" in rep
    assert "repo/tests/test_hooks.py:2" in rep
    before = led.dump_state()
    led.rebuild()
    assert led.dump_state() == before


def test_report_khong_doi_khi_khong_co_clarification(tmp_path):
    led = _ledger(tmp_path, conclude_k3=False)
    assert "Hỏi đáp nội bộ" not in campaign_report(led, "c1")


def test_dispatcher_tron_luong(tmp_path):
    led = _ledger(tmp_path, conclude_k3=False)
    roots = _roots(tmp_path)

    def session(s):
        task = json.loads((s.task_dir / "task.json").read_text())
        if s.role == cl.ROLE:
            rows = [{"id": c["id"], "status": "answered", "rule": "Member không được xóa.", "quote": TEST_QUOTE,
                     "source": "repo/tests/test_hooks.py:2", "kind": "tests"} for c in task["clarifications"]]
            (s.out_dir / "answers.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            return Handle(cost=0.1)
        (s.out_dir / "tests").mkdir(parents=True, exist_ok=True)
        units = []
        for u in task["units"]:
            if u["aspect"] == "K3" and not u.get("clarification"):
                units.append({"id": u["id"], "status": "inconclusive", "reason_code": "ambiguous_expectation",
                              "note": "không rõ", "question": {"ask": f"ai được gọi {u['subject']}?", "searched": []}})
                continue
            name = f"t_{u['id']}"
            (s.out_dir / "tests" / f"{name}.json").write_text(json.dumps({"name": name, "request": "GET /api/items"}))
            units.append({"id": u["id"], "status": "passed", "tests": [name], "findings": []})
        (s.out_dir / "task-result.json").write_text(json.dumps({"task_id": task["task_id"], "attempt": task["attempt"],
                                                                "units": units}))
        return Handle()

    be = FakeBackend([session])
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws", clarify=True, analyst_roots=roots,
                                           role_models={"analyst": "sonnet"}, model="haiku"), clock=Clock())
    assert d.run(sleep=lambda s: None, max_steps=50)
    roles = [c.role for c in be.calls]
    assert roles.count(cl.ROLE) == 1 and roles.index(cl.ROLE) < len(roles) - 1  # Tester chạy lại sau câu trả lời
    assert be.calls[roles.index(cl.ROLE)].model == "sonnet"
    assert {u["status"] for u in led.query("SELECT status FROM units")} == {"passed"}
    assert led.one("SELECT COUNT(*) AS n FROM clarifications WHERE status = 'answered'")["n"] == 3
    assert led.one("SELECT status FROM campaigns WHERE id = 'c1'")["status"] == "done"
