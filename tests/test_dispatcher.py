"""F07: Dispatcher tuần tự với FakeBackend (docs/features/F07-dispatcher.md)."""
import json
from pathlib import Path

import pytest

from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.env.backend import SessionResult
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton

SPEC = {"openapi": "3.0.0", "security": [{"b": []}], "paths": {
    "/api/items": {"get": {"tags": ["Items"]}, "post": {"tags": ["Items"]}},
    "/api/items/{id}": {"get": {"tags": ["Items"]}, "patch": {"tags": ["Items"]}, "delete": {"tags": ["Items"]}},
    "/api/items/{id}/archive": {"post": {"tags": ["Items"]}},
}}  # 6 unit K3 + 1 unit K5 = 7 unit


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


def conclude(spec, only=None):
    """Tester giả: viết một test cho mỗi unit và kết luận passed (chỉ các unit trong `only` nếu có)."""
    task = json.loads((spec.task_dir / "task.json").read_text())
    out = spec.out_dir
    (out / "tests").mkdir(parents=True, exist_ok=True)
    units = []
    for i, u in enumerate(task["units"]):
        if only is not None and i not in only:
            continue
        name = f"t_{u['id']}"
        (out / "tests" / f"{name}.json").write_text(json.dumps({"name": name, "request": "GET /api/items"}))
        with (out / "tests" / "results.jsonl").open("a") as fh:
            fh.write(json.dumps({"name": name, "result": "PASS"}) + "\n")
        units.append({"id": u["id"], "status": "passed", "tests": [name], "findings": []})
    (out / "task-result.json").write_text(json.dumps({"task_id": task["task_id"], "attempt": task["attempt"],
                                                      "units": units}))


class Handle:
    def __init__(self, done=True, cost=0.5, exit_code=0):
        self.done, self.cost, self.exit_code, self.killed = done, cost, exit_code, False

    def poll(self):
        return self.done

    def kill(self):
        self.killed, self.done = True, True

    def result(self):
        return SessionResult(exit_code=-9 if self.killed else self.exit_code, cost_usd=self.cost)


class FakeBackend:
    """Mỗi lần run_session lấy một hành vi trong `script` (hết thì dùng hành vi cuối)."""

    def __init__(self, script):
        self.script, self.calls, self.handles = list(script), [], []

    def run_session(self, spec):
        behave = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        self.calls.append(spec)
        h = behave(spec)
        self.handles.append(h)
        return h


def ok(spec):
    conclude(spec)
    return Handle()


def hang(spec):
    return Handle(done=False)


def garbage(spec):
    (spec.out_dir / "task-result.json").write_text("{không phải json")
    return Handle(exit_code=1)


def partial(spec):
    conclude(spec, only={0})
    return Handle()


def setup(tmp_path, script, **cfg):
    led = Ledger(tmp_path / "ledger.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    be = FakeBackend(script)
    clock = Clock()
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws", **cfg), clock=clock)
    return led, be, d, clock


def statuses(led):
    return [r["status"] for r in led.query("SELECT status FROM units")]


def test_duong_thuan(tmp_path):
    led, be, d, _ = setup(tmp_path, [ok], task_units=4)
    assert d.run(sleep=lambda s: None, max_steps=20)
    assert set(statuses(led)) == {"passed"} and len(statuses(led)) == 7
    assert len(be.calls) == 2                                   # 4 + 3 unit
    assert led.one("SELECT status FROM campaigns")["status"] == "done"
    assert d.spent_usd() == pytest.approx(1.0)


def test_session_treo_thi_giao_lai(tmp_path):
    led, be, d, clock = setup(tmp_path, [hang, ok], task_units=8)
    d.step()
    assert len(be.calls) == 1
    clock.t += 3600                                              # quá lease (20 + 5 phút)
    d.step()
    assert be.handles[0].killed
    assert len(be.calls) == 2
    t = json.loads((be.calls[1].task_dir / "task.json").read_text())
    assert t["attempt"] == 2
    assert d.run(sleep=lambda s: None, max_steps=10)
    assert set(statuses(led)) == {"passed"}


def test_output_sai_het_luot_thi_inconclusive(tmp_path):
    led, be, d, _ = setup(tmp_path, [garbage], task_units=8, max_attempts=3)
    assert d.run(sleep=lambda s: None, max_steps=20)
    assert len(be.calls) == 3
    rows = led.query("SELECT status, conclusion FROM units")
    assert {r["status"] for r in rows} == {"inconclusive"}
    assert all(json.loads(r["conclusion"])["reason_code"] == "session_error" for r in rows)
    assert led.one("SELECT status FROM tasks")["status"] == "exhausted"
    assert led.query("SELECT COUNT(*) n FROM events WHERE kind = 'task.failed'")[0]["n"] == 4   # 3 lần sai + hết lượt


def test_ket_luan_mot_phan_thi_giao_task_moi(tmp_path):
    led, be, d, _ = setup(tmp_path, [partial, ok], task_units=8)
    assert d.run(sleep=lambda s: None, max_steps=20)
    assert set(statuses(led)) == {"passed"}
    assert len(be.calls) == 2
    assert len(json.loads((be.calls[1].task_dir / "task.json").read_text())["units"]) == 6
    assert len(led.query("SELECT id FROM tasks")) == 2


def test_tran_cung(tmp_path):
    led, be, d, _ = setup(tmp_path, [lambda s: (conclude(s), Handle(cost=1.5))[1]], task_units=2,
                          hard_usd=3.0, task_budget={"usd": 1.0, "minutes": 20})
    assert d.run(sleep=lambda s: None, max_steps=20)
    assert led.one("SELECT status FROM campaigns")["status"] == "budget"
    assert len(be.calls) == 2                                   # 1.5 + 1.5 = 3.0; task thứ 3 sẽ vượt
    assert statuses(led).count("ready") == 3


def test_chay_tiep_sau_khi_dung(tmp_path):
    led, be, d, _ = setup(tmp_path, [ok, hang], task_units=4)
    d.step()                                                    # task 1 chạy và xong ở vòng sau
    d.step()                                                    # thu task 1, giao task 2 (treo)
    assert statuses(led).count("passed") == 4
    # tiến trình chết: Dispatcher mới trên cùng ledger
    be2 = FakeBackend([ok])
    d2 = Dispatcher(led, be2, d.cfg, clock=Clock())
    assert d2.run(sleep=lambda s: None, max_steps=10)
    assert set(statuses(led)) == {"passed"}
    assert len(be2.calls) == 1                                  # chỉ làm lại task 2
    t = json.loads((be2.calls[0].task_dir / "task.json").read_text())
    assert t["attempt"] == 2 and len(t["units"]) == 3


def test_rebuild_sau_campaign(tmp_path):
    led, be, d, _ = setup(tmp_path, [partial, garbage, ok], task_units=8)
    d.run(sleep=lambda s: None, max_steps=20)
    before = led.dump_state()
    led.rebuild()
    assert led.dump_state() == before


def test_loi_api_thi_tam_dung_khong_dot_luot_thu(tmp_path):
    from qadept.env.backend import SessionResult

    class ApiErr(Handle):
        def result(self):
            return SessionResult(exit_code=1, cost_usd=0.0, error="API Error: Request rejected (429)")

    led, be, d, _ = setup(tmp_path, [lambda s: ApiErr()], task_units=8)
    assert d.run(sleep=lambda s: None, max_steps=10)
    assert led.one("SELECT status FROM campaigns")["status"] == "paused"
    assert len(be.calls) == 1                                    # không thử lại trong lúc model lỗi
    assert led.one("SELECT status FROM tasks")["status"] == "ready"
    assert set(statuses(led)) == {"ready"}                       # unit trả về ready, không kẹt in_progress
    # model trở lại: chạy tiếp
    led.append("campaign.resumed", "cli", {"id": "c1"})
    d2 = Dispatcher(led, FakeBackend([ok]), d.cfg, clock=Clock())
    assert d2.run(sleep=lambda s: None, max_steps=10)
    assert set(statuses(led)) == {"passed"}
