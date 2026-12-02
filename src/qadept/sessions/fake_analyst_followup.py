"""Fake Analyst vòng hai (F40): chạy trong container session, không gọi model.

Mỗi finding trong task sinh một unit K4 trên operation cuối của area (không có expectation, `followup_of` là mã
finding); thêm một unit `gap` trên operation đầu. In một dòng `result` để runner đọc chi phí 0.
"""
import json

task = json.load(open("/work/task/task.json"))
ops = task["area"]["operations"]
aspect = "K4" if "K4" in task["aspects"] else task["aspects"][0]
units = [{"subject": ops[-1], "aspect": aspect, "expectation": None, "risk": "high", "followup_of": f["id"],
          "hypothesis": f"fake follow-up of {f['id']}: same flaw on a sibling operation"} for f in task["findings"]]
units.append({"subject": ops[0], "aspect": aspect, "expectation": None, "risk": "medium", "followup_of": "gap",
              "hypothesis": "fake follow-up gap"})
open("/work/out/expectations.jsonl", "w").write("")
open("/work/out/units.jsonl", "w").write("\n".join(json.dumps(u) for u in units) + "\n")
open("/work/out/followup.md", "w").write(f"# follow-up {task['area']['id']}\n\n{len(task['findings'])} finding\n")
print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0, "num_turns": 1}), flush=True)
