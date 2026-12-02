"""Scorecard mỗi lượt (docs/SCORECARD-TEMPLATE.md, eval/harness/scorecard.py)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval" / "harness"))

import bench_lib  # noqa: E402
import scorecard  # noqa: E402

from test_dispatcher import ok, setup  # noqa: E402

TPL = """<!--
chú thích
-->
# Scorecard: `<run-id>`

## 2. Kết quả chính

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Upstream fixed bug caught | … | đn | n |
| Precision | … | đn | n |

## 7. Trạng thái chấm

| Bước | Đã chạy | Ghi chú |
| --- | --- | --- |
| `upstream_check.py` | có / chưa | |

## 8. So với đối chứng

| Độ đo | Đối chứng (… lượt) | Lượt này | Hiệu | Khoảng tin 90% |
| --- | --- | --- | --- | --- |
| Upstream fixed bug caught | … | … | … | … |
"""


def test_fill_dien_dung_cot_va_muc():
    out = scorecard.fill(TPL, {"Upstream fixed bug caught": "9"}, {"`upstream_check.py`": ("có", "nhãn x")},
                         {"Upstream fixed bug caught": ["1,0 (3 lượt)", "9,0", "+8,0", "[7,0; 9,0]"]})
    assert "<!--" not in out and "chú thích" not in out
    assert "| Upstream fixed bug caught | 9 | đn | n |" in out
    assert "| Precision | … | đn | n |" in out                         # không có số: giữ …
    assert "| `upstream_check.py` | có | nhãn x |" in out
    assert "| Upstream fixed bug caught | 1,0 (3 lượt) | 9,0 | +8,0 | [7,0; 9,0] |" in out  # mục 8 chỉ lấy compare
    assert scorecard._n(0.125, 2) == "0,12" or scorecard._n(0.125, 2) == "0,13"


def test_build_tren_luot_gia(tmp_path, monkeypatch):
    monkeypatch.setattr(bench_lib, "RESULTS", tmp_path)
    run_dir = tmp_path / "r1" / "case"
    led, be, d, _ = setup(run_dir / "ws", [ok], task_units=4)
    assert d.run(sleep=lambda s: None, max_steps=20)
    led.conn.commit()  # setup() ghi ledger ở `<run>/<case>/ws/ledger.db`, đúng chỗ scorecard đọc
    (run_dir / "qadept.json").write_text(json.dumps({"areas": [], "aspects": ["K3"], "sandbox": {"model": "m"}}))
    text, data = scorecard.build("case", "r1")
    assert "# Scorecard: `r1`" in text
    assert "| Total finding | 0 |" in text and "| Reported finding | 0 |" in text
    assert "| Upstream fixed bug caught | … |" in text                 # chưa có upstream_check
    assert "| `upstream_check.py` | chưa |" in text
    assert "Scanner tắt" in text and "Unit theo trạng thái | passed 7" in text
    assert data["ledger"]["runs"] == 1
