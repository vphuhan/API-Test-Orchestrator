#!/usr/bin/env python3
"""Differential replay (docs/features/F47-miss-analysis.md mục 2.4), 0 token.

    python3 eval/harness/diff_replay.py --case mealie-multi-eval --run f35-l2 \
        --image ghcr.io/mealie-recipes/mealie:v3.31.0 --label v3.31.0

Chạy lại mọi test của lượt (cả test PASS) trên bản lỗi (`--control-image`) và bản vá (`--image`), mỗi bản `--times` lần,
reset trước mỗi lần, như `upstream_check.py`. So từng bước: status, body đã chuẩn hóa (bỏ id, thời gian, token), kết quả
từng check. Bước khác nhau giữa hai bản mà ổn định trong mỗi bản là bước khác biệt; bước không ổn định trong một bản bị
loại và đếm làm nhiễu. `miss_attrib.py` dùng kết quả để biết test nào kích hoạt lỗi nào (G6) và vì sao chưa thành
finding (G7). Mặc định chỉ chạy test có bước gọi operation của một bug card (`--all` để chạy hết).

Kết quả ở `eval/results/diff-replay-<nhãn>/<lượt>.json`, thêm thư mục ID thực thi nếu case có `grade_as` khác ID.
"""
import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import miss_lib as ml  # noqa: E402

UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
TIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?")
LONGNUM = re.compile(r"(?<![\w.])\d{5,}(?![\w.])")
RAND = re.compile(r"\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{32,}\b")   # chuỗi ngẫu nhiên (hash, key)
TOKEN = re.compile(r"\b[A-Za-z0-9_-]{24,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\b|\b[0-9a-f]{32,}\b")
def normalize(body, vars_=None):
    """Che giá trị đổi giữa các lần chạy: biến của kit (`{{uniq}}`, id đã lưu), token, uuid, thời gian, số dài."""
    s = body or ""
    for k, v in sorted((vars_ or {}).items(), key=lambda kv: -len(str(kv[1]))):
        if isinstance(v, (str, int)) and not isinstance(v, bool) and len(str(v)) >= 4:
            s = s.replace(str(v), f"<{k}>")
    for rx, rep in ((TOKEN, "<tok>"), (UUID, "<id>"), (TIME, "<time>"), (RAND, "<tok>"), (LONGNUM, "<n>")):
        s = rx.sub(rep, s)
    return s


def _json(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None          # body bị cắt ở 600 ký tự hoặc không phải JSON


def canon(v):
    """Danh sách không có thứ tự cố định (API không sắp xếp): xếp phần tử theo `id` nếu có, không thì theo nội dung."""
    if isinstance(v, dict):
        return {k: canon(x) for k, x in v.items()}
    if isinstance(v, list):
        items = [canon(x) for x in v]
        return sorted(items, key=lambda x: (str(x.get("id")) if isinstance(x, dict) and "id" in x else "",
                                             json.dumps(x, sort_keys=True, ensure_ascii=False)))
    return v


def trimmed(text):
    """Body JSON bị kit cắt ở 600 ký tự: giữ phần trước trường cuối cùng còn đủ, vì điểm cắt lệch theo độ dài giá trị."""
    i = text.rfind(',"')
    return text[:i] if i > 0 else text


def shared_diff(a, b):
    """Khác nhau trên phần chung của hai JSON: bỏ qua khóa chỉ có ở một bản (trường mới, trường bỏ ở bản sau)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return any(shared_diff(a[k], b[k]) for k in a.keys() & b.keys())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) != len(b) or any(shared_diff(x, y) for x, y in zip(a, b))
    return a != b


def _sig(status, body, checks, vars_):
    text = normalize(body, vars_)
    j = _json(text)
    return {"status": status, "body": text, "json": None if j is None else canon(j), "checks": checks}


def step_sigs(rec):
    """Chữ ký mỗi bước của một lần chạy: status, body chuẩn hóa (và JSON nếu đọc được), kết quả từng check."""
    if not isinstance(rec, dict):
        return []
    vars_ = rec.get("vars") or {}
    if isinstance(rec.get("steps"), list):
        out = []
        for s in rec["steps"]:
            if not isinstance(s, dict) or "status" not in s:
                out.append(None)          # bước build hoặc lỗi
                continue
            out.append(_sig(s.get("status"), s.get("body"), [bool(c.get("ok")) for c in s.get("checks") or []],
                            vars_))
        return out
    r = rec.get("response") or {}
    body = r.get("body")
    if not isinstance(body, str):
        body = json.dumps(body, ensure_ascii=False, sort_keys=True)[:600] if body is not None else ""
    return [_sig(r.get("status"), body, [bool(c.get("ok")) for c in rec.get("checks") or []], vars_)]


def _key(sig):
    if sig is None:
        return None
    body = json.dumps(sig["json"], sort_keys=True, ensure_ascii=False) if sig["json"] is not None else trimmed(sig["body"])
    return (sig["status"], body, tuple(sig["checks"]))


def _same(x, y):
    """Hai lần chạy cùng bản cho cùng kết quả ở một bước. Body bị cắt: phần đủ của bản ngắn là đầu của bản dài."""
    if isinstance(x, str) or isinstance(y, str) or x is None or y is None:
        return x == y
    kx, ky = _key(x), _key(y)
    if kx[0] != ky[0] or kx[2] != ky[2]:
        return False
    if x["json"] is None and y["json"] is None:
        a, b = sorted((kx[1], ky[1]), key=len)
        return b.startswith(a)
    return kx[1] == ky[1]


def _stable(runs, i):
    vals = [r[i] if i < len(r) else "missing" for r in runs]
    return vals[0] if all(_same(v, vals[0]) for v in vals) else "unstable"


def compare(ctrl_runs, up_runs, ops):
    """ctrl_runs, up_runs: danh sách lần chạy, mỗi lần là danh sách chữ ký bước. Trả về bước khác biệt và bước nhiễu.

    Bước khác biệt: ổn định trong mỗi bản, và khác về status, kết quả check, hoặc giá trị trên phần JSON chung. Body
    không đọc được JSON thì không dùng body (tránh tính trường mới của bản vá là kích hoạt lỗi)."""
    n = max([len(r) for r in ctrl_runs + up_runs] or [0])
    diffs, noisy = [], []
    for i in range(n):
        a, b = _stable(ctrl_runs, i), _stable(up_runs, i)
        if a == "unstable" or b == "unstable":
            noisy.append(i)
            continue
        if a in (None, "missing") or b in (None, "missing"):
            if (a == "missing") != (b == "missing"):
                diffs.append({"step": i, "op": ops[i] if i < len(ops) else None, "kind": "length"})
            continue
        body = a["json"] is not None and b["json"] is not None and shared_diff(a["json"], b["json"])
        status = a["status"] != b["status"]
        checks = a["checks"] != b["checks"]
        if status or checks or body:
            diffs.append({"step": i, "op": ops[i] if i < len(ops) else None,
                          "control_status": a["status"], "upstream_status": b["status"],
                          "body_diff": body, "status_diff": status,
                          "checks_control": a["checks"], "checks_upstream": b["checks"]})
    return diffs, noisy


def spec_ops(spec, match):
    """Operation của từng bước trong spec (scenario hoặc test đơn)."""
    steps = spec.get("steps") if isinstance(spec.get("steps"), list) else [spec]
    out = []
    for s in steps:
        req = (s.get("request") or "").split()
        out.append(match(req[0], re.sub(r"\{\{[^}]*\}\}", "x", req[1])) if len(req) >= 2 else None)
    return out


def load_items(ws, cards, all_tests=False):
    c = sqlite3.connect(Path(ws) / "ledger.db")
    c.row_factory = sqlite3.Row
    ops = [o for r in c.execute("SELECT operations FROM areas") for o in json.loads(r["operations"] or "[]")]
    match = ml.op_matcher(ops)
    card_ops = {o for cd in cards for o in cd["operations"]}
    items = []
    for r in c.execute("SELECT name, kind, units, spec FROM tests WHERE spec IS NOT NULL ORDER BY name"):
        spec = json.loads(r["spec"])
        sops = spec_ops(spec, match)
        if not all_tests and not card_ops & set(sops):
            continue
        kind = "scenario" if isinstance(spec.get("steps"), list) else (r["kind"] or "test")
        items.append({"name": r["name"], "kind": kind, "spec": spec, "ops": sops,
                      "units": json.loads(r["units"] or "[]")})
    return items


def run_phase(c, image, suffix, port, items, times, out_dir, upgrade):
    import backend_docker
    import env
    import upstream_check as uc
    from qadept.verify.verifier import Verifier, kit_name
    v = uc.variant(c, image, suffix, port)
    env.cmd_down(v)
    env.cmd_up(v)
    res = {}
    try:
        if upgrade and (c.get("upstream_check") or {}).get("freeze", True):
            uc.freeze_template(v)
        with backend_docker.DockerBackend(v, out_dir / f"tool-{suffix}", kit_dir=ROOT / "src" / "agent_kit",
                                          service_md=c["dir"] / c.get("agent_input", "agent_input") / "service.md",
                                          auth=False) as tool:
            ver = Verifier(None, tool, None)
            for i, it in enumerate(items, 1):
                runs = []
                for _ in range(times):
                    tool.reset(warm=True)
                    result, rec = ver._run(kit_name(it["name"]), it["spec"], it["kind"])
                    runs.append({"result": result, "sigs": step_sigs(rec)})
                res[it["name"]] = runs
                if i % 10 == 0:
                    env.log(f"{suffix}: {i}/{len(items)}")
    finally:
        env.cmd_down(v)
    return res


def from_logs(tool_dir, items):
    """Dựng lại kết quả run_phase từ results.jsonl của kit (mỗi test `times` bản ghi, theo thứ tự chạy)."""
    from qadept.verify.verifier import kit_name
    recs = {}
    for sub in ("scenarios", "tests"):
        f = Path(tool_dir) / "workspace" / "out" / sub / "results.jsonl"
        if f.exists():
            for line in f.read_text(errors="replace").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                recs.setdefault(r.get("name"), []).append(r)
    return {it["name"]: [{"result": r.get("result"), "sigs": step_sigs(r)} for r in recs.get(kit_name(it["name"]), [])]
            for it in items}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--control-image", default="ghcr.io/mealie-recipes/mealie:v3.0.0")
    ap.add_argument("--times", type=int, default=2)
    ap.add_argument("--all", action="store_true", help="chạy mọi test, không lọc theo operation của bug card")
    ap.add_argument("--port-offset", type=int, help="cộng vào cổng 19041, 19042 (mặc định theo case, hoặc 0)")
    ap.add_argument("--from-logs", action="store_true", help="so lại từ log kit của lần chạy trước, không chạy Docker")
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    import env
    import miss_attrib
    base = miss_attrib.data_root()
    cards = miss_attrib.load_cards(base, a.case)
    results = miss_attrib.results_root(base, a.case, a.run)
    ws = results / a.run / a.case / "ws"
    items = load_items(ws, cards, a.all)
    c = env.load_case(a.case)
    offset = a.port_offset if a.port_offset is not None else c.get("grading_port_offset", 0)
    name = f"diff-replay-{a.label}"
    out_dir = env.evidence_dir(results, name, a.case)
    out_dir.mkdir(parents=True, exist_ok=True)
    env.log(f"{len(items)} test của {a.run}")
    # Proxy chỉ ghi log dưới env.RESULTS. JSON kết quả nằm cùng cây results với dữ liệu lượt.
    tool_dir = env.evidence_dir(results if a.from_logs else env.RESULTS, name, a.case) / a.run
    tool_dir.mkdir(parents=True, exist_ok=True)
    # Tên stack và cổng riêng, không đụng upstream_check.py (19031, 19032) hay stack của lượt.
    if a.from_logs:
        up, ctrl = from_logs(tool_dir / "tool-dr-upstream", items), from_logs(tool_dir / "tool-dr-control", items)
    else:
        up = run_phase(c, a.image, "dr-upstream", 19042 + offset, items, a.times, tool_dir, upgrade=True)
        ctrl = run_phase(c, a.control_image, "dr-control", 19041 + offset, items, a.times, tool_dir,
                         upgrade=False)
    tests, n_steps, n_noisy = {}, 0, 0
    for it in items:
        cr = [r["sigs"] for r in ctrl.get(it["name"], [])]
        ur = [r["sigs"] for r in up.get(it["name"], [])]
        diffs, noisy = compare(cr, ur, it["ops"])
        n_steps += max([len(r) for r in cr + ur] or [0])
        n_noisy += len(noisy)
        tests[it["name"]] = {"ops": it["ops"], "units": it["units"], "diff_steps": diffs, "noisy_steps": noisy,
                             "result_control": [r["result"] for r in ctrl.get(it["name"], [])],
                             "result_upstream": [r["result"] for r in up.get(it["name"], [])]}
    out = {"run": a.run, "image": a.image, "control": a.control_image, "times": a.times, "tests": tests,
           "noise": {"steps": n_steps, "noisy": n_noisy, "share": round(n_noisy / n_steps, 4) if n_steps else None},
           "tests_with_diff": sum(1 for t in tests.values() if t["diff_steps"])}
    (out_dir / f"{a.run}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ("run", "noise", "tests_with_diff")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
