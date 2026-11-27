#!/usr/bin/env python3
"""Chỉ số quá trình của một lượt đo, KHÔNG cần oracle (dùng được trên cả case eval).

Đọc thư mục kết quả `results/<run>/<variant>/<case>/` (grade.json, traffic.jsonl, workspace/out, workspace/input) và in:
  - kỳ vọng (requirement): tổng, đã có kết quả, đã test thật (pass/fail), bị chặn/bỏ kèm nhóm lý do, chưa ai đụng;
  - operation: số operation trong spec, số được gọi (mọi nguồn / chỉ agent), số có ít nhất một response 2xx;
  - request: tách probe của kit và agent, tỷ lệ agent/probe;
  - từng probe: số request, số bất thường (đọc từ probes.txt và requests_by);
  - docs: số đơn vị đã xem trên tổng;
  - tổng: request, 5xx, token, thời gian.
Không đọc oracle, bugs hay level của grade.json.

Dùng:
  python3 harness/process_metrics.py results/2026-11-21-mealie-v33-1 [results/...]   # bảng gọn
  python3 harness/process_metrics.py --json results/...                                # đủ chi tiết
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

# User-Agent "bench-kit/<x>": các probe tự động của kit; còn lại (kit test/build/scenario, curl, python) là agent.
PROBE_TOOLS = {"surface", "authz-matrix", "filterprobe", "partition", "actiondiff", "schemaprobe", "sessionprobe",
               "lifecycle", "replay", "triage", "st"}
AGENT_KIT = {"test", "build", "scenario"}
METHODS = ("get", "post", "put", "patch", "delete", "head", "options")

REASONS = [  # nhóm lý do bỏ/chặn, theo thứ tự ưu tiên khớp
    ("multipart", r"multipart|chỉ gửi json|only (send|sends) json|upload|tệp|file (ảnh|upload)|zip"),
    ("cau-hinh", r"configur|cấu hình|deployment|server-side|setting|idp|oidc|provider|maintenance|plugin"),
    ("pha-trang-thai", r"destructive|phá trạng thái|đăng xuất|logout|restore|thay thế dữ liệu"),
    ("server-loi", r"\b5\d\d\b|internal server error|lỗi server"),
    ("spec", r"not in (the )?spec|spec (does not|doesn't|lacks|missing)|không có trong spec|ngoài spec|no (such )?(route|endpoint)|not exposed|404"),
    ("tien-de", r"prereq|precondition|tiền đề|fixture|cannot (create|build)|could not (create|build)|kit build|dựng|setup|seed|no .*(object|instance|record)"),
    ("quyen", r"permission|unauthori[sz]ed|forbidden|401|403|admin|superuser|quyền|token"),
    ("het-gio", r"time|deadline|hết giờ|budget|ngân sách|out of"),
    ("khong-kiem-duoc", r"not testable|untestable|ui[- ]only|frontend|manual|external|email|smtp|webhook|không kiểm|cannot (observe|verify)|can't (observe|verify)"),
    ("trung-lap", r"duplicate|already (covered|tested)|same as|trùng|covered by"),
]


def _rows(p):
    if not p.exists():
        return []
    out = []
    for line in p.read_text(errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _source(ua):
    m = re.match(r"bench-kit/([\w-]+)", ua or "")
    if m:
        t = m.group(1)
        return ("probe" if t in PROBE_TOOLS else "agent" if t in AGENT_KIT else "kit-khac"), t
    if not ua:
        return "agent", "(trống)"
    if re.match(r"schemathesis", ua, re.I):
        return "probe", "schemathesis"
    return "agent", ua.split("/")[0]


def _spec_ops(spec_path):
    if not spec_path.exists():
        return [], ""
    spec = json.loads(spec_path.read_text())
    base = ""
    for s in spec.get("servers") or []:
        u = re.sub(r"^\w+://[^/]+", "", s.get("url") or "")
        if u and u != "/":
            base = u.rstrip("/")
            break
    base = base or (spec.get("basePath") or "").rstrip("/")
    ops = []
    for p, item in (spec.get("paths") or {}).items():
        for m in METHODS:
            if m in (item or {}):
                ops.append((m.upper(), p))
    return ops, base


def _matcher(ops, base):
    idx = collections.defaultdict(list)
    for m, p in ops:
        n_par = p.count("{")
        rx = re.compile("^" + re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(p.rstrip("/"))) + "/?$")
        idx[m].append((n_par, rx, p))
    for m in idx:
        idx[m].sort(key=lambda x: x[0])  # literal trước template

    def match(method, target):
        path = (target or "").split("?")[0]
        cands = [path] + ([path[len(base):]] if base and path.startswith(base) else []) + ([base + path] if base else [])
        for c in cands:
            for _, rx, p in idx.get(method, []):
                if rx.match(c.rstrip("/") + "/") or rx.match(c.rstrip("/")):
                    return f"{method} {p}"
        return None
    return match


def _reason(note):
    t = (note or "").lower()
    for name, rx in REASONS:
        if re.search(rx, t):
            return name
    return "khac"


def _probe_lines(out):
    res = {}
    p = out / "probes.txt"
    if p.exists():
        for m in re.finditer(r"kit (\w+): (\w+) request, (\d+) bất thường", p.read_text(errors="replace")):
            res[m.group(1)] = {"request_bao": None if m.group(2) == "None" else int(m.group(2)),
                               "bat_thuong": int(m.group(3))}
    lc = out / "lifecycle.json"
    if lc.exists():
        try:
            d = json.loads(lc.read_text())
            if isinstance(d, dict):
                c = d.get("collections")
                res.setdefault("lifecycle", {})["collections"] = c if isinstance(c, int) else len(c or [])
                res["lifecycle"]["buoc"] = len(d.get("steps") or [])
        except ValueError:
            pass
    return res


def metrics(case_dir):
    case_dir = Path(case_dir)
    g = json.loads((case_dir / "grade.json").read_text()) if (case_dir / "grade.json").exists() else {}
    ws = case_dir / "workspace"
    out, inp = ws / "out", ws / "input"
    r = {"lượt": case_dir.parts[-3], "variant": case_dir.parts[-2], "case": case_dir.parts[-1]}

    # --- kỳ vọng -----------------------------------------------------------------------------------------------------
    reqs = _rows(out / "requirements.jsonl")
    ids = {x.get("id") for x in reqs}
    last = {}
    for x in _rows(out / "requirements-results.jsonl"):
        last[x.get("id")] = x
    oc = collections.Counter(x.get("outcome") for x in last.values())
    why = collections.Counter(_reason(x.get("note")) for x in last.values() if x.get("outcome") in ("blocked", "skipped"))
    status = collections.Counter(x.get("status") for x in reqs)
    r["req"] = {"dong": len(reqs), "id": len(ids), "co_ket_qua": len(last),
                "test_that": oc.get("pass", 0) + oc.get("fail", 0), "pass": oc.get("pass", 0), "fail": oc.get("fail", 0),
                "blocked": oc.get("blocked", 0), "skipped": oc.get("skipped", 0),
                "chua_dung": len(ids - set(last)), "ly_do_bo": dict(why.most_common()),
                "status_so": dict(status.most_common())}

    # --- request và operation ----------------------------------------------------------------------------------------
    ops, base = _spec_ops(inp / "openapi.json")
    match = _matcher(ops, base)
    by_src, by_tool = collections.Counter(), collections.Counter()
    touched, touched_agent, ok2xx, unmatched = set(), set(), set(), 0
    n5 = collections.Counter()
    for t in _rows(case_dir / "traffic.jsonl"):
        if t.get("internal"):
            continue
        ua = (t.get("req_headers") or {}).get("User-Agent", "")
        src, tool = _source(ua)
        by_src[src] += 1
        by_tool[tool] += 1
        st = t.get("status") or 0
        if st >= 500:
            n5[src] += 1
        op = match(t.get("method", ""), t.get("target", ""))
        if not op:
            unmatched += 1
            continue
        touched.add(op)
        if src == "agent":
            touched_agent.add(op)
        if 200 <= st < 300:
            ok2xx.add(op)
    n_ops = len(ops)
    r["op"] = {"spec": n_ops, "cham": len(touched), "agent_cham": len(touched_agent), "co_2xx": len(ok2xx),
               "request_ngoai_spec": unmatched}
    r["request"] = {"tong": sum(by_src.values()), "probe": by_src.get("probe", 0), "agent": by_src.get("agent", 0),
                    "kit_khac": by_src.get("kit-khac", 0),
                    "agent_tren_probe": round(by_src.get("agent", 0) / by_src["probe"], 2) if by_src.get("probe") else None,
                    "5xx": dict(n5), "theo_cong_cu": dict(by_tool.most_common())}
    if not by_src and g.get("requests_by"):  # lượt không lưu traffic: lấy số tổng từ grade
        r["request"]["theo_cong_cu"] = g["requests_by"]

    # --- probe -----------------------------------------------------------------------------------------------------
    pl = _probe_lines(out)
    for tool in PROBE_TOOLS:
        if by_tool.get(tool):
            pl.setdefault(tool, {})["request"] = by_tool[tool]
    r["probe"] = pl

    # --- docs, giả thuyết, phát hiện ---------------------------------------------------------------------------------
    di = out / "_docs-index.json"
    seen = out / "docs-seen.txt"
    if di.exists():
        n_units = len((json.loads(di.read_text()).get("units") or {}))
        n_seen = len({ln.split()[0] for ln in seen.read_text().splitlines() if ln.strip()}) if seen.exists() else 0
        r["docs"] = {"don_vi": n_units, "da_xem": n_seen}
    r["hypotheses"] = len(_rows(out / "hypotheses.jsonl"))
    r["findings"] = len(_rows(out / "findings.jsonl"))
    r["tests"] = len(list((out / "tests").glob("*.json"))) if (out / "tests").exists() else 0
    # --- bộ test để lại (tầng 2): operation mà test/kịch bản chạy lại được phủ (bước cuối của kịch bản) ----------------
    tw_ops = set()
    for f in sorted((out / "tests").glob("*.json")) if (out / "tests").exists() else []:
        try:
            req = json.loads(f.read_text()).get("request", "")
            m, _, path = str(req).strip().partition(" ")
            op = match(m.upper(), path.split()[0] if path else "")
            if op:
                tw_ops.add(op)
        except (ValueError, AttributeError):
            pass
    n_sc = 0
    for f in sorted((out / "scenarios").glob("*.json")) if (out / "scenarios").exists() else []:
        try:
            steps = json.loads(f.read_text()).get("steps") or []
        except ValueError:
            continue
        n_sc += 1
        for st in steps:
            m, _, path = str(st.get("request") or "").partition(" ")
            op = match(m.upper(), re.sub(r"\{\{[^}]+\}\}", "x", path.split()[0])) if path else None
            if op:
                tw_ops.add(op)
    r["testware"] = {"tests": r["tests"], "scenarios": n_sc, "op_phu": len(tw_ops), "op_spec": n_ops}

    tok = g.get("tokens") or {}
    r["tong"] = {"n_requests": g.get("n_requests"), "n_5xx": g.get("n_5xx"), "wall_phut": round((g.get("wall_s") or 0) / 60, 1),
                 "token_vao": tok.get("input_tokens"), "token_ra": tok.get("output_tokens")}
    return r


def case_dirs(paths):
    for p in map(Path, paths):
        if (p / "grade.json").exists() or (p / "traffic.jsonl").exists():
            yield p
        else:
            for d in sorted(p.glob("*/*")):
                if d.is_dir() and ((d / "grade.json").exists() or (d / "traffic.jsonl").exists()):
                    yield d


def _pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else f"{a}/-"


def table(rows):
    hdr = ["lượt", "case", "req test thật/tổng id", "có kết quả", "chặn+bỏ", "chưa đụng", "lý do bỏ chính",
           "op chạm/spec", "agent chạm", "op 2xx", "testware op/test+kb", "req agent", "req probe", "agent/probe", "docs xem", "token vào (tr)", "phút"]
    print("| " + " | ".join(hdr) + " |")
    print("|" + "---|" * len(hdr))
    for r in rows:
        q, o, rq = r["req"], r["op"], r["request"]
        why = ", ".join(f"{k} {v}" for k, v in list(q["ly_do_bo"].items())[:3])
        d = r.get("docs")
        tv = r["tong"]["token_vao"]
        print("| " + " | ".join(str(x) for x in [
            r["lượt"], r["case"], _pct(q["test_that"], q["id"]), q["co_ket_qua"], q["blocked"] + q["skipped"],
            q["chua_dung"], why, _pct(o["cham"], o["spec"]), o["agent_cham"], o["co_2xx"],
            f'{r["testware"]["op_phu"]}/{r["testware"]["tests"] + r["testware"]["scenarios"]}', rq["agent"], rq["probe"],
            rq["agent_tren_probe"], _pct(d["da_xem"], d["don_vi"]) if d else "", f"{tv / 1e6:.1f}" if tv else "",
            r["tong"]["wall_phut"]]) + " |")
    print()
    for r in rows:
        pr = ", ".join(f"{k} {v.get('request', v.get('request_bao', '?'))}r/{v.get('bat_thuong', '?')}bt"
                       for k, v in sorted(r["probe"].items()))
        print(f"- {r['lượt']} probe: {pr}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+", help="thư mục lượt (results/<run>) hoặc thư mục case")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rows = [metrics(d) for d in case_dirs(a.paths)]
    if not rows:
        sys.exit("không tìm thấy thư mục case nào có grade.json hoặc traffic.jsonl")
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        table(rows)


if __name__ == "__main__":
    main()
