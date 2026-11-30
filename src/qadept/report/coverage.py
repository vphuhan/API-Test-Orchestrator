"""Coverage ledger (docs/features/F24-progress-coverage-cost.md mục 2.1). Code, 0 token.

Ma trận area × aspect theo trạng thái unit, và độ phủ theo operation: có ít nhất một 2xx trong traffic, có ít nhất một
unit đã kết luận (`docs/arch/10-observability-eval.md` mục 2)."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

STATUSES = ("passed", "defect", "inconclusive", "blocked", "dropped", "stale", "ready", "new", "waiting", "in_progress")
CONCLUDED = ("passed", "defect", "inconclusive")
PROBE = re.compile(r"^(schemathesis|bench-kit/(surface|authz-matrix|filterprobe|partition|actiondiff|schemaprobe|"
                   r"sessionprobe|lifecycle|replay|triage|st|doctor|load-probe)\b)", re.I)


def _matcher(ops):
    idx = defaultdict(list)
    for op in ops:
        m, _, p = op.partition(" ")
        rx = re.compile("^" + re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(p.rstrip("/"))) + "/?$")
        idx[m.upper()].append((p.count("{"), rx, op))
    for v in idx.values():
        v.sort(key=lambda x: x[0])

    def match(method, target):
        path = (target or "").split("?")[0].rstrip("/") or "/"
        return next((op for _, rx, op in idx.get((method or "").upper(), []) if rx.match(path)), None)
    return match


def default_traffic(ws):
    """Traffic của proxy: `ws/proxy/log/traffic.jsonl` (bản giao), hoặc `traffic.jsonl` cạnh ws (harness eval)."""
    ws = Path(ws)
    for p in (ws / "proxy" / "log" / "traffic.jsonl", ws.parent / "traffic.jsonl"):
        if p.exists():
            return p
    return None


def _subject_covers(u, op):
    s = (u.get("subject") or "").strip()
    if " " in s:
        return s == op
    path = op.partition(" ")[2]
    return bool(s) and (path == s.rstrip("/") or path.startswith(s.rstrip("/") + "/"))


def coverage(led, campaign=None, traffic=None, areas=None):
    """Dict: matrix {area: {aspect: {status: n}}}, ops {op: {area, ok_2xx, agent_calls, concluded}}, và tỷ lệ."""
    area_ops = {a["id"]: json.loads(a["operations"] or "[]") for a in led.query("SELECT id, operations FROM areas")}
    if areas:
        area_ops = {a: o for a, o in area_ops.items() if a in areas}
    units = [u for u in led.query("SELECT id, area, subject, aspect, status FROM units") if u["area"] in area_ops]
    matrix = defaultdict(lambda: defaultdict(Counter))
    for u in units:
        matrix[u["area"]][u["aspect"]][u["status"]] += 1
    ops = {op: {"area": a, "ok_2xx": False, "agent_calls": 0, "concluded": False}
           for a, lst in area_ops.items() for op in lst}
    for u in units:
        if u["status"] in CONCLUDED:
            for op in area_ops.get(u["area"], []):
                if _subject_covers(u, op):
                    ops[op]["concluded"] = True
    tp = Path(traffic) if traffic else None
    if tp and tp.exists():
        match = _matcher(list(ops))
        for line in tp.read_text(errors="replace").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("internal"):
                continue
            op = match(r.get("method"), r.get("target"))
            if not op:
                continue
            st = r.get("status")
            if isinstance(st, int) and 200 <= st < 300:
                ops[op]["ok_2xx"] = True
            if not PROBE.match((r.get("req_headers") or {}).get("User-Agent", "") or ""):
                ops[op]["agent_calls"] += 1
    n = len(ops) or 1
    return {
        "matrix": {a: {k: dict(v) for k, v in sorted(asp.items())} for a, asp in sorted(matrix.items())},
        "ops": ops,
        "traffic": str(tp) if tp and tp.exists() else None,
        "op_total": len(ops),
        "op_2xx": sum(o["ok_2xx"] for o in ops.values()),
        "op_concluded": sum(o["concluded"] for o in ops.values()),
        "op_2xx_share": round(sum(o["ok_2xx"] for o in ops.values()) / n, 3),
        "op_concluded_share": round(sum(o["concluded"] for o in ops.values()) / n, 3),
    }


def format_coverage(cv, max_ops=60):
    cols = [s for s in STATUSES if any(s in asp for a in cv["matrix"].values() for asp in a.values())]
    L = ["| Area | Aspect | " + " | ".join(cols) + " |", "| --- | --- |" + " --- |" * len(cols)]
    for a, asp in cv["matrix"].items():
        for k, c in asp.items():
            L.append(f"| {a} | {k} | " + " | ".join(str(c.get(s, 0)) for s in cols) + " |")
    L += ["", f"Operation có ít nhất một 2xx: {cv['op_2xx']}/{cv['op_total']}"
          + ("" if cv["traffic"] else " (không có traffic)")
          + f"; có unit đã kết luận: {cv['op_concluded']}/{cv['op_total']}."]
    gaps = [op for op, o in cv["ops"].items() if not o["concluded"]]
    if gaps:
        L += ["", "Operation chưa có unit nào kết luận:", ""] + [f"- `{op}`" for op in gaps[:max_ops]]
        if len(gaps) > max_ops:
            L.append(f"- và {len(gaps) - max_ops} operation khác")
    return "\n".join(L)
