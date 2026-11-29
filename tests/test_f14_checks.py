"""F14: task gate nhận scenario, Verifier kiểm status, câu trích, vị trí code (docs/features/F14-verifier-checks.md)."""
import json
from pathlib import Path

from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.verify import checks as ck
from qadept.verify.verifier import Verifier

from test_contracts import kit, setup  # noqa: F401  (fixture)
from test_dispatcher import SPEC


# ---- 2.1 task gate
def test_kit_done_nhan_scenario_lam_test_tai_hien(setup):  # noqa: F811
    _, work, _, _ = setup
    out = work / "out"
    (out / "scenarios").mkdir(exist_ok=True)
    (out / "scenarios" / "dung-tien-de.json").write_text(json.dumps(
        {"name": "dung-tien-de", "steps": [{"request": "POST /api/items", "save": {"i": "body.id"}},
                                           {"request": "PUT /api/items/{{i}}", "expect": ["status == 403"]}]}))
    with (out / "scenarios" / "results.jsonl").open("a") as fh:
        fh.write(json.dumps({"name": "dung-tien-de", "result": "FAIL"}) + "\n")
    rows = [json.loads(x) for x in (out / "findings.jsonl").read_text().splitlines() if x.strip()]
    fids = list(dict.fromkeys(r["id"] for r in rows))
    with (out / "findings.jsonl").open("a") as fh:
        fh.write(json.dumps({"id": fids[0], "test": "scenario:dung-tien-de", "verified": True}) + "\n")
        fh.write(json.dumps({"id": fids[1], "test": "dung-tien-de", "verified": True}) + "\n")
        fh.write(json.dumps({"id": fids[2], "test": "khong-co-file", "verified": True}) + "\n")
    _, msg = kit(work, "done", "--task")
    assert f"{fids[0]}: chưa có test tái hiện" not in msg, msg
    assert f"{fids[1]}: chưa có test tái hiện" not in msg, msg
    assert f"{fids[2]}: chưa có test tái hiện" in msg, msg


# ---- 2.2 phép kiểm thuần
def test_failure_status_va_observed():
    sc = {"result": "FAIL", "steps": [{"status": 201, "ok": True}, {"status": 200, "ok": False}]}
    assert ck.failure_status(sc) == 200
    assert ck.failure_status({"result": "FAIL", "response": {"status": 500}}) == 500
    assert ck.failure_status(None) is None
    assert ck.observed_statuses("PUT as limited returned 200 (scenario t0001-k3-put, step 7, id 4f9a-3050)") == {200}
    assert ck.observed_statuses("POST returned 500 instead of 409") == {500, 409}
    assert ck.check_status("returned 200", [200, 200])["result"] == "ok"
    assert ck.check_status("returned 200", [500, 500])["result"] == "mismatch"
    assert ck.check_status("renamed the tag", [500, 500])["result"] == "unchecked"


def test_quote_index(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "service.md").write_text("# Roles\n\nHousehold **managers** can organize\n  shared data.\n"
                                                "The basic member has none of these permissions.\n")
    (tmp_path / "repo" / "tests").mkdir(parents=True)
    (tmp_path / "repo" / "tests" / "test_x.py").write_text("assert response.status_code == 403  # members cannot edit\n")
    idx = ck.QuoteIndex(tmp_path / "in", None, tmp_path / "repo")
    assert idx.find("Household managers can organize shared data.", "docs")["result"] == "found"
    assert idx.find("Household “managers” can organize ... has none of these permissions", "docs")["result"] \
        == "found"
    assert idx.find("Only admins may ever delete shared data.", "docs")["result"] == "not_found"
    assert idx.find("response.status_code == 403", "tests")["result"] == "found"
    assert idx.find("The 404 (Not Found) status code indicates", "rfc")["result"] == "unchecked"
    assert idx.find("bad input returns 4xx not 5xx", "common-sense")["result"] == "unchecked"


def test_code_ref(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "r.py").write_text("a\nb\nc\n")
    assert ck.code_ref(tmp_path, "app/r.py:2")["result"] == "ok"
    assert ck.code_ref(tmp_path, "app/r.py:2-3")["result"] == "ok"
    assert ck.code_ref(tmp_path, "app/r.py:9")["result"] == "missing"
    assert ck.code_ref(tmp_path, "app/khong.py:1")["result"] == "missing"
    assert ck.code_ref(tmp_path, "../ngoai.py:1")["result"] == "missing"
    assert ck.code_ref(tmp_path, None)["result"] == "none"


# ---- 2.2 Verifier với tool giả có status
class StatusTool:
    """Tool giả: mỗi lần chạy ghi một dòng kết quả có status của bước FAIL."""

    def __init__(self, out_dir, results):
        self.out_dir, self.results, self.runs = Path(out_dir), list(results), []

    def reset(self):
        return True

    def sh(self, cmd):
        name = cmd.split()[-1]
        sub = "scenarios" if cmd.startswith("kit scenario") else "tests"
        res, status = self.results.pop(0)
        self.runs.append(name)
        rec = {"name": name, "result": res, "response": {"status": status}}
        with (self.out_dir / sub / "results.jsonl").open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return 0, ""


def _ledger(tmp_path, findings):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    u = [x["id"] for x in led.query("SELECT id FROM units ORDER BY subject")]
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": u})
    for i, (observed, detail) in enumerate(findings):
        n = f"x{i}"
        led.append("test.added", "ingest", {"name": f"t1/{n}", "units": [u[0]], "spec": {"name": n, "request": "GET /a"}})
        led.append("finding.drafted", "ingest", {"id": f"F{i}", "title": n, "units": [u[0]], "tests": [f"t1/{n}"],
                                                 "observed": observed, "detail": detail})
    return led


def test_verifier_tra_ve_khi_fail_vi_ly_do_khac(tmp_path):
    led = _ledger(tmp_path, [("returned 200", {}), ("returned 200", {}), ("renamed it", {})])
    tool = StatusTool(tmp_path / "tool", [("FAIL", 200)] * 2 + [("FAIL", 500)] * 2 + [("FAIL", 404)] * 2)
    assert Verifier(led, tool, "c1").verify_drafts() == {"verified": 2, "returned": 1}
    rows = {f["id"]: f for f in led.query("SELECT * FROM findings")}
    assert rows["F0"]["status"] == "verified" and "status: ok" in rows["F0"]["note"]
    assert rows["F1"]["status"] == "returned" and "FAIL vì lý do khác" in rows["F1"]["note"]
    assert rows["F2"]["status"] == "verified" and "status: unchecked" in rows["F2"]["note"]
    ev = led.query("SELECT payload FROM events WHERE kind = 'finding.returned'")
    assert json.loads(ev[0]["payload"])["checks"]["status"]["rerun"] == [500, 500]


def test_verifier_tra_ve_cau_trich_bia_khong_chay_lai(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "service.md").write_text("Members can read items. Managers can edit items.\n")
    led = _ledger(tmp_path, [
        ("returned 200", {"expect_from": "docs", "quote": "Managers can edit items."}),
        ("returned 200", {"expect_from": "docs", "quote": "Only owners may ever edit items."}),
        ("returned 500", {"expect_from": "common-sense", "quote": "bad input returns 4xx not 5xx"})])
    tool = StatusTool(tmp_path / "tool", [("FAIL", 200)] * 2 + [("FAIL", 500)] * 2)
    v = Verifier(led, tool, "c1", sources=ck.QuoteIndex(tmp_path / "in", None, None))
    assert v.verify_drafts() == {"verified": 2, "returned": 1}
    rows = {f["id"]: f for f in led.query("SELECT * FROM findings")}
    assert rows["F1"]["status"] == "returned" and "câu trích" in rows["F1"]["note"]
    assert "quote: found" in rows["F0"]["note"] and "quote: unchecked" in rows["F2"]["note"]
    assert len(tool.runs) == 4  # F1 không chạy lại


def test_quote_gan_giong_la_near(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "service.md").write_text("- Local test accounts. All are in group `Home`; each user belongs to "
                                                "one team of that group:\n- other line here\n")
    idx = ck.QuoteIndex(tmp_path / "in", None, None)
    r = idx.find("each user belongs to one team of the group", "docs")
    assert r["result"] == "near" and r["ratio"] >= ck.NEAR_RATIO and "that group" in r["excerpt"]
    assert idx.find("each admin may delete every team in any group", "docs")["result"] == "not_found"
    from qadept.roles.reviewer import ceiling
    ok = {"rerun": {"result": "ok"}, "status": {"result": "ok"}}
    assert ceiling({**ok, "quote": {"result": "near"}}, "docs") == "medium"


def test_review_fixes(tmp_path):
    assert ck.observed_statuses("PUT returned 200.") == {200}
    assert ck.observed_statuses("took 1.500 s") == set()
    assert ck.QuoteIndex(None, None, None).find("assert response.status_code == 403", "tests")["result"] == "unchecked"
    from qadept.planning import areas, plan_skeleton
    from qadept.planning import spec as sp
    paths = {f"/api/big/r{i}": {"get": {"tags": ["Big"]}} for i in range(20)}
    spec = {"openapi": "3.0.0", "security": [{"b": []}], "paths": paths}
    led = Ledger(tmp_path / "l.db")
    r = plan_skeleton(led, "d", spec, ["big"], sizing=True)
    assert r["areas"] == ["big-1", "big-2"] and r["new_units"] == 20


def test_bo_tien_to_vi_tri_va_scenario_trong_tests(tmp_path):
    (tmp_path / "repo" / "tests").mkdir(parents=True)
    (tmp_path / "repo" / "tests" / "test_c.py").write_text("def test_delete():\n    # Validate Deletion\n"
                                                           "    assert response.status_code == 404\n")
    idx = ck.QuoteIndex(None, None, tmp_path / "repo")
    q = "tests tests/test_c.py test_delete: '# Validate Deletion ... assert response.status_code == 404'"
    assert idx.find(q, "tests")["result"] == "found"
    assert ck.strip_location("Members cannot edit items.") == "Members cannot edit items."
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    led.append("test.added", "ingest", {"name": "t1/sc", "kind": "test", "units": [],
                                       "spec": {"name": "sc", "steps": [{"request": "POST /api/items"}]}})
    led.append("finding.drafted", "ingest", {"id": "F1", "title": "x", "units": [], "tests": ["t1/sc"]})
    (tmp_path / "tool" / "scenarios").mkdir(parents=True)
    tool = StatusTool(tmp_path / "tool", [("FAIL", 500)] * 2)
    assert Verifier(led, tool, "c1").verify_drafts() == {"verified": 1, "returned": 0}


def test_bo_nhan_ham_dau_cau_trich(tmp_path):
    (tmp_path / "repo" / "tests").mkdir(parents=True)
    (tmp_path / "repo" / "tests" / "test_c.py").write_text('@pytest.mark.parametrize("qf, code", [\n'
        '    ("badfield = \\"badvalue\\"", 422),\n    ("recipe_category.id IN [\\"1\\"]", 422),\n])\n')
    idx = ck.QuoteIndex(None, None, tmp_path / "repo")
    q = 'test_cookbook_validate: ("badfield = \\"badvalue\\"", 422), ("recipe_category.id IN [\\"1\\"]", 422)'
    assert idx.find(q, "tests")["result"] == "found"
    assert ck.strip_location("Note: members cannot edit items at all.") == "Note: members cannot edit items at all."


def test_fail_o_body_thi_khong_so_status():
    rec = {"result": "FAIL", "steps": [
        {"status": 404, "ok": True, "checks": [{"expect": "status == 404", "ok": True}]},
        {"status": 200, "ok": False, "checks": [{"expect": "status == 200", "ok": True},
                                                {"expect": "body.position == 7", "ok": False}]}]}
    assert ck.failure_status(rec) is None
    assert ck.check_status("bob PUT returns 404 but the write is applied", [None, None])["result"] == "unchecked"
    rec["steps"][1]["checks"][0]["ok"] = False
    assert ck.failure_status(rec) == 200
