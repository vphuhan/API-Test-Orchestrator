"""Role Analyst tối thiểu: area map, expectation có kiểm nguyên văn, rule unit (docs/features/F13-analyst.md).

- `make_analyst_tasks`: mỗi area có unit trong campaign mà chưa có area map và chưa có task Analyst thì tạo một task;
  `tasks.units` chứa id area.
- `build_analyst_task`: task.json cho một area.
- `ingest_analyst`: kiểm output; expectation phải có nguyên văn trong file nó dẫn; ghi expectation, rule unit, area map.
"""
import hashlib
import json
import re
import shutil
from pathlib import Path

from .. import contracts
from ..ledger.ids import expectation_id, unit_id, last_task_seq
from ..verify import checks as ck

ROLE = "analyst"
ASPECTS = ("K2", "K3", "K4", "K5", "K6", "K7")
KINDS = ("docs", "tests", "spec", "standard")  # F43: standard invariant, nguồn ở kit/standards/sources/
RISKS = ("high", "medium", "low")
MAX_UNITS = 40  # F34: chỉ chặn sinh lan man; phần bị cắt là phần hạng thấp nhất
DEFAULT_ASPECTS = ("K3", "K4", "K5", "K6", "K7")  # F34: K1, K2 để cho Scanner
SOURCE_SCORE = {"docs": 3, "spec": 2, "tests": 2, "standard": 1.5}  # F43: dưới nguồn của project, trên không nguồn
RISK_SCORE = {"high": 2, "medium": 1, "low": 0}


def rank(source_kind, risk):
    """Hạng của rule unit (F34 mục 2.2): 3 x điểm nguồn + điểm rủi ro; không có expectation thì nguồn 1."""
    return 3 * SOURCE_SCORE.get(source_kind, 1) + RISK_SCORE.get(risk, 0)


def allowed_aspects(cfg_aspects=None):
    """Aspect Analyst được sinh: aspect trong cấu hình cộng K7; cấu hình không nêu thì DEFAULT_ASPECTS."""
    if not cfg_aspects:
        return DEFAULT_ASPECTS
    return tuple(a for a in ASPECTS if a in set(cfg_aspects) | {"K7"})
KIT_DIR = Path(__file__).resolve().parents[2] / "agent_kit"  # F43: chỉ standards/sources/ được dẫn
STANDARD_PREFIX = "standards/sources/"
SOURCE = re.compile(r"^(?P<root>repo|input|docs|kit)/(?P<path>[^:]+):(?P<line>\d+)(?:-\d+)?$")


def _has_task(ledger, campaign, area):
    for t in ledger.query("SELECT units FROM tasks WHERE campaign = ? AND role = ?", (campaign, ROLE)):
        if area in json.loads(t["units"] or "[]"):
            return True
    return False


def make_analyst_tasks(ledger, campaign, budget, actor="dispatcher", scope=None):
    """`scope`: chỉ các area của campaign (None: mọi area có unit `ready`).

    F45: từ run thứ hai, mỗi area trong phạm vi của run có một task Analyst mới (kể cả area đã có area map), một lần
    mỗi run."""
    from .. import runs as runmod
    run = runmod.current(ledger, campaign)
    if run and run["id"] != "r01":
        areas = sorted(scope) if scope is not None else [
            r["area"] for r in ledger.query("SELECT DISTINCT area FROM units ORDER BY area")]
        done = set()
        for t in ledger.query("SELECT e.seq, t.units FROM tasks t JOIN events e ON e.kind = 'task.created' "
                              "AND e.ref = t.id WHERE t.campaign = ? AND t.role = ?", (campaign, ROLE)):
            if t["seq"] > run["seq"]:
                done.update(json.loads(t["units"] or "[]"))
        areas = [a for a in areas if a not in done]
    else:
        areas = [r["area"] for r in ledger.query("SELECT DISTINCT area FROM units WHERE status = 'ready' ORDER BY area")
                 if scope is None or r["area"] in scope]
        areas = [a for a in areas if not ((ledger.one("SELECT map_path FROM areas WHERE id = ?", (a,)) or {})
                                          .get("map_path") or _has_task(ledger, campaign, a))]
    n = last_task_seq(ledger)
    new = []
    for a in areas:
        n += 1
        tid = f"t{n:04d}"
        ledger.append("task.created", actor, {"id": tid, "campaign": campaign, "role": ROLE, "units": [a],
                                              "budget": budget}, campaign=campaign)
        new.append(tid)
    return new


def _brief(ledger, campaign):
    from .intake import task_brief  # F22
    return task_brief(ledger, campaign)


def build_analyst_task(ledger, task_id, aspects=DEFAULT_ASPECTS):
    t = ledger.one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if t is None or t["role"] != ROLE:
        raise ValueError(f"không có task analyst {task_id}")
    aid = json.loads(t["units"])[0]
    a = ledger.one("SELECT * FROM areas WHERE id = ?", (aid,))
    units = [{"subject": u["subject"], "aspect": u["aspect"]}
             for u in ledger.query("SELECT subject, aspect FROM units WHERE area = ? ORDER BY aspect, subject", (aid,))]
    return {"task_id": task_id, "attempt": t["attempt"], "role": ROLE, "campaign": t["campaign"],
            "budget": json.loads(t["budget"] or "{}"),
            "area": {"id": aid, "name": a["name"] if a else aid, "operations": json.loads(a["operations"]) if a else []},
            "existing_units": units, "max_units": MAX_UNITS, "aspects": list(aspects),
            **({"brief": _brief(ledger, t["campaign"])} if _brief(ledger, t["campaign"]) else {}),
            **_run_context(ledger, t["campaign"], aid),
            "outputs": ["area-map.md", "expectations.jsonl", "units.jsonl"]}


def _run_context(ledger, campaign, area_id):
    """F45: từ run thứ hai, task có `run`, `run_brief` và `history` của area (việc các run trước đã làm)."""
    from .. import runs as runmod
    from ..report.summary import analyst_history
    from .intake import run_brief
    run = runmod.current(ledger, campaign)
    if not run or run["id"] == "r01":
        return {}
    hist, files = analyst_history(ledger, campaign, area_id, run["seq"])
    out = {"run": run["id"], **({"run_brief": run_brief(ledger, campaign)} if run_brief(ledger, campaign) else {})}
    if hist:
        out["history"] = hist
    if files:
        out["_files"] = files
    return out


def _jsonl(path):
    rows, errs = [], []
    if not path.exists():
        return None, [f"thiếu {path.name}"]
    for i, line in enumerate(path.read_text(errors="replace").splitlines()):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            errs.append(f"{path.name} dòng {i + 1}: không phải JSON")
            continue
        rows.append(r if isinstance(r, dict) else {})
    return rows, errs


def _verbatim(roots, source, quote):
    """Câu trích có nguyên văn trong file `source` (`repo/...:dòng`) không. Trả (đúng?, path, dòng)."""
    src = (source or "").strip()
    src = src[len("/work/"):] if src.startswith("/work/") else src
    m = SOURCE.match(src)
    if not m:
        return False, None, None
    root, rel = (str(KIT_DIR) if m["root"] == "kit" else roots.get(m["root"])), m["path"].lstrip("/")
    if not root or (m["root"] == "kit" and not rel.startswith(STANDARD_PREFIX)):
        return False, None, None
    if isinstance(root, dict):  # F30: nhiều nguồn, `repo/<tên>/<path>`
        name, _, rel = rel.partition("/")
        if not root.get(name) or not rel:
            return False, None, None
        root = root[name]
    base = Path(root).resolve()
    p = (base / rel).resolve()
    if base not in p.parents or not p.is_file():
        return False, None, None
    frags = ck.fragments(quote)
    if not frags:
        return False, None, None
    text = ck.normalize(p.read_text(errors="replace"))
    return all(f in text for f in frags), f"{m['root']}/{m['path']}", int(m["line"])



SEQUENCE_MAX = 3  # F55: tối đa unit chuỗi trạng thái mỗi operation


def sequence_of(u):
    """F55: `sequence` hợp lệ của unit K5 ({precondition_steps, forbidden_action, expected}) hoặc None."""
    sq = u.get("sequence")
    if u.get("aspect") != "K5" or not isinstance(sq, dict):
        return None
    steps = sq.get("precondition_steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 6 or not all(isinstance(x, str) and x.strip() for x in steps):
        return None
    act, exp = sq.get("forbidden_action"), sq.get("expected")
    if not (isinstance(act, str) and act.strip() and isinstance(exp, str) and exp.strip()):
        return None
    return {"precondition_steps": [x.strip()[:300] for x in steps], "forbidden_action": act.strip()[:300],
            "expected": exp.strip()[:300]}

def ingest_analyst(ledger, task, out_dir, roots, department, map_dir, actor="ingest", followup=False):
    """`roots`: {"repo": thư mục host hoặc {tên: thư mục}, "input": ..., "docs": ...}. `map_dir`: nơi lưu area map bền.

    `followup` (F40): Analyst vòng hai; không cần và không ghi đè area map, unit có `basis.round = 2`."""
    out = Path(out_dir)
    tid, att = task["task_id"], task["attempt"]
    row = ledger.one("SELECT attempt FROM tasks WHERE id = ?", (tid,))
    if row is None:
        return {"ok": False, "errors": [f"không có task {tid}"]}
    if row["attempt"] != att:
        return {"ok": False, "stale": True, "errors": [f"attempt {att} đã cũ (hiện tại {row['attempt']})"]}
    errs = []
    amap = out / ("followup.md" if followup else "area-map.md")
    if not followup and (not amap.exists() or not amap.read_text(errors="replace").strip()):
        errs.append("thiếu area-map.md hoặc rỗng")
    exps, e1 = _jsonl(out / "expectations.jsonl")
    units, e2 = _jsonl(out / "units.jsonl")
    errs += e1 + e2
    if exps is None or units is None or errs:
        return {"ok": False, "errors": errs}
    area = task["area"]
    ops = set(area["operations"])
    kept_exp, dropped_exp = {}, []
    for i, e in enumerate(exps):
        kind = e.get("kind")
        ok, path, line = _verbatim(roots, e.get("source"), e.get("quote") or "")
        std_src = str(e.get("source") or "").replace("/work/", "", 1).startswith("kit/")
        if kind not in KINDS or not ok or (kind == "standard") != std_src:
            dropped_exp.append({"line": i, "source": e.get("source"), "reason": "kind lạ" if kind not in KINDS
                                else "không có nguyên văn trong file dẫn" if not ok
                                else "kind standard phải dẫn kit/standards/sources/ và ngược lại"})
            continue
        kept_exp[i] = {"id": expectation_id(path, e["quote"]), "quote": e["quote"], "source_path": path,
                       "source_line": line, "kind": kind}
    have = {r["id"] for r in ledger.query("SELECT id FROM units")}
    allowed = tuple(task.get("aspects") or ASPECTS)
    cand, dropped_units = [], []
    for u in units:
        ex = u.get("expectation")
        reason = None
        if u.get("subject") not in ops:
            reason = "subject ngoài area"
        elif u.get("aspect") not in ASPECTS:
            reason = "aspect lạ"
        elif u.get("aspect") not in allowed:
            reason = "aspect ngoài cấu hình"
        elif u.get("aspect") == "K7" and not isinstance(ex, int):
            reason = "K7 cần expectation"
        elif isinstance(ex, int) and ex not in kept_exp:
            reason = "expectation bị bỏ hoặc không có"
        if reason:
            dropped_units.append({"subject": u.get("subject"), "aspect": u.get("aspect"), "reason": reason})
            continue
        eid = kept_exp[ex]["id"] if isinstance(ex, int) else None
        hyp = (u.get("hypothesis") or "")[:600]
        seq = sequence_of(u)  # F55: chuỗi trạng thái cho K5
        if seq and sum(1 for k in cand if k["subject"] == u["subject"] and "sequence" in k["basis"]) >= SEQUENCE_MAX:
            seq = None
        # F40: giả thuyết vòng hai không có expectation lấy mã theo giả thuyết, không thì trùng unit vòng một
        uid = unit_id(department, "operation", u["subject"], u["aspect"],
                      "seq:" + hashlib.sha1(json.dumps(seq, sort_keys=True).encode("utf-8")).hexdigest()[:12] if seq
                      else eid if eid or not followup else "fu:" + hashlib.sha1(hyp.encode("utf-8")).hexdigest()[:12])
        if (uid in have or any(k["id"] == uid for k in cand)) and task.get("run") and not eid and hyp:
            # F45: run sau, hypothesis mới trên (operation, aspect) đã có unit: mã theo hypothesis thay vì bỏ
            uid = unit_id(department, "operation", u["subject"], u["aspect"],
                          "h:" + hashlib.sha1(hyp.encode("utf-8")).hexdigest()[:12])
        if uid in have or any(k["id"] == uid for k in cand):
            dropped_units.append({"subject": u["subject"], "aspect": u["aspect"], "reason": "trùng unit đã có"})
            continue
        risk = u.get("risk") if u.get("risk") in RISKS else None
        unit_area = (task.get("op_area") or {}).get(u["subject"], area["id"])  # F29: unit xuyên area về area sở hữu
        cand.append({"id": uid, "area": unit_area, "subject_kind": "operation", "subject": u["subject"],
                     "aspect": u["aspect"], "origin": "analyst", "expectation": eid, "risk": risk,
                     "priority": rank(kept_exp[ex]["kind"] if isinstance(ex, int) else None, risk),
                     "basis": {"hypothesis": hyp, **({"run": task["run"]} if task.get("run") else {}), **({"round": 2, "followup_of": str(u.get("followup_of") or "gap")[:80]}
                                                     if followup and not task.get("cross") else {}),
                               **({"cross": [str(x) for x in (u.get("related_areas") or [])][:6]}
                                  if task.get("cross") else {}),
                               **({"sequence": seq} if seq else {})}})
    # F34: cắt theo hạng, không theo thứ tự agent viết; sort ổn định giữ thứ tự viết trong cùng hạng
    cand.sort(key=lambda k: -k["priority"])
    cap = int(task.get("max_units") or MAX_UNITS) if followup else MAX_UNITS
    kept_units = cand[:cap]
    dropped_units += [{"subject": k["subject"], "aspect": k["aspect"], "reason": f"quá {cap} unit (hạng thấp)"}
                      for k in cand[cap:]]
    map_dir = Path(map_dir)
    map_dir.mkdir(parents=True, exist_ok=True)
    if followup:  # ghi chú vòng hai (nếu có) để cạnh area map, không ghi đè
        dest = map_dir / f"{area['id']}.followup.md"
        if amap.exists() and amap.read_text(errors="replace").strip():
            shutil.copy(amap, dest)
    else:
        dest = map_dir / (f"{area['id']}.{task['run']}.md" if task.get("run") else f"{area['id']}.md")  # F45
        shutil.copy(amap, dest)
    camp = task.get("campaign")
    with ledger.transaction():
        for e in kept_exp.values():
            ledger.append("expectation.added", actor, e, campaign=camp)
        for u in kept_units:
            ledger.append("unit.created", actor, u, campaign=camp)
            ledger.append("unit.status", actor, {"id": u["id"], "status": "ready"}, campaign=camp)
        if task.get("cross"):
            ledger.append("campaign.cross_analyzed", actor, {"campaign": camp, "task": tid,
                                                             "units": [u["id"] for u in kept_units],
                                                             "dropped_expectations": dropped_exp,
                                                             "dropped_units": dropped_units}, ref=camp, campaign=camp)
        elif followup:
            ledger.append("area.followed_up", actor, {"id": area["id"], "campaign": camp, "task": tid,
                                                      "units": [u["id"] for u in kept_units],
                                                      "dropped_expectations": dropped_exp,
                                                      "dropped_units": dropped_units}, campaign=camp)
        else:
            ledger.append("area.mapped", actor, {"id": area["id"], "map_path": str(dest), "task": tid,
                                                 "dropped_expectations": dropped_exp, "dropped_units": dropped_units},
                          campaign=camp)
    return {"ok": True, "errors": [], "units": len(kept_units), "tests": 0, "findings": 0,
            "expectations": len(kept_exp), "dropped_expectations": len(dropped_exp),
            "dropped_units": len(dropped_units)}
