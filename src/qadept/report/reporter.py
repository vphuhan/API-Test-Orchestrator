"""Campaign report bằng Markdown, dựng từ ledger (docs/features/F10-reporter.md). Chỉ đọc ledger."""
import json
from collections import Counter, defaultdict
from pathlib import Path

ORDER = ("passed", "defect", "inconclusive", "blocked", "ready", "in_progress", "waiting", "new", "dropped", "stale")


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def campaign_report(led, campaign):
    c = led.one("SELECT * FROM campaigns WHERE id = ?", (campaign,))
    if c is None:
        raise ValueError(f"không có campaign {campaign}")
    sessions = led.query("SELECT s.* FROM sessions s JOIN tasks t ON s.task = t.id WHERE t.campaign = ? ORDER BY s.id",
                         (campaign,))
    unit_ids = {u for t in led.query("SELECT units FROM tasks WHERE campaign = ?", (campaign,))
                for u in _j(t["units"], [])}
    units = [u for u in led.query("SELECT * FROM units ORDER BY area, aspect, subject")]
    # unit của campaign: unit đã vào task của campaign, cộng unit còn chờ (W0: một campaign mỗi department)
    units = [u for u in units if u["id"] in unit_ids or u["status"] in ("ready", "new", "waiting")]
    findings = [f for f in led.query("SELECT * FROM findings ORDER BY id") if set(_j(f["units"], [])) & unit_ids]
    cost = sum(s["cost_usd"] or 0 for s in sessions)
    st = Counter(u["status"] for u in units)

    L = [f"# Campaign report: {campaign}", "",
         f"Mục tiêu: {c['goal']}  ", f"Trạng thái: {c['status']} · bắt đầu {c['started']} · kết thúc {c['ended'] or '-'}", "",
         "## 1. Tóm tắt", "",
         f"- Chi phí: {cost:.2f} USD, {len(sessions)} session.",
         f"- Work unit: {len(units)}; " + ", ".join(f"{k} {st[k]}" for k in ORDER if st[k]) + ".",
         f"- Finding: {len(findings)}" + ("; " + ", ".join(f"{k} {v}" for k, v in
                                                       Counter(f['status'] for f in findings).items()) if findings else "")
         + ".", ""]

    L += ["## 2. Work unit theo area và aspect", "", "| Area | Aspect | " + " | ".join(ORDER[:6]) + " |",
          "| --- | --- |" + " --- |" * 6]
    grid = defaultdict(Counter)
    for u in units:
        grid[(u["area"], u["aspect"])][u["status"]] += 1
    for (area, aspect), cnt in sorted(grid.items()):
        L.append(f"| {area} | {aspect} | " + " | ".join(str(cnt[k] or "") for k in ORDER[:6]) + " |")
    L.append("")

    def finding_block(f):
        d = _j(f["detail"], {}) or {}
        tests = _j(f["tests"], [])
        req = ""
        if tests:
            t = led.one("SELECT spec FROM tests WHERE name = ?", (tests[0],))
            req = (_j(t["spec"], {}) or {}).get("request", "") if t else ""
        subj = [led.one("SELECT aspect, subject FROM units WHERE id = ?", (u,)) for u in _j(f["units"], [])]
        out = [f"### {f['id']}: {f['title']}", "",
               f"- Unit: " + "; ".join(f"{s['aspect']} {s['subject']}" for s in subj if s),
               f"- Request: `{req}`" if req else "- Request: (không có)",
               f"- Kỳ vọng ({d.get('expect_from') or '-'}): {d.get('quote') or '-'}",
               f"- Mong đợi: {d.get('expected') or '-'}. Quan sát: {f['observed'] or '-'}"]
        if f["note"]:
            out.append(f"- Ghi chú: {f['note']}")
        return out + [""]

    ver = [f for f in findings if f["status"] in ("verified", "accepted")]
    L += ["## 3. Finding đã xác minh", ""] + ([x for f in ver for x in finding_block(f)] or ["(không có)", ""])
    other = [f for f in findings if f not in ver]
    L += ["## 4. Finding chưa xác minh hoặc bị trả về", ""]
    L += [x for f in other for x in finding_block(f)] or ["(không có)", ""]

    L += ["## 5. Unit không kết luận được hoặc bị chặn", ""]
    rows = [u for u in units if u["status"] in ("inconclusive", "blocked")]
    if rows:
        L += ["| Unit | Trạng thái | Lý do | Ghi chú |", "| --- | --- | --- | --- |"]
        for u in rows:
            cc = _j(u["conclusion"], {}) or {}
            L.append(f"| {u['aspect']} {u['subject']} | {u['status']} | {cc.get('reason_code') or '-'} | "
                     f"{(cc.get('note') or '').replace('|', '/')[:120]} |")
    else:
        L.append("(không có)")
    L.append("")

    L += ["## 6. Session", "", "| Session | Role | Task | Chi phí (USD) | Mã thoát |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {s['id']} | {s['role']} | {s['task']} | {s['cost_usd'] or 0:.2f} | {s['exit_code']} |" for s in sessions]
    return "\n".join(L) + "\n"


def write_report(led, campaign, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(campaign_report(led, campaign))
    return p
