"""F05: hợp đồng task, `kit unit set`, `kit done --task`, ingest (docs/features/F05-task-contract.md)."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from qadept import contracts
from qadept.ledger import Ledger
from qadept.ledger.ingest import ingest_tester
from qadept.planning import plan_skeleton
from qadept.roles.tester import build_task, write_task_dir

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "src" / "agent_kit" / "bin" / "kit"
FIX = Path(__file__).parent / "fixtures"

SPEC = {"openapi": "3.0.0", "security": [{"b": []}], "paths": {
    "/api/organizers/tags": {"get": {"tags": ["Tags"]}, "post": {"tags": ["Tags"]}},
    "/api/organizers/tags/{id}": {"get": {"tags": ["Tags"]}, "put": {"tags": ["Tags"]}, "delete": {"tags": ["Tags"]}},
}}


def kit(work, *args):
    env = {**os.environ, "KIT_OUT": str(work / "out"), "KIT_TASK": str(work / "task"), "KIT_INPUT": str(work / "input"),
           "KIT_TRAFFIC": str(work / "traffic.jsonl")}
    r = subprocess.run([sys.executable, str(KIT), *args], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


@pytest.fixture
def setup(tmp_path):
    """Ledger có một task của area tags (attempt 1), thư mục session có task.json và output thật của t3."""
    led = Ledger(tmp_path / "ledger.db")
    plan_skeleton(led, "d", SPEC, ["tags"])
    units = [r["id"] for r in led.query("SELECT id FROM units ORDER BY subject")]
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    led.append("task.created", "dispatcher", {"id": "t1", "campaign": "c1", "role": "tester", "units": units})
    led.append("task.leased", "dispatcher", {"id": "t1", "lease_until": "x"}, attempt=1)
    work = tmp_path / "s1"
    task = build_task(led, "t1")
    write_task_dir(work / "task", task)
    (work / "input").mkdir()
    shutil.copytree(FIX / "t3" / "tests", work / "out" / "tests")
    shutil.copy(FIX / "t3" / "findings.jsonl", work / "out" / "findings.jsonl")
    by_subject = {r["subject"] + " " + r["aspect"]: r["id"] for r in led.query("SELECT * FROM units")}
    yield led, work, task, by_subject
    led.close()


def test_hang_so_khop_giua_kit_va_qadept():
    src = (ROOT / "src" / "agent_kit" / "lib" / "task.py").read_text()
    for name in ("STATUSES", "REASON_CODES"):
        block = re.search(rf"^{name} = \((.*?)\)\n", src, re.S | re.M).group(1)
        assert tuple(re.findall(r'"([a-z_]+)"', block)) == getattr(contracts, name)


def test_kit_unit_set_tu_choi_sai(setup):
    _, work, task, u = setup
    uid = u["POST /api/organizers/tags K3"]
    cases = [
        (["unit", "set", "khongco", "passed", "--test", "limited_cannot_create_tag"], "không thuộc task"),
        (["unit", "set", uid, "passed"], "cần ít nhất một --test"),
        (["unit", "set", uid, "defect", "--test", "limited_cannot_create_tag"], "cần ít nhất một --test và một --finding"),
        (["unit", "set", uid, "blocked"], "cần --reason"),
        (["unit", "set", uid, "blocked", "--reason", "vi_ly_do_khac"], "cần --reason"),
        (["unit", "set", uid, "passed", "--test", "khong_co_test"], "chưa có file"),
        (["unit", "set", uid, "defect", "--test", "limited_cannot_create_tag", "--finding", "F099"], "chưa có trong"),
    ]
    for args, msg in cases:
        rc, out = kit(work, *args)
        assert rc != 0 and msg in out, (args, out)
    assert not (work / "out" / "task-result.json").exists()


def conclude_all(work, u):
    """Kết luận như Tester sẽ làm với output của t3."""
    calls = [
        [u["POST /api/organizers/tags K3"], "defect", "--test", "limited_cannot_create_tag", "--finding", "F001"],
        [u["PUT /api/organizers/tags/{id} K3"], "defect", "--test", "tag_update_missing_404", "--finding", "F003"],
        [u["/api/organizers/tags K5"], "defect", "--test", "tag_dup_create_second", "--finding", "F002"],
        [u["GET /api/organizers/tags K3"], "passed", "--test", "tag_dup_create_no_5xx"],
        [u["GET /api/organizers/tags/{id} K3"], "inconclusive", "--reason", "ambiguous_expectation", "--note", "x"],
    ]
    for c in calls:
        rc, out = kit(work, "unit", "set", *c)
        assert rc == 0, out
    return calls


def test_kit_done_task_chan_roi_cho_qua(setup):
    _, work, _, u = setup
    rc, out = kit(work, "done", "--task")
    assert rc == 1 and "unit chưa kết luận" in out
    conclude_all(work, u)
    rc, out = kit(work, "done", "--task")
    assert "unit chưa kết luận: " + u["DELETE /api/organizers/tags/{id} K3"] in out   # còn một unit
    kit(work, "unit", "set", u["DELETE /api/organizers/tags/{id} K3"], "blocked", "--reason", "missing_data")
    rc, out = kit(work, "done", "--task")
    assert rc == 0 and out.startswith("XONG"), out


def test_ingest_nap_output_that_cua_t3(setup):
    led, work, task, u = setup
    conclude_all(work, u)
    r = ingest_tester(led, task, work / "out")
    assert r["ok"], r
    assert r["units"] == 5 and r["findings"] == 3
    st = {x["id"]: x["status"] for x in led.query("SELECT id, status FROM units")}
    assert st[u["POST /api/organizers/tags K3"]] == "defect"
    assert st[u["GET /api/organizers/tags/{id} K3"]] == "inconclusive"
    assert st[u["DELETE /api/organizers/tags/{id} K3"]] == "ready"         # chưa kết luận thì giữ nguyên
    f = led.one("SELECT * FROM findings WHERE id = 't1.a1.F001'")
    assert f["status"] == "draft" and json.loads(f["tests"]) == ["t1/limited_cannot_create_tag"]
    assert json.loads(f["detail"])["expect_from"] == "docs"
    t = led.one("SELECT * FROM tests WHERE name = 't1/limited_cannot_create_tag'")
    assert t["last_result"] == "FAIL" and json.loads(t["spec"])["request"].startswith("POST")


def test_ingest_file_sai_thi_khong_ghi_gi(setup):
    led, work, task, u = setup
    conclude_all(work, u)
    res = json.loads((work / "out" / "task-result.json").read_text())
    res["units"][0]["status"] = "maybe"
    (work / "out" / "task-result.json").write_text(json.dumps(res))
    n = len(led.query("SELECT seq FROM events"))
    r = ingest_tester(led, task, work / "out")
    assert not r["ok"] and any("không hợp lệ" in e for e in r["errors"])
    assert len(led.query("SELECT seq FROM events")) == n


def test_ingest_attempt_cu_khong_nap(setup):
    led, work, task, u = setup
    conclude_all(work, u)
    led.append("task.lease_expired", "dispatcher", {"id": "t1"}, attempt=1)
    led.append("task.leased", "dispatcher", {"id": "t1", "lease_until": "y"}, attempt=2)
    n = len(led.query("SELECT seq FROM events"))
    r = ingest_tester(led, task, work / "out")
    assert not r["ok"] and r.get("stale")
    assert len(led.query("SELECT seq FROM events")) == n


def test_build_task_mang_ghi_chu_attempt_truoc(setup):
    led, work, task, u = setup
    conclude_all(work, u)
    ingest_tester(led, task, work / "out")
    led.append("task.lease_expired", "dispatcher", {"id": "t1"}, attempt=1)
    led.append("task.leased", "dispatcher", {"id": "t1", "lease_until": "y"}, attempt=2)
    t2 = build_task(led, "t1")
    note = {x["id"]: x.get("notes") for x in t2["units"]}[u["GET /api/organizers/tags/{id} K3"]]
    assert t2["attempt"] == 2 and "ambiguous_expectation" in note


def test_test_cua_finding_dung_dau(setup):
    led, work, task, u = setup
    # unit K5 có hai test; test của finding (tag_dup_create_second) đứng sau theo thứ tự chữ cái
    kit(work, "unit", "set", u["/api/organizers/tags K5"], "defect", "--test", "cat_dup_create",
        "--test", "tag_dup_create_second", "--finding", "F002")
    for k in ("POST /api/organizers/tags K3", "PUT /api/organizers/tags/{id} K3", "GET /api/organizers/tags K3",
              "GET /api/organizers/tags/{id} K3", "DELETE /api/organizers/tags/{id} K3"):
        kit(work, "unit", "set", u[k], "blocked", "--reason", "missing_data")
    assert ingest_tester(led, task, work / "out")["ok"]
    f = led.one("SELECT tests FROM findings WHERE id = 't1.a1.F002'")
    assert json.loads(f["tests"])[0] == "t1/tag_dup_create_second"
