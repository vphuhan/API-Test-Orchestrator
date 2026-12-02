"""Fake Analyst xuyên area (F29): không gọi model. Mỗi cạnh nối (tối đa 3) sinh một unit K6 trên operation đầu của
area thứ hai, `related_areas` là hai area của cạnh. In một dòng `result` để runner đọc chi phí 0."""
import json

task = json.load(open("/work/task/task.json"))
by_id = {a["id"]: a for a in task["areas"]}
aspect = "K6" if "K6" in task["aspects"] else task["aspects"][0]
units = []
for e in task["edges"][:3]:
    a, b = e["areas"]
    if by_id.get(b, {}).get("operations"):
        units.append({"subject": by_id[b]["operations"][0], "aspect": aspect, "expectation": None, "risk": "medium",
                      "related_areas": [a, b], "hypothesis": f"fake cross-area: reference from {a} into {b}"})
if not units and len(task["areas"]) >= 2 and task["areas"][1]["operations"]:
    units.append({"subject": task["areas"][1]["operations"][0], "aspect": aspect, "expectation": None, "risk": "low",
                  "related_areas": [task["areas"][0]["id"], task["areas"][1]["id"]], "hypothesis": "fake cross-area gap"})
open("/work/out/expectations.jsonl", "w").write("")
open("/work/out/units.jsonl", "w").write("\n".join(json.dumps(u) for u in units) + ("\n" if units else ""))
open("/work/out/followup.md", "w").write(f"# cross-area\n\n{len(task['edges'])} cạnh\n")
print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0, "num_turns": 1}), flush=True)
