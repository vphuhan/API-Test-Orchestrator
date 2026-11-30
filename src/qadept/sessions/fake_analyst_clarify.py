"""Fake Analyst trả lời clarification (F46): chạy trong container session, không gọi model.

Chọn theo số của mã clarification (ổn định giữa các task): số chia 3 dư 1 thì `answered` với một dòng của
`/work/input/service.md` (câu trích nguyên văn, kind docs); dư 2 thì `lead` dẫn `input/<spec>:1`; dư 0 thì `unanswered`
với câu hỏi viết lại. In một dòng `result` để runner đọc chi
phí 0.
"""
import json
import os
from pathlib import Path

task = json.load(open("/work/task/task.json"))
inp = Path("/work/input")
quote = line = None
svc = inp / "service.md"
if svc.exists():
    for i, s in enumerate(svc.read_text(errors="replace").splitlines(), 1):
        s = s.strip()
        if len(s) >= 40 and not s.startswith("#") and "`" not in s and "*" not in s:
            quote, line = s[:120].rsplit(" ", 1)[0], i
            break
spec = os.environ.get("SPEC_NAME", "openapi.json")
rows = []
for c in task["clarifications"]:
    n = int(c["id"][2:]) % 3
    if n == 1 and quote:
        rows.append({"id": c["id"], "status": "answered", "rule": "fake: theo service.md", "quote": quote,
                     "source": f"input/service.md:{line}", "kind": "docs"})
    elif n == 2:
        rows.append({"id": c["id"], "status": "lead", "rule": "fake: thử như operation anh em",
                     "lead": {"source": f"input/{spec}:1", "note": "fake lead"}})
    else:
        rows.append({"id": c["id"], "status": "unanswered", "question": f"fake: ai được gọi {c['resource']}?",
                     "searched": ["input/service.md"]})
Path("/work/out/answers.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0, "num_turns": 1}), flush=True)
