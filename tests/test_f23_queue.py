"""F23: human queue bản gọn (docs/features/F23-human-queue.md)."""
import pytest

from qadept.human import answer, open_decisions, raise_decisions
from qadept.human.queue import resource
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.report import campaign_report
from qadept.roles.tester import build_task

from test_dispatcher import SPEC


def _ledger(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    units = led.query("SELECT * FROM units ORDER BY subject, aspect")
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": [u["id"] for u in units]})
    for u in units:
        reason = "ambiguous_expectation" if u["aspect"] == "K3" else "env_error"
        led.append("unit.concluded", "ingest", {"id": u["id"], "task": "t1", "status": "inconclusive",
                                                "reason_code": reason, "note": f"không rõ quyền {u['subject']}"},
                   attempt=0)
    return led


def test_resource():
    assert resource("GET /api/items/{id}/archive") == "/api/items"
    assert resource("POST /api/items") == "/api/items"


def test_gom_theo_resource_va_tran(tmp_path):
    led = _ledger(tmp_path)
    k3 = [u["subject"] for u in led.query("SELECT subject FROM units WHERE aspect = 'K3'")]
    new = raise_decisions(led, "c1")
    assert new == ["Q001"]  # mọi K3 trong SPEC chung resource /api/items; K5 env_error không gom
    d = open_decisions(led)[0]
    assert d["aspect"] == "K3" and d["resource"] == "/api/items" and len(d["units"]) == len(k3)
    assert "role nào được phép" in d["question"] and all(s in d["question"] for s in k3)
    assert raise_decisions(led, "c1") == []  # unit đã thuộc decision không gom lại


def test_tran_queue(tmp_path):
    led = _ledger(tmp_path)
    assert raise_decisions(led, "c1", cap=0) == []


def test_tra_loi(tmp_path):
    led = _ledger(tmp_path)
    raise_decisions(led, "c1")
    inp = tmp_path / "input"
    inp.mkdir()
    n = answer(led, "Q001", "Chỉ owner và admin được sửa hoặc xóa item; member chỉ đọc.", inp, by="anh")
    d = open_decisions(led, True)[0]
    assert n == len(d["units"]) and d["status"] == "resolved" and d["actor"] == "anh"
    text = (inp / "decisions.md").read_text()
    assert "## Q001 (K3, /api/items)" in text and "Chỉ owner và admin được sửa hoặc xóa item" in text
    assert all(led.one("SELECT status FROM units WHERE id = ?", (u,))["status"] == "ready" for u in d["units"])
    led.append("task.created", "d", {"id": "t2", "campaign": "c1", "role": "tester", "units": d["units"][:1]})
    item = build_task(led, "t2")["units"][0]
    assert item["human_answer"][0]["decision"] == "Q001"
    with pytest.raises(ValueError):
        answer(led, "Q001", "lần hai", inp)
    assert "## 8. Câu hỏi chờ người" in campaign_report(led, "c1")


def test_rebuild_giu_decision(tmp_path):
    led = _ledger(tmp_path)
    raise_decisions(led, "c1")
    answer(led, "Q001", "x", tmp_path)
    before = led.dump_state()
    led.rebuild()
    assert led.dump_state() == before
