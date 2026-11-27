"""Hai lệnh kiểm reset nóng trên máy thật (design-notes/14, tiêu chí xong 1 và 2). Chỉ in số đếm.

check-reset <case>: làm bẩn qua API chung (POST tự sinh từ OpenAPI, thêm một file lạ trong thư mục file, và nếu có
`--run` thì phát lại request ghi của lượt đó), rồi so ảnh chụp sau reset nóng với ảnh chụp sau reset đầy đủ: dữ liệu
và schema database (pg_dump), file (sha256), các GET không tham số path lấy từ OpenAPI (đã che uuid, thời gian, token).
Cấu hình ảnh chụp ở `env.reset_check` của case.yaml; không có gì riêng cho một lỗi.

compare-reset <lượt> --buggy --fixed: trên mỗi bản, chạy riêng mọi mục hai lượt: trước mỗi mục reset đầy đủ, và trước
mỗi mục reset nóng; đếm mục khác chữ ký.
"""
import difflib
import fnmatch
import hashlib
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import isolate

MASKS = [(re.compile(r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}", re.I), "<uuid>"),
         (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?"), "<time>"),
         (re.compile(r"\d{4}-\d{2}-\d{2}"), "<date>"),
         (re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+"), "<token>")]


def mask(text):
    for rx, rep in MASKS:
        text = rx.sub(rep, text)
    return text


def find_spec(c):
    for p in (c["dir"] / c.get("agent_input", "agent_input") / c["spec"], c["dir"] / c["spec"]):
        if p.exists():
            return json.loads(p.read_text())
    raise SystemExit(f"{c['id']}: không thấy OpenAPI {c['spec']}")


def _ref(spec, s, depth=0):
    while isinstance(s, dict) and "$ref" in s and depth < 20:
        node = spec
        for part in s["$ref"].lstrip("#/").split("/"):
            node = node.get(part, {})
        s, depth = node, depth + 1
    return s if isinstance(s, dict) else {}


def sample(spec, s, depth=0):
    """Giá trị mẫu tối thiểu từ JSON schema (chỉ trường bắt buộc)."""
    s = _ref(spec, s)
    if depth > 6:
        return None
    for k in ("anyOf", "oneOf", "allOf"):
        if s.get(k):
            return sample(spec, s[k][0], depth + 1)
    if "example" in s:
        return s["example"]
    if "default" in s and s["default"] is not None:
        return s["default"]
    if s.get("enum"):
        return s["enum"][0]
    t = s.get("type")
    if t == "object" or "properties" in s:
        return {k: sample(spec, v, depth + 1) for k, v in (s.get("properties") or {}).items() if k in (s.get("required") or [])}
    if t == "array":
        return []
    if t == "integer":
        return 1
    if t == "number":
        return 1.0
    if t == "boolean":
        return False
    return "resetcheck" + hashlib.sha1(str(depth).encode()).hexdigest()[:6]


def ops(spec, method):
    for path, item in (spec.get("paths") or {}).items():
        if "{" in path or method not in item:
            continue
        yield path, item[method]


def _call(c, method, path, headers, body=None):
    url = f"http://127.0.0.1:{c['proxy_port']}{c.get('base_path', '')}{path}"
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        **headers, "X-Bench-Internal": "1", **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__


def admin_headers(c):
    acc = c.get("accounts") or []
    return dict((acc[0] if acc else {}).get("headers") or {})


def dirty(bench, c, spec, run_traffic):
    """Làm bẩn: POST tự sinh cho mọi collection, file lạ trong thư mục file, request ghi của một lượt (nếu có)."""
    hdr, n_ok = admin_headers(c), 0
    for path, op in ops(spec, "post"):
        content = ((op.get("requestBody") or {}).get("content") or {})
        if content and "application/json" not in content:
            continue
        body = sample(spec, content["application/json"].get("schema") or {}) if content else None
        st, _ = _call(c, "POST", path, hdr, body)
        n_ok += bool(st and 200 <= st < 300)
    f = c["env"]["reset_check"].get("files")
    if f:
        bench.compose(c, "exec", "-T", f["service"], "sh", "-c",
                      f"for d in {f['dir']}/*/; do echo dirty > \"$d/resetcheck.bin\" 2>/dev/null; done; true",
                      check=False, capture=True)
    if run_traffic:
        be = _TrafficSender(c)
        subst = {}
        for r in run_traffic:
            if (r.get("method") or "").upper() in isolate.WRITE_METHODS:
                st, body = be.send(r, subst)
                if st and 200 <= st < 300:
                    isolate.remap(r.get("resp_body"), body, subst)
                n_ok += bool(st and 200 <= st < 300)
    return n_ok


class _TrafficSender:
    def __init__(self, c):
        self.c = c

    send = isolate.DockerBackend.send


def snapshot(bench, c, spec, n_gets):
    cfg = c["env"]["reset_check"]
    snap = {}
    db = cfg.get("db")
    if db:
        base = ["exec", "-T", db["service"], "pg_dump", "-U", db["user"], "-d", db["database"], "--no-owner"]
        # pg_dump chèn khóa ngẫu nhiên mỗi lần chạy (`\\restrict`, `\\unrestrict`) và dòng trống: bỏ, không phải dữ liệu
        clean = lambda s: [l for l in s.splitlines() if l and not l.startswith(("\\restrict", "\\unrestrict"))]
        snap["schema"] = clean(bench.compose(c, *base, "-s", capture=True).stdout)
        snap["data"] = clean(bench.compose(c, *base, "-a", capture=True).stdout)
    f = cfg.get("files")
    if f:
        out = bench.compose(c, "exec", "-T", f["service"], "sh", "-c",
                            f"cd {f['dir']} && find . -type f -exec sha256sum {{}} + | sort -k2", capture=True).stdout
        ex = f.get("exclude") or []
        snap["files"] = [l for l in out.splitlines()
                         if not any(fnmatch.fnmatch(l.split()[-1], f"*{e}") or f"/{e}" in l for e in ex)]
    hdr = admin_headers(c)
    gets = []
    for path, _ in list(ops(spec, "get"))[:n_gets]:
        st, body = _call(c, "GET", path, hdr)
        gets.append(f"{path} {st} {hashlib.sha256(mask(body).encode()).hexdigest()}")
    snap["gets"] = gets
    return snap


def differ(a, b):
    """Số dòng khác nhau giữa hai ảnh chụp, theo phần."""
    return {k: sum(1 for l in difflib.unified_diff(a.get(k, []), b.get(k, []), lineterm="", n=0)
                   if l[:1] in "+-" and not l.startswith(("+++", "---")))
            for k in sorted(set(a) | set(b))}


def cmd_check_reset(bench, a):
    c = bench.load_case(a.case)
    if "reset_check" not in c["env"]:
        raise SystemExit(f"{a.case}: case.yaml thiếu env.reset_check")
    if not bench.supports_warm_reset(c):
        raise SystemExit(f"{a.case}: reset không có chế độ nóng")
    spec = find_spec(c)
    traffic = bench.load_traffic(Path(a.run) / "traffic.jsonl") if a.run else []
    bench.ensure_target_alias(c)
    bench.proxy_admin_logfile(c, "")
    bench.cmd_reset(c)
    ref = snapshot(bench, c, spec, a.gets)
    out = {"lan": []}
    for i in range(a.times):
        n = dirty(bench, c, spec, traffic)
        dirty_diff = differ(ref, snapshot(bench, c, spec, a.gets))
        ok = bench.cmd_reset_warm(c)
        warm = differ(ref, snapshot(bench, c, spec, a.gets)) if ok else None
        dirty(bench, c, spec, traffic)
        bench.cmd_reset(c)
        full = differ(ref, snapshot(bench, c, spec, a.gets))
        out["lan"].append({"request_ghi_2xx": n, "khac_sau_lam_ban": dirty_diff, "reset_nong_dat": ok,
                           "khac_sau_reset_nong": warm, "khac_sau_reset_day_du": full})
    bench.cmd_reset(c)
    out["giong_het"] = all(x["reset_nong_dat"] and not any(x["khac_sau_reset_nong"].values())
                           and not any(x["khac_sau_reset_day_du"].values()) for x in out["lan"])
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if not out["giong_het"]:
        raise SystemExit(1)


def isolated_with(engine, items, warm):
    """Chạy riêng mọi mục, trước mỗi mục reset nóng (warm=True) hoặc reset đầy đủ."""
    engine.full()
    out = {}
    for n in items:
        engine.warm() if warm else engine.full()
        out[n] = engine.run(n)
    return out


def compare_reset(backend, items):
    e = isolate.Engine(backend)
    full = isolated_with(e, items, warm=False)
    warm = isolated_with(e, items, warm=True)
    same = sum(full[n] == warm[n] for n in items)
    return {"muc": len(items), "giong": same, "khac": len(items) - same,
            "reset_nong_hong": e.n_warm_failed, "reset_nong": e.n_warm, "reset_day_du": e.n_full}


def cmd_compare_reset(bench, a, item_order, kit_dir):
    run_dir = Path(a.run).resolve()
    items = item_order(run_dir / "workspace" / "out")
    n_scn = sum(n.startswith(isolate.SCN) for n in items)
    out = {"kich_ban": n_scn}
    for build, cid in (("buggy", a.buggy), ("fixed", a.fixed)):
        c = bench.load_case(cid)
        with isolate.DockerBackend(bench, c, run_dir, kit_dir) as be:
            out[build] = compare_reset(be, items)
        bench.cmd_reset(c)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if out["buggy"]["khac"] or out["fixed"]["khac"]:
        raise SystemExit(1)
