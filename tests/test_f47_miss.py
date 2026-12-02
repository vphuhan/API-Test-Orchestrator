"""L0 cho miss analysis (docs/features/F47-miss-analysis.md mục 3, tiêu chí 1 và 2). Dữ liệu tổng hợp, không theo case."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval" / "harness"))

import miss_lib as ml  # noqa: E402

OP = "PUT /api/things/{item_id}"
OPS = ["GET /api/things", "POST /api/things", "GET /api/things/{item_id}", OP]


def card(**kw):
    c = {"id": "C1", "origin": "upstream", "area": "things", "operations": [OP], "aspect": "K4",
         "detect": "diff_replay", "evidence": [], "doc_basis": {"level": "explicit"}}
    c.update(kw)
    return c


def run(units=None, tests=None, areas=None):
    return {"areas": areas if areas is not None else {"things": OPS}, "units": units or [], "tests": tests or {},
            "findings": []}


def unit(status="passed", aspect="K4", subject=OP, kind="operation", expectation=None, origin="analyst", uid="u1"):
    return {"id": uid, "area": "things", "subject_kind": kind, "subject": subject, "aspect": aspect,
            "expectation": expectation, "origin": origin, "status": status}


def tr(status, method="PUT", target="/api/things/abc", probe=False):
    return {"method": method, "target": target, "status": status, "probe": probe}


def replay_hit(checks_control, checks_upstream, step=0):
    return {"tests": {"t1": {"ops": [OP, "GET /api/things/{item_id}"], "units": ["u1"],
                             "diff_steps": [{"step": step, "op": OP, "checks_control": checks_control,
                                             "checks_upstream": checks_upstream}]}}}


def test_op_matcher_prefers_literal():
    m = ml.op_matcher(["GET /api/things/{item_id}", "GET /api/things/search"])
    assert m("GET", "/api/things/search?q=1") == "GET /api/things/search"
    assert m("GET", "/api/things/42/") == "GET /api/things/{item_id}"
    assert m("POST", "/api/things/42") is None


def test_subject_covers_resource():
    assert ml.subject_covers("/api/things", "resource", OP)
    assert ml.subject_covers("/api/things", "resource", "GET /api/things")
    assert ml.subject_covers("/api/things", "resource", "PUT /api/things/{item_id}/sub/{x}")
    assert not ml.subject_covers("/api/things", "resource", "GET /api/thingsother")
    assert not ml.subject_covers("GET /api/things", "operation", OP)
    assert ml.subject_covers("PUT /api/things/{id}", "operation", OP)      # tên tham số khác


def test_stage_each():
    s = lambda c, r, t=(), **kw: ml.attribute(c, r, list(t), run_name="R", **kw)["stage"]  # noqa: E731
    assert s(card(evidence=[{"run": "R", "status": "accepted"}]), run()) == "found"
    g8 = ml.attribute(card(evidence=[{"run": "R", "status": "rejected"}]), run(), [], run_name="R")
    assert (g8["stage"], g8["sub"]) == ("G8", "reviewer_rejected")
    assert s(card(evidence=[{"run": "OTHER", "status": "accepted"}]), run(areas={"x": ["GET /x"]})) == "out"
    assert s(card(), run(units=[unit(aspect="K3")])) == "G2"
    g4 = ml.attribute(card(), run(units=[unit(status="blocked")]), [], run_name="R")
    assert (g4["stage"], g4["sub"]) == ("G4", "blocked")
    g5 = ml.attribute(card(), run(units=[unit()]), [tr(403)], run_name="R")
    assert (g5["stage"], g5["sub"]) == ("G5", "only_rejected")
    g5b = ml.attribute(card(), run(units=[unit()]), [tr(200, probe=True)], run_name="R")
    assert (g5b["stage"], g5b["sub"]) == ("G5", "scanner_only")
    reached = [tr(200)]
    assert s(card(), run(units=[unit()]), reached) == "G6-7"                   # chưa có replay
    assert s(card(), run(units=[unit()]), reached, replay={"tests": {}}) == "G6"
    g7 = ml.attribute(card(), run(units=[unit()]), reached, replay=replay_hit([True], [True]), run_name="R")
    assert (g7["stage"], g7["sub"]) == ("G7", "no_assertion")
    g7b = ml.attribute(card(), run(units=[unit()]), reached, replay=replay_hit([True], [False]), run_name="R")
    assert g7b["sub"] == "accepted_behavior"
    g7c = ml.attribute(card(), run(units=[unit()]), reached, replay=replay_hit([False], [True]), run_name="R")
    assert g7c["sub"] == "noticed_not_reported"


def test_replay_diff_on_other_resource_does_not_count():
    rp = {"tests": {"t1": {"ops": [OP, "GET /api/other"], "diff_steps": [{"step": 1, "op": "GET /api/other"}]}}}
    assert ml.attribute(card(), run(units=[unit()]), [tr(200)], replay=rp, run_name="R")["stage"] == "G6"
    rp = {"tests": {"t1": {"ops": [OP, "GET /api/things"], "diff_steps": [{"step": 1, "op": "GET /api/things",
                                                                         "checks_control": [True],
                                                                         "checks_upstream": [True]}]}}}
    assert ml.attribute(card(), run(units=[unit()]), [tr(200)], replay=rp, run_name="R")["stage"] == "G7"


def test_replay_diff_before_card_step_does_not_count():
    rp = {"tests": {"t1": {"ops": ["POST /api/things", OP], "diff_steps": [{"step": 0}]}}}
    r = ml.attribute(card(), run(units=[unit()]), [tr(200)], replay=rp, run_name="R")
    assert r["stage"] == "G6"


def test_planted_oracle_trigger():
    c = card(detect="rule_x")
    r = ml.attribute(c, run(units=[unit()]), [tr(200)], triggered=set(), run_name="R")
    assert r["stage"] == "G6"
    r = ml.attribute(c, run(units=[unit(status="inconclusive")]), [tr(200)], triggered={"C1"}, run_name="R")
    assert (r["stage"], r["sub"]) == ("G7", "blocked_by_doubt")


def test_no_source_overrides():
    r = ml.attribute(card(doc_basis={"level": "none"}), run(units=[unit()]), [tr(403)], run_name="R")
    assert (r["stage"], r["sub"]) == ("G0", "G5")
    r = ml.attribute(card(doc_basis={"level": "none"}, evidence=[{"run": "R", "status": "accepted"}]), run(), [],
                     run_name="R")
    assert r["stage"] == "found"


def test_summary_has_no_case_strings_and_leak_check_works():
    cards = [card(), card(id="C2", aspect="K5", evidence=[{"run": "R", "status": "accepted"}])]
    rows = [{"card": c["id"], **ml.attribute(c, run(units=[unit()]), [tr(200)], run_name="R")} for c in cards]
    s = ml.summarize(rows, cards)
    text = json.dumps(s) + ml.render_md("R", s)
    assert s["found"] == 1 and s["in_scope"] == 2
    assert ml.check_leak(text, cards) == []
    assert "things" in ml.check_leak(text + " /api/things", cards)


def test_stability():
    a = [{"card": "C1", "stage": "G5"}, {"card": "C2", "stage": "found"}]
    b = [{"card": "C1", "stage": "G5"}, {"card": "C2", "stage": "G7"}]
    s = ml.stability([a, b])
    assert s["stable_miss"] == {"G5": 1} and s["found_rate"] == {"0/2": 1, "1/2": 1}


def test_cards_from_pool():
    pool = {"bugs": [{"key": f"{OP} | K4", "tier": "tail", "area": "things", "aspect": "K4", "operation": OP,
                      "evidence": [{"run": "R", "finding": "F1", "test": "t/x", "status": "accepted"}]}]}
    (c,) = ml.cards_from_pool(pool)
    assert c["operations"] == [OP] and c["detect"] == "diff_replay" and c["repro"] == {"run": "R", "test": "t/x"}
    assert c["id"] == ml.cards_from_pool(pool)[0]["id"]          # mã ổn định


# ---------- differential replay ----------
import diff_replay as dr  # noqa: E402


def sig(status, body="{}", checks=(True,)):
    return dr._sig(status, body, list(checks), {})


def test_normalize_masks_volatile_values():
    a = '{"id": "3f2b1c4d-1111-4222-8333-444455556666", "at": "2026-11-30T10:00:01.123Z", "n": "t a1b2c3 x"}'
    b = '{"id": "00000000-0000-4000-8000-000000000001", "at": "2026-12-01T11:22:33Z", "n": "t ffee01 x"}'
    assert dr.normalize(a, {"uniq": "a1b2c3"}) == dr.normalize(b, {"uniq": "ffee01"})


def test_new_fields_in_fixed_version_are_not_a_diff():
    ctrl = [[sig(200, '{"a": 1}')]] * 2
    up = [[sig(200, '{"a": 1, "added": true}')]] * 2
    assert dr.compare(ctrl, up, ["GET /x"]) == ([], [])
    up = [[sig(200, '{"a": 2, "added": true}')]] * 2
    assert dr.compare(ctrl, up, ["GET /x"])[0][0]["body_diff"]
    # body bị cắt (không đọc được JSON): không dùng body
    assert dr.compare([[sig(200, '{"a": 1, "b": "xx')]], [[sig(200, '{"a": 2, "b": "yy')]], ["GET /x"]) == ([], [])


def test_compare_stable_diff_and_noise():
    ops = ["POST /x", "GET /x"]
    ctrl = [[sig(201), sig(200, '{"a":1}')], [sig(201), sig(200, '{"a":1}')]]
    up = [[sig(201), sig(200, '{"a":2}', (False,))], [sig(201), sig(200, '{"a":2}', (False,))]]
    diffs, noisy = dr.compare(ctrl, up, ops)
    assert noisy == [] and len(diffs) == 1
    d = diffs[0]
    assert d["step"] == 1 and d["op"] == "GET /x" and d["body_diff"] and not d["status_diff"]
    assert d["checks_control"] == [True] and d["checks_upstream"] == [False]
    # Không ổn định trong một bản: loại, đếm nhiễu
    up2 = [[sig(201), sig(200, '{"a":2}')], [sig(201), sig(500)]]
    diffs, noisy = dr.compare(ctrl, up2, ops)
    assert diffs == [] and noisy == [1]
    # Cùng bản hai lần: không khác biệt
    assert dr.compare(ctrl, ctrl, ops) == ([], [])


def test_compare_length_diff_and_kit_test_record():
    ctrl = [[sig(201)]]
    up = [[sig(201), sig(200)]]
    diffs, _ = dr.compare(ctrl, up, ["POST /x", "GET /x"])
    assert diffs[0]["kind"] == "length"
    rec = {"result": "FAIL", "checks": [{"ok": False}], "response": {"status": 404, "body": {"detail": "x"}}}
    (s,) = dr.step_sigs(rec)
    assert s["status"] == 404 and s["checks"] == [False]


def test_spec_ops_templates():
    m = ml.op_matcher(OPS)
    spec = {"steps": [{"request": "POST /api/things"}, {"request": "PUT /api/things/{{tid}}"}, {"build": "things"}]}
    assert dr.spec_ops(spec, m) == ["POST /api/things", OP, None]
    assert dr.spec_ops({"request": "GET /api/things"}, m) == ["GET /api/things"]


def test_found_alias():
    # Có replay: test kích hoạt card thuộc một finding đã báo (dưới aspect khác)
    r = run(units=[unit()])
    r["findings"] = [{"id": "F1", "units": "[]", "tests": '["t1"]', "status": "accepted"}]
    a = ml.attribute(card(), r, [tr(200)], replay=replay_hit([False], [True]), run_name="R")
    assert (a["stage"], a["sub"]) == ("found_alias", "same_test")
    # Chưa có replay: card cùng operation khác aspect được báo trong lượt
    other = card(id="C2", aspect="K3", evidence=[{"run": "R", "status": "accepted"}])
    a = ml.attribute(card(), run(units=[unit()]), [tr(200)], run_name="R", siblings=[card(), other])
    assert (a["stage"], a["sub"]) == ("found_alias", "same_op")


def test_read_back_only_without_other_write_between():
    post = "POST /api/things"
    c = card(operations=[post], aspect="K6")
    u = unit(subject=post, aspect="K6")
    ops = [post, OP, "GET /api/things/{item_id}"]
    rp = {"tests": {"t1": {"ops": ops, "diff_steps": [{"step": 2, "op": "GET /api/things/{item_id}"}]}}}
    assert ml.attribute(c, run(units=[u]), [tr(200, "POST", "/api/things")], replay=rp, run_name="R")["stage"] == "G6"
    rp["tests"]["t1"]["ops"] = [post, "GET /api/things", "GET /api/things/{item_id}"]
    assert ml.attribute(c, run(units=[u]), [tr(200, "POST", "/api/things")], replay=rp, run_name="R")["stage"] == "G7"
