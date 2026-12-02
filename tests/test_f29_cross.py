"""L0 cho F29 phần 2: task Analyst xuyên area (docs/features/F29-cross-area.md mục 3, tiêu chí 3 phần code)."""
import json

from qadept.ledger.events import Ledger
from qadept.roles import analyst, cross


def _led(tmp_path, mapped=("orders", "products")):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    led.append("area.created", "p", {"id": "orders", "name": "Orders",
                                     "operations": ["POST /api/orders", "GET /api/orders/{id}"]})
    led.append("area.created", "p", {"id": "products", "name": "Products",
                                     "operations": ["DELETE /api/products/{id}", "GET /api/products/{id}"]})
    for a in mapped:
        p = tmp_path / f"{a}.md"
        p.write_text(f"# {a}\n")
        led.append("area.mapped", "a", {"id": a, "map_path": str(p), "task": "t0"})
    return led


def test_chi_tao_mot_task_khi_moi_area_da_co_map(tmp_path):
    led = _led(tmp_path, mapped=("orders",))
    assert cross.make_cross_task(led, "c1", {"usd": 1}) == []
    p = tmp_path / "products.md"
    p.write_text("# p\n")
    led.append("area.mapped", "a", {"id": "products", "map_path": str(p), "task": "t1"})
    (tid,) = cross.make_cross_task(led, "c1", {"usd": 1})
    assert cross.make_cross_task(led, "c1", {"usd": 1}) == []
    task = cross.build_cross_task(led, tid, ("K3", "K4", "K5", "K6"))
    assert task["aspects"] == ["K4", "K5", "K6"] and set(task["_files"]) == {"maps/orders.md", "maps/products.md"}
    assert task["op_area"]["DELETE /api/products/{id}"] == "products" and task["cross"]


def test_ingest_gan_unit_ve_area_so_huu(tmp_path):
    led = _led(tmp_path)
    (tid,) = cross.make_cross_task(led, "c1", {"usd": 1})
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = cross.build_cross_task(led, tid, ("K4", "K5", "K6"))
    out = tmp_path / "out"
    out.mkdir()
    (out / "expectations.jsonl").write_text("")
    (out / "units.jsonl").write_text("\n".join(json.dumps(u) for u in [
        {"subject": "DELETE /api/products/{id}", "aspect": "K6", "expectation": None, "risk": "high",
         "related_areas": ["orders", "products"], "hypothesis": "xóa product còn order tham chiếu"},
        {"subject": "GET /api/nowhere", "aspect": "K6", "expectation": None, "hypothesis": "ngoài"}]) + "\n")
    r = analyst.ingest_analyst(led, task, out, {"input": str(tmp_path)}, "d", tmp_path / "maps", followup=True)
    assert r["ok"] and r["units"] == 1 and r["dropped_units"] == 1
    u = led.one("SELECT area, basis, status FROM units WHERE subject = 'DELETE /api/products/{id}'")
    assert u["area"] == "products" and json.loads(u["basis"])["cross"] == ["orders", "products"]
    assert led.one("SELECT 1 AS x FROM events WHERE kind = 'campaign.cross_analyzed'")
    led.rebuild()
