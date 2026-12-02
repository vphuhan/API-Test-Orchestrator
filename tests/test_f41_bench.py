"""F41: bench v2, bug key, pool, chấm (docs/features/F41-bench-v2.md)."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval" / "harness"))

import bench_lib as bl  # noqa: E402

OPS = ["GET /api/items", "POST /api/items", "GET /api/items/{id}", "PUT /api/items/{id}",
       "PUT /api/items/{id}/settings", "GET /api/items/slug/{slug}"]


def test_match_operation():
    assert bl.match_operation("PUT /api/items/{{aid}}/settings", OPS) == "PUT /api/items/{id}/settings"
    assert bl.match_operation("GET /api/items/slug/abc", OPS) == "GET /api/items/slug/{slug}"
    assert bl.match_operation("GET /api/items/12?x=1", OPS) == "GET /api/items/{id}"
    assert bl.match_operation("DELETE /api/items/1", OPS) is None
    assert bl.match_operation("garbage", OPS) is None


def test_failing_step_read_after_write():
    spec = {"steps": [{"request": "POST /api/items"}, {"request": "PUT /api/items/{{a}}/settings"},
                      {"request": "GET /api/items/{{a}}"}]}
    # Cùng status, bản gốc dừng ở bước GET đọc lại: quy về bước ghi trước nó.
    assert bl.failing_step(spec, [201, 200, 200], [201, 200, 200]) == 1
    # Status khác ở bước ghi.
    assert bl.failing_step(spec, [201, 200], [201, 404, 200]) == 1
    # GET đứng đầu, không có bước ghi trước: giữ GET.
    spec2 = {"steps": [{"request": "GET /api/items/{{a}}"}]}
    assert bl.failing_step(spec2, [200], [404]) == 0


def _run(tmp, run, findings, upstream, areas=None):
    """Ledger tối thiểu cho một lượt và kết quả upstream_check."""
    ws = tmp / run / "case" / "ws"
    ws.mkdir(parents=True)
    c = sqlite3.connect(ws / "ledger.db")
    c.executescript("""
        CREATE TABLE areas (id TEXT, operations TEXT);
        CREATE TABLE units (id TEXT, area TEXT, subject TEXT, aspect TEXT, origin TEXT, basis TEXT);
        CREATE TABLE tests (name TEXT, spec TEXT);
        CREATE TABLE findings (id TEXT, units TEXT, tests TEXT, status TEXT);
    """)
    for a, ops in (areas or {"items": OPS}).items():
        c.execute("INSERT INTO areas VALUES (?, ?)", (a, json.dumps(ops)))
    for i, (fid, status, request, aspect, basis) in enumerate(findings):
        uid = f"u{i}"
        c.execute("INSERT INTO units VALUES (?, 'items', ?, ?, 'analyst', ?)", (uid, request, aspect, json.dumps(basis)))
        c.execute("INSERT INTO tests VALUES (?, ?)", (f"t/{fid}", json.dumps({"steps": [{"request": request}]})))
        c.execute("INSERT INTO findings VALUES (?, ?, ?, ?)", (fid, json.dumps([uid]), json.dumps([f"t/{fid}"]), status))
    c.commit()
    up = tmp / "upstream-x"
    up.mkdir(exist_ok=True)
    (up / f"{run}.json").write_text(json.dumps([
        {"id": fid, "test": f"t/{fid}", "class": cls, "control": [{"steps": [200]}], "upstream": [{"steps": [404]}]}
        for fid, cls in upstream.items()]))


def test_pool_and_score(tmp_path, monkeypatch):
    monkeypatch.setattr(bl, "RESULTS", tmp_path)
    put, sett = "PUT /api/items/{{a}}", "PUT /api/items/{{a}}/settings"
    _run(tmp_path, "r1", [("F1", "accepted", put, "K3", {}), ("F2", "accepted", put, "K3", {}),
                          ("F3", "accepted", sett, "K4", {}), ("F4", "accepted", "GET /api/items", "K5", {})],
         {"F1": "fixed_upstream", "F2": "fixed_upstream", "F3": "fixed_upstream", "F4": "still_fails"})
    _run(tmp_path, "r2", [("F1", "accepted", put, "K3", {}), ("F2", "review_returned", sett, "K6", {}),
                          ("F3", "accepted", "POST /api/items", "K4", {"round": 2})],
         {"F1": "fixed_upstream", "F2": "fixed_upstream", "F3": "fixed_upstream"})
    pool = bl.build_pool(["r1", "r2"], "case", "x")
    tiers = {b["key"]: (b["tier"], b["found_by"]) for b in pool["bugs"]}
    assert tiers["PUT /api/items/{id} | K3"] == ("core", ["r1", "r2"])      # hai finding cùng key gộp một
    assert tiers["PUT /api/items/{id}/settings | K4"] == ("tail", ["r1"])
    assert tiers["PUT /api/items/{id}/settings | K6"] == ("tail", [])       # lỗi thật Reviewer bỏ: vào pool
    assert "GET /api/items | K5" not in tiers                                # still_fails không vào pool

    s1 = bl.score_run("r1", "case", pool, "x")
    assert (s1["bugs"], s1["core"], s1["tail"], s1["suspect"]) == (2, 1, 1, 1)
    # Độ đo chính: mỗi reported finding fixed_upstream là một bug, không gộp theo key (F1, F2 cùng key vẫn là 2).
    assert s1["upstream_fixed"] == 3 and s1["upstream_fixed_per_area"] == {"items": 3}
    s2 = bl.score_run("r2", "case", pool, "x")
    assert (s2["bugs"], s2["missed_by_review"]) == (2, 1)
    assert s2["upstream_fixed"] == 2                                         # finding không ở trạng thái báo không tính
    assert s2["per_source"] == {"analyst": 1, "analyst_r2": 1}

    # Gộp tay hai key: pool và điểm theo key đích.
    pool2 = bl.build_pool(["r1", "r2"], "case", "x",
                          {"merges": {"PUT /api/items/{id}/settings | K4": "PUT /api/items/{id} | K3"}})
    assert "PUT /api/items/{id}/settings | K4" not in {b["key"] for b in pool2["bugs"]}
    assert bl.score_run("r1", "case", pool2, "x")["bugs"] == 1
    assert bl.score_run("r1", "case", pool2, "x")["upstream_fixed"] == 3     # merges không đổi độ đo chính


def test_bootstrap_diff():
    lo, hi = bl.bootstrap_diff([5, 6, 7], [9, 10, 11])
    assert 2 <= lo <= hi <= 6
    assert bl.bootstrap_diff([], [1]) is None


def test_replay_cuts():
    import replay_run as rr

    def ev(seq, kind, payload, actor="dispatcher"):
        return {"seq": seq, "kind": kind, "actor": actor, "payload": payload}
    rows = [
        ev(1, "campaign.created", {"id": "c"}, "cli"),
        ev(2, "area.created", {"id": "a"}, "planning"),
        ev(3, "unit.created", {"id": "u1"}, "planning"), ev(4, "unit.status", {"id": "u1", "status": "ready"}, "planning"),
        ev(5, "task.created", {"id": "tA", "role": "analyst"}), ev(6, "session.started", {"id": "s1", "task": "tA"}),
        ev(7, "unit.created", {"id": "u2"}, "ingest"), ev(8, "unit.status", {"id": "u2", "status": "ready"}, "ingest"),
        ev(9, "session.ended", {"id": "s1"}), ev(10, "task.completed", {"id": "tA"}),
        ev(11, "task.created", {"id": "tT", "role": "tester"}), ev(12, "session.started", {"id": "s2", "task": "tT"}),
        ev(13, "unit.status", {"id": "u1", "status": "in_progress"}),
        ev(14, "finding.drafted", {"id": "F1"}, "ingest"), ev(15, "unit.concluded", {"id": "u1"}, "ingest"),
        ev(16, "session.ended", {"id": "s2"}), ev(17, "campaign.ended", {"id": "c"}),
        ev(18, "campaign.resumed", {"id": "c"}, "cli"),
        ev(19, "task.created", {"id": "tR", "role": "reviewer"}), ev(20, "finding.reviewed", {"id": "F1"}, "ingest"),
        ev(21, "campaign.ended", {"id": "c"}),
    ]
    assert rr.keep_tester(rows) == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 18]
    assert rr.keep_followup(rows) == list(range(1, 17)) + [18]


def test_ma_task_sau_khi_cat_ledger_khong_trung(tmp_path):
    """L1 replay 30/11: ledger cắt giữ t0006 đến t0008; COUNT(*) + 1 cho t0004, t0005, t0006 (trùng)."""
    from qadept.ledger import Ledger
    from qadept.ledger.ids import last_task_seq
    led = Ledger(tmp_path / "l.db")
    assert last_task_seq(led) == 0
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    for n in (6, 7, 8):
        led.append("task.created", "x", {"id": f"t{n:04d}", "campaign": "c1", "role": "analyst", "units": [],
                                         "budget": {}}, campaign="c1")
    assert last_task_seq(led) == 8
