"""L0 cho F23 phần 2: inbox, autonomy level theo cấu hình (docs/features/F23-inbox-autonomy.md mục 3)."""
import pytest

from qadept.dispatch.dispatcher import DispatchConfig, Dispatcher
from qadept.human import autonomy, inbox
from qadept.report.reporter import campaign_report

from test_f24_progress import _setup


def _decision(led, did, kind):
    led.append("decision.raised", "x", {"id": did, "kind": kind, "level": "C", "question": f"hỏi {did}",
                                        "default": "mặc định", "units": []})


def test_muc_theo_cau_hinh():
    lv = autonomy.levels({"autonomy": {"question": "b"}})
    assert lv["question"] == "B" and lv["budget"] == "C"
    with pytest.raises(ValueError):
        autonomy.levels({"autonomy": {"budget": "X"}})


def test_muc_a_b_tu_dong_va_bao_trong_report(tmp_path):
    led = _setup(tmp_path)
    _decision(led, "Q001", "question")
    _decision(led, "Q002", "budget")
    n = autonomy.apply(led, autonomy.levels({"autonomy": {"question": "B"}}), "c1")
    assert n == 1
    assert led.one("SELECT status, actor FROM decisions WHERE id = 'Q001'") == {"status": "resolved",
                                                                              "actor": "department (B)"}
    assert led.one("SELECT status FROM decisions WHERE id = 'Q002'")["status"] == "open"
    assert "Department tự quyết (mức B)" in campaign_report(led, "c1")
    assert not (tmp_path / "decisions.md").exists()


def test_budget_muc_d_chan_tester(tmp_path):
    led = _setup(tmp_path)
    uid = led.one("SELECT id FROM units WHERE risk = 'high'")["id"]
    led.append("unit.status", "d", {"id": uid, "status": "ready"})
    led.append("task.created", "d", {"id": "th", "campaign": "c1", "role": "tester", "units": [uid], "budget": {}})
    cfg = DispatchConfig(campaign="c1", workspace=tmp_path, hard_usd=10, soft_usd=0.5,
                         autonomy=autonomy.levels({"autonomy": {"budget": "D"}}))
    d = Dispatcher(led, backend=None, config=cfg)
    d._budget_marks()
    assert d._eligible() is None                    # mức D: chờ người, kể cả unit rủi ro cao
    did = led.one("SELECT id FROM decisions WHERE kind = 'budget'")["id"]
    led.append("decision.resolved", "human", {"id": did, "resolution": "tiếp", "by": "anh"})
    assert d._eligible()["id"] == "th"


def test_inbox(tmp_path):
    led = _setup(tmp_path)
    a, b = inbox.add(led, "kiểm kỹ thanh toán"), inbox.add(led, "kiểm lại bản 3.1")
    assert inbox.next_pending(led)["id"] == a
    inbox.take(led, a, "r02")
    assert inbox.next_pending(led)["id"] == b
    assert [i["status"] for i in inbox.items(led)] == ["taken", "pending"]
    with pytest.raises(ValueError):
        inbox.add(led, "  ")
    led.rebuild()
