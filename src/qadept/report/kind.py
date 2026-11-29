"""Phân loại finding cho report: lỗi logic hay 5xx, và độ khó với tool quét (docs/features/F33-report-logic-first.md)."""
import json
import re
from collections import defaultdict

from .repro import failing_step

REACH_ORDER = ("multi_account", "chain", "single")
REACH_LABEL = {"multi_account": "nhiều tài khoản", "chain": "chuỗi bước", "single": "một request"}
_5XX = re.compile(r"\b5\d\d\b")


def classify(f, steps):
    """{"kind": "logic"|"robustness", "reach": "single"|"chain"|"multi_account"}."""
    fs = failing_step(steps)
    if fs and fs["status"] is not None:
        robust = int(fs["status"]) >= 500
    else:
        robust = bool(_5XX.search(f["observed"] or ""))
    if not steps or not fs or len(steps) == 1 or fs["n"] == 1:
        reach = "single"
    else:
        accs = {s["account"] for s in steps[:fs["n"]] if s["account"]}
        reach = "multi_account" if len(accs) > 1 else "chain"
    return {"kind": "robustness" if robust else "logic", "reach": reach}


def groups(findings, reviews):
    """Nhóm cùng gốc: thành phần liên thông theo `merge_with` của Reviewer, giữ thứ tự xuất hiện."""
    ids = {f["id"] for f in findings}
    parent = {i: i for i in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for f in findings:
        for o in (reviews.get(f["id"]) or {}).get("merge_with") or []:
            if o in ids:
                parent[find(f["id"])] = find(o)
    g = defaultdict(list)
    for f in findings:
        g[find(f["id"])].append(f)
    return list(g.values())


def last_review(led, fid):
    rows = led.query("SELECT payload FROM events WHERE kind = 'finding.reviewed' AND ref = ? ORDER BY seq DESC LIMIT 1",
                     (fid,))
    try:
        return json.loads(rows[0]["payload"]) if rows else {}
    except ValueError:
        return {}
