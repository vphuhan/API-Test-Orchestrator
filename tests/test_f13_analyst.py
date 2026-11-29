"""F13: Analyst tối thiểu (docs/features/F13-analyst.md)."""
import json

from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.roles import analyst as an
from qadept.sessions import runner

from test_dispatcher import SPEC, Clock, FakeBackend, Handle, conclude
from test_w0_parts import sandbox, spec as session_spec


def _roots(tmp_path):
    (tmp_path / "in").mkdir(exist_ok=True)
    (tmp_path / "in" / "service.md").write_text("# Roles\n\nOnly the **owner** of an item may archive it.\n")
    (tmp_path / "repo" / "tests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "repo" / "tests" / "test_items.py").write_text("def test_x():\n    assert r.status_code == 403\n")
    return {"input": str(tmp_path / "in"), "repo": str(tmp_path / "repo")}


def _ledger(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    return led


def _write_out(out, exps, units, amap="# map\n"):
    out.mkdir(parents=True, exist_ok=True)
    if amap is not None:
        (out / "area-map.md").write_text(amap)
    (out / "expectations.jsonl").write_text("\n".join(json.dumps(e) for e in exps) + "\n")
    (out / "units.jsonl").write_text("\n".join(json.dumps(u) for u in units) + "\n")


def test_ingest_analyst_kiem_nguyen_van(tmp_path):
    led = _ledger(tmp_path)
    roots = _roots(tmp_path)
    tid = an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5})[0]
    assert an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5}) == []  # không tạo lại
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tid, an.ASPECTS)  # có K2 để kiểm unit K2 hợp lệ (F34: mặc định không có K2)
    assert task["area"]["id"] == "items" and task["existing_units"]
    exps = [{"quote": "Only the owner of an item may archive it.", "source": "input/service.md:3", "kind": "docs"},
            {"quote": "assert r.status_code == 403", "source": "/work/repo/tests/test_items.py:2", "kind": "tests"},
            {"quote": "Admins may archive anything at any time.", "source": "input/service.md:3", "kind": "docs"},
            {"quote": "Only the owner of an item may archive it.", "source": "repo/../in/service.md:3", "kind": "docs"}]
    units = [{"subject": "POST /api/items/{id}/archive", "aspect": "K7", "expectation": 0, "hypothesis": "h",
              "risk": "high"},
             {"subject": "POST /api/items/{id}/archive", "aspect": "K7", "expectation": 2, "hypothesis": "bịa"},
             {"subject": "GET /api/other", "aspect": "K3", "expectation": None, "hypothesis": "ngoài area"},
             {"subject": "PATCH /api/items/{id}", "aspect": "K9", "expectation": None, "hypothesis": "aspect lạ"},
             {"subject": "PATCH /api/items/{id}", "aspect": "K7", "expectation": None, "hypothesis": "thiếu"},
             {"subject": "PATCH /api/items/{id}", "aspect": "K2", "expectation": 1, "hypothesis": "ok", "risk": "low"}]
    out = tmp_path / "out"
    _write_out(out, exps, units)
    r = an.ingest_analyst(led, task, out, roots, "d", tmp_path / "maps")
    assert r["ok"] and r["expectations"] == 2 and r["dropped_expectations"] == 2, r
    assert r["units"] == 2 and r["dropped_units"] == 4
    rows = led.query("SELECT * FROM units WHERE origin = 'analyst' ORDER BY aspect")
    assert [u["aspect"] for u in rows] == ["K2", "K7"] and all(u["status"] == "ready" for u in rows)
    k7 = rows[1]
    ex = led.one("SELECT * FROM expectations WHERE id = ?", (k7["expectation"],))
    assert ex["source_path"] == "input/service.md" and ex["source_line"] == 3 and k7["priority"] == 11  # F34: docs 3 x 3 + high 2
    area = led.one("SELECT map_path FROM areas WHERE id = 'items'")
    assert area["map_path"].endswith("items.md") and (tmp_path / "maps" / "items.md").exists()


def test_ingest_analyst_loi_cau_truc(tmp_path):
    led = _ledger(tmp_path)
    tid = an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tid)
    out = tmp_path / "out"
    _write_out(out, [], [], amap=None)
    r = an.ingest_analyst(led, task, out, _roots(tmp_path), "d", tmp_path / "maps")
    assert not r["ok"] and "thiếu area-map.md" in r["errors"][0]
    assert led.one("SELECT map_path FROM areas WHERE id = 'items'")["map_path"] is None


def test_dispatcher_analyst_truoc_tester_va_tester_co_map(tmp_path):
    led = _ledger(tmp_path)
    roots = _roots(tmp_path)
    seen = {}

    def analyst(s):
        task = json.loads((s.task_dir / "task.json").read_text())
        assert s.role == "analyst"
        _write_out(s.out_dir, [{"quote": "Only the owner of an item may archive it.", "source": "input/service.md:3",
                                "kind": "docs"}],
                   [{"subject": "POST /api/items/{id}/archive", "aspect": "K7", "expectation": 0, "hypothesis": "h",
                     "risk": "high"}], amap="# items map\nbuild data with alice\n")
        assert task["area"]["id"] == "items"
        return Handle(cost=0.2)

    def tester(s):
        task = json.loads((s.task_dir / "task.json").read_text())
        seen.setdefault("maps", []).append((s.task_dir / "area-map.md").read_text())
        seen.setdefault("units", []).extend(u["aspect"] for u in task["units"])
        assert task["area"]["map"] == "/work/task/area-map.md" and "_files" not in task
        conclude(s)
        return Handle()

    be = FakeBackend([analyst, tester])
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws", analyst=True,
                                           analyst_roots=roots, department="d"), clock=Clock())
    assert d.run(sleep=lambda s: None, max_steps=20)
    assert [c.role for c in be.calls][0] == "analyst" and set(c.role for c in be.calls[1:]) == {"tester"}
    assert all("items map" in m for m in seen["maps"]) and "K7" in seen["units"]
    k7 = led.one("SELECT status FROM units WHERE aspect = 'K7'")
    assert k7["status"] == "passed"


def test_fake_analyst_theo_role(tmp_path):
    s = session_spec(tmp_path)
    s.role = "analyst"
    _, args = runner.build_command(sandbox(tmp_path, mode="fake"), s)
    assert "python3 /fake/fake_analyst.py" in " ".join(args)
    assert (runner.FAKE_DIR / "fake_analyst.py").exists()
