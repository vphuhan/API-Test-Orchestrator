"""F55: unit K5 dạng chuỗi trạng thái (docs/features/F55-multistep-scenarios.md)."""
import json

from qadept.flags import flags_of, render
from qadept.roles import analyst as an
from qadept.roles.tester import build_task

from test_f13_analyst import _ledger, _roots, _write_out

SEQ = {"precondition_steps": ["create item", "archive item", "read item back: archived"],
       "forbidden_action": "PATCH the archived item", "expected": "rejected with 4xx; read back unchanged"}


def test_sequence_of_hop_le():
    assert an.sequence_of({"aspect": "K5", "sequence": SEQ})["forbidden_action"] == "PATCH the archived item"
    assert an.sequence_of({"aspect": "K3", "sequence": SEQ}) is None                  # chỉ K5
    assert an.sequence_of({"aspect": "K5", "sequence": {**SEQ, "precondition_steps": []}}) is None
    assert an.sequence_of({"aspect": "K5", "sequence": {**SEQ, "expected": ""}}) is None
    assert an.sequence_of({"aspect": "K5"}) is None


def test_ingest_tran_va_tester_nhan_skill(tmp_path):
    led = _ledger(tmp_path)
    tid = an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tid, an.ASPECTS)
    subj = "PATCH /api/items/{id}"
    units = [{"subject": subj, "aspect": "K5", "expectation": None, "hypothesis": f"h{i}",
              "sequence": {**SEQ, "forbidden_action": f"action {i}"}} for i in range(5)]
    units.append({"subject": subj, "aspect": "K5", "expectation": None, "hypothesis": "không chuỗi"})
    _write_out(tmp_path / "out", [], units)
    r = an.ingest_analyst(led, task, tmp_path / "out", _roots(tmp_path), "d", tmp_path / "maps")
    assert r["ok"], r
    rows = [json.loads(x["basis"]) for x in led.query("SELECT basis FROM units WHERE origin = 'analyst'")]
    seq = [b for b in rows if "sequence" in b]
    assert len(seq) == an.SEQUENCE_MAX                     # trần mỗi operation; phần thừa thành unit thường
    uid = led.one("SELECT id FROM units WHERE basis LIKE '%sequence%'")["id"]
    led.append("task.created", "d", {"id": "t9", "campaign": "c1", "role": "tester", "units": [uid],
                                      "budget": {"usd": 1, "minutes": 5}})
    t = build_task(led, "t9")
    assert t["units"][0]["basis"]["sequence"]["read_before_testing"] == ["/work/task/skills/state_transition.md"]
    assert "skills/state_transition.md" in t["_files"]


def test_prompt_theo_co():
    from pathlib import Path
    import qadept.roles as roles
    p = (Path(roles.__file__).parent / "prompts" / "tester.md").read_text()
    a = (Path(roles.__file__).parent / "prompts" / "analyst.md").read_text()
    assert "basis.sequence" not in render(p, flags_of({}))
    assert "basis.sequence" in render(p, flags_of({"sequence_units": {"enabled": True}}))
    assert "precondition_steps" in render(a, flags_of({"sequence_units": {"enabled": True}}))
    assert "precondition_steps" not in render(a, flags_of({}))
