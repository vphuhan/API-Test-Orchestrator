"""Clarification (docs/features/F46-clarification.md): Tester hỏi khi expectation mơ hồ, Analyst trả lời theo lô có
nguồn trích, câu không trả lời được lên human queue (F23).

- `raise_clarifications`: unit `inconclusive` vì `ambiguous_expectation`, chưa được hỏi trong run hiện tại, gom theo
  (area, resource, aspect) thành một clarification `CL001`...
- `make_clarify_tasks`: task `analyst_clarify` cho area khi Tester xong area, hoặc khi đủ `batch_min` câu hỏi mở;
  `tasks.units` chứa mã clarification.
- `build_clarify_task`, `ingest_clarify`: câu trả lời `answered` (câu trích nguyên văn từ docs, test, spec, standard;
  không nhận code ứng dụng), `lead` (operation anh em, chỉ là hướng thử), `unanswered` (lên người).
- `close_open`: cuối campaign, clarification còn mở thành `escalated` để F23 gom như cũ.
- `answers_for`: câu trả lời cho một unit, đưa vào task Tester.
"""
import json
import re
from pathlib import Path

from ..human.queue import raise_decision, resource
from ..ledger.ids import expectation_id, last_task_seq
from ..verify.checks import DOC_EXT
from . import analyst as an
from .followup import _tester_busy

ROLE = "analyst_clarify"
ACTOR = "clarify"
BATCH_MIN = 6
MAX_PER_TASK = 12
NOTE_CHARS = 400
MAP_CHARS = 12000
MAX_EXPECTATIONS = 30
STATUSES = ("answered", "lead", "unanswered")
KINDS = ("docs", "tests", "spec", "standard")
SPEC_EXT = {".json", ".yaml", ".yml"}
# file test theo quy ước chung của nhiều ngôn ngữ: thư mục `test`, `tests`, `*_tests`, `__tests__`, `spec`, `e2e`;
# file `test_*`, `*_test.*`, `*.test.*`, `*.spec.*`
TEST_PATH = re.compile(r"(^|/)([\w-]*tests?|__tests__|specs?|e2e)(/|$)|(^|/)test_[^/]+$|_test\.\w+$|\.(test|spec)\.\w+$",
                       re.I)


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def _run_seq(led, campaign):
    """Seq bắt đầu run hiện tại (F45); 0 khi chưa có run."""
    try:
        from .. import runs as runmod
    except ImportError:
        return 0
    run = runmod.current(led, campaign)
    return (run or {}).get("seq") or 0


def raise_clarifications(led, campaign, scope=None, actor=ACTOR):
    """Mở clarification cho unit chưa kết luận được vì expectation mơ hồ. Mỗi unit hỏi tối đa một lần mỗi run; unit
    đã thuộc decision (đã lên người) không hỏi. Trả danh sách mã mới."""
    since = _run_seq(led, campaign)
    asked = {r["unit"] for r in led.query(
        "SELECT cu.unit FROM clarification_units cu JOIN clarifications c ON c.id = cu.clarification "
        "WHERE c.campaign = ? AND (c.raised_seq >= ? OR c.status = 'open')", (campaign, since))}
    asked |= {r["unit"] for r in led.query("SELECT unit FROM decision_units")}
    groups = {}
    for u in led.query("SELECT * FROM units WHERE status = 'inconclusive' ORDER BY area, subject, aspect, id"):
        cc = _j(u["conclusion"], {}) or {}
        if cc.get("reason_code") != "ambiguous_expectation" or u["id"] in asked:
            continue
        if scope is not None and u["area"] not in scope:
            continue
        groups.setdefault((u["area"], resource(u["subject"]), u["aspect"]), []).append((u, cc))
    n = led.one("SELECT COUNT(*) AS n FROM clarifications")["n"]
    new = []
    for (area, res, aspect), items in sorted(groups.items()):
        n += 1
        cid = f"CL{n:03d}"
        asks = []
        for u, cc in items:
            q = cc.get("question") or {}
            asks.append({"unit": u["id"], "subject": u["subject"], "ask": q.get("ask"),
                         "searched": q.get("searched") or [], "note": (cc.get("note") or "")[:NOTE_CHARS]})
        lines = [f"- {a['subject']} ({aspect}): {a['ask'] or a['note'][:200] or 'không rõ hành vi đúng'}" for a in asks]
        led.append("clarification.raised", actor, {"id": cid, "campaign": campaign, "area": area, "aspect": aspect,
                                                   "resource": res, "question": "\n".join(lines),
                                                   "units": [a["unit"] for a in asks], "asks": asks},
                   campaign=campaign)
        new.append(cid)
    return new


def _assigned(led, campaign):
    return {c for t in led.query("SELECT units FROM tasks WHERE campaign = ? AND role = ?", (campaign, ROLE))
            for c in _j(t["units"], [])}


def make_clarify_tasks(led, campaign, budget, scope=None, max_attempts=3, batch_min=BATCH_MIN, actor="dispatcher"):
    """Task Analyst trả lời cho clarification mở chưa giao. Trả danh sách task mới."""
    taken = _assigned(led, campaign)
    by_area = {}
    for c in led.query("SELECT id, area FROM clarifications WHERE campaign = ? AND status = 'open' ORDER BY id",
                       (campaign,)):
        if c["id"] not in taken and (scope is None or c["area"] in scope):
            by_area.setdefault(c["area"], []).append(c["id"])
    n = last_task_seq(led)
    new = []
    for area, ids in sorted(by_area.items()):
        idle = not _tester_busy(led, campaign, area, max_attempts) and not led.one(
            "SELECT 1 AS x FROM units WHERE area = ? AND status IN ('ready', 'in_progress') LIMIT 1", (area,))
        if not idle and len(ids) < batch_min:
            continue
        for i in range(0, len(ids), MAX_PER_TASK):
            n += 1
            tid = f"t{n:04d}"
            led.append("task.created", actor, {"id": tid, "campaign": campaign, "role": ROLE,
                                               "units": ids[i:i + MAX_PER_TASK], "budget": budget}, campaign=campaign)
            new.append(tid)
    return new


def _clarification(led, cid):
    c = led.one("SELECT * FROM clarifications WHERE id = ?", (cid,))
    if c is None:
        return None
    p = led.one("SELECT payload FROM events WHERE kind = 'clarification.raised' AND ref = ?", (cid,))
    asks = (_j(p["payload"], {}) if p else {}).get("asks") or []
    c["units"] = [r["unit"] for r in led.query("SELECT unit FROM clarification_units WHERE clarification = ? "
                                                "ORDER BY unit", (cid,))]
    c["asks"] = asks
    return c


def _area_expectations(led, area):
    rows = led.query("SELECT DISTINCT e.quote, e.source_path, e.source_line, e.kind FROM expectations e "
                     "JOIN units u ON u.expectation = e.id WHERE u.area = ? ORDER BY e.source_path, e.source_line",
                     (area,))
    return [{"quote": r["quote"][:300], "source": f"{r['source_path']}:{r['source_line'] or ''}".rstrip(":"),
             "kind": r["kind"]} for r in rows[:MAX_EXPECTATIONS]]


def build_clarify_task(led, task_id):
    t = led.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None or t["role"] != ROLE:
        raise ValueError(f"không có task clarify {task_id}")
    cls = [c for c in (_clarification(led, cid) for cid in _j(t["units"], [])) if c]
    if not cls:
        raise ValueError(f"task {task_id} không có clarification")
    aid = cls[0]["area"]
    a = led.one("SELECT * FROM areas WHERE id = ?", (aid,))
    items = []
    for c in cls:
        asks = []
        for x in c["asks"]:
            u = led.one("SELECT basis FROM units WHERE id = ?", (x["unit"],))
            b = _j(u and u["basis"], {}) or {}
            asks.append({**{k: x.get(k) for k in ("unit", "subject", "ask", "searched", "note") if x.get(k)},
                         **({"hypothesis": b["hypothesis"]} if b.get("hypothesis") else {})})
        items.append({"id": c["id"], "aspect": c["aspect"], "resource": c["resource"], "units": asks})
    task = {"task_id": task_id, "attempt": t["attempt"], "role": ROLE, "campaign": t["campaign"],
            "budget": _j(t["budget"], {}),
            "area": {"id": aid, "name": a["name"] if a else aid, "operations": _j(a["operations"], []) if a else [],
                     "map": "/work/task/area-map.md" if a and a["map_path"] else None},
            "expectations": _area_expectations(led, aid), "clarifications": items,
            **({"brief": an._brief(led, t["campaign"])} if an._brief(led, t["campaign"]) else {}),
            "outputs": ["answers.jsonl", "clarify.md"]}
    if a and a["map_path"] and Path(a["map_path"]).exists():
        task["_files"] = {"area-map.md": Path(a["map_path"]).read_text(errors="replace")[:MAP_CHARS]}
    return task


def source_problem(source, kind):
    """Lý do nguồn không dùng được làm câu trả lời, hoặc None. Không nhận code ứng dụng: code cho biết hệ thống làm gì,
    không cho biết phải làm gì (`kit/principles/code-is-not-the-oracle.md`)."""
    src = (source or "").strip()
    src = src[len("/work/"):] if src.startswith("/work/") else src
    m = an.SOURCE.match(src)
    if not m:
        return "source phải dạng <root>/<path>:<dòng>"
    root, path = m["root"], m["path"]
    if (kind == "standard") != (root == "kit"):
        return "kind standard phải dẫn kit/standards/sources/ và ngược lại"
    if root != "repo":
        return None
    suffix = Path(path).suffix.lower()
    if kind == "docs" and suffix in DOC_EXT:
        return None
    if kind == "tests" and TEST_PATH.search(path):
        return None
    if kind == "spec" and suffix in SPEC_EXT:
        return None
    return "nguồn là code ứng dụng, không phải docs, test hay spec"


def _lead_problem(roots, lead):
    src = (lead.get("source") or "").strip()
    src = src[len("/work/"):] if src.startswith("/work/") else src
    m = an.SOURCE.match(src)
    if not m or m["root"] not in ("repo", "input", "docs"):
        return "lead cần source dạng repo/<path>:<dòng>"
    root = roots.get(m["root"])
    rel = m["path"].lstrip("/")
    if isinstance(root, dict):
        name, _, rel = rel.partition("/")
        root = root.get(name)
    if not root:
        return "không có thư mục nguồn"
    base = Path(root).resolve()
    p = (base / rel).resolve()
    if base not in p.parents or not p.is_file():
        return "file của lead không có"
    if not str(lead.get("rule") or "").strip():
        return "lead thiếu rule (điều cần thử)"
    return None


def ingest_clarify(led, task, out_dir, roots, actor="ingest"):
    """Áp câu trả lời của Analyst. Trả {"ok", "errors", "units" (unit về ready), "answered", "lead", "escalated"}."""
    out = Path(out_dir)
    tid, att = task["task_id"], task["attempt"]
    row = led.one("SELECT attempt FROM tasks WHERE id = ?", (tid,))
    if row is None:
        return {"ok": False, "errors": [f"không có task {tid}"]}
    if row["attempt"] != att:
        return {"ok": False, "stale": True, "errors": [f"attempt {att} đã cũ (hiện tại {row['attempt']})"]}
    rows, errs = an._jsonl(out / "answers.jsonl")
    if rows is None or errs:
        return {"ok": False, "errors": errs}
    by_id = {}
    for r in rows:
        if r.get("id"):
            by_id.setdefault(r["id"], r)
    camp = task.get("campaign")
    res = {"ok": True, "errors": [], "units": 0, "tests": 0, "findings": 0, "answered": 0, "lead": 0,
           "escalated": 0, "downgraded": []}
    with led.transaction():
        for item in task["clarifications"]:
            c = _clarification(led, item["id"])
            if c is None or c["status"] != "open":
                continue
            r = by_id.get(c["id"]) or {"status": "unanswered", "reason": "không có dòng trả lời"}
            status = r.get("status")
            subset = [u for u in (r.get("units") or c["units"]) if u in c["units"]] or c["units"]
            why = None
            if status not in STATUSES:
                why = f"status lạ: {status!r}"
            elif status == "answered":
                kind = r.get("kind")
                why = ("kind lạ" if kind not in KINDS else source_problem(r.get("source"), kind)
                       or (None if str(r.get("rule") or "").strip() else "thiếu rule"))
                if why is None:
                    ok, path, line = an._verbatim(roots, r.get("source"), r.get("quote") or "")
                    if not ok:
                        why = "không có nguyên văn trong file dẫn"
            elif status == "lead":
                why = _lead_problem(roots, {**(r.get("lead") or {}), "rule": r.get("rule")})
            if why and status != "unanswered":
                res["downgraded"].append({"id": c["id"], "status": status, "reason": why})
                status = "unanswered"
            if status == "answered":
                eid = expectation_id(path, r["quote"])
                if not led.one("SELECT 1 AS x FROM expectations WHERE id = ?", (eid,)):
                    led.append("expectation.added", actor, {"id": eid, "quote": r["quote"], "source_path": path,
                                                           "source_line": line, "kind": r["kind"]}, campaign=camp)
                led.append("clarification.answered", actor,
                           {"id": c["id"], "status": "answered", "rule": r["rule"].strip(), "quote": r["quote"],
                            "source": f"{path}:{line}", "kind": r["kind"], "expectation": eid, "units": subset,
                            "task": tid}, campaign=camp)
            elif status == "lead":
                lead = r.get("lead") or {}
                led.append("clarification.answered", actor,
                           {"id": c["id"], "status": "lead", "rule": str(r["rule"]).strip(),
                            "lead": {"source": lead.get("source"), "note": lead.get("note")}, "units": subset,
                            "task": tid}, campaign=camp)
            if status in ("answered", "lead"):
                res[status] += 1
                for uid in subset:
                    u = led.one("SELECT status FROM units WHERE id = ?", (uid,))
                    if u and u["status"] == "inconclusive":
                        led.append("unit.status", actor, {"id": uid, "status": "ready"}, campaign=camp)
                        res["units"] += 1
                rest = [u for u in c["units"] if u not in subset]
                if rest:  # phần câu hỏi Analyst không trả lời: lên người với câu hỏi gốc
                    raise_decision(led, camp, c["question"], c["aspect"], c["resource"], rest, clarification=c["id"],
                                   allow=c["id"])
                continue
            q = str(r.get("question") or "").strip() or c["question"]
            searched = [str(s) for s in (r.get("searched") or [])][:10]
            text = q + (("\n\nAnalyst đã tìm: " + ", ".join(searched)) if searched else "")
            did = raise_decision(led, camp, text, c["aspect"], c["resource"], c["units"], clarification=c["id"],
                                 allow=c["id"])
            led.append("clarification.escalated", actor,
                       {"id": c["id"], "reason": r.get("reason") or (why or "Analyst không tìm được nguồn"),
                        "question": q, "searched": searched, "decision": did, "task": tid}, campaign=camp)
            res["escalated"] += 1
    return res


def close_open(led, campaign, actor=ACTOR):
    """Clarification còn mở khi campaign kết thúc: escalated (chưa có câu trả lời), để F23 gom unit như trước."""
    rows = led.query("SELECT id FROM clarifications WHERE campaign = ? AND status = 'open' ORDER BY id", (campaign,))
    for r in rows:
        led.append("clarification.escalated", actor, {"id": r["id"], "reason": "campaign kết thúc khi chưa có câu trả lời"},
                   campaign=campaign)
    return [r["id"] for r in rows]


def answers_for(led, unit_id):
    """Câu trả lời `answered` hoặc `lead` có áp cho unit (mới nhất trước)."""
    out = []
    for c in led.query("SELECT c.* FROM clarifications c JOIN clarification_units cu ON cu.clarification = c.id "
                       "WHERE cu.unit = ? AND c.status IN ('answered', 'lead') ORDER BY c.last_seq DESC", (unit_id,)):
        a = _j(c["answer"], {}) or {}
        if unit_id not in (a.get("units") or []):
            continue
        item = {"id": c["id"], "status": c["status"], "rule": a.get("rule")}
        if c["status"] == "answered":
            item.update({"quote": a.get("quote"), "source": a.get("source"), "kind": a.get("kind")})
        else:
            item["lead"] = a.get("lead")
        out.append(item)
    return out


def summary(led, campaign):
    """Số đếm và danh sách cho report."""
    rows = led.query("SELECT * FROM clarifications WHERE campaign = ? ORDER BY id", (campaign,))
    for r in rows:
        r["answer"] = _j(r["answer"], {}) or {}
        r["n_units"] = led.one("SELECT COUNT(*) AS n FROM clarification_units WHERE clarification = ?",
                               (r["id"],))["n"]
    return rows
