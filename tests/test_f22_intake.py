"""F22 phần đầu: intake ra test brief, duyệt, campaign theo brief (docs/features/F22-intake.md)."""
import json

import pytest

from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.roles import analyst, intake
from qadept.roles.tester import build_task, write_task_dir

from test_dispatcher import SPEC

AREAS = {"items": {"name": "Items", "operations": ["GET /api/items", "POST /api/items", "DELETE /api/items/{id}"]},
         "tags": {"name": "Tags", "operations": ["GET /api/tags"]}}
RAW = {"intent": "Vừa sửa quyền xóa item", "scope": {"areas": ["items", "ghost"], "operations": [
    "DELETE /api/items/{id}", "GET /api/tags", "PUT /api/nope"]},
       "rules": [{"text": "Chỉ owner được xóa", "source": "ticket", "quote": "only the owner"}, {"text": ""}],
       "accounts": ["owner", "member"], "out_of_scope": ["tags"], "questions": ["admin có xóa được không?"],
       "budget_usd": 1.5}


def test_build_task_co_file_va_area_map(tmp_path):
    (tmp_path / "items.md").write_text("# map")
    t = intake.build_intake_task("kiểm giúp", AREAS, tmp_path, {"diff.txt": "x" * 40000})
    assert t["areas"][0]["area_map"] is True and t["files"] == ["diff.txt"]
    write_task_dir(tmp_path / "task", t)
    assert (tmp_path / "task" / "area-maps" / "items.md").exists()
    assert len((tmp_path / "task" / "diff.txt").read_text()) == intake.FILE_CHARS


def test_validate_bo_area_va_operation_la():
    b, dropped = intake.validate_brief(RAW, AREAS)
    assert b["scope"]["areas"] == ["items", "tags"]  # tags thêm vì operation GET /api/tags hợp lệ
    assert b["scope"]["operations"] == ["DELETE /api/items/{id}", "GET /api/tags"]
    assert dropped == ["ghost", "PUT /api/nope"] and len(b["rules"]) == 1 and b["budget_usd"] == 1.5
    with pytest.raises(ValueError):
        intake.validate_brief({"scope": {"areas": ["ghost"]}}, AREAS)


def test_duyet_va_task_co_brief(tmp_path):
    led = Ledger(tmp_path / "l.db")
    b, d = intake.validate_brief(RAW, AREAS)
    bid = intake.record_brief(led, "kiểm giúp", b, d, 0.12)
    assert bid == "B001" and intake.briefs(led)["B001"]["status"] == "draft"
    intake.approve(led, bid, "anh")
    assert intake.briefs(led)["B001"]["status"] == "approved"
    with pytest.raises(ValueError):
        intake.approve(led, bid)
    led.append("campaign.created", "cli", {"id": "c1", "goal": "g", "brief": bid})
    plan_skeleton(led, "d", SPEC)
    units = [u["id"] for u in led.query("SELECT id FROM units")][:2]
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": units})
    tb = build_task(led, "t1")["brief"]
    assert tb["id"] == "B001" and tb["rules"][0]["text"] == "Chỉ owner được xóa" and tb["out_of_scope"] == ["tags"]
    led.append("task.created", "d", {"id": "t2", "campaign": "c1", "role": "analyst", "units": ["items"]})
    assert analyst.build_analyst_task(led, "t2")["brief"]["intent"] == "Vừa sửa quyền xóa item"


def test_run_brief_chua_duyet_bi_tu_choi(tmp_path):
    from qadept.cli import cmd_run
    led = Ledger(tmp_path / "ws" / "ledger.db")
    b, d = intake.validate_brief(RAW, AREAS)
    intake.record_brief(led, "r", b, d)
    led.close()
    cfg = {"workspace": str(tmp_path / "ws"), "department": "d", "spec": str(tmp_path / "s.json"), "mode": "full"}
    with pytest.raises(RuntimeError, match="chưa duyệt"):
        cmd_run(cfg, "g", "B001")


def test_refine_dua_brief_truoc_va_tra_loi_vao_task(tmp_path):
    t = intake.build_intake_task("kiểm giúp", AREAS, previous={"intent": "x"}, answers="admin xóa được")
    assert t["previous_brief"] == {"intent": "x"} and t["developer_answers"] == "admin xóa được"
    led = Ledger(tmp_path / "l.db")
    b, d = intake.validate_brief(RAW, AREAS)
    intake.record_brief(led, "r", b, d)
    intake.record_brief(led, "r", b, d, parent="B001")
    assert intake.briefs(led)["B002"]["parent"] == "B001"
