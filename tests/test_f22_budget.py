"""L0 cho F22 phần budget checkpoint và soft cap (docs/features/F22-budget-checkpoint.md mục 3)."""
from qadept.dispatch.dispatcher import DispatchConfig, Dispatcher

from test_f24_progress import _setup


def _d(led, tmp_path, **kw):
    calls = []
    cfg = DispatchConfig(campaign="c1", workspace=tmp_path, checkpoint_hook=lambda l, c, p: calls.append(p), **kw)
    return Dispatcher(led, backend=None, config=cfg), calls


def test_checkpoint_moi_moc_mot_lan(tmp_path):
    led = _setup(tmp_path)                      # 0,75 USD đã tiêu
    d, calls = _d(led, tmp_path, hard_usd=2.0)  # 37,5%: chỉ mốc 25%
    d._budget_marks()
    d._budget_marks()
    assert calls == [0.25]
    d.cfg.hard_usd = 1.0                        # 75%: thêm 50%, 75%
    d._budget_marks()
    assert calls == [0.25, 0.5, 0.75]
    assert led.one("SELECT COUNT(*) AS n FROM events WHERE kind = 'budget.checkpoint'")["n"] == 3


def test_soft_cap_bao_nguoi_va_chi_lam_unit_rui_ro_cao(tmp_path):
    led = _setup(tmp_path)
    ids = [u["id"] for u in led.query("SELECT id FROM units WHERE COALESCE(risk, '') != 'high' ORDER BY id")]
    hi = led.one("SELECT id FROM units WHERE risk = 'high'")["id"]
    led.append("unit.status", "d", {"id": ids[0], "status": "ready"})
    led.append("task.created", "d", {"id": "tlow", "campaign": "c1", "role": "tester", "units": [ids[0]], "budget": {}})
    d, _ = _d(led, tmp_path, hard_usd=10.0, soft_usd=0.5)
    assert d._eligible()["id"] == "tlow"           # chưa chạm soft cap
    d._budget_marks()
    q = led.one("SELECT kind, level, question FROM decisions WHERE kind = 'budget'")
    assert q and q["level"] == "C" and "soft cap" in q["question"]
    assert d._eligible() is None                   # sau soft cap: task không có unit rủi ro cao bị bỏ qua
    led.append("unit.status", "d", {"id": hi, "status": "ready"})
    led.append("task.created", "d", {"id": "thigh", "campaign": "c1", "role": "tester", "units": [hi], "budget": {}})
    assert d._eligible()["id"] == "thigh"
    d._budget_marks()
    assert led.one("SELECT COUNT(*) AS n FROM decisions WHERE kind = 'budget'")["n"] == 1   # không hỏi lại
