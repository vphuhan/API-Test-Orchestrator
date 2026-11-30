#!/usr/bin/env python3
"""Chấm mù finding với 32 lỗi cài sẵn cho các lượt chưa có grades.json (F47 grader session, 01/12). Dùng lại prompt,
judge và cách bỏ phiếu của eval/harness/blind_grade.py (relay, Sonnet, 2 lần), nhưng:
- chỉ ghi vào eval/private/<case>/blind/<run>/grades.json (không ghi eval/results);
- lọc trước: chỉ gửi finding có unit hoặc bước test chạm họ resource của operation thuộc một card lỗi cài sẵn
  (miss_lib.related_op). Judge chỉ tính khớp khi cùng endpoint hoặc nhóm endpoint nên finding ngoài họ resource không
  khớp được; finding bị lọc ghi `bug: null, filtered: true`.

    python3 eval/private/mealie-multi-eval/tools/judge_planted.py --run f41-cal-1 [--run ...] [--dry]
"""
import argparse
import json
import re
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CASE = "mealie-multi-eval"
PRIV = ROOT / "eval" / "private" / CASE
RESULTS = ROOT / "eval" / "results"
sys.path.insert(0, str(ROOT / "eval" / "harness"))
import blind_grade as bg  # noqa: E402
import claude_local  # noqa: E402
import miss_lib  # noqa: E402


def touched_ops(ledger, op_match):
    """id finding -> tập operation mà unit hoặc bước test của finding chạm tới."""
    c = sqlite3.connect(ledger)
    c.row_factory = sqlite3.Row
    units = {r["id"]: r["subject"] for r in c.execute("SELECT id, subject FROM units")}
    specs = {r["name"]: r["spec"] for r in c.execute("SELECT name, spec FROM tests")}
    out = {}
    for f in c.execute("SELECT id, units, tests FROM findings"):
        ops = set()
        for u in json.loads(f["units"] or "[]"):
            s = units.get(u) or ""
            if " " in s:
                ops.add(s.strip())
            elif s:
                ops.add("GET " + s.strip())   # subject dạng resource: lấy path để so họ resource
        for t in json.loads(f["tests"] or "[]"):
            try:
                sp = json.loads(specs.get(t) or "{}")
            except ValueError:
                continue
            for st in sp.get("steps") or [sp]:
                if isinstance(st, dict):
                    m, _, p = str(st.get("request") or "").partition(" ")
                    if not p:
                        m, p = st.get("method"), st.get("path") or st.get("url") or ""
                    if m and p:
                        p = re.sub(r"\{\{[^}]*\}\}", "x", p.split("?")[0])
                        ops.add(op_match(m, p) or f"{m.upper()} {p}")
        out[f["id"]] = ops
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="append", required=True)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--passes", type=int, default=2)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    oracle = bg.load_module(PRIV / "oracle-ticket-rules" / "oracle.py")
    bugs = oracle.BUGS
    label = {f"B{i:02d}": b for i, b in enumerate(bugs, 1)}
    bug_text = "\n\n".join(f"[{k}] {b['DESCRIPTION'].strip()}" for k, b in label.items())
    cards = json.loads((PRIV / "catalog" / "planted-cards.json").read_text())
    card_ops = {o for c in cards for o in c["operations"]}
    spec_ops = list(json.loads((RESULTS / "f41-cal-1" / CASE / "input" / "openapi.json").read_text())["paths"].items())
    all_ops = [f"{m.upper()} {p}" for p, it in spec_ops for m in it if m in ("get", "post", "put", "patch", "delete")]
    op_match = miss_lib.op_matcher(all_ops)
    relay = None if a.dry else claude_local.relay(a.model)
    if not a.dry and not relay:
        raise SystemExit("không có relay")
    total_usd = 0.0
    for run in a.run:
        ledger = RESULTS / run / CASE / "ws" / "ledger.db"
        fs = bg.findings(ledger)
        tops = touched_ops(ledger, op_match)
        keep = [f for f in fs if any(miss_lib.related_op(o, card_ops) for o in tops.get(f["judge"]["id"], ()))]
        print(f"{run}: {len(fs)} finding, gửi judge {len(keep)}")
        if a.dry:
            continue
        jobs = [(p, keep[i:i + bg.BATCH]) for p in range(a.passes) for i in range(0, len(keep), bg.BATCH)]

        def job(j):
            text = "\n\n".join(json.dumps(f["judge"], ensure_ascii=False) for f in j[1])
            return bg.call(bg.PROMPT.format(bugs=bug_text, findings=text), a.model, relay)

        with ThreadPoolExecutor(4) as ex:
            res = list(ex.map(job, jobs))
        votes, usage = {}, {}
        for (p, _), (rows, u) in zip(jobs, res):
            for k, v in u.items():
                if isinstance(v, int):
                    usage[k] = usage.get(k, 0) + v
            for r in rows:
                votes.setdefault(r["id"], {})[p] = r
        pin, pout = bg.PRICE.get(a.model, (3.0, 15.0))
        usd = ((usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)) * pin
               + usage.get("output_tokens", 0) * pout) / 1e6
        total_usd += usd
        kept = {f["judge"]["id"] for f in keep}
        detail = []
        for f in fs:
            fid = f["judge"]["id"]
            if fid not in kept:
                detail.append({"id": fid, "status": f["status"], "bug": None, "filtered": True})
                continue
            vs = [votes.get(fid, {}).get(p) for p in range(a.passes)]
            picks = [label.get((v or {}).get("bug") or "", {}).get("id") for v in vs]
            agree = len(set(picks)) == 1 and None not in vs
            detail.append({"id": fid, "status": f["status"], "bug": picks[0] if agree else None, "picks": picks,
                           "reasons": [(v or {}).get("reason") for v in vs]})
        pd = PRIV / "blind" / run
        pd.mkdir(parents=True, exist_ok=True)
        summary = {"run": run, "case": CASE, "model": a.model, "passes": a.passes, "judge_usd": round(usd, 3),
                   "findings": len(fs), "judged": len(keep), "prefilter": "related_op(planted card operations)",
                   "matched": sum(1 for d in detail if d.get("bug")), "tool": "eval/private/mealie-multi-eval/tools/judge_planted.py"}
        (pd / "grades.json").write_text(json.dumps({"summary": summary, "detail": detail, "votes": votes},
                                                   ensure_ascii=False, indent=1))
        print(f"  khớp {summary['matched']}, {usd:.3f} USD")
    print(f"tổng {total_usd:.3f} USD")


if __name__ == "__main__":
    main()
