#!/usr/bin/env python3
"""Điền scorecard của một lượt theo `docs/SCORECARD-TEMPLATE.md` (docs/METRICS.md), 0 token.

    python3 eval/harness/scorecard.py --case mealie-multi-eval --run f41-cal-1
    python3 eval/harness/scorecard.py --case mealie-multi-eval --run f45-l2-run2 \
        --config "Chạy tiếp lượt thứ hai trong cùng campaign" --diff "thêm run thứ hai" \
        --baseline f41-cal-1,f41-cal-2,f41-cal-3 --commit e1e5f69

Chỉ đọc file kết quả đã có: ledger, `qadept.json`, `traffic.jsonl`, `upstream-<nhãn>/<lượt>.json`,
`diff-replay-<nhãn>/<lượt>.json`, `miss-summary.json`, `blind-summary.json` hoặc `triggered-summary.json`.
Không chạy chấm, không gọi judge. Ô không có dữ liệu giữ `…`; mục "Trạng thái chấm" ghi bước nào đã chạy.
Ghi ra `eval/results/<lượt>/<case>/scorecard.md` (và `scorecard.json`).
"""
import argparse
import datetime as dt
import json
import re
import sqlite3
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import bench_lib  # noqa: E402
from env import evidence_dir, grade_case  # noqa: E402

TEMPLATE = ROOT / "docs" / "SCORECARD-TEMPLATE.md"
NA = "…"
STAGES = ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8")


def _p(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def _load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def _labelled(run, case, prefix):
    """Nhãn và đường dẫn của kết quả mới nhất cho case."""
    results = bench_lib.RESULTS
    pattern = evidence_dir(results, f"{prefix}-*", case).relative_to(results) / f"{run}.json"
    hits = sorted(results.glob(str(pattern)), key=lambda f: f.stat().st_mtime)
    if not hits:
        return None, None
    f = hits[-1]
    return f.relative_to(results).parts[0][len(prefix) + 1:], f


def _n(x, d=2):
    """Số thập phân kiểu Việt Nam (dấu phẩy)."""
    return f"{x:.{d}f}".replace(".", ",")


def _pct(a, b):
    return f"{_n(100 * a / b, 1)} %" if b else NA


def _frac(a, b):
    return f"{a} / {b}" if b is not None else NA


# ---- thu số

def ledger_stats(run_dir):
    c = sqlite3.connect(run_dir / "ws" / "ledger.db")
    c.row_factory = sqlite3.Row
    q = lambda sql, *a: c.execute(sql, a).fetchall()  # noqa: E731
    out = {}
    camp = q("SELECT id, status, started FROM campaigns ORDER BY started")
    out["campaign_status"] = ", ".join(f"{r['id']} {r['status']}" for r in camp) or NA
    nrun = 1 + q("SELECT COUNT(*) AS n FROM events WHERE kind = 'run.started'")[0]["n"]
    out["runs"] = nrun
    if nrun > 1:  # F45: ledger tích lũy nhiều run, mọi số đo là tổng
        out["campaign_status"] += f"; ledger tích lũy {nrun} run, số đo là tổng các run (thời gian gồm cả lúc nghỉ giữa run)"
    ts = q("SELECT MIN(ts) AS a, MAX(ts) AS b FROM events")[0]
    out["date"] = ts["a"][:10] if ts["a"] else NA
    out["minutes"] = round((_p(ts["b"]) - _p(ts["a"])).total_seconds() / 60) if ts["a"] else None
    paused, start = 0.0, None
    for r in q("SELECT ts, kind FROM events WHERE kind IN ('campaign.paused', 'campaign.resumed') ORDER BY seq"):
        if r["kind"] == "campaign.paused":
            start = _p(r["ts"])
        elif start:
            paused += (_p(r["ts"]) - start).total_seconds() / 60
            start = None
    out["paused_minutes"] = round(paused)
    out["findings_total"] = q("SELECT COUNT(*) AS n FROM findings")[0]["n"]
    out["findings_by_status"] = dict(Counter(r["status"] for r in q("SELECT status FROM findings")))
    out["reported"] = sum(n for s, n in out["findings_by_status"].items() if s in bench_lib.REPORTED)
    cost = Counter()
    sessions = Counter()
    for r in q("SELECT role, cost_usd FROM sessions"):
        cost[r["role"]] += r["cost_usd"] or 0
        sessions[r["role"]] += 1
    out["cost"] = {k: round(v, 2) for k, v in cost.items()}
    out["cost_total"] = round(sum(cost.values()), 2)
    out["sessions"] = dict(sessions)
    out["decisions_open"] = q("SELECT COUNT(*) AS n FROM decisions WHERE status = 'open'")[0]["n"]
    verified = q("SELECT COUNT(*) AS n FROM events WHERE kind = 'finding.verified'")[0]["n"]
    not_repro = 0
    for r in q("SELECT payload FROM events WHERE kind = 'finding.returned'"):
        rr = ((json.loads(r["payload"]).get("checks") or {}).get("rerun") or {}).get("result")
        if rr and rr != "ok":
            not_repro += 1
    returned_by_verifier = sum(1 for r in q("SELECT payload FROM events WHERE kind = 'finding.returned'")
                               if "rerun" in (json.loads(r["payload"]).get("checks") or {}))
    out["verifier_judged"] = verified + returned_by_verifier
    out["not_reproduced"] = not_repro
    c.close()
    return out


def coverage_stats(run_dir, areas):
    from qadept.ledger import Ledger
    from qadept.report.coverage import coverage
    led = Ledger(run_dir / "ws" / "ledger.db")
    tr = run_dir / "traffic.jsonl"
    cv = coverage(led, traffic=tr if tr.exists() else None, areas=set(areas) if areas else None)
    st = Counter()
    for asp in cv["matrix"].values():
        for c in asp.values():
            st.update(c)
    return cv, dict(st)


def upstream_stats(run, case):
    label, f = _labelled(run, case, "upstream")
    if not f:
        return None
    recs, _ = bench_lib.load_run(run, case, label)
    pool = _load(ROOT / "eval" / "bench" / grade_case(case) / "pool.json") or {}
    merges = pool.get("merges", {})
    rep = [r for r in recs if r["status"] in bench_lib.REPORTED]
    fixed = [r for r in rep if r["class"] == "fixed_upstream"]
    keys = {bench_lib.apply_merges(r["key"], merges) for r in fixed if r["key"]}
    suspect = {bench_lib.apply_merges(r["key"], merges) for r in rep if r["class"] == "still_fails" and r["key"]} - keys
    missed = {bench_lib.apply_merges(r["key"], merges) for r in recs
              if r["status"] not in bench_lib.REPORTED and r["class"] == "fixed_upstream" and r["key"]} - keys
    return {"label": label, "upstream_fixed": len(fixed), "bug_keys": len(keys), "suspect": len(suspect),
            "suspect_findings": sum(1 for r in rep if r["class"] == "still_fails"),
            "missed_by_review": len(missed), "unchecked": sum(1 for r in rep if r["class"] is None),
            "classes": dict(Counter(r["class"] for r in rep))}


def has_planted(case):
    """Tra khai báo oracle theo ID dữ liệu chấm."""
    grading = grade_case(case)
    try:
        import blind_grade
        return grading in blind_grade.ORACLE
    except Exception:  # noqa: BLE001
        return None


def planted_stats(run_dir):
    b = _load(run_dir / "blind-summary.json")
    t = _load(run_dir / "triggered-summary.json")
    if b:
        return {"caught": b.get("accepted_distinct"), "total": b.get("planted_total"), "triggered": b.get("triggered"),
                "judge": True}
    if t:
        return {"caught": None, "total": t.get("planted_total"), "triggered": t.get("triggered"), "judge": False}
    return None


def miss_stats(run, case, run_dir):
    m = _load(run_dir / "miss-summary.json")
    _, f = _labelled(run, case, "diff-replay")
    noise = (_load(f) or {}).get("noise") if f else None
    return m, noise


# ---- điền mẫu

def describe(cfg):
    sc = cfg.get("scanner") or {}
    parts = [f"aspect {', '.join(cfg.get('aspects') or [])}"]
    parts.append("Analyst có" if cfg.get("analyst") else "không Analyst")
    if cfg.get("analyst_followup"):
        parts.append("Analyst vòng hai")
    if cfg.get("clarify"):
        parts.append("Tester hỏi, Analyst trả lời")
    if cfg.get("cross_area"):
        parts.append("Analyst xuyên area")
    if sc.get("enabled"):
        parts.append("Scanner bật" + (", id thật" if sc.get("real_ids", True) else "")
                     + (", chạy nền" if sc.get("background", True) else ", chạy trước"))
    else:
        parts.append("Scanner tắt")
    return "; ".join(parts)


def models(cfg):
    base = (cfg.get("sandbox") or {}).get("model") or NA
    rm = cfg.get("role_models") or {}
    return ", ".join([f"mặc định {base}"] + [f"{k} {v}" for k, v in sorted(rm.items())])


def baseline_rows(case, runs, me):
    """Mục 8: trung bình đối chứng, lượt này, hiệu, khoảng tin 90% (bootstrap)."""
    def one(r):
        rd = bench_lib.RESULTS / r / case
        u = upstream_stats(r, case) or {}
        lg = ledger_stats(rd)
        return {"uf": u.get("upstream_fixed"), "keys": u.get("bug_keys"), "usd": lg["cost_total"],
                "min": (lg["minutes"] or 0) - lg["paused_minutes"]}
    base = [one(r) for r in runs]
    rows = {}
    for key, label, d, unit in (("uf", "Upstream fixed bug caught", 1, ""), ("usd", "Chi phí", 2, " USD"),
                                ("min", "Thời gian", 0, " phút")):
        vals = [b[key] for b in base if b[key] is not None]
        mine = me.get(key)
        if not vals or mine is None:
            continue
        mean = statistics.mean(vals)
        ci = bench_lib.bootstrap_diff(vals, [mine]) if key == "uf" and len(vals) >= 2 else None
        diff = mine - mean
        rows[label] = [f"{_n(mean, d)}{unit} ({len(vals)} lượt)", f"{_n(mine, d)}{unit}",
                       ("+" if diff >= 0 else "") + _n(diff, d),
                       f"[{_n(ci[0], 1)}; {_n(ci[1], 1)}]" if ci else ("cần ít nhất 2 lượt đối chứng" if key == "uf" else "")]
    ratios = [b["uf"] / b["keys"] for b in base if b["uf"] is not None and b["keys"]]
    if ratios and me.get("keys"):
        r = me["uf"] / me["keys"]
        diff = r - statistics.mean(ratios)
        rows["Finding mỗi bug key"] = [_n(statistics.mean(ratios)), _n(r), ("+" if diff >= 0 else "") + _n(diff), ""]
    return rows


def fill(template, values, status, compare):
    out, section = [], None
    for line in template.splitlines():
        if line.startswith("<!--") or (out and out[-1] is None):
            out.append(None if not line.rstrip().endswith("-->") else "")  # bỏ khối chú thích
            continue
        if line.startswith("## "):
            section = line
        if line.startswith("| ") and not line.startswith("| ---"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            key = cells[0]
            if section and section.startswith("## 7") and key in status:
                cells[1] = status[key][0]
                cells[2] = status[key][1]
            elif section and section.startswith("## 8"):
                if key in compare:
                    cells[1:5] = compare[key]
            elif key in values and values[key] is not None:
                cells[1] = str(values[key])
            line = "| " + " | ".join(cells) + " |"
        out.append(line)
    text = "\n".join(x for x in out if x is not None).strip() + "\n"
    return re.sub(r"\n{3,}", "\n\n", text)


def build(case, run, config_desc=None, diff_desc=None, commit=None, baseline=None, note=None):
    run_dir = bench_lib.RESULTS / run / case
    cfg = _load(run_dir / "qadept.json") or {}
    areas = cfg.get("areas") or []
    lg = ledger_stats(run_dir)
    cv, ust = coverage_stats(run_dir, areas)
    up = upstream_stats(run, case)
    pl = planted_stats(run_dir)
    miss, noise = miss_stats(run, case, run_dir)
    concluded = sum(ust.get(s, 0) for s in ("passed", "defect", "inconclusive", "blocked"))
    v = {
        "Run id": f"`{run}`",
        "Case, area": f"{case}; {len(areas)} area: {', '.join(areas)}" if areas else case,
        "Cấu hình (mô tả ngắn)": config_desc or describe(cfg),
        "Khác đối chứng ở đâu": diff_desc,
        "Branch, commit": commit,
        "Model theo role": models(cfg),
        "Số session song song": (cfg.get("budget") or {}).get("max_parallel", 1),
        "Ngày chạy": lg["date"],
        "Trạng thái campaign": lg["campaign_status"],
        "Total finding": lg["findings_total"],
        "Reported finding": lg["reported"],
        "Chi phí": f"{_n(lg['cost_total'])} USD (" + ", ".join(f"{k} {_n(c)}" for k, c in sorted(lg["cost"].items())) + ")",
        "Thời gian": f"{lg['minutes']} phút (đứng chờ {lg['paused_minutes']} phút)" if lg["minutes"] is not None else None,
        "Session": ", ".join(f"{k} {n}" for k, n in sorted(lg["sessions"].items())),
        "Human queue": lg["decisions_open"],
        "Finding không tái hiện": f"{_pct(lg['not_reproduced'], lg['verifier_judged'])} "
                                  f"({lg['not_reproduced']} / {lg['verifier_judged']})",
        "Unit `inconclusive`": f"{_pct(ust.get('inconclusive', 0), concluded)} ({ust.get('inconclusive', 0)} / {concluded})",
        "Operation có 2xx": _frac(cv["op_2xx"], cv["op_total"]) if cv.get("traffic") else None,
        "Operation có kết luận": _frac(cv["op_concluded"], cv["op_total"]),
        "Unit theo trạng thái": ", ".join(
            [f"{s} {ust.get(s, 0)}" for s in ("passed", "defect", "inconclusive", "blocked", "dropped")]
            + [f"chưa làm {ust.get('ready', 0) + ust.get('in_progress', 0)}"]
            + [f"{s} {n}" for s, n in sorted(ust.items()) if s not in
               ("passed", "defect", "inconclusive", "blocked", "dropped", "ready", "in_progress")]),
    }
    if up:
        v.update({
            "Upstream fixed bug caught": f"{up['upstream_fixed']} (bản upstream `{up['label']}`"
                                         + (f"; {up['unchecked']} reported finding chưa qua upstream_check" if up["unchecked"] else "") + ")",
            "Nghi vấn (`still_fails`)": f"{up['suspect_findings']} finding ({up['suspect']} bug key)",
            "Lỗi thật bị bỏ": up["missed_by_review"],
            "Bug key": up["bug_keys"],
            "Finding mỗi bug key": _n(up['upstream_fixed'] / up['bug_keys']) if up["bug_keys"] else None,
            "USD mỗi upstream fixed bug": _n(lg['cost_total'] / up['upstream_fixed']) if up["upstream_fixed"] else None,
        })
    if not pl and has_planted(case) is False:
        v["Planted bug caught"] = v["Planted bug kích hoạt"] = "N/A (case không có lỗi cài sẵn)"
    if pl:
        v["Planted bug kích hoạt"] = _frac(pl["triggered"], pl["total"])
        if pl["judge"]:
            v["Planted bug caught"] = _frac(pl["caught"], pl["total"])
    if miss:
        v["Recall theo catalog"] = _frac(miss.get("found", 0), miss.get("in_scope"))
        v["`found_alias`"] = miss.get("found_alias")
        st = miss.get("stage") or {}
        v["Miss cause"] = ", ".join(f"{g} {st.get(g, 0)}" for g in STAGES) + \
            (f", unknown {st['unknown']}" if st.get("unknown") else "")
    if noise:
        v["Nhiễu replay"] = f"{_n(100 * noise.get('share', 0), 1)} % ({noise.get('noisy')} / {noise.get('steps')} bước)"
    no_planted = not pl and has_planted(case) is False
    yes = lambda b, note="": ("có" if b else "chưa", note)  # noqa: E731
    status = {
        "`upstream_check.py`": yes(up, f"nhãn `{up['label']}`" if up else ""),
        "`bench_score.py`": yes(up, "tính lại trong scorecard từ upstream_check" if up else ""),
        "`diff_replay.py`, `miss_attrib.py`": yes(miss and noise is not None),
        "`process_metrics.py`, `qadept coverage`": yes(True, "coverage tính trong scorecard"
                                                       + ("" if cv.get("traffic") else "; không có traffic")),
        "`blind_grade.py` phần oracle (0 token)": ("N/A", "case không có lỗi cài sẵn") if no_planted else yes(pl),
        "Judge: planted bug báo đúng": ("N/A", "case không có lỗi cài sẵn") if no_planted else
        yes(pl and pl["judge"], "" if pl and pl["judge"] else "cần anh duyệt chi phí"),
        "Grader session: precision": ("chưa", "cần anh duyệt chi phí"),
    }
    me = {"uf": up["upstream_fixed"] if up else None, "keys": up["bug_keys"] if up else None,
          "usd": lg["cost_total"], "min": (lg["minutes"] or 0) - lg["paused_minutes"]}
    compare = baseline_rows(case, baseline, me) if baseline else {}
    text = fill(TEMPLATE.read_text(), v, status, compare).replace("`<run-id>`", f"`{run}`", 1)
    if note:
        text = text.rstrip() + "\n" + note.strip() + "\n"
    data = {"run": run, "case": case, "values": v, "status": status, "compare": compare,
            "upstream": up, "planted": pl, "ledger": lg, "units": ust}
    return text, data


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--config", help="mô tả ngắn cấu hình (mặc định tự sinh từ qadept.json)")
    ap.add_argument("--diff", help="khác đối chứng ở đâu")
    ap.add_argument("--commit", help="branch, commit của code lúc chạy")
    ap.add_argument("--baseline", help="các lượt đối chứng, phân tách bằng dấu phẩy (mục 8)")
    ap.add_argument("--note", help="nhận xét (mục 9)")
    ap.add_argument("--out", help="mặc định eval/results/<lượt>/<case>/scorecard.md")
    a = ap.parse_args(argv)
    text, data = build(a.case, a.run, a.config, a.diff, a.commit,
                       [r for r in (a.baseline or "").split(",") if r], a.note)
    out = Path(a.out) if a.out else bench_lib.RESULTS / a.run / a.case / "scorecard.md"
    out.write_text(text)
    out.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n")
    left = len(re.findall(r"\| … \|", text))
    print(f"đã ghi {out}; còn {left} ô chưa có số (chờ chấm hoặc điền tay)")


if __name__ == "__main__":
    main()
