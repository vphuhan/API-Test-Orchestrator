"""Fake reviewer: chạy trong container session, không gọi model (docs/features/F15-reviewer.md).

Đọc lô ở /work/task/task.json, chấp nhận mọi finding có `checks.status` khác `mismatch`, loại phần còn lại. Ghi
/work/out/review.json, in một dòng `result` giống stream-json để runner đọc chi phí (0).
"""
import json

task = json.load(open("/work/task/task.json"))
out = []
for f in task["findings"]:
    ok = ((f.get("checks") or {}).get("status") or {}).get("result") != "mismatch"
    out.append({"id": f["id"], "verdict": "accept" if ok else "reject", "classification": "api_bug" if ok else "test_error",
                "confidence": "high", "merge_with": [], "reason": "fake reviewer: theo kết quả kiểm của Verifier"})
json.dump(out, open("/work/out/review.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0, "num_turns": 1}), flush=True)
