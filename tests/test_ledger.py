"""F03: ledger (docs/features/F03-ledger.md)."""
import pytest

from qadept.ledger import Ledger, LedgerError, expectation_id, unit_id


@pytest.fixture
def led(tmp_path):
    led = Ledger(tmp_path / "ledger.db")
    yield led
    led.close()


def seed(led):
    """Một chuỗi event có đủ kind của W0, gồm cả kết quả của attempt cũ."""
    a = led.append
    a("campaign.created", "system", {"id": "c1", "goal": "kiểm area org", "budget": {"soft_usd": 50}})
    a("area.created", "system", {"id": "org", "name": "org", "operations": ["POST /tags", "PUT /tags/{id}"]})
    u1, u2 = unit_id("d", "operation", "POST /tags", "K3"), unit_id("d", "operation", "PUT /tags/{id}", "K5")
    for u, s, k in ((u1, "POST /tags", "K3"), (u2, "PUT /tags/{id}", "K5")):
        a("unit.created", "system", {"id": u, "area": "org", "subject_kind": "operation", "subject": s, "aspect": k,
                                     "origin": "skeleton"})
        a("unit.status", "dispatcher", {"id": u, "status": "ready"})
    ex = expectation_id("docs/a.md", "Basic member  cannot\norganize")
    a("expectation.added", "analyst", {"id": ex, "quote": "Basic member cannot organize", "source_path": "docs/a.md",
                                       "source_line": 3, "kind": "docs"})
    a("task.created", "dispatcher", {"id": "t1", "campaign": "c1", "role": "tester", "units": [u1, u2]}, campaign="c1")
    a("task.leased", "dispatcher", {"id": "t1", "session": "s1", "lease_until": "2026-11-27T10:00:00Z"}, attempt=1)
    a("session.started", "dispatcher", {"id": "s1", "task": "t1", "role": "tester", "model": "m"})
    a("session.ended", "dispatcher", {"id": "s1", "exit_code": 124, "cost_usd": 0.4})
    a("task.lease_expired", "dispatcher", {"id": "t1"}, attempt=1)
    a("task.leased", "dispatcher", {"id": "t1", "session": "s2", "lease_until": "2026-11-27T11:00:00Z"}, attempt=2)
    a("session.started", "dispatcher", {"id": "s2", "task": "t1", "role": "tester"})
    # session cũ nộp muộn: attempt 1 đã hết hạn
    late = a("unit.concluded", "ingest", {"id": u1, "task": "t1", "status": "passed", "tests": ["x"]}, attempt=1)
    a("test.added", "ingest", {"name": "limited_cannot_create_tag", "units": [u1]})
    a("test.run", "verifier", {"name": "limited_cannot_create_tag", "result": "FAIL"})
    a("finding.drafted", "ingest", {"id": "t1-F001", "title": "basic member tạo được tag", "units": [u1],
                                     "tests": ["limited_cannot_create_tag"], "expectation": ex})
    a("unit.concluded", "ingest", {"id": u1, "task": "t1", "status": "defect", "findings": ["t1-F001"],
                                   "tests": ["limited_cannot_create_tag"]}, attempt=2)
    a("unit.concluded", "ingest", {"id": u2, "task": "t1", "status": "blocked", "reason_code": "missing_data"},
      attempt=2)
    a("finding.verified", "verifier", {"id": "t1-F001"})
    a("session.ended", "dispatcher", {"id": "s2", "exit_code": 0, "cost_usd": 1.1})
    a("task.completed", "dispatcher", {"id": "t1"}, attempt=2)
    a("campaign.ended", "dispatcher", {"id": "c1"})
    return u1, u2, late


def test_schema_mo_lai_khong_mat_du_lieu(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    led.close()
    led2 = Ledger(tmp_path / "l.db")
    assert led2.one("SELECT goal FROM campaigns WHERE id='c1'")["goal"] == "g"
    assert len(led2.query("SELECT * FROM events")) == 1
    led2.close()


def test_moi_kind_cap_nhat_dung_trang_thai(led):
    u1, u2, _ = seed(led)
    assert led.one("SELECT status FROM campaigns")["status"] == "ended"
    assert led.one("SELECT status, attempt, session FROM tasks") == {"status": "done", "attempt": 2, "session": "s2"}
    units = {r["id"]: r for r in led.query("SELECT * FROM units")}
    assert units[u1]["status"] == "defect" and units[u2]["status"] == "blocked"
    assert led.one("SELECT status FROM findings")["status"] == "verified"
    assert led.one("SELECT last_result FROM tests")["last_result"] == "FAIL"
    assert led.one("SELECT cost_usd FROM sessions WHERE id='s1'")["cost_usd"] == 0.4
    assert led.one("SELECT status FROM expectations")["status"] == "active"


def test_rebuild_cho_cung_ket_qua(led):
    seed(led)
    before = led.dump_state()
    led.rebuild()
    assert led.dump_state() == before


def test_attempt_cu_khong_doi_unit(led):
    u1, _, late = seed(led)
    assert late[1] is False  # event được ghi nhưng không áp
    assert led.one("SELECT COUNT(*) n FROM events WHERE seq = ?", (late[0],))["n"] == 1
    assert '"attempt": 2' in led.one("SELECT conclusion FROM units WHERE id = ?", (u1,))["conclusion"]


def test_task_completed_cua_attempt_cu_bi_bo_qua(led):
    led.append("campaign.created", "system", {"id": "c", "goal": "g"})
    led.append("task.created", "d", {"id": "t", "campaign": "c", "role": "tester"})
    led.append("task.leased", "d", {"id": "t", "lease_until": "x"}, attempt=1)
    led.append("task.lease_expired", "d", {"id": "t"}, attempt=1)
    led.append("task.leased", "d", {"id": "t", "lease_until": "y"}, attempt=2)
    _, applied = led.append("task.completed", "d", {"id": "t"}, attempt=1)
    assert applied is False
    assert led.one("SELECT status FROM tasks")["status"] == "in_progress"


@pytest.mark.parametrize("kind,payload,attempt", [
    ("unit.teleported", {"id": "x"}, None),                    # kind lạ
    ("campaign.created", {"id": "c"}, None),                   # thiếu goal
    ("unit.concluded", {"id": "u", "task": "t", "status": "passed"}, None),   # thiếu attempt
])
def test_tu_choi_event_khong_hop_le(led, kind, payload, attempt):
    with pytest.raises(LedgerError):
        led.append(kind, "x", payload, attempt=attempt)
    assert led.query("SELECT * FROM events") == []


def test_vi_pham_quy_tac_thi_rollback_ca_event(led):
    seed(led)
    n = len(led.query("SELECT * FROM events"))
    with pytest.raises(LedgerError):  # blocked mà không có reason_code
        led.append("unit.concluded", "x", {"id": "u", "task": "t1", "status": "blocked"}, attempt=2)
    with pytest.raises(LedgerError):  # lease nhảy attempt
        led.append("task.leased", "d", {"id": "t1", "lease_until": "z"}, attempt=9)
    assert len(led.query("SELECT * FROM events")) == n


def test_ma_on_dinh():
    assert unit_id("d", "operation", "POST /a", "K3") == unit_id("d", "operation", "POST /a", "K3")
    assert unit_id("d", "operation", "POST /a", "K3") != unit_id("d", "operation", "POST /a", "K5")
    assert expectation_id("a.md", "x  y\nz") == expectation_id("a.md", "x y z")
    assert len(unit_id("d", "operation", "GET /", "K1")) == 12
