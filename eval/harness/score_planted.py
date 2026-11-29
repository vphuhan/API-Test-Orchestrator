#!/usr/bin/env python3
"""Chấm Reviewer trên bộ cài sẵn (docs/features/F15-reviewer.md mục 5), chỉ đọc ledger, 0 token.

    python3 eval/harness/score_planted.py eval/results/w1-l2b-weak/mealie-multi-eval/ws-review-planted
    python3 eval/harness/score_planted.py eval/results/w1-l2b-falsefind/mealie-multi-eval/ws-review-haiku

`planted.json` (cạnh `qadept.json` của lượt) liệt kê unit có test yếu cài sẵn, hoặc finding sai cài sẵn. Unit: cài sẵn
mà `weak` là bắt đúng. Finding: cài sẵn mà `reject` là bắt đúng; finding thật mà `reject` là loại nhầm.
"""
import json
import sqlite3
import sys
from pathlib import Path


def score(ws):
    ws = Path(ws)
    planted = set(json.loads((ws.parent / "planted.json").read_text()))
    c = sqlite3.connect(ws / "ledger.db")
    out = {"units": {"tp": 0, "fn": 0, "fp": 0, "tn": 0}, "findings": {"tp": 0, "fn": 0, "fp": 0, "tn": 0}}
    for kind, key, bad in (("unit.reviewed", "units", "weak"), ("finding.reviewed", "findings", "reject")):
        for (p,) in c.execute("SELECT payload FROM events WHERE kind = ? AND actor != 'plant'", (kind,)):  # bỏ event dựng bộ
            p = json.loads(p)
            flagged, pl = p["verdict"] == bad, p["id"] in planted
            out[key]["tp" if flagged and pl else "fn" if pl else "fp" if flagged else "tn"] += 1
    cost = sum(r[0] or 0 for r in c.execute(
        "SELECT s.cost_usd FROM sessions s JOIN tasks t ON s.task = t.id WHERE t.role = 'reviewer'"))
    out = {k: v for k, v in out.items() if sum(v.values())}
    return {**out, "reviewer_usd_all_sessions": round(cost, 3)}


if __name__ == "__main__":
    for w in sys.argv[1:]:
        print(w, json.dumps(score(w)))
