"""Bước tái hiện của một finding: spec của test ghép với lần Verifier chạy lại (docs/features/F32-report-html.md 2.1)."""
import json


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def _split(req):
    m, _, p = (req or "").strip().partition(" ")
    return m.upper(), p.strip()


def _expect(e):
    return "; ".join(e) if isinstance(e, list) else (e or "")


def rerun_record(led, finding_id):
    rows = led.query("SELECT payload FROM events WHERE kind = 'finding.verified' AND ref = ? ORDER BY seq DESC LIMIT 1",
                     (finding_id,))
    return (_j(rows[0]["payload"], {}) or {}).get("rerun_record") or {} if rows else {}


def repro_steps(led, f):
    """[{n, account, method, path, actual_path, expect, status, ok, failing, ran}] hoặc [] khi finding không có test."""
    tests = _j(f["tests"], []) or []
    if not tests:
        return []
    t = led.one("SELECT kind, spec FROM tests WHERE name = ?", (tests[0],))
    spec = _j(t["spec"], {}) if t else {}
    if not spec:
        return []
    rr = rerun_record(led, f["id"])
    default_acc = spec.get("account") or ""
    if spec.get("steps"):
        done = {s.get("step"): s for s in rr.get("steps") or []}
        out = []
        for i, s in enumerate(spec["steps"], 1):
            m, p = _split(s.get("request"))
            r = done.get(i)
            out.append({"n": i, "account": s.get("account") or default_acc, "method": m, "path": p,
                        "actual_path": (r or {}).get("path") or "", "expect": _expect(s.get("expect")),
                        "status": (r or {}).get("status"), "ok": (r or {}).get("ok"), "ran": r is not None,
                        "failing": False})
    else:
        m, p = _split(spec.get("request"))
        resp = rr.get("response") or {}
        ok = None if not rr else rr.get("result") == "PASS"
        out = [{"n": 1, "account": default_acc, "method": m, "path": p, "actual_path": _split(rr.get("request"))[1],
                "expect": _expect(spec.get("expect")), "status": resp.get("status"), "ok": ok, "ran": bool(rr),
                "failing": False}]
    bad = [s for s in out if s["ok"] is False]
    if bad:
        bad[0]["failing"] = True
    elif out and rr.get("result") == "FAIL":
        ran = [s for s in out if s["ran"]]
        (ran[-1] if ran else out[-1])["failing"] = True
    return out


def failing_step(steps):
    return next((s for s in steps if s["failing"]), None)


def step_request(s):
    path = s["actual_path"] or s["path"]
    return f"{s['method']} {path}".strip()


# ---- lệnh tái hiện dạng bash (F32 2.2, bổ sung 29/11) ----
import re as _re
import shlex as _shlex

_VAR = _re.compile(r"\{\{\s*(\w+)\s*\}\}")
_JQ = _re.compile(r"^body((?:\.\w+|\[\d+\])*)$")
HEADER = """#!/usr/bin/env bash
# BASE: URL proxy của qadept (X-QA-Account chọn tài khoản). Gọi thẳng service thì thay header X-QA-Account
# bằng thông tin xác thực của tài khoản đó. Cần curl và jq.
BASE=${BASE:?đặt BASE, ví dụ http://localhost:19027}
UNIQ=$(openssl rand -hex 3)
step() { local n=$1 exp=$2; shift 2
  R=$(curl -sS -w '\\n%{http_code}' "$@"); S=${R##*$'\\n'}; R=${R%$'\\n'*}
  echo "bước $n: status $S (mong đợi: $exp)"; }"""


def _shvar(name):
    return "UNIQ" if name == "uniq" else name.upper()


def _dq(s):
    """Chuỗi trong nháy kép của bash, {{x}} thành ${X}."""
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    return '"' + _VAR.sub(lambda m: "${" + _shvar(m.group(1)) + "}", s) + '"'


def _parse_single(req):
    m = _re.match(r"^([A-Za-z]+)\s+(\S+)\s*(.*)$", (req or "").strip(), _re.S)
    if not m:
        return "", "", None
    body = m.group(3).strip()
    try:
        body = json.loads(body) if body else None
    except ValueError:
        pass
    return m.group(1).upper(), m.group(2), body


def _curl_args(method, path, body, account, headers=None, form=None, files=None):
    a = ["-X", method]
    if account:
        a += ["-H", _shlex.quote(f"X-QA-Account: {account}")]
    for k, v in (headers or {}).items():
        a += ["-H", _dq(f"{k}: {v}")]
    if form or files:
        for k, v in {**(body if isinstance(body, dict) else {}), **(form or {})}.items():
            a += ["--form-string", _dq(f"{k}={json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}")]
        for k, v in (files or {}).items():
            a += ["-F", _dq(f"{k}=@{str(v).lstrip('@')}")]
    elif body is not None:
        data = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        a += ["-H", "'Content-Type: application/json'", "--data", _dq(data)]
    a.append(_dq("$BASE" + path).replace("\\$BASE", "$BASE", 1))
    return " ".join(a)


def _saves(save):
    out = []
    for k, expr in (save or {}).items():
        m = _JQ.match(str(expr).strip())
        if m:
            out.append(f"{_shvar(k)}=$(jq -r {_shlex.quote(m.group(1) or '.')} <<<\"$R\")")
        else:
            out.append(f"# không chuyển được save {k} = {expr}: gán {_shvar(k)}=... bằng tay")
    return out


def repro_script(led, f):
    """Đoạn bash tái hiện finding từ spec của test, hoặc "" khi finding không có test."""
    tests = _j(f["tests"], []) or []
    t = led.one("SELECT spec FROM tests WHERE name = ?", (tests[0],)) if tests else None
    spec = _j(t["spec"], {}) if t else {}
    if not spec:
        return ""
    acc = spec.get("account") or ""
    L = [HEADER, f"# test {tests[0]}"]
    if not spec.get("steps"):
        m, p, body = _parse_single(spec.get("request"))
        if spec.get("body") is not None:
            body = spec["body"]
        L.append(f"step 1 {_shlex.quote(_expect(spec.get('expect')))} "
                 + _curl_args(m, p, body, acc, spec.get("headers"), spec.get("form"), spec.get("files")))
        L.append('echo "$R" | head -c 500; echo')
        return "\n".join(L)
    for i, s in enumerate(spec["steps"], 1):
        a = s.get("account") or acc
        if s.get("build"):
            L.append(f"# bước {i} ({a}): dựng object {s['build']} bằng kit build"
                     + (f", trường {json.dumps(s.get('set'), ensure_ascii=False)}" if s.get("set") else "")
                     + "; tạo tay rồi gán: " + ", ".join(f"{_shvar(k)}=<{v}>" for k, v in (s.get("save") or {}).items()))
            continue
        m, p = _split(s.get("request"))
        role = "kiểm" if s.get("check") else "tiền đề"
        L.append(f"# bước {i} ({a}, {role})")
        if s.get("wait"):
            L.append(f"# lặp lại bước này tới khi {s['wait'].get('until')} (tối đa {s['wait'].get('timeout')} giây)")
        L.append(f"step {i} {_shlex.quote(_expect(s.get('expect')))} "
                 + _curl_args(m, p, s.get("body"), a, s.get("headers"), s.get("form"), s.get("files")))
        L += _saves(s.get("save"))
    L.append('echo "$R" | head -c 500; echo')
    return "\n".join(L)


def failing_response(led, f, steps):
    """(status, check sai, body cắt) của bước hỏng, lấy từ rerun_record; None khi không có."""
    rr = rerun_record(led, f["id"])
    if not rr:
        return None
    if rr.get("steps"):
        fs = failing_step(steps)
        r = next((x for x in rr["steps"] if fs and x.get("step") == fs["n"]), None) or rr["steps"][-1]
        body, checks, status = r.get("body"), r.get("checks") or [], r.get("status")
    else:
        resp = rr.get("response") or {}
        body, checks, status = resp.get("body"), rr.get("checks") or [], resp.get("status")
    bad = [c.get("expect") for c in checks if c.get("ok") is False]
    return {"status": status, "failed": bad, "body": (body or "")[:500]}
