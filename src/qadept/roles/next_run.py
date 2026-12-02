"""F56: tự chạy vòng tiếp theo trong campaign (docs/features/F56-auto-next-run.md).

Cổng 0 token quyết có chạy tiếp không (số vòng, ngân sách còn, finding mới mỗi USD của vòng vừa xong); qua cổng thì
một session viết yêu cầu cho vòng sau từ campaign summary. Yêu cầu đi qua intake như yêu cầu của người dùng."""
import json
import time
from pathlib import Path

from .. import runs as runmod

ROLE = "next_run"
REPORTED = ("accepted", "verified")
DEFAULTS = {"enabled": False, "max_runs": 2, "min_findings_per_usd": 1.0, "min_usd_left": 3.0, "total_usd": None}


def settings(cfg):
    a = cfg.get("auto_runs") or {}
    if not isinstance(a, dict):
        raise ValueError("auto_runs phải là mapping")
    return {**DEFAULTS, **a}


def last_run_stats(led, campaign):
    """Số đo của run gần nhất: id, số run, finding báo mới (accepted, verified), chi phí, chi phí cả campaign."""
    rs = runmod.runs(led, campaign)
    if not rs:
        return None
    start = rs[-1]["seq"]
    new = led.one("""SELECT COUNT(*) AS n FROM findings f WHERE f.status IN ('accepted', 'verified')
                     AND (SELECT MIN(seq) FROM events e WHERE e.kind = 'finding.drafted' AND e.ref = f.id) > ?""",
                  (start,))["n"]
    usd = led.one("""SELECT COALESCE(SUM(s.cost_usd), 0) AS u FROM sessions s
                     WHERE (SELECT MIN(seq) FROM events e WHERE e.kind = 'session.started' AND e.ref = s.id) > ?""",
                  (start,))["u"]
    total = led.one("SELECT COALESCE(SUM(cost_usd), 0) AS u FROM sessions")["u"]
    return {"run": rs[-1]["id"], "runs": len(rs), "new_findings": new, "run_usd": round(usd or 0, 2),
            "campaign_usd": round(total or 0, 2)}


def decide(stats, st, hard_usd):
    """(chạy tiếp?, lý do). Không gọi LLM. Trần cả campaign: `total_usd`, mặc định `hard_usd` nhân `max_runs`."""
    if not st.get("enabled"):
        return False, "auto_runs tắt"
    if stats is None:
        return False, "chưa có run"
    if stats["runs"] >= int(st["max_runs"]):
        return False, f"đã đủ {stats['runs']} run (max_runs {st['max_runs']})"
    cap = float(st.get("total_usd") or float(hard_usd) * int(st["max_runs"]))
    left = cap - stats["campaign_usd"]
    if left < float(st["min_usd_left"]):
        return False, f"còn {left:.2f} USD, dưới {st['min_usd_left']}"
    rate = stats["new_findings"] / stats["run_usd"] if stats["run_usd"] > 0 else 0.0
    if rate < float(st["min_findings_per_usd"]):
        return False, f"run {stats['run']}: {rate:.2f} finding mới mỗi USD, dưới {st['min_findings_per_usd']}"
    return True, f"run {stats['run']}: {stats['new_findings']} finding mới, {rate:.2f} mỗi USD; còn {left:.2f} USD"


def build_task(summary, stats):
    return {"role": ROLE, "history": summary, "last_run": stats}


def validate(raw):
    """`request.json` của session: {"request": str, "rationale": str}. Trả request hoặc None."""
    if not isinstance(raw, dict):
        return None
    req = raw.get("request")
    if not isinstance(req, str) or not 20 <= len(req.strip()) <= 1500:
        return None
    return req.strip()


def write_request(backend_cls, sb, ws, summary, stats, model=None, budget=None, poll=2):
    """Chạy session viết yêu cầu. Trả (request hoặc None, chi phí, thư mục session, lỗi)."""
    from ..env.backend import SessionSpec
    from .tester import write_task_dir
    sid = time.strftime("n%Y%m%d-%H%M%S")
    base = Path(ws) / "next-run" / sid
    write_task_dir(base / "task", build_task(summary, stats))
    (base / "out").mkdir(parents=True, exist_ok=True)
    h = backend_cls(sb).run_session(SessionSpec(sid, ROLE, base / "task", base / "out",
                                                budget or {"usd": 0.5, "minutes": 8}, model))
    while not h.poll():
        time.sleep(poll)
    res = h.result()
    f = base / "out" / "request.json"
    raw = None
    if f.exists():
        try:
            raw = json.loads(f.read_text())
        except ValueError:
            raw = None
    return validate(raw), res.cost_usd, base, res.error
