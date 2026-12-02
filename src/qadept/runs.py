"""Run trong campaign (docs/features/F45-continuation.md mục 2.1).

Run đầu (`r01`) là phần từ `campaign.created`; mỗi run sau có event `run.started`. Ranh giới run theo seq của event,
nên bảng trạng thái không cần cột run."""
import json


def runs(led, campaign):
    """[{id, seq, request, brief}] theo thứ tự; run đầu lấy từ `campaign.created`."""
    c = led.one("SELECT seq, payload FROM events WHERE kind = 'campaign.created' AND ref = ?", (campaign,))
    if c is None:
        return []
    p = json.loads(c["payload"])
    out = [{"id": "r01", "seq": c["seq"], "request": p.get("goal"), "brief": p.get("brief")}]
    for e in led.query("SELECT seq, payload FROM events WHERE kind = 'run.started' AND campaign = ? ORDER BY seq",
                       (campaign,)):
        q = json.loads(e["payload"])
        out.append({"id": q["id"], "seq": e["seq"], "request": q.get("request"), "brief": q.get("brief")})
    return out


def current(led, campaign):
    rs = runs(led, campaign)
    return rs[-1] if rs else None


def multi(led, campaign):
    """Campaign đã có run thứ hai trở đi: role nhận lịch sử, prompt bật phần F45."""
    return len(runs(led, campaign)) > 1


def start_run(led, campaign, request, brief=None, actor="cli"):
    """Mở run mới. Campaign đã kết thúc thì mở lại. Trả id run."""
    row = led.one("SELECT status FROM campaigns WHERE id = ?", (campaign,))
    if row is None:
        raise RuntimeError(f"không có campaign {campaign}")
    rid = f"r{len(runs(led, campaign)) + 1:02d}"
    with led.transaction():
        if row["status"] not in ("running", "paused"):
            led.append("campaign.reopened", actor, {"id": campaign, "run": rid}, campaign=campaign)
        elif row["status"] == "paused":
            led.append("campaign.resumed", actor, {"id": campaign}, campaign=campaign)
        led.append("run.started", actor, {"id": rid, "campaign": campaign, "request": request,
                                          **({"brief": brief} if brief else {})}, campaign=campaign)
    return rid


def created_seq(led, kind, ref):
    """Seq của event tạo một đối tượng (unit.created, finding.drafted, task.created)."""
    r = led.one("SELECT MIN(seq) AS s FROM events WHERE kind = ? AND ref = ?", (kind, ref))
    return r["s"] if r else None
