"""Proxy cho target thật (docs/features/F31-target-proxy.md). Chỉ thư viện chuẩn (YAML cần pyyaml nếu spec là YAML).

Chạy trong container proxy của campaign:
    python3 server.py        # đọc cấu hình từ biến môi trường QA_PROXY_CONFIG (đường dẫn file JSON)

Việc làm:
- chuyển request tới `upstream`; agent gửi `X-QA-Account: <tên>`, proxy bỏ header đó và chèn thông tin xác thực thật
  (`static`, `oauth`, `command`), làm mới khi gần hết hạn hoặc khi upstream trả 401;
- rào an toàn: `write_scope` (`own`: chỉ ghi lên object trong object registry), system operation, `block`, giới hạn
  tốc độ và số request đồng thời;
- ghi traffic (không ghi thông tin xác thực đã chèn) và object registry.
"""
import base64
import http.client
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ACCOUNT_HEADER = "x-qa-account"
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length", ACCOUNT_HEADER}
READ = {"GET", "HEAD", "OPTIONS"}
SYSTEM_OP_RE = re.compile(r"backup|restore|/import|migrat|/reset|/seed|purge|maintenance|/settings|/config|"
                          r"/debug|/flush|/wipe|/shutdown|/reindex|/rebuild", re.I)  # cùng mẫu với kitcore
ID_KEY = re.compile(r"(^|_)(id|uuid|code|slug)$|Id$|Uuid$|Code$|Slug$")
ID_LIKE = re.compile(r"^(\d+|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|"
                     r"(?=[^/]*\d)[A-Za-z0-9_-]{8,})$")
BODY_LIMIT = 256 * 1024
REFRESH_MARGIN = 60


class AuthError(Exception):
    pass


def resolve(v, env):
    """Giá trị cấu hình: chuỗi, hoặc {"env": "TÊN"} lấy từ biến môi trường."""
    if isinstance(v, dict) and set(v) == {"env"}:
        if v["env"] not in env:
            raise AuthError(f"thiếu biến môi trường {v['env']}")
        return env[v["env"]]
    if isinstance(v, dict):
        return {k: resolve(x, env) for k, x in v.items()}
    return v


def _http_post_form(url, form, timeout=30):
    u = urllib.parse.urlsplit(url)
    conn = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc,
                                                                                                timeout=timeout)
    body = urllib.parse.urlencode(form)
    conn.request("POST", (u.path or "/") + (f"?{u.query}" if u.query else ""), body=body,
                 headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, data


class Accounts:
    """Cache thông tin xác thực theo tài khoản. `post_form` và `run` thay được trong test."""

    def __init__(self, accounts, env=None, allow_hosts=(), clock=time.time, post_form=_http_post_form,
                 run=None, secrets_dir="/secrets"):
        self.by = {a["name"]: a for a in accounts}
        self.env = dict(os.environ if env is None else env)
        self.clock, self.post_form, self.secrets_dir = clock, post_form, secrets_dir
        self.run = run or self._run
        self.cache, self.locks = {}, {n: threading.Lock() for n in self.by}
        for a in accounts:
            au = a.get("auth") or {}
            if au.get("type") not in ("static", "oauth", "command"):
                raise AuthError(f"tài khoản {a['name']}: auth.type phải là static, oauth hoặc command")
            if au.get("type") == "oauth":
                host = urllib.parse.urlsplit(au.get("token_url", "")).netloc
                if not host or host not in allow_hosts:
                    raise AuthError(f"tài khoản {a['name']}: token_url {host!r} không nằm trong allow_hosts")

    def names(self):
        return list(self.by)

    def _run(self, command, env):
        r = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=60, cwd=self.secrets_dir,
                           env=env)
        if r.returncode:
            raise AuthError(f"lệnh đăng nhập thoát {r.returncode}: {(r.stderr or r.stdout)[-300:]}")
        return r.stdout

    def _fetch(self, a):
        au = a["auth"]
        now = self.clock()
        if au["type"] == "static":
            return resolve(au.get("headers") or {}, self.env), None
        if au["type"] == "oauth":
            form = {"grant_type": au.get("grant_type", "client_credentials"), "client_id": resolve(au["client_id"],
                                                                                                    self.env)}
            for k in ("client_secret", "scope", "audience"):
                if au.get(k) is not None:
                    form[k] = resolve(au[k], self.env)
            form.update(resolve(au.get("params") or {}, self.env))
            status, data = self.post_form(au["token_url"], form)
            try:
                tok = json.loads(data)
            except ValueError:
                tok = {}
            if status != 200 or "access_token" not in tok:
                raise AuthError(f"token_url trả {status} cho {a['name']}")
            exp = now + float(tok.get("expires_in") or 300)
            return {"Authorization": f"Bearer {tok['access_token']}"}, exp
        out = self.run(au["command"], {**self.env, "QA_ACCOUNT": a["name"]})
        try:
            o = json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise AuthError(f"lệnh đăng nhập của {a['name']} không in JSON")
        if not isinstance(o.get("headers"), dict):
            raise AuthError(f"lệnh đăng nhập của {a['name']} thiếu headers")
        return {k: str(v) for k, v in o["headers"].items()}, (now + float(o["expires_in"]) if o.get("expires_in")
                                                              else None)

    def headers(self, name, force=False):
        if name not in self.by:
            raise AuthError(f"không có tài khoản {name!r}")
        with self.locks[name]:
            c = self.cache.get(name)
            if force or c is None or (c[1] is not None and c[1] - REFRESH_MARGIN <= self.clock()):
                c = self._fetch(self.by[name])
                self.cache[name] = c
            return dict(c[0])

    def secret_values(self):
        """Mọi giá trị đang chèn, để lọc khỏi traffic nếu upstream lỡ phản hồi lại."""
        return [v for h, _ in self.cache.values() for v in h.values() if len(v) >= 8]


def _template_re(path):
    parts = re.split(r"(\{[^}]+\})", path)
    rx = "".join("([^/]+)" if p.startswith("{") else re.escape(p) for p in parts if p)
    return re.compile(f"^{rx}/?$")


class Guard:
    def __init__(self, cfg=None, spec_paths=(), registry=(), system_patterns=()):
        cfg = cfg or {}
        self.write_scope = cfg.get("write_scope", "own")
        self.allow_ids = {str(x) for x in cfg.get("allow_ids") or ()}
        self.base_path = (cfg.get("base_path") or "").rstrip("/")
        self.block = [re.compile(p) for p in list(cfg.get("block") or ()) + list(system_patterns)]
        # path dài và cụ thể khớp trước: `/a/me` trước `/a/{id}`
        self.templates = sorted(((p, _template_re(p)) for p in spec_paths),
                                key=lambda t: (-t[0].count("/"), t[0].count("{"), t[0]))
        self.ids = set(registry)
        self.lock = threading.Lock()

    def _params(self, path):
        p = path.split("?", 1)[0]
        if self.base_path and p.startswith(self.base_path):
            p = p[len(self.base_path):] or "/"
        for _t, rx in self.templates:
            m = rx.match(p)
            if m:
                return [urllib.parse.unquote(g) for g in m.groups()]
        return [urllib.parse.unquote(s) for s in p.split("/") if ID_LIKE.match(s)]  # không có trong spec: đoán

    def check(self, method, path):
        """Lý do chặn, hoặc None."""
        m = method.upper()
        if m in READ:
            return None
        bare = path.split("?", 1)[0]
        if SYSTEM_OP_RE.search(bare):
            return "system operation"
        for rx in self.block:
            if rx.search(f"{m} {bare}"):
                return f"bị chặn theo cấu hình ({rx.pattern})"
        if self.write_scope == "own":
            with self.lock:
                foreign = [v for v in self._params(path) if v not in self.ids and v not in self.allow_ids]
            if foreign:
                return f"write_scope own: {', '.join(foreign[:3])} không do department tạo"
        return None

    def record(self, method, status, resp_headers, body):
        """Id mới từ response 2xx của request ghi. Trả danh sách id thêm vào registry."""
        if method.upper() in READ or not 200 <= status < 300:
            return []
        found = []
        loc = {k.lower(): v for k, v in (resp_headers or {}).items()}.get("location")
        if loc:
            seg = urllib.parse.urlsplit(loc).path.rstrip("/").rsplit("/", 1)[-1]
            if seg:
                found.append(seg)
        try:
            data = json.loads(body) if body else None
        except ValueError:
            data = None

        def walk(o, depth=0):
            if depth > 6:
                return
            if isinstance(o, dict):
                for k, v in o.items():
                    if isinstance(v, (str, int)) and not isinstance(v, bool) and ID_KEY.search(k) and str(v):
                        found.append(str(v))
                    elif isinstance(v, (dict, list)):
                        walk(v, depth + 1)
            elif isinstance(o, list):
                for x in o[:200]:
                    walk(x, depth + 1)

        if isinstance(data, (str, int)) and not isinstance(data, bool) and str(data):
            found.append(str(data))  # API trả id hoặc slug trần, ví dụ "my-object-1"
        walk(data)
        with self.lock:
            new = [x for x in dict.fromkeys(found) if x not in self.ids]
            self.ids.update(new)
        return new


class RateLimiter:
    def __init__(self, per_sec=5.0, concurrency=4, clock=time.monotonic, sleep=time.sleep):
        self.interval = 1.0 / per_sec if per_sec else 0.0
        self.sem = threading.Semaphore(max(1, int(concurrency)))
        self.lock, self.next, self.clock, self.sleep = threading.Lock(), 0.0, clock, sleep

    def acquire(self):
        self.sem.acquire()
        with self.lock:
            now = self.clock()
            at = max(now, self.next)
            self.next = at + self.interval
        if at > now:
            self.sleep(at - now)

    def release(self):
        self.sem.release()


SESSION_RX = re.compile(r"(?:^|-)(s\d{3,})(?:[.-]|$)")


class SessionResolver:
    """F19: IP của container session thành mã session, qua DNS ngược của mạng docker (tên container
    `<tiền tố>-<session>`). Cache ngắn vì IP được dùng lại khi container cũ đã xóa."""

    def __init__(self, ttl=30.0, lookup=None, clock=time.monotonic):
        import socket
        self.lookup = lookup or (lambda ip: socket.gethostbyaddr(ip)[0])
        self.ttl, self.clock, self.cache, self.lock = ttl, clock, {}, threading.Lock()

    def __call__(self, ip):
        if not ip:
            return None
        now = self.clock()
        with self.lock:
            hit = self.cache.get(ip)
            if hit and now - hit[1] < self.ttl:
                return hit[0]
        try:
            m = SESSION_RX.search(self.lookup(ip) or "")
            sid = m.group(1) if m else None
        except Exception:  # noqa: BLE001  không phân giải được: không gắn session
            sid = None
        with self.lock:
            self.cache[ip] = (sid, now)
        return sid


class SessionLimiter:
    """F19: giới hạn tốc độ riêng mỗi session (cộng với giới hạn tổng của RateLimiter)."""

    def __init__(self, per_sec=0.0, clock=time.monotonic, sleep=time.sleep):
        self.interval = 1.0 / per_sec if per_sec else 0.0
        self.next, self.lock, self.clock, self.sleep = {}, threading.Lock(), clock, sleep

    def acquire(self, sid):
        if not self.interval or not sid:
            return
        with self.lock:
            now = self.clock()
            at = max(now, self.next.get(sid, 0.0))
            self.next[sid] = at + self.interval
        if at > now:
            self.sleep(at - now)


def _encode(raw):
    if raw is None:
        return None, False
    cut = raw[:BODY_LIMIT]
    try:
        return cut.decode("utf-8"), len(raw) > BODY_LIMIT
    except UnicodeDecodeError:
        return "base64:" + base64.b64encode(cut).decode(), len(raw) > BODY_LIMIT


class Proxy:
    """Trạng thái chung của proxy; `forward` tách khỏi HTTP server để kiểm ở L0."""

    def __init__(self, upstream, accounts, guard, limiter, log_dir=None, send=None, resolver=None, session_limiter=None):
        self.up = urllib.parse.urlsplit(upstream.rstrip("/"))
        self.accounts, self.guard, self.limiter = accounts, guard, limiter
        self.send = send or self._send
        self.resolver = resolver or (lambda ip: None)
        self.session_limiter = session_limiter or SessionLimiter(0)
        self.lock, self.seq = threading.Lock(), 0
        self.traffic = self.reg = None
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
            self.traffic = open(os.path.join(log_dir, "traffic.jsonl"), "a", encoding="utf-8")
            self.reg = open(os.path.join(log_dir, "registry.jsonl"), "a", encoding="utf-8")

    def _send(self, method, path, headers, body):
        conn = (http.client.HTTPSConnection if self.up.scheme == "https" else http.client.HTTPConnection)(
            self.up.netloc, timeout=120)
        conn.request(method, (self.up.path or "") + path, body=body or None, headers=headers)
        r = conn.getresponse()
        data = r.read()
        hs = [(k, v) for k, v in r.getheaders() if k.lower() not in HOP]
        conn.close()
        return r.status, hs, data

    def _log(self, entry, new_ids):
        with self.lock:
            self.seq += 1
            entry["id"] = self.seq
            secrets = self.accounts.secret_values()
            line = json.dumps(entry, ensure_ascii=False)
            for s in secrets:
                line = line.replace(s, "<redacted>")
            if self.traffic:
                self.traffic.write(line + "\n")
                self.traffic.flush()
            if self.reg:
                for i in new_ids:
                    self.reg.write(json.dumps({"id": i, "method": entry["method"], "path": entry["target"],
                                               "account": entry.get("account"), "session": entry.get("session"),
                                               "ts": entry["ts"]}) + "\n")
                self.reg.flush()

    def forward(self, method, path, in_headers, body, client=None):
        """Trả (status, [(header, value)], body). `client`: IP nguồn, để gắn mã session (F19)."""
        t0 = time.time()
        session = self.resolver(client)
        account = None
        hdrs = {}
        for k, v in in_headers.items():
            if k.lower() == ACCOUNT_HEADER:
                account = v.strip() or None
            elif k.lower() not in HOP:
                hdrs[k] = v
        entry = {"ts": round(t0, 3), "method": method, "target": path, "account": account,
                 "session": session, "req_headers": dict(hdrs)}
        entry["req_body"], entry["req_body_truncated"] = _encode(body)
        reason = self.guard.check(method, path)
        new_ids = []
        if reason:
            data = json.dumps({"qa_proxy": "blocked", "reason": reason}).encode()
            status, rh = 403, [("Content-Type", "application/json")]
            entry.update(blocked=True, block_reason=reason)
        else:
            self.session_limiter.acquire(session)
            self.limiter.acquire()
            try:
                status, rh, data = self._call(method, path, hdrs, body, account)
            finally:
                self.limiter.release()
            new_ids = self.guard.record(method, status, dict(rh), data)
        entry.update(status=status, resp_headers=dict(rh), elapsed_ms=round((time.time() - t0) * 1000))
        entry["resp_body"], entry["resp_body_truncated"] = _encode(data)
        if new_ids:
            entry["registered"] = new_ids
        self._log(entry, new_ids)
        return status, rh, data

    def auth_check(self, name):
        """Thử lấy thông tin xác thực cho một tài khoản. Chỉ trả tên header, không trả giá trị."""
        try:
            h = self.accounts.headers(name, force=True)
            return {"account": name, "ok": True, "headers": sorted(h)}
        except Exception as e:  # noqa: BLE001
            return {"account": name, "ok": False, "reason": str(e)[:300]}

    def _call(self, method, path, hdrs, body, account):
        h = dict(hdrs)
        h["Host"] = self.up.netloc
        if body:
            h["Content-Length"] = str(len(body))
        try:
            if account:
                h.update(self.accounts.headers(account))
            status, rh, data = self.send(method, path, h, body)
            if status == 401 and account:  # thông tin xác thực có thể vừa hết hạn: làm mới, gửi lại một lần
                h.update(self.accounts.headers(account, force=True))
                status, rh, data = self.send(method, path, h, body)
            return status, rh, data
        except AuthError as e:
            return 502, [("Content-Type", "application/json")], json.dumps(
                {"qa_proxy": "auth_error", "account": account, "reason": str(e)}).encode()
        except Exception as e:  # noqa: BLE001
            return 502, [("Content-Type", "application/json")], json.dumps(
                {"qa_proxy": "upstream_error", "reason": str(e)[:300]}).encode()


def make_handler(proxy):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _handle(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            if self.path == "/__qa__/health":
                status, rh, data = 200, [("Content-Type", "application/json")], json.dumps(
                    {"ok": True, "accounts": proxy.accounts.names()}).encode()
            elif self.path.startswith("/__qa__/auth/"):  # preflight: thử đăng nhập, không trả giá trị
                status, rh, data = 200, [("Content-Type", "application/json")], json.dumps(
                    proxy.auth_check(urllib.parse.unquote(self.path[len("/__qa__/auth/"):]))).encode()
            else:
                status, rh, data = proxy.forward(self.command, self.path, dict(self.headers.items()), body,
                                                 client=self.client_address[0])
            try:
                self.send_response(status)
                for k, v in rh:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _handle

    return Handler


def spec_paths(path):
    if not path or not os.path.exists(path):
        return []
    text = open(path, encoding="utf-8").read()
    if path.endswith((".yaml", ".yml")):
        import yaml
        spec = yaml.safe_load(text)
    else:
        spec = json.loads(text)
    return list((spec or {}).get("paths") or {})


def load_registry(log_dir):
    f = os.path.join(log_dir or "", "registry.jsonl")
    if not log_dir or not os.path.exists(f):
        return []
    out = []
    for line in open(f, encoding="utf-8"):
        try:
            out.append(str(json.loads(line)["id"]))
        except (ValueError, KeyError):
            continue
    return out


def system_patterns(path):
    if not path or not os.path.exists(path):
        return []
    return [ln.strip() for ln in open(path, encoding="utf-8") if ln.strip() and not ln.startswith("#")]


def build(cfg, env=None):
    """Proxy từ cấu hình đã gộp (launch.py viết): upstream, accounts_file, guard, log_dir, spec, system_ops."""
    up_host = urllib.parse.urlsplit(cfg["upstream"]).netloc
    allow = {up_host, *(cfg.get("allow_hosts") or ())}
    accs = []
    if cfg.get("accounts_file"):
        accs = json.load(open(cfg["accounts_file"], encoding="utf-8")).get("accounts") or []
    accounts = Accounts(accs, env=env, allow_hosts=allow,
                        secrets_dir=os.path.dirname(cfg["accounts_file"]) if cfg.get("accounts_file") else "/")
    g = cfg.get("guard") or {}
    guard = Guard(g, spec_paths(cfg.get("spec")), load_registry(cfg.get("log_dir")),
                  system_patterns(cfg.get("system_ops")))
    limiter = RateLimiter(float(g.get("rate_per_sec", 5)), int(g.get("max_concurrency", 4)))
    return Proxy(cfg["upstream"], accounts, guard, limiter, log_dir=cfg.get("log_dir"),
                 resolver=SessionResolver() if g.get("tag_sessions", True) else None,
                 session_limiter=SessionLimiter(float(g.get("session_rate_per_sec", 0))))


def main():
    cfg = json.load(open(os.environ.get("QA_PROXY_CONFIG", "/proxy/config.json"), encoding="utf-8"))
    proxy = build(cfg)
    ThreadingHTTPServer.daemon_threads = True
    print(f"qa proxy: {cfg['upstream']} trên cổng {cfg.get('port', 8000)}, {len(proxy.accounts.names())} tài khoản",
          flush=True)
    ThreadingHTTPServer(("0.0.0.0", int(cfg.get("port", 8000))), make_handler(proxy)).serve_forever()


if __name__ == "__main__":
    main()
