"""F21: N session song song (docs/features/F21-parallel.md)."""
from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton

from test_dispatcher import SPEC, Clock, FakeBackend, Handle, hang


def _d(tmp_path, n, analyst=False, hard=100.0, task_units=2):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    be = FakeBackend([hang])
    cfg = DispatchConfig(campaign="c1", workspace=tmp_path / "ws", task_units=task_units, max_parallel=n,
                         analyst=analyst, hard_usd=hard, task_budget={"usd": 1.0, "minutes": 20})
    return led, be, Dispatcher(led, be, cfg, clock=Clock())


def test_mac_dinh_mot_session(tmp_path):
    led, be, d = _d(tmp_path, 1)
    d.step()
    assert len(d.running) == 1


def test_ba_session_cung_luc(tmp_path):
    led, be, d = _d(tmp_path, 3)
    d.step()
    assert len(d.running) == 3 and len({c.session_id for c in be.calls}) == 3
    d.step()  # đủ 3 thì không giao thêm
    assert len(d.running) == 3


def test_tester_cho_analyst_cua_area(tmp_path):
    led, be, d = _d(tmp_path, 3, analyst=True)
    d.step()
    roles = [r["task"]["role"] for r in d.running.values()]
    assert roles == ["analyst"]  # một area: Tester của area đó chờ Analyst


def test_ngan_sach_tinh_ca_session_dang_chay(tmp_path):
    led, be, d = _d(tmp_path, 3, hard=2.5)
    d.step()
    assert len(d.running) == 2  # 1 USD mỗi task: session thứ ba vượt 2,5


def test_analyst_het_luot_khong_chan_tester(tmp_path):
    led, be, d = _d(tmp_path, 3, analyst=True)
    d.step()
    t = led.one("SELECT * FROM tasks WHERE role = 'analyst'")
    for _ in range(3):  # hết lượt thử
        led.append("task.failed", "d", {"id": t["id"], "reason": "x"}, attempt=led.one(
            "SELECT attempt FROM tasks WHERE id = ?", (t["id"],))["attempt"])
        led.conn.execute("UPDATE tasks SET attempt = attempt + 1 WHERE id = ?", (t["id"],))
    d.running.clear()
    assert d._eligible()["role"] == "tester"
