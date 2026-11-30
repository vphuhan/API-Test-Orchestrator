"""L0 cho F25 phần 2: snapshot, diff, basis, stale (docs/features/F25-incremental.md mục 3)."""
import copy
import json

from qadept import incremental as inc
from qadept.ledger.events import Ledger


def _spec(extra_param=False, drop=False, new_op=False):
    s = {"openapi": "3.0.0", "paths": {
        "/api/items": {"get": {"responses": {"200": {"description": "ok"}}},
                       "post": {"requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Item"}}}},
                                "responses": {"201": {"description": "x"}}}},
        "/api/items/{id}": {"get": {"parameters": [{"name": "id", "in": "path"}], "responses": {"200": {}}},
                            "delete": {"responses": {"204": {}}}},
    }, "components": {"schemas": {"Item": {"type": "object", "properties": {"name": {"type": "string"}}}}}}
    if extra_param:
        s["components"]["schemas"]["Item"]["properties"]["owner"] = {"type": "string"}
    if drop:
        del s["paths"]["/api/items/{id}"]["delete"]
    if new_op:
        s["paths"]["/api/tags"] = {"get": {"responses": {"200": {}}}}
    return s


def _env(tmp_path):
    repo, docs, inp, ws = (tmp_path / x for x in ("repo", "docs", "input", "ws"))
    for d in (repo / "app", docs, inp, ws / "area-maps"):
        d.mkdir(parents=True)
    (repo / "app" / "items.py").write_text("def create(): pass\n")
    (repo / "app" / "other.py").write_text("x = 1\n")
    (docs / "guide.md").write_text("Only the owner can delete an item.\n")
    led = Ledger(ws / "ledger.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    ops = ["GET /api/items", "POST /api/items", "GET /api/items/{id}", "DELETE /api/items/{id}"]
    led.append("area.created", "p", {"id": "items", "name": "items", "operations": ops})
    (ws / "area-maps" / "items.md").write_text("Code: `app/items.py` (create).\n")
    led.append("expectation.added", "a", {"id": "E1", "quote": "Only the owner can delete an item.",
                                           "source_path": "docs/guide.md", "kind": "docs"})
    for uid, subj, asp, exp in (("u1", "POST /api/items", "K2", None), ("u2", "DELETE /api/items/{id}", "K3", "E1"),
                                ("u3", "/api/items", "K5", None)):
        led.append("unit.created", "p", {"id": uid, "area": "items", "subject_kind": "operation" if " " in subj
                                         else "resource", "subject": subj, "aspect": asp, "expectation": exp,
                                         "origin": "skeleton"})
    roots = {"repo": str(repo), "docs": str(docs), "input": str(inp)}
    return led, roots, ws, repo, docs


def test_spec_hash_bo_qua_mo_ta_va_theo_ref():
    a, b = _spec(), _spec()
    b["paths"]["/api/items"]["get"]["description"] = "đổi mô tả"
    assert inc.spec_ops(a) == inc.spec_ops(b)
    c = inc.spec_ops(_spec(extra_param=True))
    assert c["POST /api/items"] != inc.spec_ops(a)["POST /api/items"] and c["GET /api/items"] == inc.spec_ops(a)["GET /api/items"]


def test_basis_va_stale_theo_spec_file_cau_trich(tmp_path):
    led, roots, ws, repo, docs = _env(tmp_path)
    old = inc.take(led, _spec(), roots, ws, "1.0")
    assert old["area_files"]["items"] == ["app/items.py"]
    assert set(old["units"]["u3"]["ops"]) == {"GET /api/items", "POST /api/items", "GET /api/items/{id}",
                                              "DELETE /api/items/{id}"}
    assert old["expectations"]["E1"]["present"] is True
    # Không đổi gì: không unit nào bị ảnh hưởng
    assert inc.impact(old, inc.diff(old, inc.take(led, _spec(), roots, ws, "1.0"))) == {}
    # Spec đổi schema của POST: u1 và u3 stale; u2 không
    d = inc.diff(old, inc.take(led, _spec(extra_param=True), roots, ws, "1.1"))
    aff = inc.impact(old, d)
    assert set(aff) == {"u1", "u3"} and aff["u1"][0] == "stale"
    # File code trong basis đổi: mọi unit của area stale
    (repo / "app" / "items.py").write_text("def create(): return 1\n")
    aff = inc.impact(old, inc.diff(old, inc.take(led, _spec(), roots, ws, "1.1")))
    assert set(aff) == {"u1", "u2", "u3"}
    (repo / "app" / "items.py").write_text("def create(): pass\n")
    # File code ngoài basis đổi: không ảnh hưởng (area có basis)
    (repo / "app" / "other.py").write_text("x = 2\n")
    assert inc.impact(old, inc.diff(old, inc.take(led, _spec(), roots, ws, "1.1"))) == {}
    # Câu trích mất: u2 stale
    (docs / "guide.md").write_text("Anyone can delete.\n")
    d = inc.diff(old, inc.take(led, _spec(), roots, ws, "1.1"))
    assert d["expectations_missing"] == ["E1"] and set(inc.impact(old, d)) == {"u2"}


def test_operation_bi_xoa_thanh_dropped_va_apply(tmp_path):
    led, roots, ws, *_ = _env(tmp_path)
    old = inc.take(led, _spec(), roots, ws)
    d = inc.diff(old, inc.take(led, _spec(drop=True, new_op=True), roots, ws))
    assert d["ops"]["added"] == ["GET /api/tags"] and d["ops"]["removed"] == ["DELETE /api/items/{id}"]
    aff = inc.impact(old, d)
    assert aff["u2"][0] == "dropped" and "u3" not in aff   # u3 còn operation khác
    n = inc.apply(led, aff, "c1")
    assert n == {"stale": 0, "dropped": 1}
    assert led.one("SELECT status FROM units WHERE id = 'u2'")["status"] == "dropped"


def test_basis_thieu_thi_ca_area_stale(tmp_path):
    led, roots, ws, repo, _ = _env(tmp_path)
    (ws / "area-maps" / "items.md").write_text("không nhắc file nào\n")
    old = inc.take(led, _spec(), roots, ws)
    (repo / "app" / "other.py").write_text("x = 3\n")
    aff = inc.impact(old, inc.diff(old, inc.take(led, _spec(), roots, ws)))
    assert set(aff) == {"u1", "u2", "u3"}
    n = inc.apply(led, aff, "c1")
    assert n["stale"] == 3
    assert {r["status"] for r in led.query("SELECT status FROM units")} == {"ready"}   # về ready cho run sau
    assert led.one("SELECT COUNT(*) AS n FROM events WHERE kind = 'unit.status' AND payload LIKE '%stale%'")["n"] == 3


def test_save_load(tmp_path):
    led, roots, ws, *_ = _env(tmp_path)
    sid, p = inc.save(led, inc.take(led, _spec(), roots, ws, "1.0"), ws, "c1")
    sid2, snap = inc.load(ws)
    assert sid == sid2 == "S001" and snap["version"] == "1.0"
    led.rebuild()
