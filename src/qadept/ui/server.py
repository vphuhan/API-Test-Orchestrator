"""`qadept serve`: phục vụ trang tĩnh và JSON API trên 127.0.0.1 (docs/features/F38-ui.md). Chỉ thư viện chuẩn."""
import json
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..ledger import Ledger
from . import api
from .ops import Ops

STATIC = Path(__file__).parent / "static"


def make_handler(workspace, input_dir, cfg_path=None):
    db = Path(workspace) / "ledger.db"
    ops = Ops(cfg_path) if cfg_path else None

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, data, ctype="application/json; charset=utf-8"):
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _led(self):
            return Ledger(db)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path.startswith("/api/"):
                led = self._led()
                try:
                    if path == "/api/campaigns":
                        return self._send(200, api.campaigns(led))
                    m = re.fullmatch(r"/api/campaign/([\w.-]+)", path)
                    if m:
                        return self._send(200, api.campaign(led, m.group(1)))
                    if path == "/api/queue":
                        return self._send(200, api.queue(led))
                    if path == "/api/briefs":
                        return self._send(200, api.briefs(led))
                    if ops is not None:   # F48: thao tác cả pipeline
                        q = dict(x.split("=", 1) for x in (self.path.split("?", 1)[1].split("&")
                                                           if "?" in self.path else []) if "=" in x)
                        if path == "/api/config":
                            return self._send(200, ops.config())
                        if path == "/api/progress":
                            return self._send(200, ops.progress(q.get("campaign")))
                        if path == "/api/inbox":
                            return self._send(200, ops.inbox())
                        if path == "/api/run":
                            return self._send(200, ops.job("run"))
                        if path == "/api/chat":
                            return self._send(200, ops.chat())
                    return self._send(404, {"error": "không có"})
                except ValueError as e:
                    return self._send(404, {"error": str(e)})
                finally:
                    led.close()
            f = (STATIC / (path.lstrip("/") or "index.html")).resolve()
            if STATIC.resolve() not in f.parents or not f.is_file():
                f = STATIC / "index.html"
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            return self._send(200, f.read_bytes(), ctype + ("; charset=utf-8" if ctype.startswith("text") else ""))

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, {"error": "body không phải JSON"})
            led = self._led()
            try:
                if self.path == "/api/decide":
                    return self._send(200, api.decide(led, input_dir, body))
                if self.path == "/api/brief/approve":
                    return self._send(200, api.approve_brief(led, body))
                if ops is not None:
                    if self.path == "/api/config":
                        return self._send(200, ops.save_config(body.get("text") or ""))
                    if self.path == "/api/preflight":
                        return self._send(200, ops.preflight())
                    if self.path == "/api/inbox":
                        return self._send(200, ops.inbox_add(body.get("text"), body.get("by") or "ui"))
                    if self.path == "/api/run":
                        return self._send(200, ops.run(body))
                    if self.path == "/api/run/stop":
                        return self._send(200, ops.stop())
                    if self.path == "/api/chat":
                        return self._send(200, ops.chat_send(body.get("text")))
                return self._send(404, {"error": "không có"})
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            finally:
                led.close()
    return H


def serve(workspace, input_dir, port=8780, cfg_path=None):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(workspace, input_dir, cfg_path))
    print(f"qadept UI: http://127.0.0.1:{port}  (Ctrl+C để dừng)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
