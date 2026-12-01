#!/usr/bin/env python3
"""Grader (02/12/2026): ghi `evidence` cho card upstream của vikunja-eval từ catalog/upstream-evidence.json. 0 token.

    python3 eval/private/vikunja-eval/tools/apply_upstream_evidence.py

Ghi vào cả upstream-cards.json và upstream-candidates.json (để `upstream_repro_check.py write` giữ evidence).
Card không có finding khớp giữ `evidence: []`. Mỗi phần tử: {run, finding, test, status} như miss_lib dùng; khóa `blind`
là id finding trong chấm mù precision-0112 (truy vết, miss_lib bỏ qua).
"""
import json
from pathlib import Path

CAT = Path(__file__).resolve().parents[1] / "catalog"
ev = json.loads((CAT / "upstream-evidence.json").read_text())["evidence"]
for name in ("upstream-cards.json", "upstream-candidates.json"):
    f = CAT / name
    data = json.loads(f.read_text())
    n = 0
    for c in data:
        if not isinstance(c, dict) or not str(c.get("id", "")).startswith("UP-"):
            continue
        c["evidence"] = ev.get(c["id"], [])
        n += bool(c["evidence"])
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    print(f"{name}: {n} card có evidence")
