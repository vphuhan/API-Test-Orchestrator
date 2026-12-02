"""L0 cho F20: circuit breaker và nối vào Dispatcher (docs/features/F20-env-health.md mục 3)."""
from qadept.env.health import CircuitBreaker


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_breaker_mo_dong_va_gian_thoi_gian():
    clk, seq, ev = Clock(), [], []
    answers = iter([True, False, False, False, False, False, True, True])
    br = CircuitBreaker(lambda: (next(answers), 0.1, "x"), clock=clk, interval=10, fail_threshold=3, base_retry=30,
                        max_retry=100, on_event=lambda k, p: ev.append(k))
    for _ in range(4):                  # đạt, hỏng, hỏng, hỏng: mở ở lần thứ 4
        seq.append(br.tick())
        clk.t += 10
    assert seq == ["closed", "closed", "closed", "open"] and ev == ["circuit.opened"]
    clk.t = br.next_check - 1
    assert br.tick() == "open" and br.retry == 30    # chưa tới hạn: không kiểm
    clk.t = br.next_check
    br.tick()                                        # hỏng: giãn 60
    assert br.retry == 60
    clk.t = br.next_check
    br.tick()                                        # hỏng: giãn tới trần 100
    assert br.retry == 100
    clk.t = br.next_check
    assert br.tick() == "closed" and ev == ["circuit.opened", "circuit.closed"]


def test_dispatcher_khong_giao_tester_khi_breaker_mo(tmp_path):
    from qadept.dispatch.dispatcher import DispatchConfig, Dispatcher
    from test_f13_analyst import _ledger
    led = _ledger(tmp_path)
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": [], "budget": {}})
    led.append("task.created", "d", {"id": "t2", "campaign": "c1", "role": "reviewer", "units": [], "budget": {}})
    br = CircuitBreaker(lambda: (False, 1.0, "timeout"), fail_threshold=1)
    cfg = DispatchConfig(campaign="c1", workspace=tmp_path, health=br, max_parallel=2)
    d = Dispatcher(led, backend=None, config=cfg)
    assert d._eligible()["id"] == "t1"
    br.tick()
    assert br.open and d._eligible()["id"] == "t2"


def test_ket_qua_luc_breaker_mo_thi_unit_ve_ready(tmp_path):
    from qadept.dispatch.dispatcher import DispatchConfig, Dispatcher
    from test_f13_analyst import _ledger
    led = _ledger(tmp_path)
    uid = led.one("SELECT id FROM units LIMIT 1")["id"]
    led.append("unit.status", "d", {"id": uid, "status": "in_progress"})
    led.append("task.created", "d", {"id": "tx", "campaign": "c1", "role": "tester", "units": [uid], "budget": {}})
    led.append("task.leased", "d", {"id": "tx", "lease_until": "x"}, attempt=1)
    led.append("unit.concluded", "ingest", {"id": uid, "task": "tx", "status": "passed", "note": "ok"},
               campaign="c1", attempt=1)
    d = Dispatcher(led, backend=None, config=DispatchConfig(campaign="c1", workspace=tmp_path))
    d._env_requeue({"units": [{"id": uid}]})
    assert led.one("SELECT status FROM units WHERE id = ?", (uid,))["status"] == "ready"


def test_mo_qua_lau_thi_tam_dung():
    clk = Clock()
    br = CircuitBreaker(lambda: (False, 0, "x"), clock=clk, fail_threshold=1, max_open=60)
    br.tick()
    assert br.open and not br.too_long()
    clk.t = 61
    assert br.too_long()
