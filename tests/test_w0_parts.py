"""F06 (runner), F09 (Verifier), F10 (Reporter): kiểm L0 (docs/features/F06, F09, F10)."""
import json
from pathlib import Path

from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.env.backend import SessionSpec
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.report import campaign_report
from qadept.sessions import runner
from qadept.verify.verifier import Verifier, kit_name

from test_dispatcher import SPEC, Clock, FakeBackend, Handle, conclude


# ---- F06
def sandbox(tmp_path, **kw):
    return runner.SandboxConfig(image="img:1", network="net-edge", base_url="http://target:8000",
                                input_dir=tmp_path / "in", kit_dir=tmp_path / "kit", repo_dir=tmp_path / "repo",
                                auth_args=["-e", "ANTHROPIC_AUTH_TOKEN"], auth_env={"ANTHROPIC_AUTH_TOKEN": "sk-bimat-123456"},
                                secrets=["sk-bimat-123456"], **kw)


def spec(tmp_path):
    return SessionSpec("s0001", "tester", tmp_path / "s" / "task", tmp_path / "s" / "out", {"usd": 2, "minutes": 20})


def test_lenh_docker_du_mount_va_khong_lo_bi_mat(tmp_path):
    name, args = runner.build_command(sandbox(tmp_path), spec(tmp_path))
    cmd = " ".join(args)
    assert name == "qa-s0001" and "--network net-edge" in cmd
    for target, mode in (("/work/task", "ro"), ("/work/out", "rw"), ("/work/input", "ro"), ("/work/repo", "ro"),
                         ("/kit", "ro")):
        assert any(a.endswith(f":{target}:{mode}") for a in args), target
    assert "sk-bimat" not in cmd and "-e ANTHROPIC_AUTH_TOKEN" in cmd
    assert "--max-budget-usd 2" in cmd and "timeout 1200 claude -p" in cmd
    assert "/fake" not in cmd
    _, fargs = runner.build_command(sandbox(tmp_path, mode="fake"), spec(tmp_path))
    assert "python3 /fake/fake_tester.py" in " ".join(fargs) and any(a.endswith(":/fake:ro") for a in fargs)


def test_doc_ket_qua_va_loc_bi_mat(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "agent-events.jsonl").write_text("\n".join([
        json.dumps({"type": "system", "session_id": "x"}),
        json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "token sk-bimat-123456"}]}}),
        json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 1.25, "num_turns": 17})]))
    assert runner.read_result(out / "agent-events.jsonl") == (1.25, 17, "success")
    assert runner.scrub(out, ["sk-bimat-123456"]) == 1
    assert "sk-bimat" not in (out / "agent-events.jsonl").read_text()


# ---- F09
class FakeTool:
    """Tool container giả: `kit test run <tên>` ghi kết quả theo kịch bản."""

    def __init__(self, out_dir, results, can_reset=True):
        self.out_dir, self.results, self.resets, self.can_reset = Path(out_dir), list(results), 0, can_reset
        self.runs = []

    def reset(self):
        if not self.can_reset:
            return None
        self.resets += 1
        return True

    def sh(self, cmd):
        name = cmd.split()[-1]
        sub = "scenarios" if cmd.startswith("kit scenario") else "tests"
        assert (self.out_dir / sub / f"{name}.json").exists()
        self.runs.append(name)
        with (self.out_dir / sub / "results.jsonl").open("a") as fh:
            fh.write(json.dumps({"name": name, "result": self.results.pop(0)}) + "\n")
        return 0, ""


def ledger_with_findings(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    u = led.query("SELECT id FROM units ORDER BY subject")
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": [x["id"] for x in u]})
    for i, n in enumerate(("a", "b")):
        led.append("test.added", "ingest", {"name": f"t1/{n}", "units": [u[i]["id"]],
                                           "spec": {"name": n, "request": "GET /api/items"}})
        led.append("finding.drafted", "ingest", {"id": f"t1.a1.F00{i + 1}", "title": n, "units": [u[i]["id"]],
                                                 "tests": [f"t1/{n}"]})
    led.append("finding.drafted", "ingest", {"id": "t1.a1.F003", "title": "không test", "units": [u[2]["id"]],
                                             "tests": ["t1/khong-co"]})
    return led


def test_verifier_xac_minh_va_tra_ve(tmp_path):
    led = ledger_with_findings(tmp_path)
    tool = FakeTool(tmp_path / "tool", ["FAIL", "FAIL", "FAIL", "PASS"])
    r = Verifier(led, tool, "c1").verify_drafts()
    assert r == {"verified": 1, "returned": 2}
    st = {f["id"]: f["status"] for f in led.query("SELECT id, status FROM findings")}
    assert st == {"t1.a1.F001": "verified", "t1.a1.F002": "returned", "t1.a1.F003": "returned"}
    assert tool.resets == 4 and tool.runs == [kit_name("t1/a")] * 2 + [kit_name("t1/b")] * 2
    assert led.one("SELECT last_result FROM tests WHERE name = 't1/b'")["last_result"] == "PASS"
    assert "không có test" in led.one("SELECT note FROM findings WHERE id = 't1.a1.F003'")["note"]


def test_verifier_khong_reset_van_chay_hai_lan(tmp_path):
    led = ledger_with_findings(tmp_path)
    tool = FakeTool(tmp_path / "tool", ["FAIL"] * 4, can_reset=False)
    assert Verifier(led, tool, "c1").verify_drafts()["verified"] == 2
    assert tool.resets == 0 and len(tool.runs) == 4


def _run_with_verifier(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)

    def with_finding(s):
        conclude(s, only={1, 2, 3, 4, 5, 6})
        task = json.loads((s.task_dir / "task.json").read_text())
        res = json.loads((s.out_dir / "task-result.json").read_text())
        name = f"t_{task['units'][0]['id']}"
        (s.out_dir / "tests" / f"{name}.json").write_text(json.dumps({"name": name, "request": "GET /api/items"}))
        (s.out_dir / "findings.jsonl").write_text(json.dumps({"id": "F001", "title": "lỗi", "test": name,
                                                              "expect_from": "rfc", "quote": "5xx là lỗi server"}) + "\n")
        res["units"].append({"id": task["units"][0]["id"], "status": "defect", "tests": [name], "findings": ["F001"]})
        (s.out_dir / "task-result.json").write_text(json.dumps(res))
        return Handle(done=False)

    be = FakeBackend([with_finding])
    tool = FakeTool(tmp_path / "tool", ["FAIL", "FAIL"])
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws"), clock=Clock(),
                   verifier=Verifier(led, tool, "c1"))
    d.step()                                     # giao task, session đang chạy
    assert tool.runs == []                       # không verify khi có session chạy
    be.handles[0].done = True
    assert d.run(sleep=lambda s: None, max_steps=5)
    assert led.one("SELECT status FROM findings")["status"] == "verified"
    assert len(tool.runs) == 2
    return led


def test_dispatcher_goi_verifier_khi_ranh(tmp_path):
    _run_with_verifier(tmp_path)


# ---- F10
def test_report_du_muc(tmp_path):
    led = _run_with_verifier(tmp_path)
    md = campaign_report(led, "c1")
    for h in ("## 1. Tóm tắt", "## 2. Work unit theo area và aspect", "## 3. Lỗi logic",
              "## 4. Lỗi 5xx (độ bền)", "## 5. Finding chưa xác minh", "## 6. Unit không kết luận", "## 7. Session"):
        assert h in md, h
    assert "Work unit: 7; passed 6, defect 1." in md
    assert "### t0001.a1.F001: lỗi" in md and "`GET /api/items`" in md
    assert "| s0001 | tester | t0001 |" in md


def test_nhan_ra_loi_api_tu_stream(tmp_path):
    f = tmp_path / "ev.jsonl"
    f.write_text(json.dumps({"type": "result", "subtype": "success", "is_error": True, "total_cost_usd": 0,
                             "result": "API Error: Request rejected (429) · rate_limit_error"}) + "\n")
    assert "429" in runner.api_error(f)
    f.write_text(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "DONE"}) + "\n")
    assert runner.api_error(f) is None


def test_verifier_chay_scenario(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    led.append("test.added", "ingest", {"name": "t1/sc", "kind": "scenario", "units": [],
                                       "spec": {"name": "sc", "steps": [{"request": "POST /api/items"}]}})
    led.append("finding.drafted", "ingest", {"id": "t1.a1.F001", "title": "x", "units": [], "tests": ["t1/sc"]})
    tool = FakeTool(tmp_path / "tool", ["FAIL", "FAIL"])
    assert Verifier(led, tool, "c1").verify_drafts() == {"verified": 1, "returned": 0}
    assert (tmp_path / "tool" / "scenarios" / f"{kit_name('t1/sc')}.json").exists()
