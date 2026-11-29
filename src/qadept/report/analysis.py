"""Analysis report của analyze mode (docs/features/F30-analyze-handover.md mục 2.7). Chỉ đọc ledger."""
import json
import os
from collections import Counter
from pathlib import Path

RISK_RANK = {"high": 0, "medium": 1, "low": 2}
ASPECT_NAMES = {"K1": "xác thực", "K2": "kiểm input", "K3": "quyền theo vai trò", "K4": "cô lập phạm vi dữ liệu",
                "K5": "vòng đời", "K6": "quan hệ và toàn vẹn", "K7": "luật nghiệp vụ từ tài liệu"}


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def _cell(text, n=400):
    return " ".join(str(text or "-").split()).replace("|", "/")[:n]


def rank_areas(areas, by_area):
    """[(area, Counter risk, [aspect])] xếp giảm dần theo (high, medium, số aspect); area chưa có rule unit xếp cuối."""
    rows = []
    for a in areas:
        us = by_area.get(a["id"], [])
        cnt = Counter(u["risk"] or "low" for u in us)
        asp = sorted({u["aspect"] for u in us})
        rows.append((a, cnt, asp))
    return sorted(rows, key=lambda r: (-r[1]["high"], -r[1]["medium"], -len(r[2]), r[0]["id"]))


def analysis_report(led, campaign, base_dir=None):
    c = led.one("SELECT * FROM campaigns WHERE id = ?", (campaign,))
    if c is None:
        raise ValueError(f"không có campaign {campaign}")
    areas = led.query("SELECT * FROM areas ORDER BY id")
    units = led.query("SELECT * FROM units ORDER BY area, aspect, subject")
    exps = {e["id"]: e for e in led.query("SELECT * FROM expectations")}
    sessions = led.query("SELECT s.* FROM sessions s JOIN tasks t ON s.task = t.id WHERE t.campaign = ? ORDER BY s.id",
                         (campaign,))
    cost = sum(s["cost_usd"] or 0 for s in sessions)
    mapped_ev = {}
    for e in led.query("SELECT ref, payload FROM events WHERE kind = 'area.mapped' ORDER BY seq"):
        mapped_ev[e["ref"]] = _j(e["payload"], {})
    rule = [u for u in units if u["origin"] == "analyst"]
    by_area = {}
    for u in rule:
        by_area.setdefault(u["area"], []).append(u)
    mapped = [a for a in areas if a["map_path"]]
    failed = led.query("SELECT units FROM tasks WHERE campaign = ? AND role = 'analyst' AND status != 'done'",
                       (campaign,))
    failed_areas = sorted({x for t in failed for x in _j(t["units"], [])})

    L = [f"# Analysis report: {campaign}", "",
         f"Mục tiêu: {c['goal']}  ", f"Trạng thái: {c['status']} · bắt đầu {c['started']} · kết thúc {c['ended'] or '-'}",
         "", "Analyze mode: Analyst đọc spec, code và tài liệu, không gọi service. Rule unit là **giả thuyết cần kiểm**, "
         "chưa có test nào chạy. Expectation đã được code kiểm có nguyên văn trong file dẫn.", "",
         "## 1. Tóm tắt", "",
         f"- Area: {len(areas)}; đã map {len(mapped)}" + (f"; chưa map được {len(failed_areas)}: "
                                                          f"{', '.join(failed_areas)}" if failed_areas else "") + ".",
         f"- Rule unit: {len(rule)} (" + ", ".join(f"{k} {v}" for k, v in sorted(Counter(
             u["risk"] or "-" for u in rule).items(), key=lambda kv: RISK_RANK.get(kv[0], 3))) + ").",
         f"- Expectation có nguyên văn: {len(exps)}.",
         f"- Skeleton unit (code sinh, chờ chạy ở full mode): {sum(1 for u in units if u['origin'] != 'analyst')}.",
         f"- Chi phí: {cost:.2f} USD, {len(sessions)} session.", ""]

    L += ["## 2. Xếp hạng area (gợi ý chọn area cho full mode)", "",
          "Xếp theo số rule unit `high`, rồi `medium`, rồi số aspect khác nhau. Đây là đánh giá của Analyst, chưa có "
          "test nào xác nhận.", "",
          "| Hạng | Area | Operation | high | medium | low | Aspect |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for i, (a, cnt, asp) in enumerate(rank_areas(areas, by_area), 1):
        L.append(f"| {i} | {a['id']} | {len(_j(a['operations'], []))} | {cnt['high']} | {cnt['medium']} | "
                 f"{cnt['low']} | {', '.join(asp) or '-'} |")
    L.append("")

    L += ["## 3. Rule unit rủi ro cao", ""]
    high = [u for u in rule if u["risk"] == "high"]
    if high:
        L += ["| Area | Aspect | Operation | Giả thuyết |", "| --- | --- | --- | --- |"]
        L += [f"| {u['area']} | {u['aspect']} | `{u['subject']}` | {_cell((_j(u['basis'], {}) or {}).get('hypothesis'))} |"
              for u in high]
    else:
        L.append("(không có)")
    L.append("")

    L += ["## 4. Theo area", ""]
    for a in areas:
        ops = _j(a["operations"], [])
        L += [f"### {a['id']}", "", f"- Operation: {len(ops)}."]
        if a["map_path"]:
            mp = a["map_path"]
            if base_dir:
                try:
                    mp = os.path.relpath(mp, base_dir)
                except ValueError:
                    pass
            L.append(f"- Area map: `{mp}`")
        else:
            L.append("- Area map: chưa có.")
        ev = mapped_ev.get(a["id"]) or {}
        de, du = ev.get("dropped_expectations") or [], ev.get("dropped_units") or []
        if de or du:
            reasons = Counter(x.get("reason") for x in de + du)
            L.append(f"- Bị bỏ khi ingest: {len(de)} expectation, {len(du)} unit (" +
                     ", ".join(f"{k} {v}" for k, v in reasons.items()) + ").")
        us = sorted(by_area.get(a["id"], []), key=lambda u: (RISK_RANK.get(u["risk"], 3), u["aspect"], u["subject"]))
        if us:
            L += ["", "| Risk | Aspect | Operation | Giả thuyết | Expectation |", "| --- | --- | --- | --- | --- |"]
            for u in us:
                e = exps.get(u["expectation"]) if u["expectation"] else None
                ex = f"\"{_cell(e['quote'], 200)}\" ({e['source_path']}:{e['source_line']})" if e else "-"
                L.append(f"| {u['risk'] or '-'} | {u['aspect']} | `{u['subject']}` | "
                         f"{_cell((_j(u['basis'], {}) or {}).get('hypothesis'))} | {ex} |")
        L.append("")

    L += ["## 5. Expectation", "", "| Nguồn | Loại | Câu trích |", "| --- | --- | --- |"]
    L += [f"| {e['source_path']}:{e['source_line']} | {e['kind']} | {_cell(e['quote'], 300)} |"
          for e in sorted(exps.values(), key=lambda e: (e["source_path"], e["source_line"] or 0))] or ["(không có)"]
    L += ["", "## 6. Aspect", ""] + [f"- {k}: {v}" for k, v in ASPECT_NAMES.items()] + [""]
    L += ["## 7. Session", "", "| Session | Role | Task | Chi phí (USD) | Mã thoát |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {s['id']} | {s['role']} | {s['task']} | {s['cost_usd'] or 0:.2f} | {s['exit_code']} |" for s in sessions]
    return "\n".join(L) + "\n"


def write_analysis_report(led, campaign, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    md = analysis_report(led, campaign, base_dir=p.parent)
    p.write_text(md)
    from .mdhtml import md_to_html  # F32 còn mở: bản HTML cạnh file .md
    p.with_suffix(".html").write_text(md_to_html(md, f"Analysis report {campaign}"))
    return p
