"""Campaign report bằng Markdown, dựng từ ledger (docs/features/F10-reporter.md). Chỉ đọc ledger."""
import json
from collections import Counter, defaultdict
from pathlib import Path

from .repro import failing_response, failing_step, repro_script, repro_steps, step_request

ORDER = ("passed", "defect", "inconclusive", "blocked", "ready", "in_progress", "waiting", "new", "dropped", "stale")


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def _last_payload(led, kind, ref):
    rows = led.query("SELECT payload FROM events WHERE kind = ? AND ref = ? ORDER BY seq DESC LIMIT 1", (kind, ref))
    return _j(rows[0]["payload"], {}) if rows else {}


def campaign_data(led, campaign):
    """Campaign, session, unit và finding của campaign (dùng chung cho Markdown và HTML)."""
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
    return c, sessions, units, findings


def campaign_report(led, campaign):
    c, sessions, units, findings = campaign_data(led, campaign)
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

    def cell(x):
        return str(x if x not in (None, "") else "-").replace("|", "/").replace("\n", " ")

    def finding_block(f, full=False):
        """full: finding đã xác minh, viết theo dạng bug ticket (F32 2.2)."""
        d = _j(f["detail"], {}) or {}
        tests = _j(f["tests"], [])
        steps = repro_steps(led, f)
        subj = [led.one("SELECT aspect, subject FROM units WHERE id = ?", (u,)) for u in _j(f["units"], [])]
        v = _last_payload(led, "finding.verified", f["id"])
        r = _last_payload(led, "finding.reviewed", f["id"])
        src = d.get("expect_from") or "-"
        info = [("Trạng thái", f"{f['status']}" + (f" · độ tin {f['confidence']}" if f["confidence"] else "")),
                ("Người báo", f"Tester (task {f['id'].split('.')[0]})"),
                ("Unit", "; ".join(f"{x['aspect']} {x['subject']}" for x in subj if x)),
                ("Vị trí code", f"`{d['code']}`" if d.get("code") else "-"),
                ("Mong đợi", d.get("expected")), ("Thực tế", f["observed"]),
                ("Nguồn kỳ vọng", f"{src}: {d['quote']}" if d.get("quote") else src)]
        out = [f"### {f['id']}: {f['title']}", "", "| | |", "| --- | --- |"]
        out += [f"| {k} | {cell(x)} |" for k, x in info]
        out.append("")
        if steps:
            out += [f"**Bước tái hiện** (test `{tests[0]}`):", "",
                    "| Bước | Tài khoản | Request | Mong đợi | Thực tế |", "| --- | --- | --- | --- | --- |"]
            for s in steps:
                actual = "không chạy" if not s["ran"] else str(s["status"] if s["status"] is not None else "-")
                cells = [str(s["n"]), s["account"] or "-", f"`{step_request(s)}`", cell(s["expect"]), actual]
                if s["failing"]:
                    cells = [f"**{c}**" for c in cells]
                out.append("| " + " | ".join(cells) + " |")
            out.append("")
        else:
            out += ["Bước tái hiện: (finding không có test)", ""]
        if full and steps:
            fr = failing_response(led, f, steps)
            if fr:
                fs = failing_step(steps)
                out += [f"**Response thực tế** ở bước {fs['n'] if fs else '-'}: status {fr['status']}"
                        + (f"; check sai: `{'`, `'.join(fr['failed'])}`" if fr["failed"] else ""), "",
                        "```text", fr["body"] or "(rỗng)", "```", ""]
            script = repro_script(led, f)
            if script:
                out += ["**Lệnh tái hiện:**", "", "```bash", script, "```", ""]
        if v.get("reason"):
            out.append(f"- Verifier: {v['reason']}")
        if r:
            merge = f"; cùng gốc với {', '.join(r['merge_with'])}" if r.get("merge_with") else ""
            out.append(f"- Reviewer: {r['verdict']} ({r.get('classification')}, độ tin {r.get('confidence')}{merge}): "
                       f"{r['reason']}")
        elif f["note"] and f["note"] != v.get("reason"):
            out.append(f"- Ghi chú: {f['note']}")
        return out + [""]

    rank = {"high": 0, "medium": 1, "low": 2}
    acc = sorted([f for f in findings if f["status"] == "accepted"], key=lambda f: (rank.get(f["confidence"], 3), f["id"]))
    ver = [f for f in findings if f["status"] == "verified"]
    L += ["## 3. Finding đã xác minh", ""]
    if acc:
        L += ["### Reviewer chấp nhận (xếp theo độ tin)", ""] + [x for f in acc for x in finding_block(f, True)]
    if ver:
        L += (["### Verifier xác minh, chưa review", ""] if acc else []) + [x for f in ver for x in finding_block(f, True)]
    if not acc and not ver:
        L += ["(không có)", ""]
    ver = acc + ver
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
