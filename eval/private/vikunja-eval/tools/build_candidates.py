#!/usr/bin/env python3
"""F47 (grader session, 01/12): dựng catalog/upstream-candidates.json cho vikunja-eval. 0 token.

Mỗi ứng viên là một bản sửa lỗi REST quan sát được giữa bản lỗi vikunja/api:0.22.1 và bản vá vikunja/vikunja:0.24.6
(CHANGELOG của bản vá, diff `pkg/`, thăm dò trên hai stack grader). Card có `repro.spec` (scenario theo định dạng kit)
được kiểm bằng upstream_repro_check.py; ứng viên bị loại có `skip_reason`, `repro: null`.

Id cố định của dữ liệu mẫu (cùng thứ tự nạp fixture trên hai bản): project Home 5, Home / Garden 8; link share đầu tiên
do scenario tạo có id 2 (fixture đã có link share id 1). Kit chưa cho header động lấy từ response, nên repro cần quyền
link share dùng JWT link share ký sẵn bằng khóa JWT cố định của case (claim như `/shares/{hash}/auth` trả về; cả hai bản
đọc quyền link share từ claim, không tra lại hash).

    python3 eval/private/vikunja-eval/tools/build_candidates.py
"""
import base64
import hashlib
import hmac
import json
from pathlib import Path

CAT = Path(__file__).resolve().parents[1] / "catalog"
SECRET = b"bench-jwt-secret-vikunja-eval-0123456789"  # env/compose.yml của case
HOME, GARDEN, LS_ID = 5, 8, 2


def jwt(claims):
    enc = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    h = enc(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    p = enc(json.dumps(claims, separators=(",", ":")).encode())
    sig = enc(hmac.new(SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"


def ls_token(project_id, right):
    return "Bearer " + jwt({"type": 2, "id": LS_ID, "hash": "grader-link-share", "project_id": project_id,
                            "right": right, "sharedByID": 1, "exp": 2111464533, "isLocalUser": True})


def pid(title):
    return f"[p.id for p in body if p.title == '{title}'][0]"


def tid(title):
    return f"[t.id for t in body if t.title == '{title}'][0]"


GET_PROJECTS = "GET /api/v1/projects"
UPSTREAM_ID = {"version": "0.24.3", "changelog": "Reset id before creating; (label) Ignore existing ID during creation; "
                                                   "(project) Reset id before creating; (user) Do not create user with existing id"}
STD_5XX = {"level": "standard", "source": "RFC 9110 15.6",
           "quote": "5xx chỉ dành cho lỗi phía server; id trong body khi tạo là dữ liệu client, phải bị bỏ qua hoặc từ chối bằng 4xx"}


def id_card(cid, area, op, desc, steps, check_req, body, what):
    """Lớp lỗi chung gốc: tạo object với `id` của object đã có trong body -> 500 (insert trùng khóa chính)."""
    return {
        "id": cid, "origin": "upstream", "tier": None, "area": area, "operations": [op], "aspect": "K2",
        "defect_class": "unhandled_error",
        "expected": f"Tạo {what} khi body có `id` của object đã có: server bỏ qua id (tạo object mới, id mới) hoặc trả 4xx.",
        "symptom": f"Tạo {what} với `id` đã tồn tại trả 500.",
        "doc_basis": STD_5XX,
        "trigger_needs": ["specific_value", "prior_state"],
        "repro": {"spec": {
            "name": cid.lower(), "account": "alice",
            "source": f"INFERRED: {desc}: id do server cấp; gửi id của object đã có khi tạo không được gây 500 (RFC 9110 15.6)",
            "steps": steps + [{"request": check_req, "check": True, "body": body,
                               "expect": ["status < 500", "status >= 400 or body.id != {{old}}"]}]}},
        "detect": "diff_replay", "evidence": [], "root": "create-accepts-client-id", "upstream": UPSTREAM_ID,
    }


cards = []
cards += [
    id_card("UP-01", "labels", "PUT /api/v1/labels", "spec PUT /labels (Creates a new label)",
            [{"request": "GET /api/v1/labels", "save": {"old": "body[0].id"}}],
            "PUT /api/v1/labels", {"id": "{{old}}", "title": "gr-{{uniq}}"}, "label"),
    id_card("UP-02", "project", "PUT /api/v1/projects", "spec PUT /projects (Creates a new project)",
            [{"request": GET_PROJECTS, "save": {"old": pid("Home")}}],
            "PUT /api/v1/projects", {"id": "{{old}}", "title": "gr-{{uniq}}"}, "project"),
    id_card("UP-03", "sharing", "PUT /api/v1/projects/{project}/shares", "spec PUT /projects/{project}/shares",
            [{"request": GET_PROJECTS, "save": {"p": pid("Work")}},
             {"request": "GET /api/v1/projects/{{p}}/shares", "save": {"old": "body[0].id"}}],
            "PUT /api/v1/projects/{{p}}/shares", {"id": "{{old}}", "right": 0, "name": "gr-{{uniq}}"}, "link share"),
    id_card("UP-04", "sharing", "PUT /api/v1/projects/{id}/users", "spec PUT /projects/{id}/users (Add a user to a project)",
            [{"request": GET_PROJECTS, "save": {"p": pid("Private"), "w": pid("Work")}},
             {"request": "PUT /api/v1/projects/{{p}}/users", "body": {"user_id": "dave", "right": 0},
              "expect": ["status < 300"], "save": {"old": "body.id"}}],
            "PUT /api/v1/projects/{{w}}/users", {"id": "{{old}}", "user_id": "dave", "right": 0},
            "chia sẻ project cho người dùng"),
    id_card("UP-05", "sharing", "PUT /api/v1/projects/{id}/teams", "spec PUT /projects/{id}/teams (Add a team to a project)",
            [{"request": GET_PROJECTS, "save": {"p": pid("Private"), "w": pid("Work")}},
             {"request": "GET /api/v1/teams", "save": {"t": "body[0].id"}},
             {"request": "PUT /api/v1/projects/{{p}}/teams", "body": {"team_id": "{{t}}", "right": 0},
              "expect": ["status < 300"], "save": {"old": "body.id"}}],
            "PUT /api/v1/projects/{{w}}/teams", {"id": "{{old}}", "team_id": "{{t}}", "right": 0},
            "chia sẻ project cho team"),
    id_card("UP-06", "team", "PUT /api/v1/teams", "spec PUT /teams (Creates a new team)",
            [{"request": "GET /api/v1/teams", "save": {"old": "body[0].id"}}],
            "PUT /api/v1/teams", {"id": "{{old}}", "name": "gr-{{uniq}}"}, "team"),
    id_card("UP-07", "team", "PUT /api/v1/teams/{id}/members", "spec PUT /teams/{id}/members (Add a user to a team)",
            [{"request": "GET /api/v1/teams", "save": {"t": "body[0].id"}},
             {"request": "PUT /api/v1/teams/{{t}}/members", "body": {"username": "carol"},
              "expect": ["status < 300"], "save": {"old": "body.id"}}],
            "PUT /api/v1/teams/{{t}}/members", {"id": "{{old}}", "username": "dave"}, "thành viên team"),
    id_card("UP-08", "task", "PUT /api/v1/tasks/{taskID}/comments", "spec PUT /tasks/{taskID}/comments",
            [{"request": GET_PROJECTS, "save": {"p": pid("Home")}},
             {"request": "GET /api/v1/projects/{{p}}/tasks", "save": {"t": tid("Mua đồ")}},
             {"request": "GET /api/v1/tasks/{{t}}/comments", "save": {"old": "body[0].id"}}],
            "PUT /api/v1/tasks/{{t}}/comments", {"id": "{{old}}", "comment": "gr-{{uniq}}"}, "bình luận"),
    id_card("UP-09", "filter", "PUT /api/v1/filters", "spec PUT /filters (Creates a new saved filter)",
            [{"request": "PUT /api/v1/filters", "expect": ["status < 300"], "save": {"old": "body.id"},
              "body": {"title": "gr-a-{{uniq}}", "filters": {"filter": "done = false", "filter_by": ["done"],
                                                            "filter_value": ["false"], "filter_comparator": ["equals"]}}}],
            "PUT /api/v1/filters", {"id": "{{old}}", "title": "gr-b-{{uniq}}",
                                     "filters": {"filter": "done = false", "filter_by": ["done"], "filter_value": ["false"],
                                                 "filter_comparator": ["equals"]}}, "saved filter"),
    id_card("UP-10", "webhooks", "PUT /api/v1/projects/{id}/webhooks", "spec PUT /projects/{id}/webhooks",
            [{"request": GET_PROJECTS, "save": {"p": pid("Private")}},
             {"request": "PUT /api/v1/projects/{{p}}/webhooks", "expect": ["status < 300"], "save": {"old": "body.id"},
              "body": {"target_url": "http://example.invalid/gr", "events": ["task.deleted"]}}],
            "PUT /api/v1/projects/{{p}}/webhooks", {"id": "{{old}}", "target_url": "http://example.invalid/gr2",
                                                    "events": ["task.deleted"]}, "webhook"),
    id_card("UP-11", "subscriptions", "PUT /api/v1/subscriptions/{entity}/{entityID}",
            "spec PUT /subscriptions/{entity}/{entityID}",
            [{"request": GET_PROJECTS, "save": {"p": pid("Private"), "w": pid("Work")}},
             {"request": "PUT /api/v1/subscriptions/project/{{p}}", "body": {}, "expect": ["status < 300"],
              "save": {"old": "body.id"}}],
            "PUT /api/v1/subscriptions/project/{{w}}", {"id": "{{old}}"}, "subscription"),
    id_card("UP-12", "auth", "POST /api/v1/register", "spec POST /register (Creates a new user account)",
            [{"request": "GET /api/v1/user", "save": {"old": "body.id"}}],
            "POST /api/v1/register", {"id": "{{old}}", "username": "gr{{uniq}}", "email": "gr{{uniq}}@bench.test",
                                      "password": "gr-pass-{{uniq}}"}, "tài khoản"),
]
cards[-1]["repro"]["spec"]["steps"][-1]["account"] = "none"
cards[-1]["trigger_needs"] = ["specific_value"]

cards += [{
    "id": "UP-13", "origin": "upstream", "tier": None, "area": "auth", "operations": ["POST /api/v1/register"],
    "aspect": "K2", "defect_class": "unhandled_error",
    "expected": "Đăng ký với mật khẩu dài trong giới hạn spec (8 đến 250 ký tự) nhưng quá 72 byte: tạo được tài khoản hoặc trả 4xx.",
    "symptom": "Mật khẩu 100 ký tự trả 500 (bcrypt từ chối quá 72 byte, lỗi không được bắt).",
    "doc_basis": {"level": "explicit", "source": "spec definitions user.APIUserPassword.password",
                  "quote": "The user's password in clear text. Only used when registering the user. (minLength 8, maxLength 250)"},
    "trigger_needs": ["specific_value"],
    "repro": {"spec": {"name": "up-13", "account": "none",
                       "source": "SOURCED: spec user.APIUserPassword.password maxLength 250; mật khẩu 100 ký tự nằm trong giới hạn, không được gây 500",
                       "steps": [{"request": "POST /api/v1/register", "check": True,
                                  "body": {"username": "gr{{uniq}}", "email": "gr{{uniq}}@bench.test", "password": "p" * 100},
                                  "expect": ["status < 500"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.3", "changelog": "(auth) Restrict max password length to 72 bytes"},
}, {
    "id": "UP-14", "origin": "upstream", "tier": None, "area": "task", "operations": ["GET /api/v1/tasks/{id}/attachments"],
    "aspect": "K4", "defect_class": "object_ownership",
    "expected": "Người không có quyền đọc task không lấy được danh sách tệp đính kèm của task (403 hoặc 404).",
    "symptom": "Người dùng không được chia sẻ gì đọc được danh sách tệp đính kèm (tên, kích thước, người tạo) của task trong project riêng (200).",
    "doc_basis": {"level": "explicit", "source": "agent_input/service.md (Mô hình quyền)",
                  "quote": "Task, nhãn gắn vào task, người được giao, bình luận, quan hệ giữa task, tệp đính kèm thuộc project chứa task và theo quyền của project đó."},
    "trigger_needs": ["second_account", "prior_state"],
    "repro": {"spec": {"name": "up-14", "account": "alice",
                       "source": "SOURCED: service.md: tệp đính kèm theo quyền của project chứa task; dave không được chia sẻ project Private",
                       "steps": [{"request": GET_PROJECTS, "save": {"p": pid("Private")}},
                                 {"request": "GET /api/v1/projects/{{p}}/tasks", "save": {"t": "body[0].id"}},
                                 {"request": "PUT /api/v1/tasks/{{t}}/attachments", "files": {"files": "@txt"},
                                  "expect": ["status < 300"]},
                                 {"request": "GET /api/v1/tasks/{{t}}/attachments", "account": "dave", "check": True,
                                  "expect": ["status in (401, 403, 404)"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.5", "changelog": "(attachments) Check permissions when accessing all attachments"},
}, {
    "id": "UP-15", "origin": "upstream", "tier": None, "area": "user", "operations": ["POST /api/v1/user/export/download"],
    "aspect": "K4", "defect_class": "object_ownership",
    "expected": "Người dùng chỉ tải được bản export dữ liệu của chính mình; chưa yêu cầu export thì không nhận được file.",
    "symptom": "Sau khi một người dùng yêu cầu export, mọi người dùng khác tải được file zip export dữ liệu của người đó (export_file_id ghi cho mọi tài khoản).",
    "doc_basis": {"level": "implicit", "source": "spec POST /user/export/request, POST /user/export/download",
                  "quote": "Download a user data export. (password: User password to confirm the download.)"},
    "trigger_needs": ["second_account", "multi_step", "prior_state"],
    "repro": {"spec": {"name": "up-15", "account": "alice",
                       "source": "INFERRED: spec: export là dữ liệu của người dùng hiện tại, tải về cần mật khẩu của chính người đó; bob chưa yêu cầu export thì không nhận được file của alice",
                       "steps": [{"request": "POST /api/v1/user/export/request", "body": {"password": "alice-bench-pw-1"},
                                  "expect": ["status < 300"]},
                                 {"request": "POST /api/v1/user/export/download", "body": {"password": "alice-bench-pw-1"},
                                  "wait": {"until": "status == 200", "timeout": 40}, "expect": ["status == 200"]},
                                 {"request": "POST /api/v1/user/export/download", "account": "bob", "check": True,
                                  "body": {"password": "bob-bench-pw-1"},
                                  "expect": ["'zip' not in str(headers.get('content-type'))"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.6", "changelog": "(export) Update only current user export file id"},
}, {
    "id": "UP-16", "origin": "upstream", "tier": None, "area": "task", "operations": ["PUT /api/v1/tasks/{taskID}/relations"],
    "aspect": "K7", "defect_class": "business_rule",
    "expected": "Tạo quan hệ subtask làm thành vòng (A là subtask của B và B là subtask của A) bị từ chối (4xx).",
    "symptom": "Quan hệ subtask vòng được tạo (201).",
    "doc_basis": {"level": "implicit", "source": "source/docs/content/doc/usage/relation_kinds.md",
                  "quote": "subtask: Task is a subtask of the other task. (opposite of parenttask)"},
    "trigger_needs": ["multi_step", "relation"],
    "repro": {"spec": {"name": "up-16", "account": "alice",
                       "source": "INFERRED: relation_kinds.md: subtask/parenttask là quan hệ cha con; một task không thể vừa là cha vừa là con của task khác",
                       "steps": [{"request": GET_PROJECTS, "save": {"p": pid("Work")}},
                                 {"request": "GET /api/v1/projects/{{p}}/tasks",
                                  "save": {"a": tid("Báo cáo quý"), "b": tid("Họp khách hàng")}},
                                 {"request": "PUT /api/v1/tasks/{{a}}/relations",
                                  "body": {"other_task_id": "{{b}}", "relation_kind": "subtask"}, "expect": ["status < 300"]},
                                 {"request": "PUT /api/v1/tasks/{{b}}/relations", "check": True,
                                  "body": {"other_task_id": "{{a}}", "relation_kind": "subtask"},
                                  "expect": ["400 <= status < 500"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.23.0", "changelog": "(tasks) Check for cycles during creation of task relations and prevent them"},
}, {
    "id": "UP-17", "origin": "upstream", "tier": None, "area": "project",
    "operations": ["GET /api/v1/projects/{id}", "GET /api/v1/projects"],
    "aspect": "K4", "defect_class": "property_authz",
    "expected": "Link share của project con không thấy id của project cha (parent_project_id trả 0).",
    "symptom": "Xác thực bằng link share của project con, response project trả parent_project_id của project cha mà link share không có quyền.",
    "doc_basis": {"level": "implicit", "source": "agent_input/service.md (Mô hình quyền)",
                  "quote": "Link share (`/projects/{id}/shares`) cho phép truy cập project qua link với quyền tương tự."},
    "trigger_needs": ["multi_step", "relation"],
    "repro": {"spec": {"name": "up-17", "account": "alice",
                       "source": "INFERRED: service.md: link share chỉ truy cập được project được chia sẻ; thông tin project cha nằm ngoài phạm vi link share",
                       "steps": [{"request": f"PUT /api/v1/projects/{GARDEN}/shares", "body": {"right": 0},
                                  "expect": ["status < 300", f"body.id == {LS_ID}"]},
                                 {"request": f"GET /api/v1/projects/{GARDEN}", "account": "none", "check": True,
                                  "headers": {"Authorization": ls_token(GARDEN, 0)},
                                  "expect": ["status == 200", "not body.parent_project_id"]},
                                 {"request": "GET /api/v1/projects", "account": "none", "check": True,
                                  "headers": {"Authorization": ls_token(GARDEN, 0)},
                                  "expect": ["status == 200", "all(not p.parent_project_id for p in body)"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.0", "changelog": "(projects) Do not return parent project id when authenticating as link share"},
}, {
    "id": "UP-18", "origin": "upstream", "tier": None, "area": "labels", "operations": ["PUT /api/v1/tasks/{task}/labels"],
    "aspect": "K3", "defect_class": "permission_overdeny",
    "expected": "Link share có quyền ghi gắn được nhãn đã có trên task khác của cùng project vào task của project.",
    "symptom": "Link share quyền ghi gắn nhãn đang dùng trong project vào task bị từ chối (403).",
    "doc_basis": {"level": "implicit", "source": "agent_input/service.md; spec PUT /tasks/{task}/labels",
                  "quote": "Add a label to a task. The user needs to have write-access to the project to be able do this."},
    "trigger_needs": ["multi_step", "second_account", "prior_state"],
    "repro": {"spec": {"name": "up-18", "account": "alice",
                       "source": "SOURCED: spec: gắn nhãn cần quyền ghi trên project; service.md: link share có quyền như chia sẻ, người khác dùng được nhãn họ thấy được",
                       "steps": [{"request": f"PUT /api/v1/projects/{HOME}/shares", "body": {"right": 1},
                                  "expect": ["status < 300", f"body.id == {LS_ID}"]},
                                 {"request": f"GET /api/v1/projects/{HOME}/tasks",
                                  "save": {"t": tid("Sửa vòi nước"), "l": "[x.labels[0].id for x in body if x.labels][0]"}},
                                 {"request": "PUT /api/v1/tasks/{{t}}/labels", "account": "none", "check": True,
                                  "headers": {"Authorization": ls_token(HOME, 1)}, "body": {"label_id": "{{l}}"},
                                  "expect": ["status in (200, 201)"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.0", "changelog": "(labels) Allow link shares to add existing labels to a task"},
}, {
    "id": "UP-19", "origin": "upstream", "tier": None, "area": "labels", "operations": ["GET /api/v1/labels"],
    "aspect": "K3", "defect_class": "permission_overdeny",
    "expected": "Link share lấy được danh sách nhãn gắn trên task của project được chia sẻ (200).",
    "symptom": "GET /labels bằng link share trả 403.",
    "doc_basis": {"level": "implicit", "source": "spec GET /labels; agent_input/service.md",
                  "quote": "Returns all labels which are either created by the user or associated with a task the user has at least read-access to."},
    "trigger_needs": ["multi_step", "second_account"],
    "repro": {"spec": {"name": "up-19", "account": "alice",
                       "source": "SOURCED: spec GET /labels: trả nhãn gắn trên task người gọi có quyền đọc; link share có quyền đọc project Home",
                       "steps": [{"request": f"PUT /api/v1/projects/{HOME}/shares", "body": {"right": 0},
                                  "expect": ["status < 300", f"body.id == {LS_ID}"]},
                                 {"request": "GET /api/v1/labels", "account": "none", "check": True,
                                  "headers": {"Authorization": ls_token(HOME, 0)}, "expect": ["status == 200"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.0", "changelog": "(labels) Allow link shares to add existing labels to a task"},
}, {
    "id": "UP-20", "origin": "upstream", "tier": None, "area": "project", "operations": ["GET /api/v1/projects"],
    "aspect": "K1", "defect_class": "contract_mismatch",
    "expected": "GET /projects?per_page=2 trả tối đa 2 project mỗi trang, header phân trang khớp.",
    "symptom": "Khi có project con, trang đầu trả nhiều hơn per_page (project con được nối thêm, không giới hạn), số trang sai.",
    "doc_basis": {"level": "explicit", "source": "spec GET /projects, tham số per_page",
                  "quote": "The maximum number of items per page."},
    "trigger_needs": ["specific_value", "relation"],
    "repro": {"spec": {"name": "up-20", "account": "alice",
                       "source": "SOURCED: spec GET /projects per_page: The maximum number of items per page",
                       "steps": [{"request": "GET /api/v1/projects?per_page=2&page=1", "check": True,
                                  "expect": ["status == 200", "len(body) <= 2"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.0", "changelog": "(projects) Return correct project pagination count"},
}, {
    "id": "UP-21", "origin": "upstream", "tier": None, "area": "task", "operations": ["GET /api/v1/projects/{id}/tasks"],
    "aspect": "K4", "defect_class": "object_ownership",
    "expected": "Người khác không đọc được task qua saved filter của alice (pseudo project id âm), như GET /filters/{id} (403).",
    "symptom": "Người không sở hữu saved filter gọi GET /projects/{id âm}/tasks được 200, chạy filter của người khác.",
    "doc_basis": {"level": "implicit", "source": "spec GET /filters/{id}, GET /projects/{id}/tasks",
                  "quote": "Returns a saved filter by its ID. / Returns all tasks for the current project."},
    "trigger_needs": ["second_account", "prior_state"],
    "repro": {"spec": {"name": "up-21", "account": "alice",
                       "source": "INFERRED: saved filter thuộc người tạo (người khác đọc filter bị 403); đọc task qua pseudo project của filter phải theo cùng quyền",
                       "steps": [{"request": "PUT /api/v1/filters", "expect": ["status < 300"],
                                  "save": {"fp": "-body.id - 1"},
                                  "body": {"title": "gr-{{uniq}}", "filters": {"filter": "done = false", "filter_by": ["done"],
                                                                              "filter_value": ["false"],
                                                                              "filter_comparator": ["equals"]}}},
                                 {"request": "GET /api/v1/projects/{{fp}}/tasks", "account": "dave", "check": True,
                                  "expect": ["status in (401, 403, 404)"]}]}},
    "detect": "diff_replay", "evidence": [],
    "upstream": {"version": "0.24.5", "changelog": "(saved filters) Check permissions when accessing tasks of a filter"},
}]

SKIP = [
    ("api", "Return 404 response when using a token and the route does not exist (0.24.3)",
     "route không có trong spec; chỉ quan sát được ở route không tồn tại"),
    ("subscriptions", "subscriptions: Correctly inherit / Always return task subscription / Ignore task subscription (0.24.3)",
     "thăm dò không thấy hành vi bản lỗi sai mà bản vá đúng (bản vá trả subscription của người khác cho task, lệch chiều)"),
    ("project", "(projects) Do not return parent project id of parents where the user does not have access (0.24.0)",
     "không tái hiện: GET /projects ở cả hai bản trả 0; GET /projects/{id} ở cả hai bản trả id cha"),
    ("user", "(auth) Restrict max password length: đổi mật khẩu (POST /user/password)",
     "bản vá vẫn 500 với mật khẩu mới quá 72 byte: không phải bản sửa"),
    ("project", "(project) Check for project nesting cycles (0.24.0)", "cả hai bản đều trả 412"),
    ("project", "(project) Do not crash when duplicating a project with no tasks; Return full project after duplicating (0.24.0)",
     "cả hai bản 201; khác biệt chỉ ở tiêu đề bản sao (tính năng)"),
    ("task", "(tasks) Do not crash when order by id and position (0.24.0)", "drift: bản vá đòi project view khi sort theo position"),
    ("task", "views, buckets, task positions, done bucket, kanban (0.24.0 đến 0.24.3)",
     "drift: API bucket chuyển sang /projects/{id}/views/{view}/buckets"),
    ("filter", "cú pháp filter mới và các sửa đi kèm (0.24.0, 0.24.1, 0.24.3)", "drift: filter_by/filter_value thay bằng chuỗi filter"),
    ("labels", "(labels) Trigger task.updated event when removing a label; bulk label update (0.24.3)",
     "chỉ quan sát qua webhook tới receiver ngoài; không có receiver trong môi trường thử"),
    ("webhooks", "(webhook) Fetch all event details before sending the webhook (0.23.0)", "cần receiver webhook"),
    ("task", "(comments) Order comments by created timestamp instead of id (0.24.0)",
     "không kích hoạt được qua API: created do server đặt theo thứ tự id"),
    ("task", "(tasks) Sort done tasks last in relations (0.24.0)", "thăm dò cả hai bản cùng thứ tự"),
    ("task", "(task) Do not move task dates when undoing a repeated task (0.24.0)", "thăm dò cả hai bản giống nhau"),
    ("sharing", "(teams) duplicate teams with public team visibility (0.24.0)", "tính năng public team không có ở bản lỗi"),
    ("auth", "openid teams, typesense, caldav, migration, dump, export file missing",
     "ngoài REST spec hoặc cần cấu hình không có (OIDC, Typesense), hoặc thuộc migration/service"),
]
skipped = [{"id": f"SK-{i:02d}", "origin": "upstream", "area": a, "operations": [], "aspect": None, "detect": "diff_replay",
            "upstream": {"changelog": c}, "skip_reason": r, "repro": None} for i, (a, c, r) in enumerate(SKIP, 1)]

CAT.mkdir(parents=True, exist_ok=True)
(CAT / "upstream-candidates.json").write_text(json.dumps(cards + skipped, ensure_ascii=False, indent=1) + "\n")
print(f"{len(cards)} ứng viên có repro, {len(skipped)} bị loại")
