"""F04: area và skeleton unit (docs/features/F04-skeleton-units.md)."""
import json
from collections import Counter
from pathlib import Path

import pytest

from qadept.ledger import Ledger
from qadept.planning import areas, plan_skeleton, spec as specmod, units

FIX = Path(__file__).parent / "fixtures" / "specs"

MINI = {
    "openapi": "3.0.0",
    "components": {"securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}}},
    "security": [{"bearer": []}],
    "paths": {
        "/api/items": {"get": {"tags": ["Items"]}, "post": {"tags": ["Items"]}},
        "/api/items/{id}": {"get": {"tags": ["Items"]}, "patch": {"tags": ["Items"]}, "delete": {"tags": ["Items"]}},
        "/api/items/{id}/archive": {"post": {"tags": ["Items"]}},
        "/api/public/info": {"get": {"tags": ["Info"], "security": []}},
        "/api/logs": {"get": {"tags": ["Logs"]}},                 # không có POST: không phải resource
        "/api/notes": {"post": {}},                               # không tag
        "/api/notes/{nid}": {"get": {}, "put": {}},
    },
}


def test_moi_operation_dung_mot_area():
    ops = specmod.operations(MINI)
    built = areas.build(ops)
    flat = [s for a in built.values() for s in a["operations"]]
    assert sorted(flat) == sorted(o.subject for o in ops) and len(flat) == len(set(flat))
    assert set(built) == {"items", "info", "logs", "path-notes"}


def test_k3_k5_tren_spec_nho():
    ops = specmod.operations(MINI)
    items = [o for o in ops if o.tags == ("Items",)]
    us = units.skeleton("d", "items", items)
    k3 = sorted(u["subject"] for u in us if u["aspect"] == "K3")
    k5 = [u["subject"] for u in us if u["aspect"] == "K5"]
    assert k3 == ["DELETE /api/items/{id}", "GET /api/items", "GET /api/items/{id}", "PATCH /api/items/{id}",
                  "POST /api/items", "POST /api/items/{id}/archive"]
    assert k5 == ["/api/items"]
    info = [o for o in ops if o.tags == ("Info",)]
    assert units.skeleton("d", "info", info) == []        # security: [] thì không có K3
    notes = [o for o in ops if not o.tags]
    assert [u["subject"] for u in units.skeleton("d", "n", notes, ("K5",))] == ["/api/notes"]


def test_chay_lai_cung_ma_khong_event_thua(tmp_path):
    led = Ledger(tmp_path / "l.db")
    r1 = plan_skeleton(led, "d", MINI, ["items"])
    n_events = len(led.query("SELECT seq FROM events"))
    r2 = plan_skeleton(led, "d", MINI, ["items"])
    assert r1["new_units"] == 7 and r2["new_units"] == 0
    assert len(led.query("SELECT seq FROM events")) == n_events
    assert {r["status"] for r in led.query("SELECT status FROM units")} == {"ready"}
    assert len(led.query("SELECT id FROM areas")) == 1
    led.close()


def test_area_la_thi_bao_loi(tmp_path):
    led = Ledger(tmp_path / "l.db")
    with pytest.raises(ValueError):
        plan_skeleton(led, "d", MINI, ["khong-co"])
    led.close()


def test_spec_that_cua_case(tmp_path):
    spec = json.loads((FIX / "case1-openapi.json").read_text())
    ops = specmod.operations(spec)
    built = areas.build(ops)
    assert sum(len(a["operations"]) for a in built.values()) == len(ops)
    led = Ledger(tmp_path / "l.db")
    r = plan_skeleton(led, "d", spec)
    by_aspect = Counter(a for (_, a), n in r["counts"].items() for _ in range(n))
    print(f"\n{len(ops)} operation ({sum(o.secured for o in ops)} có bảo vệ), {len(built)} area, unit: {dict(by_aspect)}")
    secured = sum(1 for o in ops if o.secured)
    assert by_aspect["K3"] == secured < len(ops)   # có endpoint công khai
    assert by_aspect["K5"] > 0
    assert r["new_units"] == sum(by_aspect.values())
    led.close()
