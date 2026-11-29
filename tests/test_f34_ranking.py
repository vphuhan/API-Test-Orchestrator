"""F34: rule unit xếp hạng theo nguồn, cắt theo hạng, chạy theo hạng (docs/features/F34-rule-unit-ranking.md)."""
import json

from qadept.dispatch.queue import make_tasks
from qadept.ledger import Ledger
from qadept.roles import analyst as an

from test_f13_analyst import _ledger, _roots, _write_out


def test_hang_theo_nguon_va_rui_ro():
    assert an.rank("docs", "low") == 9 and an.rank("spec", "high") == 8 and an.rank("tests", None) == 6
    assert an.rank(None, "high") == 5 and an.rank("docs", "low") > an.rank(None, "high")


def test_aspect_theo_cau_hinh():
    assert an.allowed_aspects(None) == ("K3", "K4", "K5", "K6", "K7")
    assert an.allowed_aspects(["K3", "K5"]) == ("K3", "K5", "K7")
    assert "K2" in an.allowed_aspects(["K2", "K3"])


def test_ingest_giu_hon_12_cat_theo_hang_bo_k2(tmp_path, monkeypatch):
    led = _ledger(tmp_path)
    roots = _roots(tmp_path)
    tid = an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tid)
    ops = task["area"]["operations"]
    exps = [{"quote": "Only the owner of an item may archive it.", "source": "input/service.md:3", "kind": "docs"},
            {"quote": "assert r.status_code == 403", "source": "repo/tests/test_items.py:2", "kind": "tests"}]
    # viết trước: 12 giả thuyết không nguồn (hạng 5) và 6 luật từ test của repo (hạng 8); viết sau cùng: luật docs (9)
    units = [{"subject": o, "aspect": a, "expectation": None, "hypothesis": "h", "risk": "high"}
             for o in ops for a in ("K4", "K6")]
    units += [{"subject": o, "aspect": "K7", "expectation": 1, "hypothesis": "t", "risk": "high"} for o in ops]
    units += [{"subject": ops[0], "aspect": "K7", "expectation": 0, "hypothesis": "luật", "risk": "low"},
              {"subject": ops[0], "aspect": "K2", "expectation": None, "hypothesis": "thiếu trường", "risk": "high"}]
    _write_out(tmp_path / "out", exps, units)
    monkeypatch.setattr(an, "MAX_UNITS", 13)
    r = an.ingest_analyst(led, task, tmp_path / "out", roots, "d", tmp_path / "maps")
    rows = led.query("SELECT aspect, priority FROM units WHERE origin = 'analyst'")
    assert r["units"] == 13 > 12 and len(rows) == 13
    assert ("K7", 9) in [(x["aspect"], x["priority"]) for x in rows]  # luật viết sau vẫn được giữ vì hạng cao
    assert not any(x["aspect"] == "K2" for x in rows)
    reasons = [d["reason"] for d in json.loads(led.query(
        "SELECT payload FROM events WHERE kind = 'area.mapped'")[0]["payload"])["dropped_units"]]
    assert "aspect ngoài cấu hình" in reasons and "quá 13 unit (hạng thấp)" in reasons


def test_task_chay_theo_hang_tren_toan_campaign(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    spec = [("aa", "GET /a/1", 0), ("aa", "GET /a/2", 0), ("zz", "GET /z/1", 11), ("zz", "GET /z/2", 3)]
    for i, (area, subj, pr) in enumerate(spec):
        led.append("unit.created", "d", {"id": f"u{i}", "area": area, "subject_kind": "operation", "subject": subj,
                                         "aspect": "K3", "origin": "analyst", "priority": pr})
        led.append("unit.status", "d", {"id": f"u{i}", "status": "ready"})
    tids = make_tasks(led, "c1", 1, {"usd": 1}, 3)
    order = [json.loads(led.one("SELECT units FROM tasks WHERE id = ?", (t,))["units"])[0] for t in tids]
    assert order[0] == "u2" and order[1] == "u3"  # area zz chạy trước aa dù đứng sau theo chữ cái
