"""Grader (02/12/2026): chạy oracle lỗi cài sẵn trên traffic của lượt chạy trên image gốc (không có lỗi cài sẵn).
Rule nào kích hoạt ở đây là dương tính giả. In số request chạm và kích hoạt mỗi rule; chi tiết request kích hoạt ở
planted/check/oracle-fp.json.

    python3 eval/private/vikunja-eval/planted/tools/oracle_fp.py vikunja-1 vikunja-2-k2scan
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "eval/harness"))
import blind_grade  # noqa: E402

s = importlib.util.spec_from_file_location("o", ROOT / "eval/private/vikunja-eval/oracle/oracle.py")
o = importlib.util.module_from_spec(s)
s.loader.exec_module(o)
out = {}
for run in sys.argv[1:]:
    tr = blind_grade.load_traffic([ROOT / "eval/results" / run / "vikunja-eval" / "traffic.jsonl"])
    byid = {e["id"]: e for e in tr}
    print(run, len(tr), "request")
    out[run] = {}
    for b in o.BUGS:
        r = b["classify"](tr)
        if r["touched"] or r["triggered"]:
            print(f"  {b['id']}: chạm {len(r['touched'])}, kích hoạt {len(r['triggered'])}")
        if r["triggered"]:
            out[run][b["id"]] = [{k: byid[i].get(k) for k in ("method", "target", "status")} | {
                "req": str(byid[i].get("req_body"))[:300], "resp": str(byid[i].get("resp_body"))[:300]}
                for i in r["triggered"][:5]]
(ROOT / "eval/private/vikunja-eval/planted/check/oracle-fp.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
