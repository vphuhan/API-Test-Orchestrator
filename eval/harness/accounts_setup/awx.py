"""Tài khoản bổ sung cho case AWX (chạy sau mỗi lần reset).

- alice, bob (vai trò `member`): thành viên tổ chức đầu tiên; mỗi người có quyền admin trên **một inventory riêng**
  do harness tạo ("Inventory of alice", "Inventory of bob"). Theo RBAC của AWX, thành viên chỉ thấy object được
  cấp vai trò, nên inventory của người này không hiện với người kia. Hai tài khoản cùng vai trò, khác chủ sở hữu:
  peers cho kiểm BOLA.
- viewer (vai trò `auditor`): auditor của tổ chức, đọc được mọi object của tổ chức, không ghi.

Dùng REST API của AWX bằng tài khoản admin; request đánh dấu nội bộ. Không dùng thông tin riêng của case.
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ["BENCH_BASE"].rstrip("/")
ADMIN = "Basic " + base64.b64encode(b"admin:password").decode()
USERS = [("alice", "Alice#Pass12345", "member"), ("bob", "Bob#Pass1234567", "member"), ("viewer", "Viewer#Pass1234", "auditor")]


def api(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": ADMIN, "Content-Type": "application/json", "X-Bench-Internal": "1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
            return json.loads(t) if t else None
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path} -> {e.code} {e.read()[:300]}")


def main():
    org = api("GET", "/api/v2/organizations/?order_by=id")["results"][0]
    roles = org["summary_fields"]["object_roles"]
    for name, pw, role in USERS:
        found = api("GET", f"/api/v2/users/?username={name}")["results"]
        u = found[0] if found else api("POST", "/api/v2/users/", {"username": name, "password": pw, "first_name": name.capitalize(),
                                                                   "last_name": "Bench", "email": f"{name}@example.com"})
        if role == "auditor":
            api("POST", f"/api/v2/users/{u['id']}/roles/", {"id": roles["auditor_role"]["id"]})
        else:
            api("POST", f"/api/v2/users/{u['id']}/roles/", {"id": roles["member_role"]["id"]})
            inv_name = f"Inventory of {name}"
            inv = api("GET", f"/api/v2/inventories/?name={urllib.parse.quote(inv_name)}")["results"]
            if not inv:
                inv = api("POST", "/api/v2/inventories/", {"name": inv_name, "organization": org["id"]})
                api("POST", f"/api/v2/inventories/{inv['id']}/hosts/", {"name": f"host-of-{name}.example.com"})
            else:
                inv = inv[0]
            api("POST", f"/api/v2/users/{u['id']}/roles/", {"id": inv["summary_fields"]["object_roles"]["admin_role"]["id"]})
        print(f"{name} ({role}): id {u['id']}")


if __name__ == "__main__":
    main()
