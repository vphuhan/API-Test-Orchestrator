#!/usr/bin/env python3
"""L1 của F31 (docs/features/F31-target-proxy.md mục 3, tiêu chí 6), 0 token.

Dựng một service giả trên host (OAuth client credentials, token sống 90 giây, một route trả 500), rồi chạy
`qadept run` full mode với `target` trỏ tới service đó qua proxy, Tester giả trong container. Kiểm:
ledger có kết luận, finding của route 500 được Verifier chạy lại không reset, traffic có `account`, token không lọt
vào traffic và output session, request ghi lên object có sẵn bị chặn.

    python3 eval/harness/f31_l1.py
"""
import json
import shutil
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "eval" / "results" / "f31-l1"
PORT = 19111
SECRET = "client-secret-f31-l1"
STATE = {"tokens": 0, "issued": set(), "unauth": 0}

SPEC = {"openapi": "3.0.0", "security": [{"b": []}], "components": {"securitySchemes": {"b": {"type": "http",
                                                                                              "scheme": "bearer"}}},
        "paths": {"/api/items": {"get": {"tags": ["Items"]}, "post": {"tags": ["Items"]}},
                  "/api/items/{id}": {"delete": {"tags": ["Items"]}},
                  "/api/broken": {"get": {"tags": ["Items"]}}}}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _auth(self):
        tok = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        if tok not in STATE["issued"]:
            STATE["unauth"] += 1
            self._send(401, {"error": "invalid_token"})
            return False
        return True

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        if self.path == "/oauth/token":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            if form.get("client_secret") != SECRET:
                return self._send(401, {"error": "invalid_client"})
            STATE["tokens"] += 1
            tok = f"tok-{STATE['tokens']}-f31"
            STATE["issued"].add(tok)
            return self._send(200, {"access_token": tok, "expires_in": 90})
        if self.path == "/api/items" and self._auth():
            return self._send(201, {"id": f"item-{STATE['tokens']}x9"})

    def do_GET(self):
        if self.path.startswith("/api/broken"):
            return self._auth() and self._send(500, {"error": "boom"})
        if self.path.startswith("/api/items") and self._auth():
            return self._send(200, [{"id": "seed-00001"}])
        if self.path == "/":
            return self._send(200, {"ok": True})

    def do_DELETE(self):
        if self._auth():
            self._send(204, {})


def main():
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "input").mkdir(parents=True)
    (OUT / "secret").mkdir()
    (OUT / "input" / "openapi.json").write_text(json.dumps(SPEC))
    (OUT / "input" / "service.md").write_text("# Items service\n\nItems belong to the account that created them.\n")
    (OUT / "secret" / "accounts.json").write_text(json.dumps({"accounts": [
        {"name": "svc", "role": "SERVICE", "org": "A",
         "auth": {"type": "oauth", "token_url": f"http://host.docker.internal:{PORT}/oauth/token",
                  "client_id": "c1", "client_secret": {"env": "F31_SECRET"}}}]}))
    cfg = {"department": "f31", "mode": "full", "workspace": "ws", "spec": "input/openapi.json",
           "sandbox": {"image": "bench-agent:3", "input_dir": "input", "kit_dir": str(ROOT / "src" / "agent_kit"),
                       "spec_name": "openapi.json", "mode": "fake"},
           "target": {"upstream": f"http://host.docker.internal:{PORT}", "accounts_file": "secret/accounts.json",
                      "env": ["F31_SECRET"], "guard": {"write_scope": "own", "rate_per_sec": 20}},
           "auth": {"mode": "none"}, "review": False,
           "budget": {"task": {"usd": 1, "minutes": 5}, "hard_usd": 1, "poll_seconds": 1}}
    (OUT / "qadept.json").write_text(json.dumps(cfg, indent=1))
    import os
    os.environ["F31_SECRET"] = SECRET
    from qadept.cli import main as qmain
    rc = qmain(["run", "--config", str(OUT / "qadept.json"), "--new", "F31 L1: proxy cho target"])
    srv.shutdown()

    from qadept.ledger import Ledger
    led = Ledger(OUT / "ws" / "ledger.db")
    units = {r["status"]: r["n"] for r in led.query("SELECT status, COUNT(*) AS n FROM units GROUP BY status")}
    finds = [dict(f) for f in led.query("SELECT id, status, title FROM findings")]
    traffic = [json.loads(x) for x in (OUT / "ws" / "proxy" / "log" / "traffic.jsonl").read_text().splitlines()]
    leaks = subprocess.run(["grep", "-rl", "-e", "tok-", "-e", SECRET, str(OUT / "ws" / "sessions"),
                            str(OUT / "ws" / "proxy" / "log"), str(OUT / "input")], capture_output=True, text=True)
    left = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True).stdout
    summary = {"rc": rc, "units": units, "findings": finds, "tokens_issued": STATE["tokens"],
               "unauthorized_upstream": STATE["unauth"], "traffic": len(traffic),
               "traffic_accounts": sorted({str(t.get("account")) for t in traffic}),
               "leak_files": leaks.stdout.split(), "containers_left": [n for n in left.split() if n.startswith("qa-")]}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
