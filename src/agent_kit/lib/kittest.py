"""`kit test`: một test cho một luật cụ thể (request + assertion + nguồn), chạy lại được, ra PASS/FAIL.

Test mô tả **hành vi đúng** theo nguồn: lỗi thì test FAIL. Ví dụ:

    kit test add --name orders-filter-status --account alice \\
      --request 'GET /orders?status=open' \\
      --expect 'status == 200' --expect 'all(o.status == "open" for o in body.data)' \\
      --source 'SOURCED: spec, tham số status của GET /orders lọc theo trạng thái'
    kit test run orders-filter-status        # hoặc: kit test run --all

Assertion là biểu thức Python ngắn trên: `status` (int), `headers` (dict, tên viết thường), `body` (JSON, truy cập
bằng dấu chấm: `body.data[0].id`, thiếu khóa thì None), `text` (body dạng chuỗi), `elapsed` (giây); hàm `len`, `any`,
`all`, `isinstance`, `str`, `int`, `float`, `set`, `sorted`, `min`, `max`, `contains(a, b)`.
Gửi multipart (upload, import): `--form trường=giá trị` và `--file trường=@png` (mẫu: @png @jpg @gif @webp @pdf @zip
@json @txt @csv @html @empty @big, hoặc @/work/out/x.bin), lặp lại được; body JSON đi kèm thì thành các trường form.
Không có `--account` thì dùng tài khoản đầu tiên trong accounts.json; `--account none` để gọi không xác thực.
Test lưu ở /work/out/tests/<tên>.json; kết quả mỗi lần chạy ở /work/out/tests/results.jsonl.
"""
import datetime as dt
import json
import os
import re
import shlex
import time

import samplefiles
from kitcore import OUT, account_headers, base_url, parse_headers, session

DIR = OUT / "tests"
RESULTS = DIR / "results.jsonl"
NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


class J:
    """Bọc JSON để truy cập bằng dấu chấm; khóa thiếu trả None."""

    def __init__(self, v):
        self._v = v

    def __getattr__(self, k):
        if isinstance(self._v, dict):
            return wrap(self._v.get(k))
        return None

    def __getitem__(self, k):
        try:
            return wrap(self._v[k])
        except (KeyError, IndexError, TypeError):
            return None

    def __len__(self):
        return len(self._v) if hasattr(self._v, "__len__") else 0

    def __iter__(self):
        return iter(wrap(x) for x in (self._v if isinstance(self._v, (list, dict)) else []))

    def __contains__(self, x):
        return x in self._v if isinstance(self._v, (list, dict, str)) else False

    def __eq__(self, o):
        return self._v == (o._v if isinstance(o, J) else o)

    def __repr__(self):
        return json.dumps(self._v, ensure_ascii=False)[:200]


def wrap(v):
    return J(v) if isinstance(v, (dict, list)) else v


def parse_request(s):
    """'METHOD /path [json body]' -> (method, path, body or None)."""
    s = s.strip()
    if s.startswith("{"):  # dạng JSON {"method", "path", "body"} (agent hay viết vậy)
        try:
            o = json.loads(s)
            return str(o["method"]).upper(), o["path"], o.get("body")
        except (ValueError, KeyError, TypeError):
            raise SystemExit("--request dạng JSON phải có method, path (và body nếu cần)")
    m = re.match(r"^([A-Za-z]+)\s+(\S+)\s*(.*)$", s, re.S)
    if not m:
        raise SystemExit("--request phải có dạng 'METHOD /path [json body]'")
    body = m.group(3).strip()
    if body:
        try:
            body = json.loads(body)
        except ValueError as e:
            raise SystemExit(f"body không phải JSON hợp lệ: {e}")
    return m.group(1).upper(), m.group(2), (body if body != "" else None)


SAFE = {"len": len, "any": any, "all": all, "isinstance": isinstance, "str": str, "int": int, "float": float,
        "set": set, "sorted": sorted, "min": min, "max": max, "list": list, "dict": dict, "True": True,
        "False": False, "None": None, "contains": lambda a, b: (b in a) if a is not None else False}


def evaluate(expr, ctx):
    try:
        return bool(eval(expr, {"__builtins__": {}}, {**SAFE, **ctx})), None  # noqa: S307 (biểu thức của agent, trong container)
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"


def execute(t):
    method, path, body = parse_request(t["request"])
    headers = {**account_headers(t.get("account")), **(t.get("headers") or {})}
    s = session("test", headers)
    url = (t.get("url") or base_url()).rstrip("/") + path
    t0 = time.time()
    kw = {"timeout": float(os.environ.get("KIT_HTTP_TIMEOUT", "30")), **samplefiles.request_kwargs(body, t.get("form"), t.get("files"))}
    try:
        r = s.request(method, url, **kw)
    except Exception as e:  # noqa: BLE001
        return {"status": None, "error": str(e)}, []
    elapsed = time.time() - t0
    try:
        js = r.json()
    except ValueError:
        js = None
    ctx = {"status": r.status_code, "headers": {k.lower(): v for k, v in r.headers.items()}, "body": wrap(js),
           "text": r.text, "elapsed": elapsed}
    checks = []
    for e in t["expect"]:
        ok, err = evaluate(e, ctx)
        checks.append({"expect": e, "ok": ok, **({"error": err} if err else {})})
    resp = {"status": r.status_code, "headers": dict(r.headers), "body": r.text[:2000], "elapsed": round(elapsed, 3)}
    return resp, checks


def path_of(name):
    if not NAME_RE.match(name):
        raise SystemExit("--name chỉ gồm chữ, số, . _ - (tối đa 80 ký tự)")
    return DIR / f"{name}.json"


def load(name):
    p = path_of(name)
    if not p.exists():
        raise SystemExit(f"không có test '{name}' (xem `kit test list`)")
    return json.loads(p.read_text())


def run_one(t):
    resp, checks = execute(t)
    passed = bool(checks) and all(c["ok"] for c in checks)
    rec = {"name": t["name"], "time": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
           "result": "PASS" if passed else "FAIL", "checks": checks, "request": t["request"],
           "account": t.get("account"), "response": resp}
    DIR.mkdir(parents=True, exist_ok=True)
    with RESULTS.open("a") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"{rec['result']} {t['name']}: status {resp.get('status')}"
          + "".join(f"\n  {'ok ' if c['ok'] else 'SAI'} {c['expect']}" + (f" ({c['error']})" if c.get("error") else "")
                    for c in checks))
    if not passed:
        print(f"  response: {str(resp.get('body', resp.get('error', '')))[:300]}")
    return rec


def to_curl(t):
    method, path, body = parse_request(t["request"])
    h = {**account_headers(t.get("account")), **(t.get("headers") or {})}
    parts = ["curl", "-sS", "-X", method]
    for k, v in h.items():
        parts += ["-H", f"{k}: {v}"]
    if t.get("form") or t.get("files"):
        for k, v in {**(body if isinstance(body, dict) else {}), **(t.get("form") or {})}.items():
            parts += ["--form-string", f"{k}={json.dumps(v) if isinstance(v, (dict, list)) else v}"]
        for k, v in (t.get("files") or {}).items():
            parts += ["-F", f"{k}=@{v.lstrip('@')}"]
    elif body is not None:
        parts += ["-H", "Content-Type: application/json", "--data", json.dumps(body, ensure_ascii=False)]
    parts.append((t.get("url") or base_url()).rstrip("/") + path)
    return " ".join(shlex.quote(p) for p in parts)


def last_result(name):
    if not RESULTS.exists():
        return None
    last = None
    for line in RESULTS.read_text().splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("name") == name:
            last = r
    return last


def _kv(items):
    if isinstance(items, dict):
        return items
    out = {}
    for it in items or []:
        k, sep, v = str(it).partition("=")
        if not sep:
            raise SystemExit(f"--form/--file phải có dạng trường=giá trị, nhận '{it}'")
        try:
            out[k.strip()] = json.loads(v) if not v.startswith("@") else v
        except ValueError:
            out[k.strip()] = v
    return out


def add(a):
    # Cách gọi agent hay đoán (log 20/11): tên làm đối số vị trí, --method/--path/--body thay cho --request.
    a.name = getattr(a, "name", None) or getattr(a, "pos_name", None)
    if not getattr(a, "request", None) and getattr(a, "method", None) and getattr(a, "path", None):
        a.request = f"{a.method} {a.path}" + (f" {a.body}" if getattr(a, "body", None) else "")
    if not a.name or not a.request:
        raise SystemExit("cần tên test (--name hoặc đối số đầu) và request (--request 'METHOD /path [json]' hoặc "
                         "--method, --path, --body)")
    a.source = a.source or ""
    if not re.match(r"^(SOURCED|ASSUMED|INFERRED):", a.source):
        raise SystemExit("--source phải bắt đầu bằng 'SOURCED: ...', 'ASSUMED: ...' hoặc 'INFERRED: ...'")
    parse_request(a.request)
    if not a.expect:
        raise SystemExit("cần ít nhất một --expect")
    account = a.account
    if account is None:  # mặc định tài khoản đầu tiên; gọi không xác thực phải ghi rõ --account none
        from kitcore import accounts
        accs = accounts()
        account = accs[0]["name"] if accs else "none"
        print(f"(không có --account: dùng tài khoản '{account}'; gọi không xác thực thì truyền --account none)")
    form = _kv(getattr(a, "form", None))
    files = {k: str(v) for k, v in _kv(getattr(a, "file", None)).items()}
    for v in files.values():
        samplefiles.resolve(v)  # báo lỗi cách ghi ngay khi thêm test
    t = {"name": a.name, "request": a.request, "account": account, "headers": parse_headers(a.header),
         "expect": a.expect, "source": a.source, "note": a.note, "url": a.url, "form": form, "files": files}
    t = {k: v for k, v in t.items() if v not in (None, {}, [])}
    p = path_of(a.name)
    DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(t, ensure_ascii=False, indent=1))
    print(f"đã lưu test {a.name} -> {p}")
    run_one(t)


def run(a):
    names = sorted(p.stem for p in DIR.glob("*.json")) if a.all else a.names
    if not names:
        raise SystemExit("không có test nào")
    res = [run_one(load(n)) for n in names]
    n_fail = sum(r["result"] == "FAIL" for r in res)
    if len(res) > 1:
        print(f"{len(res)} test: {len(res) - n_fail} PASS, {n_fail} FAIL")


def listing(_a):
    for p in sorted(DIR.glob("*.json")):
        t = json.loads(p.read_text())
        r = last_result(t["name"])
        print(f"{t['name']}: {r['result'] if r else 'chưa chạy'} | {t['request'][:80]} | {len(t['expect'])} assertion")


def export(a):
    t = load(a.name)
    print(to_curl(t))


def add_json(a):
    """Ghi và chạy nhiều test một lần từ file JSON: [{name, request, account?, expect: [...], source, note?}]."""
    import argparse
    data = json.loads(open(a.file).read())
    ok = bad = 0
    for t in data if isinstance(data, list) else [data]:
        body = t.get("body")
        if isinstance(t.get("request"), dict):
            t["request"] = json.dumps(t["request"])
        ns = argparse.Namespace(name=t.get("name"), request=t.get("request"), account=t.get("account"),
                                method=t.get("method"), path=t.get("path"),
                                body=json.dumps(body) if isinstance(body, (dict, list)) else body,
                                header=t.get("headers") or [], expect=t.get("expect") or [],
                                source=t.get("source") or "", note=t.get("note"), url=None,
                                form=t.get("form"), file=t.get("files"))
        try:
            add(ns)
            ok += 1
        except SystemExit as e:
            bad += 1
            print(f"BỎ test {t.get('name')}: {e}")
    print(f"add-json: {ok} test đã ghi và chạy, {bad} bị bỏ")
