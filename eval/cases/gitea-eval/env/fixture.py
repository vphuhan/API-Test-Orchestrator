# Dữ liệu mẫu cho gitea-eval, chạy trong container bench-agent trên mạng svc (BASE trỏ tới sut). Không dùng chi tiết
# lỗi nào: chỉ dựng tình huống tổ chức, team và repo thông thường. Tài khoản admin site do init.sh tạo bằng CLI.
# In ra stdout (JSON): id người dùng, id dữ liệu mẫu, và câu SQL đặt token dài hạn về giá trị cố định của case.
import base64, hashlib, json, os, urllib.request as u

BASE = os.environ.get("BASE", "http://sut:3000/api/v1")
PW = {n: f"{n}-bench-pw-1" for n in ("admin", "alice", "bob", "carol", "dave")}
SALT = "benchsalt0"


def fixed_token(name):
    return hashlib.sha1(f"gitea-eval-bench-token-{name}".encode()).hexdigest()


def call(m, p, b=None, user="admin", ok=(200, 201, 204)):
    auth = base64.b64encode(f"{user}:{PW[user]}".encode()).decode()
    r = u.Request(BASE + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                  headers={"Content-Type": "application/json", "Authorization": "Basic " + auth})
    try:
        with u.urlopen(r, timeout=60) as x:
            raw = x.read()
            return json.loads(raw) if raw else None
    except u.HTTPError as e:
        raise SystemExit(f"{m} {p} -> {e.code} {e.read()[:300]!r}")


uid, sql = {}, []
for n in ("alice", "bob", "carol", "dave"):
    call("POST", "/admin/users", {"username": n, "email": f"{n}@bench.test", "password": PW[n],
                                   "must_change_password": False, "full_name": n.capitalize()})
for n in PW:
    uid[n] = call("GET", "/user", user=n)["id"]
    t = call("POST", f"/users/{n}/tokens", {"name": "bench", "scopes": ["all"]}, user=n)
    tok = fixed_token(n)
    h = hashlib.pbkdf2_hmac("sha256", tok.encode(), SALT.encode(), 10000, 50).hex()
    sql.append(f"UPDATE access_token SET token_hash='{h}', token_salt='{SALT}', token_last_eight='{tok[-8:]}' "
               f"WHERE id={t['id']};")

ids = {}
# Org acme (public): alice là chủ; team developers (ghi) và readers (chỉ đọc) trên api, web; internal chỉ Owners.
call("POST", "/orgs", {"username": "acme", "full_name": "Acme Corp", "visibility": "public"}, user="alice")
for name, priv in (("api", True), ("web", False), ("internal", True)):
    r = call("POST", "/orgs/acme/repos", {"name": name, "private": priv, "auto_init": True, "default_branch": "main",
                                          "readme": "Default", "description": f"acme {name}"}, user="alice")
    ids[f"acme/{name}"] = r["id"]
units = ["repo.code", "repo.issues", "repo.pulls", "repo.releases", "repo.wiki", "repo.projects"]
for team, perm, member in (("developers", "write", "carol"), ("readers", "read", "bob")):
    t = call("POST", "/orgs/acme/teams", {"name": team, "permission": perm, "units": units,
                                          "units_map": {k: perm for k in units}, "includes_all_repositories": False,
                                          "can_create_org_repo": False, "description": f"{team} of acme"}, user="alice")
    ids[f"team:{team}"] = t["id"]
    call("PUT", f"/teams/{t['id']}/members/{member}", user="alice")
    for repo in ("api", "web"):
        call("PUT", f"/teams/{t['id']}/repos/acme/{repo}", user="alice")
# Org labs (private): carol là chủ, repo riêng secret.
call("POST", "/orgs", {"username": "labs", "full_name": "Labs", "visibility": "private"}, user="carol")
ids["labs/secret"] = call("POST", "/orgs/labs/repos", {"name": "secret", "private": True, "auto_init": True,
                                                       "default_branch": "main", "readme": "Default"}, user="carol")["id"]
# Repo cá nhân: alice/notes (riêng, bob cộng tác chỉ đọc), dave/playground (công khai).
ids["alice/notes"] = call("POST", "/user/repos", {"name": "notes", "private": True, "auto_init": True,
                                                  "default_branch": "main", "readme": "Default"}, user="alice")["id"]
call("PUT", "/repos/alice/notes/collaborators/bob", {"permission": "read"}, user="alice")
ids["dave/playground"] = call("POST", "/user/repos", {"name": "playground", "private": False, "auto_init": True,
                                                      "default_branch": "main", "readme": "Default"}, user="dave")["id"]

# Nhãn, milestone, issue, bình luận trên acme/api.
ids["label:org:priority-high"] = call("POST", "/orgs/acme/labels", {"name": "priority/high", "color": "#e11d21",
                                                                    "description": "Cần xử lý sớm"}, user="alice")["id"]
for name, color in (("bug", "#ee0701"), ("feature", "#84b6eb")):
    ids[f"label:api:{name}"] = call("POST", "/repos/acme/api/labels", {"name": name, "color": color}, user="alice")["id"]
ids["milestone:v1.0"] = call("POST", "/repos/acme/api/milestones", {"title": "v1.0", "description": "Bản đầu"},
                             user="alice")["id"]
m09 = call("POST", "/repos/acme/api/milestones", {"title": "v0.9"}, user="alice")["id"]
call("PATCH", f"/repos/acme/api/milestones/{m09}", {"state": "closed"}, user="alice")
ids["milestone:v0.9"] = m09
i1 = call("POST", "/repos/acme/api/issues", {"title": "Login fails with SSO", "body": "Đăng nhập SSO trả lỗi.",
                                              "labels": [ids["label:api:bug"]], "milestone": ids["milestone:v1.0"],
                                              "assignees": ["carol"]}, user="alice")
call("POST", "/repos/acme/api/issues", {"title": "Add CSV export", "body": "Xuất dữ liệu ra CSV.",
                                        "labels": [ids["label:api:feature"]]}, user="carol")
call("POST", "/repos/acme/api/issues/1/comments", {"body": "Đã tái hiện được."}, user="carol")
ids["issue:api#1"] = i1["id"]
# acme/web: issue của bob, release, nhánh bảo vệ, nhánh feature và pull request của carol.
call("POST", "/repos/acme/web/issues", {"title": "Typo on homepage", "body": "Sai chính tả ở trang chủ."}, user="bob")
ids["release:v1.0.0"] = call("POST", "/repos/acme/web/releases", {"tag_name": "v1.0.0", "target_commitish": "main",
                                                                   "name": "v1.0.0", "body": "Bản phát hành đầu"},
                             user="alice")["id"]
ids["release:v1.1.0-draft"] = call("POST", "/repos/acme/web/releases", {"tag_name": "v1.1.0", "target_commitish": "main",
                                                                         "name": "v1.1.0", "body": "Bản nháp",
                                                                         "draft": True}, user="alice")["id"]
call("POST", "/repos/acme/web/branch_protections", {"rule_name": "main", "enable_push": False,
                                                    "required_approvals": 1}, user="alice")
call("POST", "/repos/acme/web/branches", {"new_branch_name": "feature-x", "old_branch_name": "main"}, user="carol")
call("POST", "/repos/acme/web/contents/docs/feature.md",
     {"content": base64.b64encode(b"# Feature X\n").decode(), "branch": "feature-x", "message": "Add feature doc"},
     user="carol")
ids["pull:web"] = call("POST", "/repos/acme/web/pulls", {"head": "feature-x", "base": "main",
                                                           "title": "Add feature X doc"}, user="carol")["number"]
call("POST", "/repos/acme/api/hooks", {"type": "gitea", "active": False, "events": ["issues"],
                                       "config": {"url": "http://hooks.bench.invalid/acme-api", "content_type": "json"}},
     user="alice")
# alice/notes: một issue riêng.
call("POST", "/repos/alice/notes/issues", {"title": "Ý tưởng riêng", "body": "Chỉ người có quyền mới thấy."}, user="alice")
print(json.dumps({"user_ids": uid, "ids": ids, "sql": sql}))
