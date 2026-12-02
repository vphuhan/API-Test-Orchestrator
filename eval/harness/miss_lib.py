"""Miss analysis (docs/features/F47-miss-analysis.md): gán mỗi (lượt, lỗi đã biết) khâu đầu tiên làm rơi lỗi, 0 token.

Đầu vào của một lượt: ledger, `traffic.jsonl`, và (nếu có) kết quả differential replay của `diff_replay.py`.
Đầu vào của lỗi: bug card (`eval/bench/schema/bug-card.schema.json`). Không đọc đáp án; card do grader session viết,
hoặc sinh từ bug pool của F41 (`cards_from_pool`).
"""
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

STAGES = ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"]
ORDER = ["found", "found_alias", "G0", "G1", "G2", "G3", "G4", "G5", "G6-7", "G6", "G7", "G8"]   # G6-7: chưa có differential replay
REPORTED = ("accepted", "verified")      # trạng thái department báo cho người (như F41)
CONCLUDED = ("passed", "defect", "inconclusive")
# Nguồn traffic theo User-Agent, như process_metrics.py: công cụ quét (Scanner, probe) tách khỏi Tester.
PROBE_TOOLS = {"surface", "authz-matrix", "filterprobe", "partition", "actiondiff", "schemaprobe", "sessionprobe",
               "lifecycle", "replay", "triage", "st"}
IGNORE_TOOLS = {"doctor", "load-probe"}
G8_SUB = {"rejected": "reviewer_rejected", "review_returned": "returned", "returned": "not_reproduced",
          "merged": "merged_wrongly"}


# ---------- operation ----------
def _rx(path):
    return re.compile("^" + re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(path.rstrip("/"))) + "/?$")


def op_matcher(ops):
    """Hàm (method, target) -> operation trong `ops`; template literal được ưu tiên hơn template có tham số."""
    idx = defaultdict(list)
    for op in ops:
        m, _, p = op.partition(" ")
        idx[m.upper()].append((p.count("{"), _rx(p), op))
    for m in idx:
        idx[m].sort(key=lambda x: x[0])

    def match(method, target):
        path = (target or "").split("?")[0].rstrip("/") or "/"
        for _, rx, op in idx.get((method or "").upper(), []):
            if rx.match(path):
                return op
        return None
    return match


def subject_covers(subject, kind, op):
    """Unit có subject này có nhắm tới operation `op` không. Subject dạng resource (path không method) phủ mọi operation
    trên path đó và mọi path con (theo id, và action con như `/{id}/...`), như skeleton unit K4, K5 được dùng."""
    if not subject:
        return False
    norm = lambda x: re.sub(r"\{[^}]*\}", "{}", x.strip().rstrip("/"))  # noqa: E731  tên tham số path có thể khác
    if kind == "operation" or " " in subject.strip():
        m, _, pth = subject.strip().partition(" ")
        om, _, opth = op.partition(" ")
        return m.upper() == om.upper() and norm(pth) == norm(opth)
    path = norm(op.partition(" ")[2])
    res = norm(subject)
    return path == res or path.startswith(res + "/")


# ---------- dữ liệu lượt ----------
def load_run(ws):
    """Đọc ledger của một lượt: area, unit, test, finding."""
    c = sqlite3.connect(Path(ws) / "ledger.db")
    c.row_factory = sqlite3.Row
    areas = {r["id"]: json.loads(r["operations"] or "[]") for r in c.execute("SELECT id, operations FROM areas")}
    units = [dict(r) for r in c.execute(
        "SELECT id, area, subject_kind, subject, aspect, expectation, origin, status FROM units")]
    tests = {}
    for r in c.execute("SELECT name, units, spec, last_result FROM tests"):
        tests[r["name"]] = {"units": json.loads(r["units"] or "[]"), "last_result": r["last_result"],
                            "spec": json.loads(r["spec"]) if r["spec"] else None}
    findings = [dict(r) for r in c.execute("SELECT id, units, tests, status FROM findings")]
    return {"areas": areas, "units": units, "tests": tests, "findings": findings}


def traffic_source(ua):
    """'agent', 'probe', hoặc None (kiểm sức khỏe, đo tải)."""
    m = re.match(r"bench-kit/([\w-]+)", ua or "")
    if m:
        t = m.group(1)
        return None if t in IGNORE_TOOLS else "probe" if t in PROBE_TOOLS else "agent"
    return "probe" if re.match(r"schemathesis", ua or "", re.I) else "agent"


def load_traffic(path):
    out = []
    p = Path(path)
    if not p.exists():
        return out
    for line in p.read_text(errors="replace").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("internal"):
            continue
        src = traffic_source((r.get("req_headers") or {}).get("User-Agent", ""))
        if src:
            out.append({"method": r.get("method"), "target": r.get("target"), "status": r.get("status"),
                        "probe": src == "probe"})
    return out


def reach_index(traffic, ops):
    """operation -> {'agent': [status...], 'probe': [status...]}."""
    match = op_matcher(ops)
    idx = defaultdict(lambda: {"agent": [], "probe": []})
    for r in traffic:
        op = match(r["method"], r["target"])
        if op:
            idx[op]["probe" if r["probe"] else "agent"].append(r["status"])
    return idx


def _passes_gate(status):
    """Request qua được xác thực và kiểm tra dữ liệu: 2xx, hoặc 5xx (lỗi xảy ra sau khi đã vào handler)."""
    return isinstance(status, int) and (200 <= status < 300 or status >= 500)


# ---------- gán khâu ----------
def related_op(op, card_ops):
    """Bước khác biệt thuộc lỗi của card: cùng operation, hoặc cùng họ resource (path này là tiền tố của path kia),
    như GET đọc lại sau bước ghi có lỗi. Bước của resource khác là lỗi khác, không tính."""
    if not op:
        return False
    norm = lambda x: re.sub(r"\{[^}]*\}", "{}", x.partition(" ")[2].rstrip("/"))  # noqa: E731
    p = norm(op)
    for c in card_ops:
        q = norm(c)
        if op == c or p == q or q.startswith(p + "/") or p.startswith(q + "/"):
            return True
    return False


def _read_back(diff, ops, card_ops):
    """Khác biệt ở bước GET cùng họ resource, đọc lại sau bước của card, không có bước ghi của operation khác xen giữa
    (nếu có, khác biệt có thể là của lỗi ở bước ghi kia)."""
    op = diff.get("op") or ""
    if not op.startswith("GET ") or not related_op(op, card_ops):
        return False
    last = max((i for i, o in enumerate(ops[:diff["step"]]) if o in card_ops), default=None)
    if last is None:
        return False
    return not any(o and not o.startswith("GET ") and o not in card_ops for o in ops[last + 1:diff["step"]])


def _replay_triggers(replay, card_ops, tests, strict=False):
    """Các test kích hoạt card: test có bước gọi operation của card và có bước khác biệt ổn định từ bước đó trở đi."""
    if not replay:
        return None
    hits = []
    for name, rec in (replay.get("tests") or {}).items():
        ops = rec.get("ops") or []
        diffs = rec.get("diff_steps") or []
        first = next((i for i, o in enumerate(ops) if o in card_ops), None)
        if first is None:
            continue
        exact = [x for x in diffs if x["step"] >= first and x.get("op") in card_ops]
        d = exact if (exact or strict) else [x for x in diffs if x["step"] >= first and _read_back(x, ops, card_ops)]
        if d:
            hits.append({"test": name, "units": (tests.get(name) or {}).get("units") or rec.get("units") or [],
                         "diff": d[0], "result_control": rec.get("result_control") or []})
    return hits


def _g7_sub(hit):
    """Vì sao test đã kích hoạt mà không thành finding, theo check ở bước khác biệt (tất định)."""
    d = hit["diff"]
    if d.get("kind") == "length":   # một bản dừng sớm vì check không đạt
        return "noticed_not_reported" if "FAIL" in hit.get("result_control", []) else "accepted_behavior"
    ctrl, up = d.get("checks_control") or [], d.get("checks_upstream") or []
    if ctrl and not all(ctrl):
        return "noticed_not_reported"
    if ctrl and all(ctrl) and up and not all(up):
        return "accepted_behavior"
    return "no_assertion"


def attribute(card, run, traffic, replay=None, triggered=None, run_name=None, siblings=None):
    """`siblings`: các card khác của catalog, để nhận lỗi đã báo dưới aspect khác (`found_alias`)."""
    r = _attribute(card, run, traffic, replay, triggered, run_name, siblings)
    if (card.get("doc_basis") or {}).get("level") == "none" and r["stage"] not in ("found", "out"):
        r = {"stage": "G0", "sub": r["stage"], "extra": r["extra"]}   # không có nguồn: khâu sau chỉ ghi kèm
    return r


def _alias(card, run, replay, run_name, siblings):
    """Lỗi đã được báo trong lượt dưới key khác: test kích hoạt card thuộc một finding đã báo (`same_test`), hoặc chưa có
    replay mà một card cùng operation khác aspect được báo trong lượt (`same_op`). Bug key theo (operation, aspect) của
    F41 có thể tách một gốc lỗi thành nhiều key; nhãn này tách trường hợp đó khỏi lỗi bỏ sót thật."""
    reported_tests = {t for f in run["findings"] if f.get("status") in REPORTED for t in json.loads(f.get("tests") or "[]")}
    hits = _replay_triggers(replay, set(card["operations"]), run["tests"], strict=True)   # đúng operation
    if hits is not None:
        return "same_test" if any(h["test"] in reported_tests for h in hits) else None
    for o in siblings or []:
        if o["id"] != card["id"] and set(o["operations"]) & set(card["operations"]) and \
                any(e.get("run") == run_name and e.get("status") in REPORTED for e in o.get("evidence") or []):
            return "same_op"
    return None


def _attribute(card, run, traffic, replay=None, triggered=None, run_name=None, siblings=None):
    """Nhãn cho một (lượt, card). `triggered`: tập id card đã kích hoạt theo oracle của case (lỗi cài sẵn).

    Trả về {stage, sub, found, extra}. stage là khâu đầu tiên không đạt; 'found' khi qua G8; 'out' khi ngoài phạm vi.
    """
    ops = card["operations"]
    extra = {}
    ev = [e for e in card.get("evidence") or [] if e.get("run") == run_name]
    if any(e.get("status") in REPORTED for e in ev):
        return {"stage": "found", "sub": None, "extra": extra}
    if ev:
        st = ev[0].get("status")
        return {"stage": "G8", "sub": G8_SUB.get(st, st), "extra": extra}

    all_ops = {o for v in run["areas"].values() for o in v}
    if not any(o in all_ops for o in ops) and card.get("area") not in run["areas"]:
        return {"stage": "out", "sub": None, "extra": extra}
    alias = _alias(card, run, replay, run_name, siblings)
    if alias:
        return {"stage": "found_alias", "sub": alias, "extra": extra}

    target = [u for u in run["units"] if u["aspect"] == card["aspect"]
              and any(subject_covers(u["subject"], u["subject_kind"], o) for o in ops)]
    near = [u for u in run["units"] if any(subject_covers(u["subject"], u["subject_kind"], o) for o in ops)]
    extra["near_aspects"] = sorted({u["aspect"] for u in near} - {card["aspect"]})
    if not target:
        return {"stage": "G2", "sub": None, "extra": extra}
    extra["rule"] = "rule_unit" if any(u["expectation"] for u in target) else "generic"
    extra["origins"] = sorted({u["origin"] or "skeleton" for u in target})

    done = [u for u in target if u["status"] in CONCLUDED]
    if not done:
        sts = {u["status"] for u in target}
        sub = "blocked" if "blocked" in sts else "dropped" if "dropped" in sts else "stale" if "stale" in sts \
            else "not_run"
        return {"stage": "G4", "sub": sub, "extra": extra}

    reach = reach_index(traffic, all_ops | set(ops))
    agent = [s for o in ops for s in reach[o]["agent"]]
    probe = [s for o in ops for s in reach[o]["probe"]]
    extra["probe_reached"] = any(_passes_gate(s) for s in probe)
    if not any(_passes_gate(s) for s in agent):
        sub = "only_rejected" if agent else ("scanner_only" if extra["probe_reached"] else "not_called")
        return {"stage": "G5", "sub": sub, "extra": extra}

    doubt = any(u["status"] == "inconclusive" for u in done)
    unmapped = any(u["status"] == "defect" for u in done)
    if triggered is not None and card.get("detect") != "diff_replay":
        if card["id"] not in triggered:
            return {"stage": "G6", "sub": "no_trigger", "extra": extra}
        sub = "defect_unmapped" if unmapped else "blocked_by_doubt" if doubt else None
        return {"stage": "G7", "sub": sub, "extra": extra}
    hits = _replay_triggers(replay, set(ops), run["tests"])
    if hits is None:
        # Chưa có differential replay: chưa tách được kích hoạt với nhận ra.
        return {"stage": "G6-7", "sub": "defect_unmapped" if unmapped else "blocked_by_doubt" if doubt else None,
                "extra": extra}
    if not hits:
        return {"stage": "G6", "sub": "no_trigger", "extra": extra}
    extra["trigger_tests"] = [h["test"] for h in hits]
    subs = Counter(_g7_sub(h) for h in hits)
    sub = "noticed_not_reported" if subs.get("noticed_not_reported") else \
        "defect_unmapped" if unmapped else "blocked_by_doubt" if doubt else subs.most_common(1)[0][0]
    return {"stage": "G7", "sub": sub, "extra": extra}


# ---------- card từ bug pool (F41) ----------
def cards_from_pool(pool):
    out = []
    for b in pool.get("bugs", []):
        cid = "U-" + re.sub(r"[^0-9a-f]", "", __import__("hashlib").sha1(b["key"].encode()).hexdigest())[:8]
        ev = b.get("evidence") or []
        out.append({
            "id": cid, "origin": "upstream", "key": b["key"], "tier": b.get("tier"), "area": b["area"],
            "operations": [b["operation"]], "aspect": b["aspect"], "defect_class": None, "expected": None,
            "symptom": None, "doc_basis": None, "trigger_needs": [],
            "repro": {"run": ev[0]["run"], "test": ev[0]["test"]} if ev else None,
            "detect": "diff_replay", "evidence": ev,
        })
    return out


# ---------- tổng hợp ----------
AXES = ("aspect", "tier", "origin", "defect_class", "doc_level")


def summarize(rows, cards):
    """Lớp chung: chỉ số đếm theo khâu và các trục chung; không tên lỗi, operation hay area."""
    byid = {c["id"]: c for c in cards}
    rows = [r for r in rows if r["stage"] != "out"]
    out = {"in_scope": len(rows), "found": sum(r["stage"] == "found" for r in rows),
           "found_alias": sum(r["stage"] == "found_alias" for r in rows),
           "stage": dict(Counter(r["stage"] for r in rows)),
           "sub": dict(Counter(f"{r['stage']}:{r['sub']}" for r in rows if r["sub"])),
           "by": {}}
    for ax in AXES:
        t = defaultdict(Counter)
        for r in rows:
            c = byid[r["card"]]
            v = (c.get("doc_basis") or {}).get("level") if ax == "doc_level" else c.get(ax)
            t[str(v)][r["stage"]] += 1
        if set(t) != {"None"}:
            out["by"][ax] = {k: dict(v) for k, v in sorted(t.items())}
    tn = defaultdict(Counter)   # yêu cầu kích hoạt: một card có thể cần nhiều điều kiện
    for r in rows:
        for need in byid[r["card"]].get("trigger_needs") or []:
            tn[str(need)][r["stage"]] += 1
    if tn:
        out["by"]["trigger_needs"] = {k: dict(v) for k, v in sorted(tn.items())}
    extra = Counter()
    for r in rows:
        e = r.get("extra") or {}
        if r["stage"] == "G2" and e.get("near_aspects"):
            extra["G2:same_op_other_aspect"] += 1
        if r["stage"] in ("G6", "G6-7", "G7") and e.get("rule"):
            extra[f"{r['stage']}:{e['rule']}"] += 1
        if r["stage"] != "found" and e.get("probe_reached"):
            extra["missed_but_scanner_reached"] += 1
    out["notes"] = dict(extra)
    return out


def stability(per_run_rows):
    """Qua nhiều lượt: mỗi card tìm thấy bao nhiêu lượt; miss ổn định (mọi lượt trong phạm vi đều rơi cùng khâu)."""
    per_card = defaultdict(list)
    for rows in per_run_rows:
        for r in rows:
            if r["stage"] != "out":
                per_card[r["card"]].append(r["stage"])
    found_rate = Counter()
    stable = Counter()
    mixed = 0
    for cid, sts in per_card.items():
        n = sum(s in ("found", "found_alias") for s in sts)
        found_rate[f"{n}/{len(sts)}"] += 1
        if n == 0 and len(sts) > 1:
            if len(set(sts)) == 1:
                stable[sts[0]] += 1
            else:
                mixed += 1
    return {"found_rate": dict(sorted(found_rate.items())), "stable_miss": dict(stable), "mixed_miss": mixed}


def leak_strings(cards):
    """Chuỗi riêng của case không được xuất hiện ở lớp chung."""
    out = set()
    for c in cards:
        for o in c.get("operations") or []:
            out.add(o)
            out.update(s for s in o.partition(" ")[2].split("/") if s and not s.startswith("{") and len(s) > 3
                       and s != "api")
        for k in ("id", "key", "area", "expected", "symptom"):
            if c.get(k):
                out.add(c[k])
    return out


def check_leak(text, cards):
    """Chuỗi riêng của case có trong text, khớp theo ranh giới từ (đoạn path `test` không khớp nhãn `same_test`)."""
    return sorted(s for s in leak_strings(cards) if re.search(r"(?<![\w-])" + re.escape(s) + r"(?![\w-])", text))


def render_md(run, s):
    lines = [f"# Miss analysis: {run}", "",
             f"Trong phạm vi: {s['in_scope']} lỗi đã biết; bắt được: {s['found']}; báo dưới key khác "
             f"(`found_alias`): {s.get('found_alias', 0)}.", "",
             "| Khâu | Số lỗi |", "| --- | --- |"]
    for st in ORDER:
        if s["stage"].get(st):
            lines.append(f"| {st} | {s['stage'][st]} |")
    if s["sub"]:
        lines += ["", "Nhãn phụ: " + ", ".join(f"{k} {v}" for k, v in sorted(s["sub"].items()))]
    for ax, t in s["by"].items():
        cols = [c for c in ORDER if any(c in v for v in t.values())]
        lines += ["", f"## Theo {ax}", "", "| " + ax + " | " + " | ".join(cols) + " |",
                  "| --- |" + " --- |" * len(cols)]
        for k, v in t.items():
            lines.append(f"| {k} | " + " | ".join(str(v.get(c, 0)) for c in cols) + " |")
    if s.get("notes"):
        lines += ["", "Ghi chú: " + ", ".join(f"{k} {v}" for k, v in sorted(s["notes"].items()))]
    return "\n".join(lines) + "\n"
