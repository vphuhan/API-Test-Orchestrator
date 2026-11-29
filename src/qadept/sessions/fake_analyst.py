"""Fake analyst: chạy trong container session, không gọi model (docs/features/F13-analyst.md).

Viết area map ngắn; lấy dòng đủ dài đầu tiên của /work/input/service.md làm expectation đúng nguyên văn, thêm một
expectation bịa (ingest phải bỏ); một unit K7 trên operation đầu của area. In một dòng `result` để runner đọc chi phí 0.
"""
import json
import os

task = json.load(open("/work/task/task.json"))
ops = task["area"]["operations"]
line, n = None, 0
for i, t in enumerate(open("/work/input/service.md", errors="replace"), 1):
    if len(t.strip()) >= 40:
        line, n = t.strip(), i
        break
open("/work/out/area-map.md", "w").write(f"# {task['area']['name']}\n\n" + "\n".join(f"- {o}" for o in ops) + "\n")
exps = [{"quote": line, "source": f"input/service.md:{n}", "kind": "docs"},
        {"quote": "This sentence does not exist in any source file at all.", "source": "input/service.md:1", "kind": "docs"}]
units = [{"subject": ops[0], "aspect": "K7", "expectation": 0, "hypothesis": "fake", "risk": "high"},
         {"subject": ops[0], "aspect": "K7", "expectation": 1, "hypothesis": "fake bịa", "risk": "low"}]
# F30: nguồn mount theo tên ở /work/docs/<tên>: thêm một expectation từ file văn bản đầu tiên có dòng đủ dài
docs = "/work/docs"
found = None
for root, _dirs, files in sorted(os.walk(docs)) if os.path.isdir(docs) else []:
    for f in sorted(files):
        if found:
            break
        path = os.path.join(root, f)
        for i, t in enumerate(open(path, errors="replace"), 1):
            if len(t.strip()) >= 40 and "<" not in t:
                found = (os.path.relpath(path, "/work"), i, t.strip())
                break
if found:
    exps.append({"quote": found[2], "source": f"{found[0]}:{found[1]}", "kind": "docs"})
    units.append({"subject": ops[-1], "aspect": "K7", "expectation": len(exps) - 1, "hypothesis": "fake docs",
                  "risk": "medium"})
open("/work/out/expectations.jsonl", "w").write("\n".join(json.dumps(e) for e in exps) + "\n")
open("/work/out/units.jsonl", "w").write("\n".join(json.dumps(u) for u in units) + "\n")
print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0, "num_turns": 1}), flush=True)
