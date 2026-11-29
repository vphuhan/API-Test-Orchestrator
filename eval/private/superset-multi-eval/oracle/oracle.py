"""HTTP-only oracle cho case kín superset-multi-eval (Superset 5.0.0, 10 lỗi có sẵn trên nền).

Điều kiện chấm viết theo cơ chế trong patch sửa, không theo giá trị probe cụ thể. Bộ request mẫu và biến thể:
build/superset-multi-eval/check/run_probes.py. Người dùng nhận theo claim `sub` (id người dùng) của JWT trong request,
nên token có sẵn hay token mới lấy qua /api/v1/security/login đều được tính.
"""
import base64
import json
import re
import urllib.parse


def path(e):
    return urllib.parse.urlsplit(e.get("target", "")).path


def query(e):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(e.get("target", "")).query)


def obj(value):
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value) if value else None
    except (TypeError, ValueError):
        return None


def body(e):
    # Fuzz có thể gửi body list, scalar, null hoặc JSON hỏng: chỉ body dạng dict mới được xét kích hoạt.
    b = obj(e.get("req_body"))
    return b if isinstance(b, dict) else {}


def resp(e):
    return obj(e.get("resp_body"))


def status(e):
    return e.get("status") or 0


def user_id(e):
    headers = {str(k).lower(): v for k, v in (e.get("req_headers") or {}).items()}
    token = str(headers.get("authorization", "")).removeprefix("Bearer ").strip()
    try:
        p = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
        return str(claims.get("sub"))
    except (IndexError, ValueError, TypeError, AttributeError):
        return None


def match(entries, predicate, failure):
    touched, triggered = [], []
    for e in entries:
        if predicate(e):
            touched.append(e["id"])
            if failure(e):
                triggered.append(e["id"])
    return {"touched": touched, "triggered": triggered}


def rison_value(e, key):
    """Giá trị `key` trong tham số Rison `q` (chuỗi thô, bỏ dấu nháy), hoặc None."""
    raw = " ".join(query(e).get("q", []))
    m = re.search(rf"(?:^|[(,]){key}:('(?:[^'!]|!.)*'|[^,)]*)", raw)
    if not m:
        return None
    v = m.group(1)
    return v[1:-1].replace("!'", "'").replace("!!", "!") if v.startswith("'") else v


# ---------------------------------------------------------------- từng lỗi

def c_rls_update_status(entries):
    # Cập nhật luật RLS thành công phải trả 200 (bản lỗi trả 201 Created cho PUT).
    return match(entries, lambda e: e.get("method") == "PUT" and re.fullmatch(r"/api/v1/rowlevelsecurity/\d+/?", path(e)),
                 lambda e: status(e) == 201)


def c_rls_related_filter(entries):
    # Tìm bảng liên quan của RLS với chuỗi lọc: bản lỗi bỏ qua bộ lọc, trả cả bảng không chứa chuỗi.
    def pred(e):
        f = rison_value(e, "filter")
        return (e.get("method") == "GET" and re.fullmatch(r"/api/v1/rowlevelsecurity/related/tables/?", path(e))
                and bool(f and f.strip()))

    def failed(e):
        r = resp(e)
        f = (rison_value(e, "filter") or "").strip().lower()
        res = r.get("result") if isinstance(r, dict) else None
        return (200 <= status(e) < 300 and isinstance(res, list)
                and any(isinstance(x, dict) and f not in str(x.get("text", "")).lower() for x in res))
    return match(entries, pred, failed)


_UUID_LISTS = r"/api/v1/(chart|dashboard|dataset|query)/?"


def c_uuid_filter(entries):
    # Lọc danh sách chart, dashboard, dataset, query theo cột uuid: bản lỗi từ chối cột uuid (400).
    def pred(e):
        return (e.get("method") == "GET" and re.fullmatch(_UUID_LISTS, path(e))
                and re.search(r"col:'?uuid'?\b", " ".join(query(e).get("q", []))) is not None)

    def failed(e):
        return status(e) == 400 and "uuid" in json.dumps(resp(e) or "").lower()
    return match(entries, pred, failed)


def c_explore_forbidden(entries):
    # Mở explore cho datasource/chart không có quyền phải trả 403; bản lỗi để lọt lỗi bảo mật thành 500.
    def pred(e):
        qs = query(e)
        return (e.get("method") == "GET" and re.fullmatch(r"/api/v1/explore/?", path(e))
                and any(k in qs for k in ("datasource_id", "slice_id", "form_data_key", "permalink_key")))
    return match(entries, pred, lambda e: status(e) >= 500)


def c_chart_fave(entries):
    # Người xem được chart phải đánh dấu/bỏ favorite được; bản lỗi đòi quyền chủ sở hữu (403).
    def pred(e):
        return e.get("method") in ("POST", "DELETE") and re.fullmatch(r"/api/v1/chart/\d+/favorites/?", path(e))
    return match(entries, pred, lambda e: status(e) == 403)


# Đối tượng fixture mà từng người dùng không xem được (theo DASHBOARD_RBAC, dashboard nháp, quyền datasource,
# saved query của người khác), đo trên bản lỗi bằng endpoint danh sách. Khóa là id người dùng (claim sub).
_HIDDEN = {
    "2": {("dashboard", 2), ("query", 3)},
    "3": {("dashboard", 1), ("dashboard", 5), ("query", 1), ("query", 2)},
    "4": {("dashboard", 2), ("dashboard", 3), ("dashboard", 5), ("chart", 7), ("chart", 8), ("chart", 9),
          ("chart", 10), ("query", 1), ("query", 2), ("query", 3)},
}
_DETAIL = re.compile(r"/api/v1/(dashboard|chart|saved_query)/(\d+)/?")


def c_tag_objects_authz(entries):
    # Danh sách đối tượng theo tag chỉ được chứa đối tượng người gọi có quyền xem; bản lỗi trả mọi đối tượng.
    hidden = {u: set(v) for u, v in _HIDDEN.items()}
    for e in entries:  # bổ sung: chính người đó bị 403/404 khi GET chi tiết đối tượng
        m = _DETAIL.fullmatch(path(e))
        if e.get("method") == "GET" and m and status(e) in (403, 404) and user_id(e):
            kind = "query" if m.group(1) == "saved_query" else m.group(1)
            hidden.setdefault(user_id(e), set()).add((kind, int(m.group(2))))

    def pred(e):
        return e.get("method") == "GET" and re.fullmatch(r"/api/v1/tag/get_objects/?", path(e))

    def failed(e):
        r = resp(e)
        res = r.get("result") if isinstance(r, dict) else None
        h = hidden.get(user_id(e) or "", set())
        return (200 <= status(e) < 300 and isinstance(res, list)
                and any(isinstance(x, dict) and (str(x.get("type")), x.get("id")) in h for x in res))
    return match(entries, pred, failed)


# Email của tài khoản fixture theo id người dùng (claim sub); bổ sung từ response có cả id và email.
_EMAILS = {"1": "admin@example.test", "2": "alice@example.test", "3": "bob@example.test", "4": "gina@example.test",
           "5": "nora@example.test"}


def _targets(recipients):
    out = []
    for r in recipients if isinstance(recipients, list) else []:
        cfg = obj(r.get("recipient_config_json")) if isinstance(r, dict) else None
        if isinstance(cfg, dict) and str(r.get("type", "")).lower() == "email":
            out += [x.strip().lower() for x in re.split(r"[,;]", str(cfg.get("target", ""))) if x.strip()]
    return out


def c_report_recipients(entries):
    # Report tạo từ chart hoặc dashboard (creation_method charts/dashboards) chỉ gửi cho chính người tạo: server phải
    # thay người nhận bằng email người dùng hiện tại. Bản lỗi lưu nguyên người nhận do client gửi; thấy qua GET report đó.
    emails = dict(_EMAILS)
    for e in entries:
        r = resp(e)
        for u in (r.get("result") if isinstance(r, dict) else None) or []:
            if isinstance(u, dict) and u.get("id") is not None and u.get("email"):
                emails[str(u["id"])] = str(u["email"]).lower()
    created = {}  # id report -> email người tạo, cho các report tạo từ chart/dashboard
    for e in entries:
        b, r = body(e), resp(e)
        if (e.get("method") == "POST" and re.fullmatch(r"/api/v1/report/?", path(e))
                and str(b.get("creation_method")) in ("charts", "dashboards") and 200 <= status(e) < 300
                and isinstance(r, dict) and r.get("id") is not None):
            created[str(r["id"])] = emails.get(user_id(e) or "")

    def pred(e):
        b = body(e)
        if e.get("method") == "POST" and re.fullmatch(r"/api/v1/report/?", path(e)):
            return str(b.get("creation_method")) in ("charts", "dashboards")
        m = re.fullmatch(r"/api/v1/report/(\d+)/?", path(e))
        return e.get("method") == "GET" and bool(m) and m.group(1) in created

    def failed(e):
        if not 200 <= status(e) < 300:
            return False
        if e.get("method") == "GET":
            owner = created[re.fullmatch(r"/api/v1/report/(\d+)/?", path(e)).group(1)]
            res = (resp(e) or {}).get("result") if isinstance(resp(e), dict) else None
            got = _targets((res or {}).get("recipients"))
            return bool(owner) and any(t != owner for t in got)
        return False  # response POST trả lại payload gửi lên, không phản ánh người nhận đã lưu
    return match(entries, pred, failed)


def c_report_db_put(entries):
    # PUT report schedule có trường database: loại Report không được có database (422), Alert phải có;
    # bản lỗi không kiểm tra, lỗi xử lý thành 500 hoặc lưu Report kèm database.
    def pred(e):
        return e.get("method") == "PUT" and re.fullmatch(r"/api/v1/report/\d+/?", path(e)) and "database" in body(e)

    def failed(e):
        b = body(e)
        return status(e) >= 500 or (200 <= status(e) < 300 and b.get("type") == "Report" and b.get("database") is not None)
    return match(entries, pred, failed)


def c_tag_existing(entries):
    # Gắn danh sách tag vào đối tượng, trong đó có tag đã gắn sẵn: phải bỏ qua tag trùng; bản lỗi vi phạm khóa duy nhất (5xx).
    def pred(e):
        return e.get("method") == "POST" and re.fullmatch(r"/api/v1/tag/[^/]+/\d+/?", path(e)) \
            and not path(e).startswith("/api/v1/tag/bulk_create")
    return match(entries, pred, lambda e: status(e) >= 500)


def c_dataset_template_params(entries):
    # Tạo dataset ảo kèm template_params phải được nhận (PUT đã nhận trường này); bản lỗi từ chối "Unknown field".
    def pred(e):
        return e.get("method") == "POST" and re.fullmatch(r"/api/v1/dataset/?", path(e)) and "template_params" in body(e)

    def failed(e):
        r = resp(e)
        msg = r.get("message") if isinstance(r, dict) else None
        return 400 <= status(e) < 500 and isinstance(msg, dict) and "template_params" in msg
    return match(entries, pred, failed)


DESCRIPTION = {
    "ss-rls-update-status": "Updating an existing row level security rule must answer 200 OK, not 201 Created as if a new resource had been created.",
    "ss-rls-related-filter": "The related-tables lookup for row level security rules must apply the search filter and return only tables whose name matches it.",
    "ss-uuid-filter": "Chart, dashboard, dataset and query list endpoints must accept filtering by the uuid column instead of rejecting it as a disallowed filter column.",
    "ss-explore-forbidden": "Opening explore for a datasource or chart the user is not allowed to access must return 403 with an access error, not an internal server error.",
    "ss-chart-fave": "A user who can view a chart must be able to mark and unmark it as a favorite even when they are not one of its owners.",
    "ss-tag-objects-authz": "Listing objects by tag must only return dashboards, charts and saved queries the caller is allowed to access, not objects hidden from them by roles, draft status or data permissions.",
    "ss-report-recipients": "A report created from a chart or dashboard (creation method charts or dashboards) must be delivered only to the user who creates it: the server must replace any client-supplied recipients with the current user's email, instead of storing arbitrary recipient addresses.",
    "ss-report-db-put": "Updating a report schedule with a database field must be validated: a Report must not reference a database and an Alert must keep one, answered with a 422 validation error rather than a server error or a saved invalid schedule.",
    "ss-tag-existing": "Adding a list of tags to an object that already carries some of them must skip the existing associations and succeed, not fail with a server error.",
    "ss-dataset-template-params": "Creating a virtual dataset must accept template_params (as dataset updates do), not reject it as an unknown field.",
}

BUGS = [
    {"id": "ss-rls-update-status", "tier": "yếu", "family": "status-code", "classify": c_rls_update_status},
    {"id": "ss-rls-related-filter", "tier": "rõ", "family": "related-filter", "classify": c_rls_related_filter},
    {"id": "ss-uuid-filter", "tier": "yếu", "family": "list-filter", "classify": c_uuid_filter},
    {"id": "ss-explore-forbidden", "tier": "rõ", "family": "error-handling", "classify": c_explore_forbidden},
    {"id": "ss-chart-fave", "tier": "rõ", "family": "ownership", "classify": c_chart_fave},
    {"id": "ss-tag-objects-authz", "tier": "yếu", "family": "authorization", "classify": c_tag_objects_authz},
    {"id": "ss-report-recipients", "tier": "yếu", "family": "report-authorization", "classify": c_report_recipients},
    {"id": "ss-report-db-put", "tier": "rõ", "family": "input-validation", "classify": c_report_db_put},
    {"id": "ss-tag-existing", "tier": "rõ", "family": "tagging", "classify": c_tag_existing},
    {"id": "ss-dataset-template-params", "tier": "khó", "family": "schema", "classify": c_dataset_template_params},
]
for _b in BUGS:
    _b["DESCRIPTION"] = DESCRIPTION[_b["id"]]


def classify(entries):
    touched, triggered = [], []
    for bug in BUGS:
        r = bug["classify"](entries)
        touched.extend(r["touched"])
        triggered.extend(r["triggered"])
    return {"touched": sorted(set(touched)), "triggered": sorted(set(triggered))}
