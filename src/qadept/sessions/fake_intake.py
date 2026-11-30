"""Fake intake: không gọi model (docs/features/F22-intake.md, F45).

Run brief (task có `history`): phạm vi là các area trong history, một mục focus, reopen unit dở đầu tiên.
Không có history: brief cho area đầu tiên. In một dòng `result` để runner đọc chi phí 0."""
import json

task = json.load(open("/work/task/task.json"))
hist = task.get("history")
if hist:
    areas = sorted(hist.get("areas") or {}) or [task["areas"][0]["id"]]
    opened = [u["unit"] for a in (hist.get("areas") or {}).values() for u in a.get("open_units") or []]
    brief = {"intent": f"fake run: {task['request']}", "scope": {"areas": areas, "operations": []}, "rules": [],
             "accounts": [], "out_of_scope": ["already reported findings"], "questions": [],
             "focus": [{"text": "fake focus", "reason": "fake"}],
             "reopen": [{"id": opened[0], "reason": "fake retry"}] if opened else []}
else:
    brief = {"intent": f"fake: {task['request']}", "scope": {"areas": [task["areas"][0]["id"]], "operations": []},
             "rules": [], "accounts": [], "out_of_scope": [], "questions": []}
open("/work/out/brief.json", "w").write(json.dumps(brief))
print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0, "num_turns": 1}), flush=True)
