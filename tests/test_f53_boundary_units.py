"""F53: unit giá trị biên theo schema (docs/features/F53-boundary-units.md)."""
import json

from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.planning import boundaries
from qadept.planning.spec import operations
from qadept.roles.tester import build_task

SPEC = {"openapi": "3.0.0", "paths": {
    "/api/items": {"post": {"tags": ["Items"], "requestBody": {"content": {"application/json": {"schema": {
        "$ref": "#/components/schemas/ItemIn"}}}}}, "get": {"tags": ["Items"]}},
    "/api/items/{id}": {"get": {"tags": ["Items"]}, "patch": {"tags": ["Items"], "requestBody": {"content": {
        "application/json": {"schema": {"type": "object", "properties": {"size": {"type": "integer", "minimum": 1,
                                                                                    "maximum": 10}}}}}}}},
}, "components": {"schemas": {"ItemIn": {"type": "object", "required": ["name"], "properties": {
    "name": {"type": "string", "minLength": 1, "maxLength": 20},
    "kind": {"anyOf": [{"type": "string", "enum": ["a", "b"]}, {"type": "null"}]},
    "owner": {"type": "string", "format": "uuid"}, "id": {"type": "string", "readOnly": True}}}}}}


def test_probes_theo_rang_buoc():
    ps = boundaries.probes(SPEC, SPEC["paths"]["/api/items"]["post"])
    kinds = [(f, k) for f, k, *_ in ps]
    assert kinds[0] == ("name", "required")
    assert ("kind", "enum") in kinds and ("owner", "format") in kinds
    assert ("name", "minLength") in kinds and ("name", "maxLength") in kinds
    assert not any(f == "id" for f, _ in kinds)                      # readOnly bỏ qua
    mx = next(p for p in ps if p[1] == "maxLength")
    assert "21" in mx[3] and "20" in mx[4]


def test_probes_swagger2_body_param():
    spec = {"swagger": "2.0", "paths": {"/items": {"put": {"parameters": [
        {"in": "path", "name": "id", "type": "integer"},
        {"in": "body", "name": "item", "schema": {"$ref": "#/definitions/Item"}}]}}},
        "definitions": {"Item": {"type": "object", "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 250}, "prio": {"type": "integer", "maximum": 5}}}}}
    kinds = [(f, k) for f, k, *_ in boundaries.probes(spec, spec["paths"]["/items"]["put"])]
    assert ("title", "minLength") in kinds and ("title", "maxLength") in kinds and ("prio", "maximum") in kinds


def test_tran_xoay_vong_va_tat(tmp_path):
    ops = operations(SPEC)
    us = boundaries.units("d", "items", ops, SPEC, ("K2",), 3)
    assert len(us) == 3 and {u["subject"] for u in us} == {"POST /api/items", "PATCH /api/items/{id}"}
    assert all(u["aspect"] == "K2" and u["origin"] == "boundary" for u in us)
    assert boundaries.units("d", "items", ops, SPEC, ("K3",), 3) == []
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC, aspects=("K2",))
    assert led.one("SELECT COUNT(*) AS n FROM units WHERE origin = 'boundary'")["n"] == 0
    plan_skeleton(led, "d", SPEC, aspects=("K2",), boundary_limit=4)
    plan_skeleton(led, "d", SPEC, aspects=("K2",), boundary_limit=4)     # chạy lại không thêm
    assert led.one("SELECT COUNT(*) AS n FROM units WHERE origin = 'boundary'")["n"] == 4


def test_tester_nhan_skill(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC, aspects=("K2",), boundary_limit=2)
    uids = [r["id"] for r in led.query("SELECT id FROM units WHERE origin = 'boundary'")]
    led.append("task.created", "d", {"id": "t1", "campaign": "c1", "role": "tester", "units": uids,
                                      "budget": {"usd": 1, "minutes": 5}})
    task = build_task(led, "t1")
    b = [u for u in task["units"] if "boundary" in (u.get("basis") or {})]
    assert b and b[0]["basis"]["boundary"]["read_before_testing"] == ["/work/task/skills/validation_missing.md"]
