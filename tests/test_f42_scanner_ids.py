"""F42: Scanner dùng id thật lấy từ GET và pha stateful (docs/features/F42-scanner-real-ids.md)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agent_kit" / "lib"))

import stscan  # noqa: E402
from qadept.ledger import Ledger  # noqa: E402
from qadept.planning import plan_skeleton  # noqa: E402
from qadept.scan import run_scanner  # noqa: E402

from test_dispatcher import SPEC  # noqa: E402

IDS = {"/api/items": ["i1", "i2"], "/api/recipes": ["r1"], "/api/households/shopping/lists": ["L1"],
       "/api/numbers": ["7"]}

S = {"openapi": "3.1.0", "paths": {
    "/api/items/{item_id}": {"get": {"parameters": [{"in": "path", "name": "item_id", "required": True,
                                                       "schema": {"type": "string"}}]}},
    "/api/items/{item_id}/recipe/{recipe_id}": {
        "parameters": [{"in": "path", "name": "item_id", "required": True, "schema": {"type": "string"}},
                       {"in": "path", "name": "recipe_id", "required": True, "schema": {"type": "string"}}],
        "post": {"requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/In"}}}}}},
    "/api/bulk": {"post": {"requestBody": {"content": {"application/json": {"schema": {
        "type": "array", "items": {"$ref": "#/components/schemas/Bulk"}}}}}}},
    "/api/numbers/{number_id}": {"get": {"parameters": [{"in": "path", "name": "number_id", "required": True,
                                                           "schema": {"type": "integer"}}]}},
}, "components": {"schemas": {"Bulk": {"type": "object", "properties": {"recipeId": {"type": "string"},
    "parts": {"anyOf": [{"type": "array", "items": {"$ref": "#/components/schemas/Part"}}, {"type": "null"}]}}},
    "Part": {"type": "object", "properties": {"itemId": {"type": "string"}}},
    "In": {"type": "object", "properties": {
    "id": {"type": "string"},
    "recipeId": {"anyOf": [{"type": "string", "format": "uuid"}, {"type": "null"}]},
    "shoppingListIds": {"type": "array", "items": {"type": "string"}},
    "unknownId": {"type": "string"},
    "name": {"type": "string"},
    "lines": {"type": "array", "items": {"type": "object", "properties": {"recipe_id": {"type": "string"}}}},
}}}}}


def test_tra_collection_theo_ten():
    assert stscan.ref_base("recipe_id") == stscan.ref_base("recipeId") == "recipe"
    assert stscan.ref_base("id") is None and stscan.ref_base("name") is None
    assert stscan.collection_by_name("recipe", IDS) == "/api/recipes"
    assert stscan.collection_by_name("shoppinglist", IDS) == "/api/households/shopping/lists"
    assert stscan.collection_by_name("unknown", IDS) is None


def test_inject_path_va_body_che_do_enum():
    spec = json.loads(json.dumps(S))
    n_path, n_body = stscan.inject_real_ids(spec, IDS, strict=True)
    p = spec["paths"]
    prm = p["/api/items/{item_id}"]["get"]["parameters"][0]
    assert prm["example"] == "i1" and prm["schema"]["enum"] == ["i1", "i2"]
    # recipe_id: không có collection /api/items/i1/recipe, tra theo tên ra /api/recipes
    nested = {x["name"]: x for x in p["/api/items/{item_id}/recipe/{recipe_id}"]["post"]["parameters"]}
    assert nested["item_id"]["example"] == "i1" and nested["recipe_id"]["example"] == "r1"
    num = p["/api/numbers/{number_id}"]["get"]["parameters"][0]
    assert num["example"] == 7 and num["schema"]["enum"] == [7]
    props = spec["components"]["schemas"]["In"]["properties"]
    assert props["recipeId"]["enum"] == ["r1"] and props["recipeId"]["example"] == "r1"
    assert props["shoppingListIds"]["items"]["enum"] == ["L1"] and props["shoppingListIds"]["example"] == ["L1"]
    assert props["lines"]["items"]["properties"]["recipe_id"]["enum"] == ["r1"]
    assert "enum" not in props["id"] and "enum" not in props["unknownId"] and "example" not in props["name"]
    sc = spec["components"]["schemas"]
    assert sc["Bulk"]["properties"]["recipeId"]["enum"] == ["r1"]  # body là mảng ở cấp ngoài cùng
    assert sc["Part"]["properties"]["itemId"]["enum"] == ["i1", "i2"]  # anyOf bọc mảng $ref
    assert n_path == 4 and n_body == 5


def test_che_do_example_khong_gan_enum():
    spec = json.loads(json.dumps(S))
    stscan.inject_real_ids(spec, IDS)
    prm = spec["paths"]["/api/items/{item_id}"]["get"]["parameters"][0]
    assert prm["example"] == "i1" and "enum" not in prm["schema"]
    assert "enum" not in spec["components"]["schemas"]["In"]["properties"]["recipeId"]


class FakeTool:
    def __init__(self, out_dir):
        self.out_dir, self.cmds = out_dir, []

    def sh(self, cmd, timeout=None):
        self.cmds.append(cmd)
        if cmd.startswith("kit st-triage"):
            (Path(self.out_dir) / "triage.json").write_text(json.dumps({"groups": []}))
        return 0, "ok"


def test_run_scanner_surface_truoc_va_luot_stateful(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    tool = FakeTool(tmp_path)
    run_scanner(led, tool, "c1", {"minutes_per_area": 1, "stateful_minutes": 1}, None, "d")
    assert tool.cmds[0] == "kit surface"
    scans = [c for c in tool.cmds if c.startswith("kit st-scan")]
    assert scans and all("--real-ids enum" in c for c in scans)
    stateful = [c for c in scans if "--phases stateful" in c]
    assert len(stateful) == len(scans) // 2 and all("-stateful " in c for c in stateful)
    # tắt cả hai: không surface, không stateful, --real-ids off (hành vi F17)
    led2 = Ledger(tmp_path / "l2.db")
    led2.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led2, "d", SPEC)
    tool2 = FakeTool(tmp_path)
    run_scanner(led2, tool2, "c1", {"real_ids": False, "stateful_minutes": 0}, None, "d")
    assert "kit surface" not in tool2.cmds and not any("stateful" in c for c in tool2.cmds)
    assert all("--real-ids off" in c for c in tool2.cmds if c.startswith("kit st-scan"))
