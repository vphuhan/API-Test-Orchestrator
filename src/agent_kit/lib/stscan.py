"""`kit st-scan`: chạy Schemathesis với cấu hình an toàn và tóm tắt kết quả ngắn gọn.

An toàn mặc định (bài học vòng strat-loop 18/11):
- Lọc spec trước khi đưa cho Schemathesis: bỏ DELETE/PUT/PATCH (trừ khi --allow-writes), mọi thao tác ghi
  lên path dạng tài khoản/thông tin xác thực, và mọi thao tác toàn hệ thống (`kitcore.system_op`: sao lưu, khôi phục,
  nhập...; trừ khi --allow-system), để công cụ không làm hỏng tài khoản, xóa dữ liệu có sẵn hay làm treo service.
- `[phases.coverage] unexpected-methods = []`: check `unsupported_method` vẫn gửi method không khai báo
  (DELETE, PUT...) kể cả khi đã lọc method; phải tắt bằng cấu hình này.
"""
import copy
import json
import re
import subprocess
import time
from pathlib import Path

from kitcore import OUT, account_headers, system_op, accounts, base_url, load_spec, parse_headers, peer_groups, spec_path, write_json

METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
WRITES = {"post", "put", "patch", "delete"}
DESTRUCTIVE = {"put", "patch", "delete"}
ACCOUNT_RE = re.compile(r"user|identity|group|permission|role|token|password|passwd|api[-_]?key|login|logout|"
                        r"session|auth|credential|account|member", re.I)


def filter_spec(spec, ops_re=None, exclude_re=None, methods=None, allow_writes=False, allow_system=False):
    spec = copy.deepcopy(spec)
    inc = re.compile(ops_re) if ops_re else None
    exc = re.compile(exclude_re) if exclude_re else None
    kept, dropped = [], []
    for path, item in list((spec.get("paths") or {}).items()):
        if not isinstance(item, dict):
            continue
        for m in [k for k in item if k.lower() in METHODS]:
            ml = m.lower()
            reason = None
            if inc and not inc.search(path):
                reason = "ngoài --ops"
            elif exc and exc.search(path):
                reason = "--exclude"
            elif methods and ml not in methods:
                reason = "method không chọn"
            elif not allow_system and system_op(ml, path):
                reason = "thao tác toàn hệ thống (dùng --allow-system chỉ khi môi trường reset được và không ai dùng chung)"
            elif ml in DESTRUCTIVE and not allow_writes:
                reason = "DELETE/PUT/PATCH (dùng --allow-writes nếu chắc chắn)"
            elif ml in WRITES and ACCOUNT_RE.search(path):
                reason = "ghi lên tài khoản/thông tin xác thực"
            if reason:
                del item[m]
                dropped.append((m.upper(), path, reason))
            else:
                kept.append((m.upper(), path))
        if not any(k.lower() in METHODS for k in item):
            del spec["paths"][path]
    return spec, kept, dropped


def _workers(given):
    """Số worker của Schemathesis: theo tham số, không thì theo `kit load-probe` (F02), không thì 4."""
    if given:
        return given
    try:
        return int(json.loads((OUT / "load-probe.json").read_text())["recommended_scanner_workers"])
    except (OSError, ValueError, KeyError, TypeError):
        return 4


PARAM_RE = re.compile(r"\{([^}]+)\}")


def _real_ids():
    f = OUT / "values.json"
    if not f.exists():
        return {}
    try:
        return {k.rstrip("/"): v for k, v in (json.loads(f.read_text()).get("ids_by_collection") or {}).items() if v}
    except ValueError:
        return {}


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def ref_base(name):
    """Tên trường tham chiếu đã chuẩn hóa (`recipe_id`, `recipeId` -> `recipe`), None nếu không phải trường tham chiếu."""
    n = _norm(name)
    for suf in ("ids", "id"):
        if n.endswith(suf) and len(n) > len(suf):
            return n[: -len(suf)]
    return None


def _sing(x):
    return x[:-1] if x.endswith("s") and len(x) > 3 else x


def collection_by_name(base, ids):
    """Collection có khóa (đoạn cuối, hoặc hai đoạn cuối ghép, bỏ `s` cuối) bằng đúng tên đã chuẩn hóa; path ngắn nhất."""
    if not base:
        return None
    hits = []
    for coll in ids:
        if "{" in coll:
            continue
        segs = [_norm(x) for x in coll.strip("/").split("/") if x]
        if not segs:
            continue
        keys = {_sing(segs[-1])} | ({_sing(segs[-2] + segs[-1]), segs[-2] + _sing(segs[-1])} if len(segs) > 1 else set())
        if _sing(base) in keys or base in keys:
            hits.append(coll)
    return min(hits, key=lambda c: (len(c), c)) if hits else None


def _typed(v, typ):
    return int(v) if typ == "integer" and str(v).lstrip("-").isdigit() else v


def _schema_type(R, sch):
    sch = R.deref(sch or {}) or {}
    if sch.get("type"):
        return sch["type"] if isinstance(sch["type"], str) else next((t for t in sch["type"] if t != "null"), None)
    for k in ("anyOf", "oneOf", "allOf"):
        for sub in sch.get(k) or []:
            t = _schema_type(R, sub)
            if t and t != "null":
                return t
    return None


def _fill(R, sch, cands, key, strict):
    """Gán example (và enum khi strict) cho schema của một giá trị id, hoặc cho items khi là mảng."""
    typ = _schema_type(R, sch)
    if typ == "array":
        items = sch.get("items")
        if isinstance(items, dict) and "$ref" not in items:
            _fill(R, items, cands, key, strict)
            sch[key] = [_typed(cands[0], _schema_type(R, items))]
            return True
        return False
    vals = [_typed(v, typ) for v in cands]
    sch[key] = vals[0]
    if strict:
        sch["enum"] = vals
    return True


def _body_schemas(R, op):
    rb = R.deref(op.get("requestBody") or {})
    for ct, media in (rb.get("content") or {}).items():
        if "json" in ct and isinstance(media, dict) and media.get("schema"):
            yield R.deref(media["schema"])
    for prm in op.get("parameters") or []:  # Swagger 2: body parameter
        prm = R.deref(prm)
        if prm.get("in") == "body" and prm.get("schema"):
            yield R.deref(prm["schema"])


def _inject_body(R, sch, ids, key, strict, depth=0, seen=None):
    """Điền trường id trong schema body: đi qua anyOf/oneOf/allOf và items của mảng (cùng cấp), thuộc tính tới cấp 2."""
    seen = seen if seen is not None else set()
    sch = R.deref(sch)
    if not isinstance(sch, dict) or depth > 2 or id(sch) in seen:
        return 0
    seen.add(id(sch))
    n = 0
    for sub in (sch.get("allOf") or []) + (sch.get("anyOf") or []) + (sch.get("oneOf") or []):
        n += _inject_body(R, sub, ids, key, strict, depth, seen)
    if isinstance(sch.get("items"), dict):
        n += _inject_body(R, sch["items"], ids, key, strict, depth, seen)
    for name, prop in list((sch.get("properties") or {}).items()):
        if not isinstance(prop, dict):
            continue
        coll = collection_by_name(ref_base(name), ids)
        if coll and "$ref" not in prop and _fill(R, prop, ids[coll], key, strict):
            n += 1
            continue
        n += _inject_body(R, prop, ids, key, strict, depth + 1, seen)
    return n


def inject_real_ids(spec, ids, strict=False):
    """Điền id có thật (từ values.json) cho tham số path và trường id trong body JSON (docs/features/F42).

    Tham số path: tra theo collection chứa tham số (thay tham số trước bằng id đã chọn để khớp collection lồng),
    không có thì tra theo tên tham số. Trường body: tên kết thúc bằng id/ids (khác `id`), tra collection theo tên.
    Ghi `example`; `strict` gán thêm `enum` để pha fuzzing ở mode positive chỉ dùng id có thật. Tham số path dùng
    chung qua $ref được chép xuống từng operation để mỗi path có id riêng. Trả (số tham số path, số trường body)."""
    from surface import Resolver
    R = Resolver(spec)
    key = "x-example" if str(spec.get("swagger", "")).startswith("2") else "example"
    n_path = n_body = 0
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        vals = {}
        for m in PARAM_RE.finditer(path):
            coll = path[:m.start()].rstrip("/")
            for name, v in vals.items():
                coll = coll.replace("{" + name + "}", str(v[0]))
            cands = ids.get(coll) or ids.get(PARAM_RE.sub("{}", coll))
            if not cands:
                byname = collection_by_name(ref_base(m.group(1)) or _norm(m.group(1)), ids)
                cands = ids.get(byname) if byname else None
            if cands:
                vals[m.group(1)] = cands
        common = [copy.deepcopy(R.deref(x)) for x in item.get("parameters", []) or []]
        for meth, op in item.items():
            if meth.lower() not in METHODS or not isinstance(op, dict):
                continue
            if vals:
                own = [copy.deepcopy(R.deref(x)) for x in op.get("parameters", []) or []]
                names = {(x.get("in"), x.get("name")) for x in own}
                params = own + [x for x in common if (x.get("in"), x.get("name")) not in names]
                for prm in params:
                    if prm.get("in") == "path" and prm.get("name") in vals:
                        cands = vals[prm["name"]]
                        if "schema" in prm and isinstance(prm["schema"], dict):
                            prm["schema"] = copy.deepcopy(R.deref(prm["schema"]))
                            typ = _schema_type(R, prm["schema"])
                            if strict:
                                prm["schema"]["enum"] = [_typed(v, typ) for v in cands]
                        else:
                            typ = prm.get("type")
                            if strict:
                                prm["enum"] = [_typed(v, typ) for v in cands]
                        prm[key] = _typed(cands[0], typ)
                        n_path += 1
                op["parameters"] = params
            for sch in _body_schemas(R, op):
                n_body += _inject_body(R, sch, ids, key, strict)
        if vals:
            item.pop("parameters", None)
    return n_path, n_body


TOML = """# sinh bởi kit st-scan
[phases.coverage]
unexpected-methods = []
"""


def _curl_samples(ndjson_path, limit=200):
    """Lấy lệnh curl mẫu theo operation từ NDJSON (cấu trúc sự kiện thay đổi giữa các bản, nên tìm đệ quy)."""
    out = {}
    if not ndjson_path.exists():
        return out
    for line in ndjson_path.open(errors="replace"):
        if "curl" not in line:
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        stack = [(ev, None)]
        while stack:
            o, label = stack.pop()
            if isinstance(o, dict):
                lab = o.get("label") or o.get("operation") or label
                for k, v in o.items():
                    if isinstance(v, str) and v.startswith("curl "):
                        key = lab if isinstance(lab, str) else "?"
                        if key not in out:
                            out[key] = re.sub(r"(.{200}).+", r"\1…", v.replace("\n", " "))
                    else:
                        stack.append((v, lab))
            elif isinstance(o, list):
                stack.extend((x, label) for x in o)
        if len(out) >= limit:
            break
    return out


def resolve_peers(opt):
    """`auto`: nhóm cùng vai trò lớn nhất trong accounts.json (≥2 tài khoản); `none`: tắt; hoặc danh sách tên."""
    if not opt or opt == "none":
        return []
    if opt == "auto":
        groups = peer_groups()
        return max(groups.values(), key=len) if groups else []
    names = [x.strip() for x in opt.split(",") if x.strip()]
    known = {a["name"] for a in accounts()}
    bad = [n for n in names if n not in known]
    if bad or len(names) < 2:
        raise SystemExit(f"--peers cần ≥2 tài khoản có trong accounts.json (có: {sorted(known)})")
    return names


def summarize(rep, curls, max_lines=60):
    lines = []
    ops = rep.get("operations", {})
    tc = rep.get("test_cases", {})
    lines.append(f"Schemathesis {rep.get('schemathesis_version')}: {ops.get('tested')}/{ops.get('selected')} operation, "
                 f"{tc.get('generated')} case, {tc.get('unique_failures')} failure duy nhất, "
                 f"{rep.get('running_time', 0):.0f}s, dừng vì {rep.get('stop_reason')}")
    for f in sorted(rep.get("failures", []), key=lambda x: (x.get("code", ""), -x.get("count", 0))):
        opl = f.get("operations", [])
        lines.append(f"- {f.get('code')} {f.get('title')} ({f.get('severity')}): {f.get('count')} operation, ví dụ: "
                     + "; ".join(opl[:6]) + (" …" if len(opl) > 6 else ""))
    if curls:
        lines.append("Mẫu tái hiện (một curl mỗi operation, rút gọn):")
        for k, v in list(curls.items())[:15]:
            lines.append(f"  [{k}] {v}")
    if len(lines) > max_lines:
        lines = lines[:max_lines] + [f"… (cắt bớt, xem file đầy đủ)"]
    return "\n".join(lines)


def run(args):
    spec = load_spec(args.spec) if args.spec else load_spec()
    methods = {m.strip().lower() for m in args.methods.split(",")} if args.methods else None
    fspec, kept, dropped = filter_spec(spec, args.ops, args.exclude, methods, args.allow_writes,
                                       getattr(args, "allow_system", False))
    real = "off" if getattr(args, "no_real_ids", False) else (getattr(args, "real_ids", None) or "example")
    n_path, n_body = (0, 0) if real == "off" else inject_real_ids(fspec, _real_ids(), strict=real == "enum")
    name = args.name or time.strftime("scan-%H%M%S")
    d = OUT / "st" / name
    d.mkdir(parents=True, exist_ok=True)
    write_json(d / "spec.filtered.json", fspec)
    (d / "schemathesis.toml").write_text(TOML)
    (d / "selection.txt").write_text("\n".join(f"KEEP {m} {p}" for m, p in kept) + "\n" +
                                     "\n".join(f"DROP {m} {p}  ({r})" for m, p, r in dropped) + "\n")
    print(f"st-scan {name}: giữ {len(kept)} operation, bỏ {len(dropped)} (chi tiết {d/'selection.txt'}); "
          f"id thật ({real}): {n_path} tham số path, {n_body} trường body")
    if not kept:
        raise SystemExit("không còn operation nào sau khi lọc")
    headers = {**account_headers(args.account), **parse_headers(args.header)}
    peers = resolve_peers(getattr(args, "peers", "auto"))
    if peers:
        # [auth.wfc] loại trừ cách xác thực khác: chuyển header xác thực của mọi tài khoản vào file WFC,
        # chỉ giữ header không thuộc tài khoản qua -H.
        auth_keys = {k.lower() for a in accounts() for k in a["headers"]}
        headers = {k: v for k, v in headers.items() if k.lower() not in auth_keys}
        write_json(d / "wfc-auth.json", {"auth": [{"name": a["name"], "fixedHeaders": [
            {"name": k, "value": v} for k, v in a["headers"].items()]} for a in accounts()]})
        toml = TOML + f'\n[auth.wfc]\npath = "{d / "wfc-auth.json"}"\npeers = {json.dumps(peers)}\n'
        if args.account:
            toml += f'user = "{args.account}"\n'
        (d / "schemathesis.toml").write_text(toml)
        print(f"st-scan {name}: bật kiểm BOLA đọc (object_level_authorization) với peers {peers}")
    minutes = min(float(args.minutes), 6.0)
    cmd = ["st", "--config-file", str(d / "schemathesis.toml"), "run", str(d / "spec.filtered.json"),
           "--url", args.url or base_url(), "--phases", args.phases, "--max-time", str(int(minutes * 60)),
           "--workers", str(_workers(args.workers)), "--report", "json,ndjson", "--report-dir", str(d),
           "--output-truncate", "true", "--mode", args.mode, "--request-timeout", "20"]
    for k, v in headers.items():
        cmd += ["-H", f"{k}: {v}"]
    if args.checks:
        cmd += ["--checks", args.checks]
    if getattr(args, "max_examples", None):
        cmd += ["--max-examples", str(args.max_examples)]
    (d / "command.txt").write_text(" ".join(c if " " not in c else repr(c) for c in cmd) + "\n")
    env = None
    if getattr(args, "check", None):
        import os
        import shutil
        shutil.copy(args.check, d / "kit_hooks.py")
        env = {**os.environ, "SCHEMATHESIS_HOOKS": "kit_hooks", "PYTHONPATH": str(d)}
    t0 = time.time()
    with (d / "st.log").open("w") as log:
        try:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=minutes * 60 + 90, cwd=str(d), env=env)
        except subprocess.TimeoutExpired:
            log.write("\n[kit] hết thời gian, đã dừng\n")
    rep_files = sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime)
    rep_files = [p for p in rep_files if p.name not in ("spec.filtered.json",)]
    if not rep_files:
        print(f"không có report JSON sau {time.time() - t0:.0f}s; xem {d/'st.log'}")
        return
    rep = json.loads(rep_files[-1].read_text())
    nd = next(iter(sorted(d.glob("*.ndjson"))), Path("/nonexistent"))
    text = summarize(rep, _curl_samples(nd))
    (d / "summary.txt").write_text(text + "\n")
    print(text)
    print(f"(report đầy đủ: {rep_files[-1]}; NDJSON: {nd if nd.exists() else 'không có'}; spec dùng: {d/'spec.filtered.json'}; "
          f"spec gốc: {spec_path() if not args.spec else args.spec})")
