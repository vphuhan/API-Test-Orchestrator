"""L0 cho F22: Manager ở budget checkpoint (docs/features/F22-budget-checkpoint.md mục 3)."""
import json

from qadept.dispatch.dispatcher import DispatchConfig, Dispatcher
from qadept.roles import manager

from test_f24_progress import _setup


def test_task_manager_o_moc_50_va_75_mot_lan(tmp_path):
    led = _setup(tmp_path)                                          # 0,75 USD đã tiêu
    d = Dispatcher(led, backend=None, config=DispatchConfig(campaign="c1", workspace=tmp_path, hard_usd=1.0,
                                                            manager=True))
    d._budget_marks()
    tasks = led.query("SELECT units FROM tasks WHERE role = 'manager' ORDER BY id")
    assert [json.loads(t["units"]) for t in tasks] == [["checkpoint:0.5"], ["checkpoint:0.75"]]
    d._budget_marks()
    assert len(led.query("SELECT id FROM tasks WHERE role = 'manager'")) == 2
    assert manager.make_manager_task(led, "c1", 0.25, {}) is None


def test_ingest_va_thu_tu_task_theo_ke_hoach(tmp_path):
    led = _setup(tmp_path)
    tid = manager.make_manager_task(led, "c1", 0.5, {"usd": 1})
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = manager.build_manager_task(led, tid, tmp_path, 1.0, None)
    assert "progress.md" in task["_files"] and task["areas"]
    area = task["areas"][0]["id"]
    out = tmp_path / "out"
    out.mkdir()
    (out / "plan.json").write_text(json.dumps({"areas": [{"id": area, "action": "pause", "priority": 1, "reason": "x"},
                                                         {"id": "khong-co", "action": "continue"}], "note": "n"}))
    r = manager.ingest_manager(led, task, out)
    assert r["ok"] and r["planned"] == 1
    plan = manager.latest_plan(led, "c1")
    assert plan["areas"][0]["action"] == "pause" and len(plan["dropped"]) == 1
    uid = led.one("SELECT id FROM units WHERE area = ?", (area,))["id"]
    led.append("unit.status", "d", {"id": uid, "status": "ready"})
    led.append("task.created", "d", {"id": "tp", "campaign": "c1", "role": "tester", "units": [uid], "budget": {}})
    d = Dispatcher(led, backend=None, config=DispatchConfig(campaign="c1", workspace=tmp_path, manager=True))
    assert d._eligible() is None or d._eligible()["id"] != "tp"     # area bị pause: không giao
