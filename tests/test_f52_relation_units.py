"""F52: sinh unit từ spec và giao đúng skill cho Tester."""
import json

import pytest

from qadept.cli import ConfigError, relation_limit
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.roles.tester import build_task, write_task_dir


def operation(tag, *fields):
    return {"tags": [tag], "requestBody": {"content": {"application/json": {"schema": {
        "type": "object", "properties": {field: {"type": "string"} for field in fields},
    }}}}}


SPEC = {"paths": {
    "/links": {"post": operation("Links", "parentId", "unknownId", "listEntryIds", "draftId")},
    "/links/{id}": {"put": operation("Links", "linkId"), "get": operation("Links")},
    "/parents": {"post": operation("Parents")},
    "/parents/{id}": {"get": operation("Parents")},
    "/catalog/list/entries/{id}": {"get": operation("Entries")},
    "/one/drafts/{id}": {"get": operation("Drafts")},
    "/two/drafts/{id}": {"get": operation("Drafts")},
    "/parents/{id}/links": {"post": operation("Child links", "listEntryIds")},
}}


def relations(ledger):
    return [(u, json.loads(u["basis"])["relation"]) for u in ledger.query(
        "SELECT * FROM units WHERE origin = 'relation' ORDER BY area, subject, aspect, id"
    )]


def test_relation_planning_opt_in_cap_and_resume(tmp_path):
    ledger = Ledger(tmp_path / "ledger.db")
    aspects = ("K4", "K6")
    plan_skeleton(ledger, "d", SPEC, aspects=aspects)
    assert relations(ledger) == []

    plan_skeleton(ledger, "d", SPEC, aspects=aspects, relation_limit=3)
    original = relations(ledger)
    assert len(original) == 6
    assert {u["status"] for u, _ in original} == {"ready"}
    assert {u["area"] for u, _ in original} == {"links", "child-links"}
    assert {rel["target_read"] for _, rel in original} == {"GET /catalog/list/entries/{id}"}
    assert {rel["variant"] for _, rel in original} == {"nonexistent", "other_scope", "deleted"}
    assert {u["aspect"] for u, _ in original} == {"K6"}
    assert plan_skeleton(ledger, "d", SPEC, aspects=aspects, relation_limit=3)["new_units"] == 0
    assert relations(ledger) == original

    plan_skeleton(ledger, "d", SPEC, aspects=aspects, relation_limit=10)
    expanded = relations(ledger)
    assert len(expanded) == 12
    assert {(u["aspect"], rel["variant"]) for u, rel in expanded} == {
        ("K6", "nonexistent"), ("K6", "other_scope"), ("K6", "deleted"), ("K4", "other_scope"),
    }
    assert {rel["field"] for _, rel in expanded} == {"parentId", "listEntryIds"}
    assert {u["subject"] for u, _ in expanded} == {"POST /links", "POST /parents/{id}/links"}
    assert len({u["id"] for u, _ in expanded}) == len(expanded)


def test_tester_receives_only_matching_skills(tmp_path):
    ledger = Ledger(tmp_path / "ledger.db")
    plan_skeleton(ledger, "d", SPEC, aspects=("K4", "K6"), relation_limit=4)
    links = [(u, rel) for u, rel in relations(ledger) if u["area"] == "links"]
    ledger.append("campaign.created", "test", {"id": "c01", "goal": "F52"})
    for n, variant in enumerate(("nonexistent", "other_scope", "deleted"), 1):
        task_id = f"t{n}"
        unit_ids = [u["id"] for u, rel in links if rel["variant"] == variant]
        ledger.append("task.created", "test", {"id": task_id, "campaign": "c01", "role": "tester", "units": unit_ids})
        task = build_task(ledger, task_id)
        names = {"reference_integrity.md"}
        if variant == "other_scope":
            names.add("object_ownership.md")
        written = write_task_dir(tmp_path / task_id, task)
        assert {p.name for p in (written.parent / "skills").iterdir()} == names
        for unit in json.loads(written.read_text())["units"]:
            assert {p.split("/")[-1] for p in unit["basis"]["relation"]["read_before_testing"]} == names

    skeleton = ledger.one("SELECT id FROM units WHERE origin = 'skeleton'")
    ledger.append("task.created", "test", {"id": "t4", "campaign": "c01", "role": "tester", "units": [skeleton["id"]]})
    assert "_files" not in build_task(ledger, "t4")


@pytest.mark.parametrize("value", [0, -1, True, "4"])
def test_cap_config_requires_positive_integer(value):
    with pytest.raises(ConfigError, match="max_per_area"):
        relation_limit({"relation_units": {"enabled": True, "max_per_area": value}})
