"""Reverse proxy ghi lại toàn bộ traffic giữa client (agent/tool) và service cần test.

Chạy trong container `bench-proxy`, nằm trên cả mạng nội bộ của service (`svc`) và mạng
của agent (`edge`). Agent chỉ thấy proxy, không thấy service, nên mọi request đều được ghi.

Biến môi trường:
  UPSTREAM   URL gốc của service, ví dụ http://sut:8080
  LOG_DIR    thư mục ghi log (mount từ host), mặc định /logs
  PORT       cổng lắng nghe, mặc định 8000

Endpoint quản trị (không chuyển tới service, không ghi log):
  POST /__bench__/logfile   body = đường dẫn tương đối trong LOG_DIR; "" để tắt ghi
Request có header `X-Bench-Internal: 1` được chuyển tiếp nhưng ghi với cờ internal=true.
"""
import base64
import http.client
import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = urllib.parse.urlsplit(os.environ.get("UPSTREAM", "http://sut:8080"))
LOG_DIR = os.environ.get("LOG_DIR", "/logs")
PORT = int(os.environ.get("PORT", "8000"))
HOST_OVERRIDE = os.environ.get("HOST_OVERRIDE", "")
PRESERVE_HOST = os.environ.get("PRESERVE_HOST", "1") == "1"
BODY_LIMIT = int(os.environ.get("BODY_LIMIT", str(256 * 1024)))
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
       "trailers", "transfer-encoding", "upgrade", "host", "content-length"}

_lock = threading.Lock()
_state = {"fh": None, "seq": 0}


def _encode_body(raw: bytes):
    if raw is None:
        return None, False
    cut = raw[:BODY_LIMIT]
    try:
        return cut.decode("utf-8"), len(raw) > BODY_LIMIT
    except UnicodeDecodeError:
        return "base64:" + base64.b64encode(cut).decode(), len(raw) > BODY_LIMIT


def _write(entry):
    with _lock:
        fh = _state["fh"]
        if fh is None:
            return
        _state["seq"] += 1
        entry["id"] = _state["seq"]
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        fh.flush()


def _set_logfile(rel: str):
    with _lock:
        if _state["fh"]:
            _state["fh"].close()
            _state["fh"] = None
        _state["seq"] = 0
        if rel:
            path = os.path.normpath(os.path.join(LOG_DIR, rel))
            if not path.startswith(os.path.normpath(LOG_DIR) + os.sep):
                raise ValueError("path outside LOG_DIR")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _state["fh"] = open(path, "a", encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _admin(self, body: bytes):
        if self.command == "POST" and self.path == "/__bench__/logfile":
            try:
                _set_logfile(body.decode().strip())
                self._reply(200, b"ok")
            except Exception as e:  # noqa: BLE001
                self._reply(400, str(e).encode())
        else:
            self._reply(404, b"unknown admin endpoint")

    def _reply(self, status, data, headers=None):
        self.send_response(status)
        for k, v in (headers or []):
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        if self.path.startswith("/__bench__/"):
            return self._admin(body)
        internal = self.headers.get("X-Bench-Internal") == "1"
        fwd = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "x-bench-internal"}
        fwd["Host"] = HOST_OVERRIDE or (self.headers.get("Host", UPSTREAM.netloc) if PRESERVE_HOST else UPSTREAM.netloc)
        if body:
            fwd["Content-Length"] = str(len(body))
        t0 = time.time()
        entry = {
            "ts": round(t0, 3), "internal": internal, "method": self.command, "target": self.path,
            "req_headers": dict(self.headers.items()),
        }
        entry["req_body"], entry["req_body_truncated"] = _encode_body(body)
        conn_cls = http.client.HTTPSConnection if UPSTREAM.scheme == "https" else http.client.HTTPConnection
        try:
            conn = conn_cls(UPSTREAM.netloc, timeout=300)
            conn.request(self.command, self.path, body=body or None, headers=fwd)
            resp = conn.getresponse()
            data = resp.read()
            headers = [(k, v) for k, v in resp.getheaders() if k.lower() not in HOP]
            entry.update(status=resp.status, resp_headers=dict(headers))
            entry["resp_body"], entry["resp_body_truncated"] = _encode_body(data)
            conn.close()
        except Exception as e:  # noqa: BLE001
            data = f"bench-proxy upstream error: {e}".encode()
            headers = [("Content-Type", "text/plain")]
            entry.update(status=502, proxy_error=str(e), resp_headers={}, resp_body=data.decode(),
                         resp_body_truncated=False)
        entry["elapsed_ms"] = round((time.time() - t0) * 1000)
        _write(entry)
        try:
            self._reply(entry["status"], data, headers)
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _handle


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
