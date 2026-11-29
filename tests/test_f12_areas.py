"""F12: area vừa cỡ, skeleton K1, K2, K4, K6 (docs/features/F12-areas-aspects.md)."""
from collections import Counter

from qadept.ledger import Ledger
from qadept.planning import areas, plan_skeleton, units
from qadept.planning import spec as sp


def _ops(n, tag, base):
    paths = {}
    for i in range(n):
        paths[f"{base}/r{i}"] = {"get": {"tags": [tag]}}
    return paths


def _spec(paths):
    return {"openapi": "3.0.0", "security": [{"b": []}], "paths": paths}


def test_tach_gop_va_giu_nguyen():
    paths = {}
    paths.update(_ops(20, "Big", "/api/big"))
    paths.update(_ops(2, "Fam: A", "/api/fa"))
    paths.update(_ops(3, "Fam: B", "/api/fb"))
    paths.update(_ops(2, "Alone", "/api/alone"))
    paths.update(_ops(6, "Mid", "/api/mid"))
    ops = sp.operations(_spec(paths))
    z = areas.size(areas.build(ops))
    assert sorted(o for a in z.values() for o in a["operations"]) == sorted(o.subject for o in ops)
    assert [len(z[k]["operations"]) for k in ("big-1", "big-2")] == [10, 10]
    assert z["fam-group-1"]["parts"] == ["fam-a", "fam-b"] and len(z["fam-group-1"]["operations"]) == 5
    assert "alone" in z and "mid" in z
    assert areas.size(areas.build(ops)) == z  # tất định


def test_tach_giu_resource_chung_phan():
    paths = {"/api/x": {"get": {"tags": ["X"]}, "post": {"tags": ["X"]}},
             "/api/x/{id}": {"get": {"tags": ["X"]}, "put": {"tags": ["X"]}, "delete": {"tags": ["X"]}}}
    for i in range(14):
        paths[f"/api/x/sub{i:02d}"] = {"post": {"tags": ["X"]}}
    ops = sp.operations(_spec(paths))
    z = areas.size(areas.build(ops))
    holder = [a for a in z.values() if "POST /api/x" in a["operations"]][0]
    assert {"GET /api/x/{id}", "PUT /api/x/{id}", "DELETE /api/x/{id}"} <= set(holder["operations"])


def test_chon_area_theo_id_tag_cu(tmp_path):
    paths = {}
    paths.update(_ops(2, "Fam: A", "/api/fa"))
    paths.update(_ops(3, "Fam: B", "/api/fb"))
    led = Ledger(tmp_path / "l.db")
    r = plan_skeleton(led, "d", _spec(paths), ["fam-b"], sizing=True)
    assert r["areas"] == ["fam-group-1"] and r["new_units"] == 5


SCHEMA_SPEC = {
    "openapi": "3.0.0", "security": [{"b": []}],
    "components": {"schemas": {
        "In": {"type": "object", "properties": {"name": {"type": "string"}, "category_id": {"type": "string"},
                                                 "tagIds": {"type": "array"}}},
        "Base": {"type": "object", "properties": {"id": {}, "groupId": {}}},
        "Out": {"allOf": [{"$ref": "#/components/schemas/Base"}, {"properties": {"name": {}}}]}}},
    "paths": {
        "/api/items": {"post": {"requestBody": {"content": {"application/json": {
            "schema": {"$ref": "#/components/schemas/In"}}}}, "responses": {"201": {"content": {"application/json": {
                "schema": {"$ref": "#/components/schemas/Out"}}}}}},
            "get": {"responses": {"200": {}}}},
        "/api/items/{id}": {"get": {"responses": {"200": {"content": {"application/json": {
            "schema": {"$ref": "#/components/schemas/Out"}}}}}}, "delete": {}},
    }}


def test_aspect_moi_tu_schema():
    ops = sp.operations(SCHEMA_SPEC)
    post = [o for o in ops if o.subject == "POST /api/items"][0]
    assert post.body_fields == ("name", "category_id", "tagIds")
    assert set(post.response_fields) == {"id", "groupId", "name"}
    us = units.skeleton("d", "items", ops, ("K1", "K2", "K3", "K4", "K5", "K6"))
    c = Counter(u["aspect"] for u in us)
    assert c == {"K1": 4, "K2": 1, "K3": 4, "K4": 1, "K5": 1, "K6": 1}
    k4 = [u for u in us if u["aspect"] == "K4"][0]
    k6 = [u for u in us if u["aspect"] == "K6"][0]
    assert k4["basis"]["scope_fields"] == ["groupId"] and k6["basis"]["ref_fields"] == ["category_id", "tagIds"]
    k1 = [u for u in us if u["aspect"] == "K1"][0]
    assert k1["basis"] == {"owner": "scanner"}
    assert len({u["id"] for u in us}) == len(us)
