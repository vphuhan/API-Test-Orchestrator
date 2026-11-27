"""Tài khoản bổ sung cho case NetBox (chạy sau mỗi lần reset).

NetBox không có chủ sở hữu object; quyền là ObjectPermission có ràng buộc. Mô phỏng quyền sở hữu theo tenant:
- alice, bob (vai trò `tenant-editor`): mỗi người một tenant riêng (`alice`, `bob`); được xem, tạo, sửa, xóa site,
  prefix, IP address, VLAN **chỉ khi object thuộc tenant của mình** (ràng buộc `tenant__slug`), xem tenant của
  mình. Mỗi tenant có sẵn một site. Hai tài khoản cùng vai trò, khác chủ sở hữu: peers cho kiểm BOLA.
- viewer (vai trò `viewer`): chỉ xem (action `view`) mọi object type của các app dcim, ipam, circuits, tenancy,
  virtualization, extras; không ghi.

Dùng REST API bằng token admin (AUTH_HEADER của case); request đánh dấu nội bộ. Không dùng thông tin riêng của case.
"""
import json
import os
import sys
import urllib.error
import urllib.request

import yaml

BASE = os.environ["BENCH_BASE"].rstrip("/")
CASE = yaml.safe_load(open(os.path.join(os.environ["BENCH_CASE_DIR"], "case.yaml")))
ADMIN = CASE["tool_env"]["AUTH_HEADER"].split(": ", 1)[1]
USERS = [("alice", "Alice#Pass12345", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1", "tenant-editor"),
         ("bob", "Bob#Pass1234567", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb2", "tenant-editor"),
         ("viewer", "Viewer#Pass1234", "cccccccccccccccccccccccccccccccccccccc03", "viewer")]
OWN_TYPES = ["dcim.site", "ipam.prefix", "ipam.ipaddress", "ipam.vlan"]
VIEW_APPS = {"dcim", "ipam", "circuits", "tenancy", "virtualization", "extras"}


def api(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": ADMIN, "Content-Type": "application/json",
                                          "Accept": "application/json", "X-Bench-Internal": "1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
            return json.loads(t) if t else None
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path} -> {e.code} {e.read()[:300]}")


def get_one(path, **q):
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    res = api("GET", f"{path}?{qs}")["results"]
    return res[0] if res else None


def main():
    # NetBox 4.2 để object type ở extras, bản sau chuyển sang core
    try:
        page = api("GET", "/api/extras/object-types/?limit=1000")
    except SystemExit:
        page = api("GET", "/api/core/object-types/?limit=1000")
    types = [f"{t['app_label']}.{t['model']}" for t in page["results"] if t["app_label"] in VIEW_APPS]
    for name, pw, key, role in USERS:
        u = get_one("/api/users/users/", username=name) or api(
            "POST", "/api/users/users/", {"username": name, "password": pw, "first_name": name.capitalize(), "last_name": "Bench"})
        if not get_one("/api/users/tokens/", user_id=u["id"]):
            api("POST", "/api/users/tokens/", {"user": u["id"], "key": key, "write_enabled": True})
        if role == "viewer":
            if not get_one("/api/users/permissions/", name="bench-viewer"):
                api("POST", "/api/users/permissions/", {"name": "bench-viewer", "object_types": types, "actions": ["view"],
                                                        "users": [u["id"]]})
        else:
            t = get_one("/api/tenancy/tenants/", slug=name) or api("POST", "/api/tenancy/tenants/", {"name": f"Tenant {name}", "slug": name})
            pname = f"bench-own-{name}"
            if not get_one("/api/users/permissions/", name=pname):
                api("POST", "/api/users/permissions/", {"name": pname, "object_types": OWN_TYPES,
                                                        "actions": ["view", "add", "change", "delete"],
                                                        "constraints": {"tenant__slug": name}, "users": [u["id"]]})
                api("POST", "/api/users/permissions/", {"name": pname + "-tenant", "object_types": ["tenancy.tenant"],
                                                        "actions": ["view"], "constraints": {"slug": name}, "users": [u["id"]]})
            if not get_one("/api/dcim/sites/", slug=f"site-of-{name}"):
                api("POST", "/api/dcim/sites/", {"name": f"Site of {name}", "slug": f"site-of-{name}", "tenant": t["id"],
                                                 "status": "active"})
        print(f"{name} ({role}): id {u['id']}")
    print(f"viewer: quyền xem trên {len(types)} object type")


if __name__ == "__main__":
    main()
