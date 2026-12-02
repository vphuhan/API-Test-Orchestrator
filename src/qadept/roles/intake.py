"""Intake (docs/features/F22-intake.md): yêu cầu của dev thành test brief; người duyệt; campaign chạy theo brief."""
import json
import time
from pathlib import Path

ROLE = "intake"
FILE_CHARS = 30000
MAP_CHARS = 6000


def build_intake_task(request, areas, map_dir=None, files=None, previous=None, answers=None, history=None):
    """`areas`: {id: {"name", "operations"}}. `files`: {tên: văn bản} (diff, ticket). Trả task dict có `_files`.

    `history` (F45): campaign summary khi yêu cầu là một run mới của campaign đã có; brief là run brief."""
    maps = {}
    for aid in areas:
        p = Path(map_dir) / f"{aid}.md" if map_dir else None
        if p and p.exists():
            maps[f"area-maps/{aid}.md"] = p.read_text(errors="replace")[:MAP_CHARS]
    extra = {name: (text or "")[:FILE_CHARS] for name, text in (files or {}).items()}
    extra_prev = {"previous_brief": previous, "developer_answers": answers} if previous else {}
    return {"role": ROLE, "request": request, **extra_prev, **({"history": history} if history else {}),
            "areas": [{"id": aid, "name": a.get("name", aid), "operations": a["operations"],
                       "area_map": f"area-maps/{aid}.md" in maps} for aid, a in sorted(areas.items())],
            "files": sorted(extra), "outputs": ["brief.json"], "_files": {**maps, **extra}}


def validate_brief(raw, areas, known=None):
    """Giữ area và operation có trong spec. Trả (brief, ghi chú bỏ). Lỗi khi không còn area nào.

    `known` (F45, run brief): mã unit và finding có trong ledger; `reopen` chỉ giữ mã có thật."""
    if not isinstance(raw, dict):
        raise ValueError("brief.json không phải object")
    scope = raw.get("scope") or {}
    dropped = []
    keep_areas = []
    for a in scope.get("areas") or []:
        (keep_areas if a in areas else dropped).append(a)
    ops_all = {o: aid for aid, a in areas.items() for o in a["operations"]}
    keep_ops = []
    for o in scope.get("operations") or []:
        if o in ops_all:
            keep_ops.append(o)
            if ops_all[o] not in keep_areas:
                keep_areas.append(ops_all[o])
        else:
            dropped.append(o)
    if not keep_areas:
        raise ValueError(f"brief không có area hợp lệ (bỏ: {dropped})")
    rules = [r for r in raw.get("rules") or [] if isinstance(r, dict) and (r.get("text") or "").strip()]
    brief = {"intent": str(raw.get("intent") or "").strip(), "scope": {"areas": keep_areas, "operations": keep_ops},
             "rules": [{k: str(r.get(k) or "") for k in ("text", "source", "quote")} for r in rules],
             "accounts": [str(x) for x in raw.get("accounts") or []],
             "out_of_scope": [str(x) for x in raw.get("out_of_scope") or []],
             "questions": [str(x) for x in raw.get("questions") or []],
             "budget_usd": raw.get("budget_usd") if isinstance(raw.get("budget_usd"), (int, float)) else None,
             "source": "intake"}
    if known is not None:  # F45: run brief
        focus = [f for f in raw.get("focus") or [] if isinstance(f, dict) and str(f.get("text") or "").strip()]
        brief["focus"] = [{"text": str(f["text"]).strip(), "reason": str(f.get("reason") or "")} for f in focus]
        reopen = []
        for r in raw.get("reopen") or []:
            rid = str(r.get("id") if isinstance(r, dict) else r)
            if rid in known:
                reopen.append({"id": rid, "reason": str(r.get("reason") or "") if isinstance(r, dict) else ""})
            else:
                dropped.append(f"reopen {rid}")
        brief["reopen"] = reopen
        brief["kind"] = "run"
    return brief, dropped


def record_brief(led, request, brief, dropped, cost_usd=None, session=None, actor="intake", parent=None):
    n = led.one("SELECT COUNT(*) AS n FROM events WHERE kind = 'brief.drafted'")["n"]
    bid = f"B{n + 1:03d}"
    led.append("brief.drafted", actor, {"id": bid, "request": request, "brief": brief, "dropped": dropped,
                                        "cost_usd": cost_usd, "session": session,
                                        **({"parent": parent} if parent else {})})
    return bid


def briefs(led):
    out = {}
    for e in led.query("SELECT kind, payload FROM events WHERE kind IN ('brief.drafted', 'brief.approved') ORDER BY seq"):
        p = json.loads(e["payload"])
        if e["kind"] == "brief.drafted":
            out[p["id"]] = {**p, "status": "draft"}
        elif p["id"] in out:
            out[p["id"]].update(status="approved", approved_by=p.get("by"))
    return out


def approve(led, bid, by="human"):
    b = briefs(led).get(bid)
    if b is None:
        raise ValueError(f"không có brief {bid}")
    if b["status"] == "approved":
        raise ValueError(f"brief {bid} đã duyệt")
    led.append("brief.approved", "human", {"id": bid, "by": by})


def campaign_brief(led, campaign):
    """Brief đã duyệt mà campaign chạy theo (None nếu không có)."""
    row = led.one("SELECT payload FROM events WHERE kind = 'campaign.created' AND ref = ?", (campaign,))
    bid = row and json.loads(row["payload"]).get("brief")
    b = briefs(led).get(bid) if bid else None
    return {"id": bid, **b["brief"]} if b else None


def task_brief(led, campaign):
    """Phần brief đưa vào task.json của Analyst và Tester."""
    b = campaign_brief(led, campaign)
    if not b:
        return None
    return {"id": b["id"], "intent": b["intent"], "rules": b["rules"], "out_of_scope": b["out_of_scope"]}


def run_brief(led, campaign):
    """F45: phần run brief của run hiện tại đưa vào task (None ở run đầu hoặc run không có brief)."""
    from .. import runs as runmod
    run = runmod.current(led, campaign)
    if not run or run["id"] == "r01" or not run.get("brief"):
        return None
    b = briefs(led).get(run["brief"])
    if not b:
        return None
    bb = b["brief"]
    return {"id": run["brief"], "request": run["request"], "intent": bb.get("intent"), "focus": bb.get("focus") or [],
            "rules": bb.get("rules") or [], "out_of_scope": bb.get("out_of_scope") or []}


def run_intake(backend_cls, sb, ws, request, areas, map_dir=None, files=None, model=None, budget=None, poll=2,
               previous=None, answers=None, history=None):
    """Chạy session intake đồng bộ. Trả (raw brief hoặc None, chi phí, thư mục session, lỗi)."""
    from ..env.backend import SessionSpec
    from .tester import write_task_dir
    sid = time.strftime("i%Y%m%d-%H%M%S")
    base = Path(ws) / "intake" / sid
    task = build_intake_task(request, areas, map_dir, files, previous, answers, history)
    write_task_dir(base / "task", task)
    (base / "out").mkdir(parents=True, exist_ok=True)
    h = backend_cls(sb).run_session(SessionSpec(sid, ROLE, base / "task", base / "out",
                                                budget or {"usd": 1.0, "minutes": 10}, model))
    while not h.poll():
        time.sleep(poll)
    res = h.result()
    f = base / "out" / "brief.json"
    raw = None
    if f.exists():
        try:
            raw = json.loads(f.read_text())
        except ValueError:
            raw = None
    return raw, res.cost_usd, base, res.error
