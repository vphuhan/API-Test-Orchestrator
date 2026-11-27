"""Chống overfit (CLAUDE.md): code của qadept không chứa tên riêng của case hay dự án đích."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# tên project trong eval/cases/*/case.yaml, cộng tên dự án đích
NAMES = set() | {p.name.split("-")[0] for p in (ROOT / "eval" / "cases").iterdir() if p.is_dir()}


def test_khong_co_ten_case_trong_qadept():
    hits = []
    files = [*(ROOT / "src" / "qadept").rglob("*.py"), *(ROOT / "src" / "qadept").rglob("*.md")]
    for f in files:
        text = f.read_text(errors="replace").lower()
        hits += [f"{f.relative_to(ROOT)}: {n}" for n in NAMES if re.search(rf"\b{re.escape(n)}\b", text)]
    assert not hits, hits
