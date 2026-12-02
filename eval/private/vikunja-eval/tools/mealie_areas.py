"""Grader (02/12/2026, phần C): đếm lỗi cài sẵn của mealie-multi-eval theo area (tag spec) để chọn 4-6 area cho holdout."""
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
P = ROOT / "eval/private/mealie-multi-eval"
cards = json.loads((P / "catalog/planted-cards.json").read_text())
spec = json.loads((P / "openapi-snapshot.json").read_text())
tag = {}
for p, ops in spec["paths"].items():
    for m, o in ops.items():
        if isinstance(o, dict) and o.get("tags"):
            tag[m.upper() + " " + p] = o["tags"][0]
by_card, by_ops = defaultdict(set), defaultdict(set)
for c in cards:
    by_card[c["area"]].add(c["id"])
    for t in {tag.get(op, "?") for op in c["operations"]} | {c["area"]}:
        by_ops[t].add(c["id"])
print("theo area của card:", sorted(((len(v), k) for k, v in by_card.items()), reverse=True))
print("theo area của card hoặc tag operation:", sorted(((len(v), k) for k, v in by_ops.items()), reverse=True))
