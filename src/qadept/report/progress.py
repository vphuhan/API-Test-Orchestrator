"""Progress report (docs/features/F24-progress-coverage-cost.md mục 2.3). Code, 0 token.

Dựng ở mỗi budget checkpoint (F22) hoặc khi gọi `qadept progress`: độ phủ, finding mới từ lần báo trước, chi phí,
sự cố môi trường, mục mới trong human queue. Mỗi lần báo ghi event `progress.reported` với seq, lần sau chỉ tính phần mới."""
import json
from pathlib import Path

from .coverage import coverage, default_traffic, format_coverage
from .cost import cost, format_cost

ENV_KINDS = ("task.lease_expired", "campaign.paused", "env.incident", "circuit.opened", "circuit.closed")


def _last_seq(led, campaign):
    r = led.one("SELECT payload FROM events WHERE kind = 'progress.reported' AND campaign IS ? ORDER BY seq DESC LIMIT 1",
                (campaign,))
    return json.loads(r["payload"]).get("upto", 0) if r else 0


def progress_report(led, campaign, ws=None, traffic=None, label=None, record=True):
    since = _last_seq(led, campaign)
    upto = led.one("SELECT COALESCE(MAX(seq), 0) AS s FROM events")["s"]
    tp = traffic or (default_traffic(ws) if ws else None)
    cv = coverage(led, campaign, tp)
    cs = cost(led, campaign)
    new_f = led.query("SELECT f.id, f.title, f.status FROM findings f JOIN events e ON e.ref = f.id "
                      "AND e.kind = 'finding.drafted' WHERE e.seq > ? ORDER BY f.id", (since,))
    env = led.query(f"SELECT kind, ref, ts FROM events WHERE seq > ? AND kind IN ({','.join('?' * len(ENV_KINDS))}) "
                    "ORDER BY seq", (since, *ENV_KINDS))
    try:
        new_q = led.query("SELECT d.id, d.question FROM decisions d JOIN events e ON e.ref = d.id "
                          "AND e.kind = 'decision.raised' WHERE e.seq > ? ORDER BY d.id", (since,))
    except Exception:  # noqa: BLE001  ledger cũ chưa có bảng decisions
        new_q = []
    c = led.one("SELECT status, goal FROM campaigns WHERE id = ?", (campaign,)) or {}
    L = [f"# Progress report: {campaign}" + (f" ({label})" if label else ""), "",
         f"Mục tiêu: {c.get('goal') or '-'} · trạng thái {c.get('status') or '-'} · event {since + 1} đến {upto}", "",
         "## 1. Độ phủ", "", format_coverage(cv), "",
         f"## 2. Finding mới ({len(new_f)})", ""]
    L += [f"- {f['id']} [{f['status']}] {(f['title'] or '')[:140]}" for f in new_f] or ["Không có."]
    L += ["", "## 3. Chi phí", "", format_cost(cs), "", f"## 4. Sự cố môi trường ({len(env)})", ""]
    L += [f"- {e['ts']} {e['kind']} {e['ref'] or ''}" for e in env] or ["Không có."]
    L += ["", f"## 5. Câu hỏi mới chờ người ({len(new_q)})", ""]
    L += [f"- {q['id']}: {(q['question'] or '')[:160]}" for q in new_q] or ["Không có."]
    text = "\n".join(L) + "\n"
    if record:
        led.append("progress.reported", "reporter", {"campaign": campaign, "since": since, "upto": upto,
                                                     "label": label, "findings": len(new_f),
                                                     "cost_usd": cs["total_usd"]}, ref=campaign, campaign=campaign)
    return text, {"coverage": cv, "cost": cs, "new_findings": len(new_f), "env": len(env), "new_questions": len(new_q)}


def write_progress(led, campaign, ws, label=None):
    text, data = progress_report(led, campaign, ws=ws, label=label)
    d = Path(ws) / "reports"
    d.mkdir(parents=True, exist_ok=True)
    n = len(list(d.glob(f"{campaign}-progress-*.md"))) + 1
    p = d / f"{campaign}-progress-{n:02d}.md"
    p.write_text(text)
    (d / f"{campaign}-progress-{n:02d}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str))
    return p
