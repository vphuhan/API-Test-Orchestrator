#!/usr/bin/env python3
"""Chấm mù finding của một lượt qadept với các lỗi cài sẵn của case (đáp án ở eval/private/, phía chỉnh agent không đọc).

    python3 eval/harness/blind_grade.py --case mealie-multi-eval --run w1-l2e
    python3 eval/harness/blind_grade.py --case mealie-multi-eval --run w1-l2c-rework --traffic-from w1-l2c

Judge (Claude qua relay, mặc định Sonnet) chỉ nhận mô tả lỗi mục tiêu và nội dung finding (tiêu đề, quan sát, kỳ vọng,
câu trích, operation, test). Judge không thấy trạng thái, phán quyết, độ tin của Reviewer hay số đo nào của lượt. Mỗi
finding được chấm `--passes` lần độc lập; một finding khớp một lỗi khi mọi lần cùng chỉ một lỗi.

Phần chấm cơ học (0 token): oracle của case chạy trên traffic proxy của lượt, cho số lỗi đã kích hoạt.

Chi tiết (tên lỗi) ghi vào `eval/private/<case>/blind/<run>/`. Màn hình và `eval/results/<run>/<case>/blind-summary.json`
chỉ có số đếm và cờ khớp theo id finding, không có tên lỗi.
"""
import argparse
import base64
import datetime as dt
import importlib.util
import json
import sqlite3
import subprocess
import sys
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import claude_local  # noqa: E402
import env  # noqa: E402

RESULTS = ROOT / "eval" / "results"
PRIVATE = ROOT / "eval" / "private"
ORACLE = {"mealie-multi-eval": "oracle-ticket-rules/oracle.py", "superset-multi-eval": "oracle/oracle.py",
          "vikunja-eval": "oracle/oracle.py", "gitea-eval": "oracle/oracle.py"}
CORE = {"mealie-multi-eval": "core-eval-v1.txt"}
BATCH = 8

PROMPT = """Bạn là người chấm benchmark kiểm thử API. Dưới đây là DANH SÁCH LỖI MỤC TIÊU (ground truth, mỗi lỗi một nhãn)
và một lô FINDING do một hệ thống kiểm thử báo. Với từng finding, xác định nó có nêu đúng một lỗi mục tiêu không.

"Nêu đúng" nghĩa là finding chỉ ra cùng một hành vi sai (cùng endpoint hoặc nhóm endpoint, cùng điều kiện kích hoạt,
cùng biểu hiện sai), kể cả khi diễn đạt khác hoặc không biết nguyên nhân. Cùng endpoint nhưng khác điều kiện hoặc khác
biểu hiện thì KHÔNG tính. Chỉ nói chung chung "có lỗi 500" mà không khớp điều kiện thì KHÔNG tính. Mỗi finding khớp tối
đa một lỗi (chọn lỗi khớp nhất), hoặc không khớp lỗi nào.

Chỉ trả về một mảng JSON, mỗi finding một phần tử, không thêm chữ nào khác:
[{{"id": "<id finding>", "bug": "<nhãn lỗi>" hoặc null, "reason": "<1 câu>"}}]

=== DANH SÁCH LỖI MỤC TIÊU ===
{bugs}

=== FINDING ===
{findings}
"""


def load_module(path):
    s = importlib.util.spec_from_file_location("case_oracle", path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _decode_body(body):
    if not isinstance(body, str) or not body.startswith("base64:"):
        return body
    raw = base64.b64decode(body[7:])
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
        except zlib.error:
            return body
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return body


def load_traffic(paths):
    rows = []
    for p in paths:
        if not p.exists():
            continue
        rows += [json.loads(line) for line in p.read_text().split("\n") if line.strip()]
    rows = [r for r in rows if not r.get("internal")]
    for i, r in enumerate(rows, 1):
        r["id"] = i  # đánh số lại: traffic ghép từ nhiều lượt
        for k in ("req_body", "resp_body"):
            r[k] = _decode_body(r.get(k))
    return rows


def findings(ledger):
    c = sqlite3.connect(ledger)
    c.row_factory = sqlite3.Row
    units = {r["id"]: r for r in c.execute("SELECT id, subject, aspect FROM units")}
    tests = {r["name"]: r for r in c.execute("SELECT name, kind, spec FROM tests")}
    out = []
    for f in c.execute("SELECT * FROM findings ORDER BY id"):
        d = json.loads(f["detail"] or "{}")
        us = json.loads(f["units"] or "[]")
        ts = json.loads(f["tests"] or "[]")
        test = tests.get(ts[0]) if ts else None
        out.append({
            "status": f["status"],  # chỉ dùng sau khi chấm, không đưa cho judge
            "judge": {
                "id": f["id"], "title": f["title"], "observed": f["observed"], "expected": d.get("expected"),
                "quote": d.get("quote"), "subjects": sorted({units[u]["subject"] for u in us if u in units}),
                "test": (test["spec"] or "")[:3000] if test else None}})
    return out


def call(prompt, model, relay):
    body = json.dumps({"model": model, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]})
    cfg = (f'url = "{relay["ANTHROPIC_BASE_URL"]}/v1/messages"\n'
           f'header = "Authorization: Bearer {relay["ANTHROPIC_AUTH_TOKEN"]}"\n'
           'header = "anthropic-version: 2023-06-01"\nheader = "content-type: application/json"\n')
    for attempt in range(3):
        with __import__("tempfile").NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write(body)
        p = subprocess.run(["curl", "-sS", "-m", "300", "-K", "-", "--data-binary", f"@{fh.name}"], input=cfg,
                           capture_output=True, text=True, timeout=320)
        Path(fh.name).unlink(missing_ok=True)
        try:
            r = json.loads(p.stdout)
            text = "".join(x.get("text", "") for x in r["content"] if x.get("type") == "text")
            s, e = text.find("["), text.rfind("]")
            return json.loads(text[s:e + 1]), r.get("usage", {})
        except (ValueError, KeyError, TypeError):
            if attempt == 2:
                raise SystemExit(f"judge trả không đọc được: {p.stdout[:300]} {p.stderr[:200]}")
    return None


PRICE = {"claude-sonnet-5-5": (3.0, 15.0), "claude-haiku-5-5": (1.0, 5.0), "claude-opus-5-5": (5.0, 25.0)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--traffic-from", action="append", default=[], help="lượt trước cùng ledger (traffic ghép thêm)")
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--passes", type=int, default=2)
    ap.add_argument("--mechanical-only", action="store_true",
                    help="chỉ phần cơ học (lỗi cài sẵn kích hoạt trên traffic), 0 token, không gọi judge")
    a = ap.parse_args()
    run_dir = RESULTS / a.run / a.case
    grading = env.grade_case(a.case)
    private = PRIVATE if grading == a.case else env.main_checkout(ROOT) / "eval" / "private"
    inputs = private / grading
    oracle = load_module(inputs / ORACLE[grading])
    core_f = inputs / CORE[grading] if grading in CORE else None  # case không có danh sách lỗi chính: coi như rỗng
    pd = private / a.case / "blind" / a.run
    core = {line.strip().removesuffix(".diff") for line in core_f.read_text().splitlines()
            if line.strip() and not line.startswith("#")} if core_f and core_f.exists() else set()
    bugs = oracle.BUGS
    label = {f"B{i:02d}": b for i, b in enumerate(bugs, 1)}
    bug_text = "\n\n".join(f"[{k}] {(b.get('DESCRIPTION') or '').strip()}" for k, b in label.items())

    # phần cơ học: lỗi đã kích hoạt trong traffic
    traffic = load_traffic([RESULTS / r / a.case / "traffic.jsonl" for r in a.traffic_from] + [run_dir / "traffic.jsonl"])
    triggered = {b["id"] for b in bugs if b["classify"](traffic)["triggered"]}

    if a.mechanical_only:  # NIGHT-PLAN 30/11: tách khỏi judge; chỉ in số đếm, tên lỗi nằm ở eval/private
        pd.mkdir(parents=True, exist_ok=True)
        (pd / "triggered.json").write_text(json.dumps(sorted(triggered), ensure_ascii=False, indent=1))
        out = {"run": a.run, "case": a.case, "graded_at": dt.datetime.now().isoformat(timespec="seconds"),
               "planted_total": len(bugs), "planted_core": len(core), "triggered": len(triggered),
               "triggered_core": len(triggered & core), "traffic_rows": len(traffic)}
        (run_dir / "triggered-summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(json.dumps(out, ensure_ascii=False))
        return
    fs = findings(run_dir / "ws" / "ledger.db")
    relay = claude_local.relay(a.model)
    if not relay:
        raise SystemExit("không có relay (ATO_RELAY_BASE_URL)")
    jobs = [(p, fs[i:i + BATCH]) for p in range(a.passes) for i in range(0, len(fs), BATCH)]

    def run(job):
        _, batch = job
        text = "\n\n".join(json.dumps(f["judge"], ensure_ascii=False) for f in batch)
        return call(PROMPT.format(bugs=bug_text, findings=text), a.model, relay)

    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(run, jobs))
    votes, usage = {}, Counter()
    for (p, _), (rows, u) in zip(jobs, res):
        usage.update({k: v for k, v in u.items() if isinstance(v, int)})
        for r in rows:
            votes.setdefault(r["id"], {})[p] = r
    pin, pout = PRICE.get(a.model, (3.0, 15.0))
    usd = (usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0)) * pin / 1e6 + usage["output_tokens"] * pout / 1e6

    detail, per = [], []
    for f in fs:
        fid = f["judge"]["id"]
        vs = [votes.get(fid, {}).get(p) for p in range(a.passes)]
        picks = [label.get((v or {}).get("bug") or "", {}).get("id") for v in vs]
        agree = len(set(picks)) == 1 and None not in [v for v in vs]
        bug = picks[0] if agree else None
        detail.append({"id": fid, "status": f["status"], "bug": bug, "picks": picks,
                       "reasons": [(v or {}).get("reason") for v in vs]})
        per.append({"id": fid, "status": f["status"], "matched": bool(bug), "agree": agree,
                    "core": bug in core if bug else False, "triggered": bug in triggered if bug else False})

    def distinct(pred):
        return {d["bug"] for d in detail if d["bug"] and pred(d)}

    found_all, found_acc = distinct(lambda d: True), distinct(lambda d: d["status"] == "accepted")
    by_status = {}
    for p in per:
        s = by_status.setdefault(p["status"], {"n": 0, "matched": 0, "disagree": 0})
        s["n"] += 1
        s["matched"] += p["matched"]
        s["disagree"] += not p["agree"]
    summary = {
        "run": a.run, "case": a.case, "graded_at": dt.datetime.now().isoformat(timespec="seconds"), "model": a.model,
        "passes": a.passes, "judge_usd": round(usd, 3), "findings": len(fs), "by_status": by_status,
        "planted_total": len(bugs), "planted_core": len(core),
        "triggered": len(triggered), "triggered_core": len(triggered & core),
        "found_distinct": len(found_all), "found_distinct_core": len(found_all & core),
        "accepted_distinct": len(found_acc), "accepted_distinct_core": len(found_acc & core),
        "found_not_triggered": len(found_all - triggered),
        "per_finding": per}
    pd.mkdir(parents=True, exist_ok=True)
    (pd / "grades.json").write_text(json.dumps({"summary": summary, "detail": detail, "triggered": sorted(triggered),
                                                "votes": votes}, ensure_ascii=False, indent=1))
    (run_dir / "blind-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "per_finding"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
