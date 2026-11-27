"""`kit scenario`: kịch bản nhiều bước (dựng tiền đề, lấy giá trị từ response, chờ trạng thái, kiểm), chạy lại được.

    kit scenario add <file.json>     # kiểm định dạng, lưu /work/out/scenarios/<name>.json rồi chạy
    kit scenario run <name> | --all
    kit scenario list

Định dạng:

    {"name": "renamed-item-is-searchable", "account": "admin",
     "source": "INFERRED: sau khi đổi tên, tìm theo tên mới phải thấy object (chỉ mục tìm kiếm cập nhật theo dữ liệu)",
     "steps": [
       {"build": "/api/items/", "save": {"iid": "id"}},
       {"request": "PATCH /api/items/{{iid}}/", "body": {"name": "renamed-x1"}, "expect": ["status < 300"]},
       {"request": "GET /api/items/?name=renamed-x1", "check": true,
        "expect": ["status == 200", "any(x.id == {{iid}} for x in body.results)"]}
     ]}

- Bước `build`: dựng object bằng `kit build` (kèm chuỗi tiền đề), `save` lấy trường của object vừa tạo (`id`).
- `{{uniq}}` có sẵn: chuỗi ngẫu nhiên mỗi lần chạy, thêm vào tên object kịch bản tạo để chạy lại không trùng.
- Bước `request`: như `kit test` (`METHOD /path`, body JSON để ở trường `body`, `account`, `expect`); `{{tên}}` thay bằng
  giá trị đã lưu ở mọi chỗ (path, body, expect, until).
  `save` lấy giá trị bằng biểu thức trên `body`, `status`, `headers` (ví dụ `body.id`, `body.results[0].id`).
- Upload: `"form": {...}` và `"files": {"trường": "@png"}` (mẫu như `kit test --file`) thì gửi multipart.
- `wait`: gửi lại request (mặc định 3 giây một lần) tới khi `until` đúng hoặc hết `timeout` giây, ví dụ
  `{"request": "GET /api/tasks/{{tid}}/", "wait": {"until": "body.status in ['done', 'failed']", "timeout": 90}}`.
- Bước có `"check": true` là phần kiểm luật; các bước khác là dựng tiền đề.
Kết quả: PASS (mọi bước check đúng), FAIL (bước check sai: ứng viên lỗi), BLOCKED (bước dựng tiền đề hỏng, ghi bước nào
và response, để sửa kịch bản hoặc ghi lý do bỏ có căn cứ). Lưu /work/out/scenarios/results.jsonl.
"""
import datetime as dt
import json
import os
import re
import secrets
import time

import kittest
from kitcore import OUT, account_headers, base_url, session

DIR = OUT / "scenarios"
RESULTS = DIR / "results.jsonl"
VAR = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _sub(s, vars_):
    def rep(m):
        if m.group(1) not in vars_:
            raise KeyError(m.group(1))
        return str(vars_[m.group(1)])
    return VAR.sub(rep, s)


def _sub_obj(o, vars_):
    if isinstance(o, str):
        full = VAR.fullmatch(o.strip())
        return vars_[full.group(1)] if full and full.group(1) in vars_ else _sub(o, vars_)
    if isinstance(o, dict):
        return {k: _sub_obj(v, vars_) for k, v in o.items()}
    if isinstance(o, list):
        return [_sub_obj(v, vars_) for v in o]
    return o


def validate(sc):
    errs = []
    if not kittest.NAME_RE.match(str(sc.get("name") or "")):
        errs.append("name chỉ gồm chữ, số, . _ - (tối đa 80 ký tự)")
    if not re.match(r"^(SOURCED|ASSUMED|INFERRED): ", str(sc.get("source") or "")):
        errs.append("source phải bắt đầu bằng SOURCED:, ASSUMED: hoặc INFERRED: kèm căn cứ/lập luận")
    steps = sc.get("steps")
    if not isinstance(steps, list) or not steps:
        errs.append("steps phải là danh sách khác rỗng")
        return errs
    for i, st in enumerate(steps, 1):
        if not isinstance(st, dict) or not (st.get("request") or st.get("build")):
            errs.append(f"bước {i}: cần 'request' hoặc 'build'")
    if not any(isinstance(st, dict) and st.get("check") for st in steps):
        errs.append("cần ít nhất một bước \"check\": true (phần kiểm luật)")
    return errs


def _do_request(st, vars_, default_account):
    method, path, body = kittest.parse_request(_sub(st["request"], vars_))
    if st.get("body") is not None:
        body = st["body"]
    body = _sub_obj(body, vars_) if body is not None else None
    acc = st.get("account", default_account)
    s = session("scenario", {**account_headers(acc), **(st.get("headers") or {})})
    url = base_url().rstrip("/") + path
    t0 = time.time()
    try:
        import samplefiles  # v3.4: bước có "form"/"files" gửi multipart
        kw = samplefiles.request_kwargs(body, _sub_obj(st.get("form"), vars_) if st.get("form") else None, st.get("files"))
        r = s.request(method, url, timeout=float(os.environ.get("KIT_HTTP_TIMEOUT", "30")), **kw)
    except Exception as e:  # noqa: BLE001
        return None, {"error": str(e)[:200]}
    try:
        js = r.json()
    except ValueError:
        js = None
    ctx = {"status": r.status_code, "headers": {k.lower(): v for k, v in r.headers.items()}, "body": kittest.wrap(js),
           "text": r.text, "elapsed": time.time() - t0}
    return ctx, {"method": method, "path": path, "status": r.status_code, "body": r.text[:600]}


def _value(expr, ctx):
    try:
        v = eval(expr, {"__builtins__": {}}, {**kittest.SAFE, **ctx})  # noqa: S307 (biểu thức của agent, trong container)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"không lấy được '{expr}': {type(e).__name__}: {e}")
    return v._v if isinstance(v, kittest.J) else v


def run_one(sc):
    import build
    from kitcore import load_spec
    vars_, log = {"uniq": secrets.token_hex(3)}, []
    default_account = sc.get("account")
    result, reason = "PASS", ""
    for i, st in enumerate(sc["steps"], 1):
        is_check = bool(st.get("check"))
        try:
            if st.get("build"):
                b = build.Builder(load_spec(), st.get("account", default_account), st.get("new_parents", False))
                rec = b.build(build.resolve_collection(b.spec, st["build"]), _sub_obj(st.get("set") or {}, vars_))
                obj = {"id": rec["id"], **(rec.get("payload") or {})}
                for k, expr in (st.get("save") or {}).items():
                    vars_[k] = obj.get(expr) if expr in obj else _value(expr, {"body": kittest.wrap(obj)})
                log.append({"step": i, "build": st["build"], "id": rec["id"], "ok": True})
                continue
            wait = st.get("wait") or {}
            deadline = time.time() + float(wait.get("timeout", 0))
            while True:
                ctx, info = _do_request(st, vars_, default_account)
                if ctx is None:
                    raise ValueError(info.get("error"))
                if not wait:
                    break
                ok, _ = kittest.evaluate(_sub(wait["until"], vars_), ctx)
                if ok or time.time() > deadline:
                    info["waited"] = "đạt" if ok else f"hết {wait.get('timeout')} giây chưa đạt: {wait['until']}"
                    break
                time.sleep(float(wait.get("interval", 3)))
            checks = [{"expect": e, "ok": kittest.evaluate(_sub(e, vars_), ctx)[0]} for e in st.get("expect") or []]
            if wait and info.get("waited", "").startswith("hết"):
                checks.append({"expect": f"wait: {wait['until']}", "ok": False})
            for k, expr in (st.get("save") or {}).items():
                vars_[k] = _value(expr, ctx)
            ok = all(c["ok"] for c in checks)
            log.append({"step": i, **info, "checks": checks, "check": is_check, "ok": ok})
            if not ok:
                result = "FAIL" if is_check else "BLOCKED"
                reason = f"bước {i} ({info['method']} {info['path']} -> {info['status']}): " + \
                         "; ".join(c["expect"] for c in checks if not c["ok"])
                break
        except (KeyError, ValueError, SystemExit) as e:
            log.append({"step": i, "ok": False, "error": str(e)[:400]})
            result, reason = "BLOCKED", f"bước {i}: {str(e)[:300]}"
            break
    rec = {"name": sc["name"], "time": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z", "result": result,
           "reason": reason, "source": sc.get("source"), "vars": vars_, "steps": log}
    DIR.mkdir(parents=True, exist_ok=True)
    with RESULTS.open("a") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    print(f"{result} {sc['name']}" + (f": {reason}" if reason else ""))
    for x in log:
        if "method" in x:
            print(f"  {x['step']}. {x['method']} {x['path']} -> {x['status']}"
                  + (f" ({x['waited']})" if x.get("waited") else "")
                  + "".join(f"\n     {'ok ' if c['ok'] else 'SAI'} {c['expect']}" for c in x.get("checks", [])))
        elif "build" in x:
            print(f"  {x['step']}. build {x['build']} id={x['id']}")
        else:
            print(f"  {x['step']}. lỗi: {x.get('error')}")
    if result == "FAIL":
        print("  -> ứng viên lỗi: chạy lại để chắc (`kit scenario run <tên>`), rồi `kit finding add ... --test scenario:"
              f"{sc['name']}` với nguồn của kịch bản")
    elif result == "BLOCKED":
        print("  -> chưa dựng được tiền đề: sửa bước hỏng (thêm build, đổi giá trị, chờ trạng thái) rồi chạy lại")
    return rec


def add(a):
    sc = json.loads(open(a.file).read())
    errs = validate(sc)
    if errs:
        raise SystemExit("không lưu kịch bản: " + "; ".join(errs))
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / f"{sc['name']}.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1))
    run_one(sc)


def run(a):
    names = sorted(p.stem for p in DIR.glob("*.json")) if a.all else [a.name]
    for n in names:
        p = DIR / f"{n}.json"
        if not p.exists():
            raise SystemExit(f"không có kịch bản '{n}' (xem `kit scenario list`)")
        run_one(json.loads(p.read_text()))


def listing(_a):
    last = {}
    if RESULTS.exists():
        for line in RESULTS.read_text().splitlines():
            r = json.loads(line)
            last[r["name"]] = r
    for p in sorted(DIR.glob("*.json")) if DIR.exists() else []:
        r = last.get(p.stem, {})
        print(f"{p.stem}: {r.get('result', 'chưa chạy')} {r.get('reason', '')[:120]}")
