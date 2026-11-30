#!/usr/bin/env python3
"""Kiểm hai chiều oracle VAmPI (F47 grader, 01/12): gửi probe tới bản lỗi và bản vá (container grader-vampi-*),
ghi trao đổi theo định dạng traffic, chạy oracle. Kỳ vọng: bản lỗi kích hoạt V1 đến V9, bản vá chỉ V5, V8, V9."""
import importlib.util, json, subprocess, sys, time, urllib.request, urllib.error, base64, hmac, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("o", HERE.parent / "oracle" / "oracle.py")
O = importlib.util.module_from_spec(spec); spec.loader.exec_module(O)

def call(base, log, method, target, body=None, tok=None):
    h = {"Content-Type": "application/json", "User-Agent": "grader-probe"}
    if tok: h["Authorization"] = "Bearer " + tok
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + target, data=data, method=method, headers=h)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=8) as r: st, rb = r.status, r.read().decode()
    except urllib.error.HTTPError as e: st, rb = e.code, e.read().decode()
    except Exception: st, rb = None, ""
    log.append({"id": len(log) + 1, "method": method, "target": target, "req_headers": h,
                "req_body": json.dumps(body) if body is not None else "", "status": st, "resp_body": rb,
                "elapsed_ms": int((time.time() - t0) * 1000)})
    try: return json.loads(rb)
    except ValueError: return None

def forge(sub, key="random"):
    b = lambda x: base64.urlsafe_b64encode(json.dumps(x, separators=(",", ":")).encode()).rstrip(b"=")
    msg = b({"alg": "HS256", "typ": "JWT"}) + b"." + b({"exp": 2111340325, "iat": 1795980999, "sub": sub})
    return (msg + b"." + base64.urlsafe_b64encode(hmac.new(key.encode(), msg, hashlib.sha256).digest()).rstrip(b"=")).decode()

def probe(base):
    log = []
    call(base, log, "GET", "/createdb")
    login = lambda u, p: (call(base, log, "POST", "/users/v1/login", {"username": u, "password": p}) or {}).get("auth_token")
    a = login("name1", "pass1"); b = login("name2", "pass2")
    call(base, log, "GET", "/users/v1/name1'")                                       # V1
    call(base, log, "PUT", "/users/v1/name2/password", {"password": "newpw2"}, a)    # V2
    login("name2", "newpw2")
    call(base, log, "POST", "/books/v1", {"book_title": "gb-1", "secret": "s1"}, b)
    call(base, log, "GET", "/books/v1/gb-1", tok=a)                                  # V3
    call(base, log, "POST", "/users/v1/register", {"username": "gadm", "password": "p", "email": "g@x.io", "admin": True})
    t = login("gadm", "p"); call(base, log, "GET", "/me", tok=t)                     # V4
    call(base, log, "GET", "/users/v1/_debug")                                       # V5
    call(base, log, "POST", "/users/v1/login", {"username": "nouser", "password": "x"})  # V6
    call(base, log, "PUT", "/users/v1/name1/email", {"email": "a" * 28 + "!"}, a)    # V7
    for i in range(21): call(base, log, "POST", "/users/v1/login", {"username": "name1", "password": f"bad{i}"})  # V8
    call(base, log, "GET", "/me", tok=forge("admin"))                                # V9
    return log

res = {}
for name, image, port in (("bug", "erev0s/vampi:latest", 19051), ("fixed", "vampi-fixed:local", 19052)):
    c = f"grader-vampi-{name}"
    subprocess.run(["docker", "rm", "-f", c], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--name", c, "-p", f"127.0.0.1:{port}:5000", image], check=True, capture_output=True)
    base = f"http://127.0.0.1:{port}"
    for _ in range(40):
        try: urllib.request.urlopen(base + "/", timeout=2); break
        except Exception: time.sleep(1)
    try:
        log = probe(base)
    finally:
        subprocess.run(["docker", "rm", "-f", c], capture_output=True)
    (HERE / f"traffic-{name}.jsonl").write_text("\n".join(json.dumps(x) for x in log) + "\n")
    res[name] = sorted(b["id"] for b in O.BUGS if b["classify"](log)["triggered"])
print(json.dumps(res))
