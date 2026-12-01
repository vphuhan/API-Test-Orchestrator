"""Grader: xem nhanh mô tả spec của các operation và trường liên quan tới lỗi cài sẵn."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
s = json.loads((ROOT / "eval/cases/vikunja-eval/agent_input/openapi.json").read_text())
P = s["paths"]
D = s.get("definitions") or s.get("components", {}).get("schemas")
for arg in sys.argv[1:]:
    if " " in arg:
        m, p = arg.split(" ", 1)
        o = P.get(p, {}).get(m.lower())
        if not o:
            print("MISSING", arg)
            continue
        print(m, p, o.get("tags"), "|", o.get("summary"), "|", (o.get("description") or "")[:300])
        print("   resp:", {k: v.get("description") for k, v in o["responses"].items()})
    else:
        d, f = arg.split(".", 2)[0] + "." + arg.split(".")[1], arg.split(".")[2]
        print(d, f, (D.get(d) or {}).get("properties", {}).get(f))
