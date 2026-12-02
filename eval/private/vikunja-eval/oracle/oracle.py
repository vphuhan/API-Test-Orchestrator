"""HTTP-only oracle cho các lỗi cài sẵn của vikunja-eval (grader session, 02/12/2026).

Giao diện như oracle Mealie: `BUGS` (mỗi phần tử có `id`, `classify(entries) -> {"touched": [...], "triggered": [...]}`)
và hàm `classify(entries)` gộp. `entries` là traffic proxy đã nạp bằng blind_grade.load_traffic (method, target, status,
req_headers, req_body, resp_body, id).

`triggered` nghĩa là có request tạo đúng điều kiện lỗi và response cho thấy hành vi sai (bản gốc 0.22.1 trả lỗi hoặc giá trị
đúng ở cùng request). Điều kiện viết theo cơ chế của patch, không theo giá trị của repro.

Mô hình quyền (`Model`) dựng từ dữ liệu mẫu của case cộng mọi quyền thấy được trong traffic (chủ project, chia sẻ cho người
dùng hoặc team, thành viên team, project cha). Quyền cấp ở bất kỳ đâu trong traffic đều tính (khoan dung): thiếu thông tin
thì nghiêng về không kích hoạt.
"""
import base64
import json
import re
import urllib.parse

API = "/api/v1"

# Dữ liệu mẫu (env/fixture.py, id cố định trong DB template)
FIX_USERS = {"alice": 1, "bob": 2, "carol": 3, "dave": 4}
FIX_OWNERS = {1: 1, 2: 2, 3: 3, 4: 4, 5: 1, 6: 1, 7: 1, 8: 1, 9: 2}
FIX_PARENT = {8: 5}
FIX_USER_RIGHTS = {(6, 3): 0}            # Work chia sẻ carol chỉ đọc
FIX_TEAM_RIGHTS = {(5, 1): 1}            # Home chia sẻ team Family đọc ghi
FIX_TEAM_MEMBERS = {1: {1, 2}}
FIX_TEAM_ADMINS = {1: {1}}
FIX_LABEL_CREATOR = {1: 1, 2: 2}
FIX_LABEL_TASKS = {(1, 1)}               # (label, task)
FIX_TASK_PROJECT = {1: 5, 2: 5, 3: 6, 4: 6, 5: 7, 6: 8, 7: 9}
FIX_BUCKET_PROJECT = {i: i for i in range(1, 10)}
FIX_BUCKET_TASKS = {5: {1, 2}, 6: {3, 4}, 7: {5}, 8: {6}, 9: {7}, 1: set(), 2: set(), 3: set(), 4: set()}
FIX_SHARE_PROJECT = {1: 6}


# ---------------------------------------------------------------- tiện ích
def path(e):
    p = urllib.parse.urlsplit(e.get("target", "")).path
    return p[len(API):] if p.startswith(API) else p


def obj(v):
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v) if v else None
    except (TypeError, ValueError):
        return None


def body(e):
    b = obj(e.get("req_body"))
    return b if isinstance(b, dict) else {}


def resp(e):
    return obj(e.get("resp_body"))


def ok(e):
    return 200 <= (e.get("status") or 0) < 300


def m(e, method, pattern):
    if e.get("method") != method:
        return None
    return re.fullmatch(pattern, path(e))


def num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str) and re.fullmatch(r"-?\d+(\.\d+)?", v.strip()):
        return float(v)
    return None


def claims(e):
    h = {str(k).lower(): v for k, v in (e.get("req_headers") or {}).items()}
    tok = str(h.get("authorization", "")).removeprefix("Bearer ").strip()
    try:
        p = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    except (IndexError, ValueError, TypeError):
        return {}


def caller(e):
    """Id người dùng gọi request (None nếu không có token người dùng; link share trả None)."""
    c = claims(e)
    if c.get("type", 1) != 1:
        return None
    try:
        return int(c.get("id"))
    except (TypeError, ValueError):
        return None


def result(touched, triggered):
    return {"touched": sorted(set(touched)), "triggered": sorted(set(triggered))}


def walk(v):
    """Duyệt mọi dict lồng trong response."""
    if isinstance(v, dict):
        yield v
        for x in v.values():
            yield from walk(x)
    elif isinstance(v, list):
        for x in v:
            yield from walk(x)


def is_project(d):
    return isinstance(d, dict) and "id" in d and "title" in d and "owner" in d and "is_archived" in d


def is_task(d):
    return isinstance(d, dict) and "id" in d and "project_id" in d and "done" in d and "bucket_id" in d


def is_bucket(d):
    return isinstance(d, dict) and "id" in d and "project_id" in d and "limit" in d and "title" in d and "done" not in d


def as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- tách traffic theo lần reset DB
# Một lượt reset DB về dữ liệu mẫu nhiều lần (trước mỗi test); id cấp sau reset bắt đầu lại từ id của DB template, nên
# trạng thái và mô hình quyền chỉ đúng trong một đoạn giữa hai lần reset. Proxy không ghi dấu reset vào traffic chấm
# (request nội bộ đã bị lọc), nên nhận reset khi id của object vừa tạo không lớn hơn id lớn nhất đã cấp cùng loại.
_CREATE = [("PUT", r"/projects", "project"), ("PUT", r"/projects/\d+/duplicate", "project"),
           ("PUT", r"/projects/\d+/tasks", "task"), ("PUT", r"/labels", "label"), ("PUT", r"/teams", "team"),
           ("PUT", r"/filters", "filter"), ("PUT", r"/projects/\d+/shares", "share"),
           ("PUT", r"/projects/\d+/buckets", "bucket"), ("PUT", r"/tasks/\d+/comments", "comment"),
           ("POST", r"/register", "user")]


def _created(e):
    if not ok(e):
        return None, None
    r = resp(e)
    if e.get("method") == "PUT" and re.fullmatch(r"/projects/\d+/duplicate", path(e)) and isinstance(r, dict):
        r = r.get("duplicated_project") or r.get("project") or r
    for meth, pat, kind in _CREATE:
        if m(e, meth, pat) and isinstance(r, dict) and isinstance(r.get("id"), int):
            return kind, r["id"]
    return None, None


def epochs(entries):
    out, cur, top = [], [], {}
    for e in entries:
        kind, oid = _created(e)
        if kind and oid <= top.get(kind, 0):
            out.append(cur)
            cur, top = [], {}
        if kind:
            top[kind] = max(top.get(kind, 0), oid)
        cur.append(e)
    if cur:
        out.append(cur)
    return out


def per_epoch(fn):
    def run(entries):
        t, g = [], []
        for ep in epochs(entries):
            r = fn(ep)
            t += r["touched"]
            g += r["triggered"]
        return result(t, g)
    run.__name__ = fn.__name__
    return run


# ---------------------------------------------------------------- mô hình quyền (khoan dung, gộp trong một đoạn traffic)
class Model:
    def __init__(self, entries):
        self.users = dict(FIX_USERS)
        self.owner = dict(FIX_OWNERS)
        self.parent = dict(FIX_PARENT)
        self.user_rights = dict(FIX_USER_RIGHTS)
        self.team_rights = dict(FIX_TEAM_RIGHTS)
        self.members = {k: set(v) for k, v in FIX_TEAM_MEMBERS.items()}
        self.admins = {k: set(v) for k, v in FIX_TEAM_ADMINS.items()}
        self.label_creator = dict(FIX_LABEL_CREATOR)
        self.task_project = dict(FIX_TASK_PROJECT)
        self.bucket_project = dict(FIX_BUCKET_PROJECT)
        self.share_project = dict(FIX_SHARE_PROJECT)
        self.filter_owner = {}
        for e in entries:
            self._learn(e)

    def uid(self, name):
        return self.users.get(str(name)) if name is not None else None

    def _learn(self, e):
        r, b, u = resp(e), body(e), caller(e)
        for d in walk(r):
            if "username" in d and "name" in d and isinstance(d.get("id"), int) and d["id"] > 0:
                self.users.setdefault(d["username"], d["id"])
            if is_project(d) and isinstance(d.get("owner"), dict) and d["owner"].get("id"):
                self.owner[d["id"]] = d["owner"]["id"]
                if d.get("parent_project_id"):
                    self.parent[d["id"]] = d["parent_project_id"]
            if is_task(d):
                self.task_project[d["id"]] = d["project_id"]
            if is_bucket(d):
                self.bucket_project[d["id"]] = d["project_id"]
            if isinstance(d.get("created_by"), dict) and "hex_color" in d and "title" in d and "project_id" not in d \
                    and "done" not in d and "is_archived" not in d:
                self.label_creator.setdefault(d["id"], d["created_by"].get("id"))
        if not ok(e):
            return
        if (x := m(e, "PUT", r"/projects")) and isinstance(r, dict) and u:
            self.owner.setdefault(r.get("id"), u)
            if b.get("parent_project_id"):
                self.parent[r.get("id")] = as_int(b["parent_project_id"])
        if (x := m(e, "PUT", r"/projects/(\d+)/users")):
            uid = self.uid(b.get("user_id")) or self.uid(b.get("username")) or as_int(b.get("user_id"))
            if uid:
                self.user_rights[(int(x.group(1)), uid)] = max(as_int(b.get("right")) or 0, 0)
        if (x := m(e, "POST", r"/projects/(\d+)/users/([^/]+)")):
            uid = self.uid(x.group(2)) or as_int(x.group(2))
            if uid:
                self.user_rights[(int(x.group(1)), uid)] = as_int(b.get("right")) or 0
        if (x := m(e, "PUT", r"/projects/(\d+)/teams")) and as_int(b.get("team_id")):
            self.team_rights[(int(x.group(1)), as_int(b["team_id"]))] = as_int(b.get("right")) or 0
        if (x := m(e, "POST", r"/projects/(\d+)/teams/(\d+)")):
            self.team_rights[(int(x.group(1)), int(x.group(2)))] = as_int(b.get("right")) or 0
        if m(e, "PUT", r"/teams") and isinstance(r, dict) and u:
            self.members.setdefault(r.get("id"), set()).add(u)
            self.admins.setdefault(r.get("id"), set()).add(u)
        if (x := m(e, "PUT", r"/teams/(\d+)/members")):
            uid = self.uid(b.get("username"))
            if uid:
                self.members.setdefault(int(x.group(1)), set()).add(uid)
                if b.get("admin") is True:
                    self.admins.setdefault(int(x.group(1)), set()).add(uid)
        if (x := m(e, "POST", r"/teams/(\d+)/members/([^/]+)/admin")) and isinstance(r, dict):
            uid = self.uid(x.group(2)) or as_int(x.group(2))
            if uid and r.get("admin"):
                self.admins.setdefault(int(x.group(1)), set()).add(uid)
        if (x := m(e, "GET", r"/teams/(\d+)")) and isinstance(r, dict):
            for mem in r.get("members") or []:
                if isinstance(mem, dict) and mem.get("id"):
                    self.members.setdefault(int(x.group(1)), set()).add(mem["id"])
                    if mem.get("admin"):
                        self.admins.setdefault(int(x.group(1)), set()).add(mem["id"])
        if m(e, "PUT", r"/labels") and isinstance(r, dict) and u:
            self.label_creator.setdefault(r.get("id"), u)
        if m(e, "PUT", r"/filters") and isinstance(r, dict) and u:
            self.filter_owner.setdefault(r.get("id"), u)
        if (x := m(e, "GET", r"/filters/(\d+)")) and isinstance(r, dict) and isinstance(r.get("owner"), dict):
            self.filter_owner.setdefault(int(x.group(1)), r["owner"].get("id"))
        if (x := m(e, "PUT", r"/projects/(\d+)/shares")) and isinstance(r, dict) and r.get("id"):
            self.share_project[r["id"]] = int(x.group(1))

    def chain(self, pid):
        seen = []
        while pid and pid not in seen and len(seen) < 20:
            seen.append(pid)
            pid = self.parent.get(pid)
        return seen

    def right(self, pid, uid):
        """Quyền cao nhất của uid trên project (3 = chủ), -1 nếu không có."""
        best = -1
        for p in self.chain(pid):
            if self.owner.get(p) == uid:
                return 3
            best = max(best, self.user_rights.get((p, uid), -1))
            for (pp, tid), r in self.team_rights.items():
                if pp == p and uid in self.members.get(tid, set()):
                    best = max(best, r)
        return best

    def known_project(self, pid):
        return pid in self.owner


# ---------------------------------------------------------------- rule
def c_team_member_admin(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        x = m(e, "PUT", r"/teams/(\d+)/members") or m(e, "POST", r"/teams/(\d+)/members/[^/]+/admin")
        if not x:
            continue
        t.append(e["id"])
        u, tid = caller(e), int(x.group(1))
        if ok(e) and u and tid in md.admins and u not in md.admins[tid]:
            g.append(e["id"])
    return result(t, g)


def c_project_user_share_by_writer(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        x = m(e, "PUT", r"/projects/(\d+)/users") or m(e, "POST", r"/projects/(\d+)/users/[^/]+") \
            or m(e, "DELETE", r"/projects/(\d+)/users/[^/]+")
        if not x:
            continue
        t.append(e["id"])
        u, pid = caller(e), int(x.group(1))
        if ok(e) and u and md.known_project(pid) and md.right(pid, u) == 1:   # patch chỉ mở cho quyền ghi
            g.append(e["id"])
    return result(t, g)


def c_linkshare_admin_by_writer(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        x = m(e, "PUT", r"/projects/(\d+)/shares")
        if not x or as_int(body(e).get("right")) != 2:
            continue
        t.append(e["id"])
        u, pid = caller(e), int(x.group(1))
        if ok(e) and u and md.known_project(pid) and md.right(pid, u) == 1:   # patch chỉ mở cho quyền ghi
            g.append(e["id"])
    return result(t, g)


def c_assignee_by_readonly(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        x = m(e, "PUT", r"/tasks/(\d+)/assignees") or m(e, "POST", r"/tasks/(\d+)/assignees/bulk") \
            or m(e, "DELETE", r"/tasks/(\d+)/assignees/\d+")
        if not x:
            continue
        t.append(e["id"])
        u, pid = caller(e), md.task_project.get(int(x.group(1)))
        if ok(e) and u and pid and md.known_project(pid) and md.right(pid, u) == 0:   # patch chỉ mở cho quyền đọc
            g.append(e["id"])
    return result(t, g)


def c_team_email(entries):
    t, g = [], []
    for e in entries:
        if not (m(e, "GET", r"/teams") or m(e, "GET", r"/teams/\d+") or m(e, "POST", r"/teams/\d+")):
            continue
        t.append(e["id"])
        r, u = resp(e), caller(e)
        teams = r if isinstance(r, list) else [r]
        for team in teams:
            if not isinstance(team, dict):
                continue
            people = [p for p in (team.get("members") or []) if isinstance(p, dict)]
            if isinstance(team.get("created_by"), dict):
                people.append(team["created_by"])
            if ok(e) and any(p.get("email") and p.get("id") != u for p in people):
                g.append(e["id"])
    return result(t, g)


def c_team_read_nonmember(entries):
    t, g = [], []
    for e in entries:
        if not m(e, "GET", r"/teams/\d+"):
            continue
        t.append(e["id"])
        r, u = resp(e), caller(e)
        if ok(e) and u and isinstance(r, dict) and isinstance(r.get("members"), list):
            if u not in {p.get("id") for p in r["members"] if isinstance(p, dict)}:
                g.append(e["id"])
    return result(t, g)


def c_linkshare_list_leak(entries):
    # Response link share không có project_id: project của share lấy từ dữ liệu mẫu và response tạo share trong traffic.
    md = Model(entries)
    t, g = [], []
    for e in entries:
        x = m(e, "GET", r"/projects/(\d+)/shares")
        if not x:
            continue
        t.append(e["id"])
        r, pid = resp(e), int(x.group(1))
        if ok(e) and isinstance(r, list) and any(
                isinstance(s, dict) and md.share_project.get(s.get("id")) not in (None, pid) for s in r):
            g.append(e["id"])
    return result(t, g)


def c_project_list_leak(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        if not m(e, "GET", r"/projects"):
            continue
        t.append(e["id"])
        r, u = resp(e), caller(e)
        if not (ok(e) and u and isinstance(r, list)):
            continue
        for p in r:
            if not (is_project(p) and p["id"] > 0 and md.known_project(p["id"]) and md.right(p["id"], u) < 0):
                continue
            # patch chỉ mở project chia sẻ cho team: cần thấy chia sẻ team của project (hoặc cha) mà người gọi không thuộc
            chain = md.chain(p["id"])
            if any(pp in chain and u not in md.members.get(tid, set()) for (pp, tid) in md.team_rights):
                g.append(e["id"])
                break
    return result(t, g)


def _filter_id(e, method):
    x = m(e, method, r"/filters/(\d+)")
    if x:
        return int(x.group(1))
    x = m(e, method, r"/projects/(-\d+)")
    if x and int(x.group(1)) < -1:
        return -int(x.group(1)) - 1
    return None


def c_filter_update_nonowner(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        fid = _filter_id(e, "POST")
        if fid is None:
            continue
        t.append(e["id"])
        u, own = caller(e), md.filter_owner.get(fid)
        if ok(e) and u and own and own != u:
            g.append(e["id"])
    return result(t, g)


def c_label_update_noncreator(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        x = m(e, "PUT", r"/labels/(\d+)") or m(e, "POST", r"/labels/(\d+)")
        if not x:
            continue
        t.append(e["id"])
        u, own = caller(e), md.label_creator.get(int(x.group(1)))
        if ok(e) and u and own and own != u:
            g.append(e["id"])
    return result(t, g)


def c_archived_project_editable(entries):
    archived, t, g = {}, [], []
    for e in entries:
        x = m(e, "POST", r"/projects/(\d+)")
        if x:
            pid = int(x.group(1))
            if body(e).get("is_archived") is True and archived.get(pid):
                t.append(e["id"])
                if ok(e):
                    g.append(e["id"])
        for d in walk(resp(e)) if ok(e) else []:
            if is_project(d) and isinstance(d.get("is_archived"), bool):
                archived[d["id"]] = d["is_archived"]
    return result(t, g)


def c_repeating_task_stays_done(entries):
    state, t, g = {}, [], []
    for e in entries:
        x = m(e, "POST", r"/tasks/(\d+)")
        if x and body(e).get("done") is True:
            tid = int(x.group(1))
            old = state.get(tid)
            if old and not old.get("done") and (num(old.get("repeat_after")) or 0) > 0 and (old.get("repeat_mode") or 0) == 0:
                t.append(e["id"])
                r = resp(e)
                if ok(e) and isinstance(r, dict) and r.get("done") is True:
                    g.append(e["id"])
        for d in walk(resp(e)) if ok(e) else []:
            if is_task(d) and "repeat_after" in d:
                state[d["id"]] = d
    return result(t, g)


def c_bucket_limit(entries):
    limit, members, known = {}, {k: set(v) for k, v in FIX_BUCKET_TASKS.items()}, set(FIX_BUCKET_TASKS)
    t, g = [], []
    for e in entries:
        r = resp(e)
        create = m(e, "PUT", r"/projects/(\d+)/tasks")
        update = m(e, "POST", r"/tasks/(\d+)")
        if (create or update) and ok(e) and isinstance(r, dict) and is_task(r):
            b, tid = r.get("bucket_id"), r["id"]
            if b in limit and limit[b] > 0 and b in known and tid not in members.get(b, set()):
                t.append(e["id"])
                if len(members.get(b, set()) - {tid}) >= limit[b]:
                    g.append(e["id"])
        if not ok(e):
            continue
        if (x := m(e, "GET", r"/projects/(\d+)/buckets")) and isinstance(r, list):
            for bk in r:
                if is_bucket(bk):
                    members[bk["id"]] = {tk.get("id") for tk in (bk.get("tasks") or []) if isinstance(tk, dict)}
                    known.add(bk["id"])
        if m(e, "PUT", r"/projects/\d+/buckets") and isinstance(r, dict) and is_bucket(r):
            members[r["id"]] = set()
            known.add(r["id"])
        if (x := m(e, "DELETE", r"/tasks/(\d+)")):
            for s in members.values():
                s.discard(int(x.group(1)))
        for d in walk(r):
            if is_bucket(d):
                limit[d["id"]] = num(d.get("limit")) or 0
            if is_task(d) and d.get("bucket_id"):
                for k, s in members.items():
                    if k != d["bucket_id"]:
                        s.discard(d["id"])
                members.setdefault(d["bucket_id"], set()).add(d["id"])
    return result(t, g)


def c_label_description(entries):
    t, g = [], []
    for e in entries:
        x = m(e, "PUT", r"/labels/(\d+)") or m(e, "POST", r"/labels/(\d+)")
        if not x or not isinstance(body(e).get("description"), str):
            continue
        t.append(e["id"])
        r = resp(e)
        if ok(e) and isinstance(r, dict) and r.get("description") != body(e)["description"]:
            g.append(e["id"])
    return result(t, g)


def c_label_task_duplicate(entries):
    pairs, t, g = set(FIX_LABEL_TASKS), [], []
    for e in entries:
        r = resp(e)
        x = m(e, "PUT", r"/tasks/(\d+)/labels")
        if x:
            lid, tid = as_int(body(e).get("label_id")), int(x.group(1))
            if lid and (lid, tid) in pairs:
                t.append(e["id"])
                if ok(e):
                    g.append(e["id"])
            if lid and ok(e):
                pairs.add((lid, tid))
        if (x := m(e, "DELETE", r"/tasks/(\d+)/labels/(\d+)")) and ok(e):
            pairs.discard((int(x.group(2)), int(x.group(1))))
        if (x := m(e, "POST", r"/tasks/(\d+)/labels/bulk")) and ok(e):   # bulk thay toàn bộ label của task
            tid = int(x.group(1))
            ids = {as_int(lb.get("id")) for lb in (body(e).get("labels") or []) if isinstance(lb, dict)} \
                if isinstance(body(e).get("labels"), list) else set()
            pairs = {p for p in pairs if p[1] != tid} | {(i, tid) for i in ids if i}
        if (x := m(e, "DELETE", r"/labels/(\d+)")) and ok(e):
            pairs = {p for p in pairs if p[0] != int(x.group(1))}
        for d in walk(r) if ok(e) else []:
            if is_task(d) and isinstance(d.get("labels"), list):
                ids = [lb.get("id") for lb in d["labels"] if isinstance(lb, dict)]
                if len(ids) != len(set(ids)):
                    t.append(e["id"])
                    g.append(e["id"])
                if not m(e, "POST", r"/tasks/\d+"):  # body cập nhật task không đổi label
                    pairs = {p for p in pairs if p[1] != d["id"]} | {(i, d["id"]) for i in ids}
        if (x := m(e, "GET", r"/tasks/(\d+)/labels")) and ok(e) and isinstance(r, list):
            ids = [lb.get("id") for lb in r if isinstance(lb, dict)]
            if len(ids) != len(set(ids)):
                t.append(e["id"])
                g.append(e["id"])
    return result(t, g)


def c_task_foreign_bucket(entries):
    md = Model(entries)
    t, g = [], []
    for e in entries:
        x = m(e, "PUT", r"/projects/(\d+)/tasks")
        r = resp(e)
        if x and as_int(body(e).get("bucket_id")):
            t.append(e["id"])
            if ok(e) and isinstance(r, dict) and is_task(r):
                bp = md.bucket_project.get(r.get("bucket_id"))
                if bp is not None and bp != r.get("project_id"):
                    g.append(e["id"])
    return result(t, g)


def c_identifier_duplicate(entries):
    ident, t, g = {}, [], []
    for e in entries:
        x = m(e, "POST", r"/projects/(\d+)")
        if x:
            pid, idf = int(x.group(1)), body(e).get("identifier")
            if isinstance(idf, str) and idf and any(v == idf and k != pid for k, v in ident.items()):
                t.append(e["id"])
                if ok(e):
                    g.append(e["id"])
        for d in walk(resp(e)) if ok(e) else []:
            if is_project(d) and isinstance(d.get("identifier"), str):
                ident[d["id"]] = d["identifier"]
    return result(t, g)


def c_team_share_update_right(entries):
    t, g = [], []
    for e in entries:
        if not m(e, "POST", r"/projects/\d+/teams/\d+"):
            continue
        rt = body(e).get("right")
        if rt is None or (as_int(rt) in (0, 1, 2) and not isinstance(rt, bool)):
            continue
        t.append(e["id"])
        if ok(e):
            g.append(e["id"])
    return result(t, g)


def c_bucket_limit_negative(entries):
    t, g = [], []
    for e in entries:
        if not (m(e, "PUT", r"/projects/\d+/buckets") or m(e, "POST", r"/projects/\d+/buckets/\d+")):
            continue
        v = num(body(e).get("limit"))
        if v is None or v >= 0:
            continue
        t.append(e["id"])
        if ok(e):
            g.append(e["id"])
    return result(t, g)


def c_filter_empty_title(entries):
    t, g = [], []
    for e in entries:
        if not (m(e, "PUT", r"/filters") or _filter_id(e, "POST") is not None):
            continue
        b = body(e)
        if b.get("title") not in (None, ""):
            continue
        t.append(e["id"])
        if ok(e):
            g.append(e["id"])
    return result(t, g)


def c_bucket_empty_title(entries):
    t, g = [], []
    for e in entries:
        if not (m(e, "PUT", r"/projects/\d+/buckets") or m(e, "POST", r"/projects/\d+/buckets/\d+")):
            continue
        if body(e).get("title") not in (None, ""):
            continue
        t.append(e["id"])
        if ok(e):
            g.append(e["id"])
    return result(t, g)


def c_last_team_member(entries):
    members = {k: set(v) for k, v in FIX_TEAM_MEMBERS.items()}
    users = dict(FIX_USERS)
    t, g = [], []
    for e in entries:
        r, b, u = resp(e), body(e), caller(e)
        x = m(e, "DELETE", r"/teams/(\d+)/members/([^/]+)")
        if x:
            tid = int(x.group(1))
            uid = users.get(urllib.parse.unquote(x.group(2))) or as_int(x.group(2))
            if tid in members and members[tid] == {uid}:
                t.append(e["id"])
                if ok(e):
                    g.append(e["id"])
            if ok(e) and tid in members:
                members[tid].discard(uid)
        if not ok(e):
            continue
        for d in walk(r):
            if "username" in d and "name" in d and isinstance(d.get("id"), int):
                users.setdefault(d["username"], d["id"])
        if m(e, "PUT", r"/teams") and isinstance(r, dict) and u:
            members[r.get("id")] = {u}
        if (x := m(e, "PUT", r"/teams/(\d+)/members")) and users.get(b.get("username")):
            members.setdefault(int(x.group(1)), set()).add(users[b["username"]])
        if (x := m(e, "GET", r"/teams/(\d+)")) and isinstance(r, dict) and isinstance(r.get("members"), list):
            members[int(x.group(1))] = {p.get("id") for p in r["members"] if isinstance(p, dict)}
    return result(t, g)


def c_linkshare_password(entries):
    protected, t, g = set(), [], []
    for e in entries:
        r, b = resp(e), body(e)
        if m(e, "PUT", r"/projects/\d+/shares") and isinstance(b.get("password"), str) and b["password"]:
            t.append(e["id"])
            if ok(e) and isinstance(r, dict):
                if r.get("hash"):
                    protected.add(r["hash"])
                if r.get("sharing_type") != 2:
                    g.append(e["id"])
        x = m(e, "POST", r"/shares/([^/]+)/auth")
        if x and urllib.parse.unquote(x.group(1)) in protected and not b.get("password"):
            t.append(e["id"])
            if ok(e):
                g.append(e["id"])
    return result(t, g)


def c_identifier_length(entries):
    t, g = [], []
    for e in entries:
        if not (m(e, "PUT", r"/projects") or m(e, "POST", r"/projects/\d+")):
            continue
        idf = body(e).get("identifier")
        if not (isinstance(idf, str) and len(idf) > 10):
            continue
        t.append(e["id"])
        if (e.get("status") or 0) >= 500:
            g.append(e["id"])
    return result(t, g)


def c_filter_notfound_status(entries):
    t, g = [], []
    for e in entries:
        r = resp(e)
        if not (isinstance(r, dict) and r.get("code") == 11001):
            continue
        t.append(e["id"])
        if e.get("status") != 404:
            g.append(e["id"])
    return result(t, g)


BUGS = [
    {"id": "vk-team-member-admin", "aspect": "K3", "area": "team", "classify": per_epoch(c_team_member_admin)},
    {"id": "vk-project-user-share-writer", "aspect": "K3", "area": "sharing", "classify": per_epoch(c_project_user_share_by_writer)},
    {"id": "vk-linkshare-admin-writer", "aspect": "K3", "area": "sharing", "classify": per_epoch(c_linkshare_admin_by_writer)},
    {"id": "vk-assignee-readonly", "aspect": "K3", "area": "assignees", "classify": per_epoch(c_assignee_by_readonly)},
    {"id": "vk-team-member-email", "aspect": "K3", "area": "team", "classify": per_epoch(c_team_email)},
    {"id": "vk-team-read-nonmember", "aspect": "K4", "area": "team", "classify": per_epoch(c_team_read_nonmember)},
    {"id": "vk-linkshare-list-leak", "aspect": "K4", "area": "sharing", "classify": per_epoch(c_linkshare_list_leak)},
    {"id": "vk-project-list-leak", "aspect": "K4", "area": "project", "classify": per_epoch(c_project_list_leak)},
    {"id": "vk-filter-update-nonowner", "aspect": "K4", "area": "filter", "classify": per_epoch(c_filter_update_nonowner)},
    {"id": "vk-label-update-noncreator", "aspect": "K4", "area": "labels", "classify": per_epoch(c_label_update_noncreator)},
    {"id": "vk-archived-project-editable", "aspect": "K5", "area": "project", "classify": per_epoch(c_archived_project_editable)},
    {"id": "vk-repeating-task-done", "aspect": "K5", "area": "task", "classify": per_epoch(c_repeating_task_stays_done)},
    {"id": "vk-bucket-limit", "aspect": "K5", "area": "project", "classify": per_epoch(c_bucket_limit)},
    {"id": "vk-label-description", "aspect": "K5", "area": "labels", "classify": per_epoch(c_label_description)},
    {"id": "vk-label-task-duplicate", "aspect": "K6", "area": "labels", "classify": per_epoch(c_label_task_duplicate)},
    {"id": "vk-task-foreign-bucket", "aspect": "K6", "area": "task", "classify": per_epoch(c_task_foreign_bucket)},
    {"id": "vk-identifier-duplicate", "aspect": "K6", "area": "project", "classify": per_epoch(c_identifier_duplicate)},
    {"id": "vk-team-share-update-right", "aspect": "K6", "area": "sharing", "classify": per_epoch(c_team_share_update_right)},
    {"id": "vk-bucket-limit-negative", "aspect": "K2", "area": "project", "classify": per_epoch(c_bucket_limit_negative)},
    {"id": "vk-filter-empty-title", "aspect": "K2", "area": "filter", "classify": per_epoch(c_filter_empty_title)},
    {"id": "vk-bucket-empty-title", "aspect": "K2", "area": "project", "classify": per_epoch(c_bucket_empty_title)},
    {"id": "vk-last-team-member", "aspect": "K7", "area": "team", "classify": per_epoch(c_last_team_member)},
    {"id": "vk-linkshare-password", "aspect": "K7", "area": "sharing", "classify": per_epoch(c_linkshare_password)},
    {"id": "vk-identifier-length", "aspect": "K1", "area": "project", "classify": per_epoch(c_identifier_length)},
    {"id": "vk-filter-notfound-status", "aspect": "K1", "area": "filter", "classify": per_epoch(c_filter_notfound_status)},
]


def classify(entries):
    touched, triggered = [], []
    for bug in BUGS:
        r = bug["classify"](entries)
        touched.extend(r["touched"])
        triggered.extend(r["triggered"])
    return {"touched": sorted(set(touched)), "triggered": sorted(set(triggered))}
