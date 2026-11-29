#!/usr/bin/env python3
"""Chấm lượt trên VAmPI bằng code (0 token): finding accepted hoặc verified ghép với lỗi công bố theo operation của bước
hỏng; lỗi được tính là phát hiện khi finding ở operation đó và (lỗi có bản vá) test PASS trên bản vá theo
`upstream_check.py`. Đáp án ở eval/private/vampi-eval/vulns.json; màn hình chỉ in số đếm và mã lỗi.

    python3 eval/harness/score_vampi.py --run f36-vampi-base [--upstream-label vampi-fixed]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qadept.ledger import Ledger  # noqa: E402
from qadept.report.repro import failing_step, repro_steps  # noqa: E402
from qadept.scan.common import OpMatcher  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--upstream-label", default="vampi-fixed")
    a = ap.parse_args()
    run_dir = ROOT / "eval" / "results" / a.run / "vampi-eval"
    vulns = json.loads((ROOT / "eval" / "private" / "vampi-eval" / "vulns.json").read_text())
    up_f = ROOT / "eval" / "results" / f"upstream-{a.upstream_label}" / f"{a.run}.json"
    up = {x["id"]: x["class"] for x in json.loads(up_f.read_text())} if up_f.exists() else {}
    led = Ledger(run_dir / "ws" / "ledger.db")
    spec = json.loads((ROOT / "eval" / "cases" / "vampi-eval" / "agent_input" / "openapi.json").read_text())
    ops = [f"{m.upper()} {p}" for p, item in spec["paths"].items() for m in item]
    match = OpMatcher(ops)
    found = {}
    rows = []
    for f in led.query("SELECT * FROM findings WHERE status IN ('accepted', 'verified')"):
        fs = failing_step(repro_steps(led, f))
        op = match.match(fs["method"], fs["actual_path"] or fs["path"]) if fs else None
        cls = up.get(f["id"])
        hit = None
        for v in vulns:
            # bản vá của VAmPI chặn bằng 404 nên `drift` (bước 2xx thành 404) là đã sửa, không phải route đổi
            if op in v["ops"] and (not v["fixed_in_safe"] or cls in (None, "fixed_upstream", "drift")):
                hit = v["id"]
        rows.append({"id": f["id"], "op": op, "upstream": cls, "vuln": hit})
        if hit:
            found.setdefault(hit, []).append(f["id"])
    out = {"run": a.run, "findings": len(rows), "upstream_checked": bool(up),
           "fixed_on_safe": sum(1 for r in rows if r["upstream"] in ("fixed_upstream", "drift")),
           "vulns_found": sorted(found), "vulns_total": len(vulns),
           "findings_on_vuln": sum(1 for r in rows if r["vuln"])}
    (ROOT / "eval" / "private" / "vampi-eval" / f"score-{a.run}.json").write_text(
        json.dumps({"summary": out, "rows": rows}, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
