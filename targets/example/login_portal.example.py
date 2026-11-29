#!/usr/bin/env python3
"""Mẫu lệnh đăng nhập kiểu `command` cho service dùng cookie phiên và CSRF (ví dụ service-b).

Proxy chạy lệnh này trong container của nó, thư mục hiện tại là thư mục chứa file tài khoản (mount ở /secrets).
Lệnh in một dòng JSON cuối: {"headers": {...}, "expires_in": giây}.

Đăng nhập service-b là luồng Authorization Code + PKCE qua trình duyệt, khó tự động. Cách đơn giản: đăng nhập bằng
trình duyệt, chép giá trị cookie `app_sid` vào file `<tên tài khoản>.cookie` cạnh file tài khoản (chmod 600). Lệnh này
đọc cookie, gọi `GET /api/v1/me` để lấy `csrf_token`, rồi in header. Hết phiên thì proxy báo `auth_error` và người chạy
chép cookie mới.

Biến môi trường (khai trong target.env): APP_ADMIN_BASE (URL gateway của service-b), APP_ADMIN_ORIGIN (Origin
hợp lệ của Portal).
"""
import json
import os
import sys
import urllib.request

name = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("QA_ACCOUNT", "")
base = os.environ["APP_ADMIN_BASE"].rstrip("/")
origin = os.environ["APP_ADMIN_ORIGIN"]
sid = open(f"{name}.cookie", encoding="utf-8").read().strip()
req = urllib.request.Request(f"{base}/api/v1/me", headers={"Cookie": f"app_sid={sid}", "Accept": "application/json"})
with urllib.request.urlopen(req, timeout=20) as r:
    me = json.loads(r.read())
data = me.get("data", me)  # có thể bọc trong {meta, data}
csrf = data.get("csrf_token") or data.get("csrfToken")
if not csrf:
    sys.exit("không thấy csrf_token trong GET /api/v1/me: kiểm lại cookie")
print(json.dumps({"headers": {"Cookie": f"app_sid={sid}", "X-CSRF-Token": csrf, "Origin": origin},
                  "expires_in": 1800}))
