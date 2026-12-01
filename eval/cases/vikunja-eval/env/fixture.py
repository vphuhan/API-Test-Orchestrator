# Dữ liệu mẫu cho vikunja-eval, chạy trong container bench-agent trên mạng svc (BASE trỏ tới sut). Không dùng chi tiết
# lỗi nào: chỉ dựng tình huống chia sẻ quyền thông thường. In token dài hạn của từng người dùng ra stdout (JSON).
import json, os, sys, urllib.request as u

BASE = os.environ.get("BASE", "http://sut:3456/api/v1")


def call(m, p, b=None, t=None):
    r = u.Request(BASE + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                  headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + t} if t else {})})
    try:
        with u.urlopen(r, timeout=30) as x:
            return json.loads(x.read() or b"null")
    except u.HTTPError as e:
        raise SystemExit(f"{m} {p} -> {e.code} {e.read()[:300]!r}")


users = {"alice": "alice-bench-pw-1", "bob": "bob-bench-pw-1", "carol": "carol-bench-pw-1", "dave": "dave-bench-pw-1"}
tok, uid = {}, {}
for n, pw in users.items():
    call("POST", "/register", {"username": n, "email": f"{n}@bench.test", "password": pw})
    tok[n] = call("POST", "/login", {"username": n, "password": pw, "long_token": True})["token"]
    uid[n] = call("GET", "/user", t=tok[n])["id"]
A, B, Cc = tok["alice"], tok["bob"], tok["carol"]
# alice: dự án Home (chia sẻ cho nhóm Family quyền đọc ghi), Work (chia sẻ riêng carol quyền chỉ đọc), Private
home = call("PUT", "/projects", {"title": "Home", "description": "Việc nhà"}, A)
work = call("PUT", "/projects", {"title": "Work", "description": "Việc công ty"}, A)
priv = call("PUT", "/projects", {"title": "Private", "description": "Chỉ alice"}, A)
sub = call("PUT", "/projects", {"title": "Home / Garden", "parent_project_id": home["id"]}, A)
team = call("PUT", "/teams", {"name": "Family", "description": "alice và bob"}, A)
call("PUT", f"/teams/{team['id']}/members", {"username": "bob"}, A)
call("PUT", f"/projects/{home['id']}/teams", {"team_id": team["id"], "right": 1}, A)
call("PUT", f"/projects/{work['id']}/users", {"user_id": "carol", "right": 0}, A)
lab = call("PUT", "/labels", {"title": "urgent", "hex_color": "e8445a"}, A)
lab_b = call("PUT", "/labels", {"title": "bob-label", "hex_color": "1973ff"}, B)
tasks = {}
for proj, titles in ((home, ("Mua đồ", "Sửa vòi nước")), (work, ("Báo cáo quý", "Họp khách hàng")),
                     (priv, ("Việc riêng",)), (sub, ("Tưới cây",))):
    for t in titles:
        tasks[t] = call("PUT", f"/projects/{proj['id']}/tasks", {"title": t, "description": f"{t} (fixture)"}, A)
call("PUT", f"/tasks/{tasks['Mua đồ']['id']}/labels", {"label_id": lab["id"]}, A)
call("PUT", f"/tasks/{tasks['Mua đồ']['id']}/assignees", {"user_id": uid["bob"]}, A)
call("PUT", f"/tasks/{tasks['Mua đồ']['id']}/comments", {"comment": "Nhớ mua sữa"}, A)
call("PUT", f"/tasks/{tasks['Mua đồ']['id']}/relations",
     {"other_task_id": tasks["Sửa vòi nước"]["id"], "relation_kind": "related"}, A)
call("PUT", f"/projects/{work['id']}/shares", {"right": 0, "name": "work-readonly-link"}, A)
# bob: dự án riêng
bobp = call("PUT", "/projects", {"title": "Bob Garage"}, B)
call("PUT", f"/projects/{bobp['id']}/tasks", {"title": "Thay dầu"}, B)
print(json.dumps({"tokens": tok, "user_ids": uid}))
