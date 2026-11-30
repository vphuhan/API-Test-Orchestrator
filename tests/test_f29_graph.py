"""L0 cho F29 phần 1: cạnh nối giữa area và gộp theo cạnh (docs/features/F29-cross-area.md mục 3, tiêu chí 1)."""
from qadept.planning import areas as ar
from qadept.planning.spec import Operation


def _op(m, path, tag, body=(), resp=()):
    return Operation(m, path, (tag,), True, tuple(body), tuple(resp))


OPS = [_op("GET", "/api/orders", "Orders"), _op("POST", "/api/orders", "Orders", body=("productId", "groupId")),
       _op("GET", "/api/orders/{id}", "Orders"), _op("PUT", "/api/orders/{id}", "Orders"),
       _op("DELETE", "/api/orders/{id}", "Orders"), _op("GET", "/api/orders/{id}/lines", "Orders"),
       _op("GET", "/api/products", "Catalog: Products"), _op("POST", "/api/products", "Catalog: Products"),
       _op("GET", "/api/products/{id}", "Catalog: Products"),
       _op("GET", "/api/tags", "Catalog: Tags"), _op("POST", "/api/tags", "Catalog: Tags"),
       _op("GET", "/api/tags/{id}", "Catalog: Tags"), _op("PUT", "/api/tags/{id}", "Catalog: Tags"),
       _op("DELETE", "/api/tags/{id}", "Catalog: Tags"), _op("GET", "/api/tags/{id}/x", "Catalog: Tags")]


def test_canh_noi_theo_truong_tham_chieu_khong_theo_truong_pham_vi():
    b = ar.build(OPS)
    em = ar.edges(OPS, b)
    assert em.get(("catalog-products", "orders"), 0) >= 1
    assert all("group" not in k[0] + k[1] for k in em)
    assert ar.edges(OPS, b) == em            # tất định


def test_area_nho_le_loi_gop_vao_area_co_canh_noi():
    b = ar.build(OPS)
    em = ar.edges(OPS, b)
    old, new = ar.size(b), ar.size(b, OPS)
    where = {pp: fid for fid, a in new.items() for pp in a["parts"]}
    assert where["catalog-products"] == where["orders"]          # cạnh nối thắng cùng họ
    assert ar.cut_edges(em, new) <= ar.cut_edges(em, old)
    assert sorted(o for a in new.values() for o in a["operations"]) == sorted(o.subject for o in OPS)
