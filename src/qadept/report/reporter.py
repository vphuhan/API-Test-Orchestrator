"""Campaign report bằng Markdown, dựng từ ledger (docs/features/F10-reporter.md). Chỉ đọc ledger."""
import json
from collections import Counter, defaultdict
from pathlib import Path

from .kind import REACH_LABEL, REACH_ORDER, classify, groups, last_review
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

    rank = {"high": 0, "medium": 1, "low": 2}
    good = sorted([f for f in findings if f["status"] == "accepted"], key=lambda f: (rank.get(f["confidence"], 3), f["id"]))
    good += [f for f in findings if f["status"] == "verified"]
    other = [f for f in findings if f not in good]
    cls = {f["id"]: classify(f, repro_steps(led, f)) for f in good}
    logic = [f for f in good if cls[f["id"]]["kind"] == "logic"]
    robust = [f for f in good if cls[f["id"]]["kind"] == "robustness"]
    reviews = {f["id"]: last_review(led, f["id"]) for f in robust}
    rgroups = sorted(groups(robust, reviews), key=lambda g: (REACH_ORDER.index(cls[g[0]["id"]]["reach"]),
                                                             good.index(g[0])))
    rc = Counter(cls[g[0]["id"]]["reach"] for g in rgroups)

    L = [f"# Campaign report: {campaign}", "",
         f"Mục tiêu: {c['goal']}  ", f"Trạng thái: {c['status']} · bắt đầu {c['started']} · kết thúc {c['ended'] or '-'}", "",
         "## 1. Tóm tắt", "",
         f"- Chi phí: {cost:.2f} USD, {len(sessions)} session.",
         f"- Work unit: {len(units)}; " + ", ".join(f"{k} {st[k]}" for k in ORDER if st[k]) + ".",
         f"- Finding: {len(findings)}" + ("; " + ", ".join(f"{k} {v}" for k, v in
                                                       Counter(f['status'] for f in findings).items()) if findings else "")
         + ".",
         f"- Đã xác minh: {len(logic)} lỗi logic; {len(robust)} finding 5xx trong {len(rgroups)} nhóm cùng gốc"
         + (" (" + ", ".join(f"{REACH_LABEL[k]} {rc[k]}" for k in REACH_ORDER if rc[k]) + ")" if rgroups else "") + ".",
         ""]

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
                ("Người báo", "Scanner (Schemathesis), Verifier chạy lại" if d.get("origin") == "scanner"
                 else f"Tester (task {f['id'].split('.')[0]})"),
                ("Unit", "; ".join(f"{x['aspect']} {x['subject']}" for x in subj if x)),
                ("Vị trí code", f"`{d['code']}`" if d.get("code") else "-"),
                ("Mong đợi", d.get("expected")), ("Thực tế", f["observed"]),
                ("Nguồn kỳ vọng", f"{src}: {d['quote']}" if d.get("quote") else src)]
        from ..verify.retest import latest_retest  # F25
        rt = latest_retest(led, f["id"])
        if rt:
            info.append(("Retest", {"fixed": "đã sửa", "still_fails": "còn lỗi"}.get(rt["result"], "không ổn định")
                         + (f" ({rt['label']})" if rt.get("label") else "")))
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

    L += ["## 3. Lỗi logic", "",
          "Finding đã xác minh mà bước hỏng không phải 5xx: loại tool quét theo spec thường bỏ sót.", ""]
    L += [x for f in logic for x in finding_block(f, True)] or ["(không có)", ""]

    L += ["## 4. Lỗi 5xx (độ bền)", "",
          "Gom theo nhóm cùng gốc (Reviewer `merge_with`); mỗi nhóm một ticket đầy đủ cho finding đại diện. "
          "Xếp theo độ khó với tool quét: nhiều tài khoản, chuỗi bước, một request.", ""]
    if not rgroups:
        L += ["(không có)", ""]
    for gi, g in enumerate(rgroups, 1):
        reach = cls[g[0]["id"]]["reach"]
        L += [f"### Nhóm 5xx {gi} ({REACH_LABEL[reach]}, {len(g)} finding)", ""]
        L += finding_block(g[0], True)
        if len(g) > 1:
            L += ["Cùng gốc:", "", "| Mã | Lỗi | Request lỗi |", "| --- | --- | --- |"]
            for f in g[1:]:
                fs = failing_step(repro_steps(led, f))
                L.append(f"| {f['id']} | {cell(f['title'])} | `{step_request(fs) if fs else '-'}` |")
            L.append("")

    L += ["## 5. Finding chưa xác minh hoặc bị trả về", ""]
    L += [x for f in other for x in finding_block(f)] or ["(không có)", ""]

    L += ["## 6. Unit không kết luận được hoặc bị chặn", ""]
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

    L += ["## 7. Session", "", "| Session | Role | Task | Chi phí (USD) | Mã thoát |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {s['id']} | {s['role']} | {s['task']} | {s['cost_usd'] or 0:.2f} | {s['exit_code']} |" for s in sessions]
    from ..human import open_decisions  # F23
    qs = open_decisions(led)
    L += ["## 8. Câu hỏi chờ người", "",
          "Trả lời bằng `qadept decide --config <cfg> <mã> \"<câu trả lời>\"`; unit liên quan về ready cho campaign sau.",
          ""]
    for q in qs:
        L += [f"### {q['id']} ({q['aspect']}, `{q['resource']}`, {len(q['units'])} unit)", "", q["question"], ""]
    if not qs:
        L += ["(không có)", ""]
    from ..human.autonomy import self_decided  # F23: mức B
    sd = self_decided(led)
    if sd:
        L += ["### Department tự quyết (mức B)", ""] + [f"- {d['id']} ({d['kind']}): {d['question'][:200]} → {d['resolution']}"
                                                        for d in sd] + [""]

    from ..roles.clarify import summary as cl_summary  # F46: chỉ có mục khi campaign có clarification
    cls = cl_summary(led, campaign)
    if cls:
        n = {s: sum(1 for c in cls if c["status"] == s) for s in ("answered", "lead", "escalated", "open")}
        L += ["## 9. Hỏi đáp nội bộ", "",
              f"Tester hỏi {len(cls)} câu ({sum(c['n_units'] for c in cls)} unit). Analyst trả lời có nguồn "
              f"{n['answered']}, gợi ý hướng thử (lead) {n['lead']}, lên người {n['escalated']}, còn mở {n['open']}.",
              "", "| Mã | Area | Aspect | Unit | Kết quả | Trả lời hoặc lý do |", "| --- | --- | --- | --- | --- | --- |"]
        for c in cls:
            a = c["answer"]
            if c["status"] == "answered":
                txt = f"{a.get('rule')} (`{a.get('source')}`)"
            elif c["status"] == "lead":
                txt = f"{a.get('rule')} (lead: `{(a.get('lead') or {}).get('source')}`)"
            else:
                txt = (a.get("reason") or "") + (f"; {c['decision']}" if c.get("decision") else "")
            L.append(f"| {c['id']} | {c['area']} | {c['aspect']} | {c['n_units']} | {c['status']} | "
                     f"{txt.replace('|', '/').replace(chr(10), ' ')[:200]} |")
        L.append("")

    # F24: độ phủ theo operation và cost ledger
    from .coverage import coverage, default_traffic, format_coverage
    from .cost import cost as cost_ledger, format_cost
    ws = Path(led.path).parent
    L += ["## 10. Độ phủ operation và chi phí", "", format_coverage(coverage(led, campaign, default_traffic(ws)), 20), "",
          format_cost(cost_ledger(led, campaign)), ""]

    return "\n".join(L) + "\n"


def write_report(led, campaign, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(campaign_report(led, campaign))
    return p
