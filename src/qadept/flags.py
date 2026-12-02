"""Cờ tính năng trong prompt và kit (docs/features/F43-standard-invariants.md mục 2.5).

Đoạn `<!--if:<cờ>-->...<!--endif-->` chỉ giữ khi cờ bật; `<!--ifnot:<cờ>-->...<!--endif-->` chỉ giữ khi cờ tắt.
Không lồng nhau. Render xong không còn marker, nên agent không thấy cờ."""
import re
import shutil
from pathlib import Path

BLOCK = re.compile(r"<!--(if|ifnot):([a-z_]+)-->(.*?)<!--endif-->", re.S)


def flags_of(cfg):
    return {"standards": bool(cfg.get("standards", False)),  # F43, mặc định tắt
            "relation": bool((cfg.get("relation_units") or {}).get("enabled")),  # F52, mặc định tắt
            "boundary": bool((cfg.get("boundary_units") or {}).get("enabled")),  # F53, mặc định tắt
            "sequence": bool((cfg.get("sequence_units") or {}).get("enabled")),  # F55, mặc định tắt
            "runs": bool(cfg.get("_multi_run", False)),  # F45: bật khi campaign có từ run thứ hai
            "clarify": bool(cfg.get("clarify", False))}  # F46, mặc định tắt


def render(text, flags):
    return BLOCK.sub(lambda m: m.group(3) if bool(flags.get(m.group(2))) == (m.group(1) == "if") else "", text)


def render_kit(src, dest, flags):
    """Chép kit sang `dest`, render file .md; bỏ `standards/` khi cờ `standards` tắt. Trả `dest`."""
    src, dest = Path(src), Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    ignore = shutil.ignore_patterns("__pycache__", *([] if flags.get("standards") else ["standards"]))
    shutil.copytree(src, dest, ignore=ignore)
    for p in dest.rglob("*.md"):
        t = p.read_text()
        if "<!--if" in t:
            p.write_text(render(t, flags))
    return dest
