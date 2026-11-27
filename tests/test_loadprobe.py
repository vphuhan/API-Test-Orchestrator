"""F02: luật đề xuất của `kit load-probe` (docs/features/F02-load-probe.md)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agent_kit" / "lib"))

import loadprobe  # noqa: E402


def row(n, p95, rps, errors=0):
    return {"threads": n, "p95_ms": p95, "rps": rps, "errors": errors}


def test_lui_mot_muc_khi_muc_tren_sap():
    # số đo thật trên Mealie 27/11 (eval/results/verify-f02-161042): 16 luồng sập
    rows = [row(1, 63.1, 19.0), row(2, 61.3, 37.9), row(4, 69.3, 76.6), row(8, 134.9, 88.4),
            row(16, 30026.0, 6.2, errors=16)]
    assert loadprobe.recommend(rows, 1000) == (4, 61.3)


def test_con_tang_thi_lay_muc_lon_nhat():
    rows = [row(1, 60, 19), row(2, 61, 39), row(4, 66, 74), row(8, 91, 128), row(16, 150, 230)]
    assert loadprobe.recommend(rows, 1000) == (16, 184.0)


def test_bao_hoa_som():
    # thông lượng gần như phẳng từ 2 luồng: lấy 2
    rows = [row(1, 14, 125), row(2, 18, 186), row(4, 33, 203), row(8, 71, 180)]
    assert loadprobe.recommend(rows, 1000) == (2, 148.8)


def test_khong_muc_nao_tot():
    assert loadprobe.recommend([row(1, 5000, 1)], 1000) == (1, None)
