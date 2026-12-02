"""Fake Manager (F22): không gọi model. Area còn nhiều unit chưa làm nhất được ưu tiên 5, area không còn unit chưa làm
thì `deprioritize`; không pause. In một dòng `result` để runner đọc chi phí 0."""
import json

task = json.load(open("/work/task/task.json"))
todo = {a["id"]: a["units"].get("ready", 0) + a["units"].get("in_progress", 0) for a in task["areas"]}
top = max(todo, key=todo.get) if todo else None
plan = {"areas": [{"id": a, "action": "continue" if n else "deprioritize", "priority": 5 if a == top else 3,
                   "reason": f"fake: {n} unit còn lại"} for a, n in todo.items()],
        "note": "fake manager plan"}
open("/work/out/plan.json", "w").write(json.dumps(plan))
print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0, "num_turns": 1}), flush=True)
