"""HTTP-only oracle for the sealed Mealie multi-defect case."""
import json
import base64
import re
import urllib.parse


def path(e):
    return urllib.parse.urlsplit(e.get("target", "")).path


def obj(value):
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value) if value else None
    except (TypeError, ValueError):
        return None


def body(e):
    # 22/11: fuzz có thể gửi body list, scalar, null hoặc JSON hỏng; chỉ body dạng dict mới được xét kích hoạt.
    b = obj(e.get("req_body"))
    return b if isinstance(b, dict) else {}


def resp(e):
    return obj(e.get("resp_body"))


def match(entries, predicate, failure):
    touched, triggered = [], []
    for e in entries:
        if predicate(e):
            touched.append(e["id"])
            if failure(e):
                triggered.append(e["id"])
    return {"touched": touched, "triggered": triggered}


# 21/11 (Claude, kiểm chất lượng): điều kiện chấm viết theo cơ chế trong patch, không theo giá trị probe cụ thể.
# Biến thể kiểm ở build/mealie-multi-eval/check/run_variants.py.
from pathlib import Path

# 24/11: thêm cookbook (bộ lọc lưu sẵn của cookbook cũng lọc qua quan hệ).
_FILTER_PARAMS = {"queryFilter", "tags", "categories", "tools", "foods", "households", "cookbook"}


def query(e):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(e.get("target", "")).query)


def c_pagination(entries):
    # Bộ lọc qua bảng quan hệ sinh dòng trùng: total đếm cả dòng trùng. Thấy được khi mọi kết quả nằm trên một trang.
    def pred(e):
        return e.get("method") == "GET" and path(e).startswith("/api/") and bool(_FILTER_PARAMS & set(query(e)))

    def failed(e):
        r = resp(e)
        if not (isinstance(r, dict) and isinstance(r.get("items"), list) and isinstance(r.get("total"), int)):
            return False
        pages = r.get("total_pages", r.get("totalPages"))
        return pages == 1 and r.get("page", 1) == 1 and r["total"] != len(r["items"])
    return match(entries, pred, failed)


def _parsed(e):
    r = resp(e)
    items = r if isinstance(r, list) else [r]
    return [i.get("ingredient") for i in items if isinstance(i, dict) and isinstance(i.get("ingredient"), dict)]


def _inputs(e):
    b = body(e)
    if path(e) == "/api/parser/ingredients":
        return [str(x) for x in (b.get("ingredients") or [])]
    return [str(b.get("ingredient", ""))]


def _is_parse(e):
    return e.get("method") == "POST" and path(e) in ("/api/parser/ingredient", "/api/parser/ingredients")


def c_brute_parser(entries):
    # Unit/food vắng mặt phải là null, không phải object có name rỗng (mọi parser, cả hai endpoint).
    def failed(e):
        return any(isinstance(ing.get(k), dict) and not ing[k].get("name") for ing in _parsed(e) for k in ("unit", "food"))
    return match(entries, _is_parse, failed)


_PURPOSE = re.compile(r"\bfor\s+(?:the\s+|a\s+|an\s+)?([A-Za-z]+)", re.I)


def c_purpose(entries):
    # Parser NLP (mặc định) bỏ mất phần mục đích ("..., for dusting") khỏi note.
    def pred(e):
        return (_is_parse(e) and str(body(e).get("parser", "nlp")).lower() == "nlp"
                and any(_PURPOSE.search(t) for t in _inputs(e)))

    def failed(e):
        words = [m.group(1).lower() for t in _inputs(e) for m in [_PURPOSE.search(t)] if m]
        notes = " ".join(str(ing.get("note") or "") + " " + str((ing.get("food") or {}).get("name") or "")
                         for ing in _parsed(e)).lower()
        return bool(_parsed(e)) and any(w not in notes for w in words)
    return match(entries, pred, failed)


def _admin_ids_from_case():
    try:
        tok = json.loads((Path(__file__).resolve().parents[1] / "env" / "tokens.json").read_text())["admin"]
        p = tok.split(".")[1]
        return {str(json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))).get("id"))}
    except (OSError, KeyError, IndexError, ValueError):
        return set()


def c_admin_delete(entries):
    admin_ids = _admin_ids_from_case()
    for e in entries:
        r = resp(e)
        users = r.get("items", [r]) if isinstance(r, dict) else []
        if e.get("method") == "GET" and path(e).startswith("/api/") and isinstance(users, list):
            admin_ids |= {str(u.get("id")) for u in users if isinstance(u, dict) and u.get("admin") is True and u.get("id")}

    def is_admin(e):
        headers = {str(k).lower(): v for k, v in (e.get("req_headers") or {}).items()}
        token = str(headers.get("authorization", "")).removeprefix("Bearer ").strip()
        try:
            payload = token.split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
            return str(claims.get("id") or claims.get("sub")) in admin_ids
        except (IndexError, ValueError, TypeError):
            return False

    return match(entries, lambda e: e.get("method") == "DELETE" and re.fullmatch(r"/api/recipes/[^/]+", path(e)) and is_admin(e), lambda e: e.get("status") == 403)


def c_cross_shopping(entries):
    # 24/11: nhận cả endpoint bulk POST .../lists/{id}/recipe (cùng hàm lỗi), không chỉ endpoint deprecated .../recipe/{recipe_id}.
    return match(entries, lambda e: e.get("method") == "POST" and re.fullmatch(r"/api/households/shopping/lists/[^/]+/recipe(/[^/]+)?", path(e)), lambda e: e.get("status", 0) >= 500)


_ORGANIZERS = ("tags", "recipeCategory", "recipe_category", "tools")


def c_tag_patch(entries):
    # Cập nhật công thức kèm organizer (tag, category, tool) chưa có id, tức tạo mới: build lỗi trả 5xx.
    def pred(e):
        b = body(e)
        return (e.get("method") in ("PATCH", "PUT") and re.fullmatch(r"/api/recipes/[^/]+", path(e))
                and any(isinstance(o, dict) and not o.get("id") for k in _ORGANIZERS for o in (b.get(k) or [])
                        if isinstance(b.get(k), list)))
    return match(entries, pred, lambda e: e.get("status", 0) >= 500)


def c_reference(entries):
    # Nguyên liệu thiếu reference id (bỏ trường hoặc null): build lỗi trả 5xx, hoặc 422 đúng ở trường này.
    def pred(e):
        b = body(e)
        ings = b.get("recipeIngredient", b.get("recipe_ingredient"))
        return (e.get("method") in ("PATCH", "PUT") and re.fullmatch(r"/api/recipes/[^/]+", path(e)) and isinstance(ings, list)
                and any(isinstance(i, dict) and not i.get("referenceId") and not i.get("reference_id") for i in ings))

    def failed(e):
        if e.get("status", 0) >= 500:
            return True
        if e.get("status") != 422:
            return False
        det = (resp(e) or {}).get("detail") if isinstance(resp(e), dict) else None
        return isinstance(det, list) and any(isinstance(d, dict) and any(x in ("referenceId", "reference_id") for x in d.get("loc", []))
                                             for d in det)
    return match(entries, pred, failed)


def c_empty_slug(entries):
    # Tên không có ký tự chữ/số nào (chỉ dấu câu, ký hiệu, emoji): build lỗi nhận và trả slug rỗng hoặc chỉ là số đếm.
    def pred(e):
        name = body(e).get("name")
        return (e.get("method") == "POST" and path(e) == "/api/recipes" and isinstance(name, str) and name.strip() != ""
                and not any(ch.isalnum() for ch in name))

    def failed(e):
        r = resp(e)
        return 200 <= e.get("status", 0) < 300 and isinstance(r, str) and re.fullmatch(r"\d*", r) is not None
    return match(entries, pred, failed)


_SCRIPT_SCHEMES = ("javascript:", "data:", "vbscript:")


def c_action_scheme(entries):
    def pred(e):
        url = str(body(e).get("url", "")).strip().lower()
        return (e.get("method") in ("POST", "PUT") and re.fullmatch(r"/api/households/recipe-actions(/[^/]+)?", path(e))
                and url.startswith(_SCRIPT_SCHEMES))
    return match(entries, pred, lambda e: 200 <= e.get("status", 0) < 300)


def c_invite_gate(entries):
    return match(entries, lambda e: e.get("method") == "POST" and path(e) == "/api/households/invitations", lambda e: 200 <= e.get("status", 0) < 300)


# ---------------------------------------------------------------- bổ sung 26/11: 22 lỗi mới
# Điều kiện viết theo cơ chế trong patch. Biến thể kiểm ở build/mealie-multi-eval/check/run_probes_v2.py.
from datetime import datetime

_RECIPE = r"/api/recipes/[^/]+"
_ZERO_WIDTH = 1e-6


def ok(e):
    return 200 <= e.get("status", 0) < 300


def is_(e, method, pattern):
    return e.get("method") in method.split("|") and re.fullmatch(pattern, path(e)) is not None


def walk(value):
    """Mọi dict lồng trong một giá trị JSON."""
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from walk(v)


def actor_id(e):
    headers = {str(k).lower(): v for k, v in (e.get("req_headers") or {}).items()}
    token = str(headers.get("authorization", "")).removeprefix("Bearer ").strip()
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return str(claims.get("id") or claims.get("sub"))
    except (IndexError, ValueError, TypeError):
        return None


def users(entries):
    """id người dùng -> {household, admin}, học từ mọi response trả đối tượng người dùng."""
    found = {}
    for e in entries:
        for d in walk(resp(e)):
            if d.get("id") and "username" in d and d.get("householdId"):
                found[str(d["id"])] = {"household": d["householdId"], "admin": bool(d.get("admin"))}
    return found


def c_shopping_scale(entries):
    # Nguyên liệu trùng trong cùng công thức bị cộng không nhân hệ số: số lượng mục nhỏ hơn recipeQuantity * recipeScale.
    def pred(e):
        if not is_(e, "POST", r"/api/households/shopping/lists/[^/]+/recipe(/[^/]+)?"):
            return False
        b = obj(e.get("req_body"))
        rows = b if isinstance(b, list) else [b or {}]
        return any(isinstance(r, dict) and (r.get("recipeIncrementQuantity", r.get("recipeScale", 1)) or 1) != 1 for r in rows)

    def failed(e):
        for item in (resp(e) or {}).get("listItems", []) if isinstance(resp(e), dict) else []:
            refs = item.get("recipeReferences") or []
            if len(refs) == 1:
                want = (refs[0].get("recipeQuantity") or 0) * (refs[0].get("recipeScale") or 0)
                if want > (item.get("quantity") or 0) + _ZERO_WIDTH:
                    return True
        return False
    return match(entries, pred, failed)


def c_duplicate_name(entries):
    seen = {}
    touched, triggered = [], []
    for e in entries:
        name = body(e).get("name")
        if not (is_(e, "POST", r"/api/recipes") and isinstance(name, str)):
            continue
        key = name.strip().lower()
        if seen.get(key, 0) >= 1:
            touched.append(e["id"])
            r = resp(e)
            if e.get("status") == 400 and "already exists" in json.dumps(r):
                triggered.append(e["id"])
        if ok(e):
            seen[key] = seen.get(key, 0) + 1
    return {"touched": touched, "triggered": triggered}


def c_label_missing(entries):
    return match(entries, lambda e: is_(e, "GET", r"/api/groups/labels/[^/]+") and not ok(e) and e.get("status") not in (401, 403),
                 lambda e: e.get("status", 0) >= 500)


def c_bulk_item_scope(entries):
    # Sửa/xóa mục mua sắm của household khác: build lỗi thực hiện thật (response 500 hoặc trả mục đã đổi).
    known, owner = users(entries), {}
    touched, triggered = [], []
    for e in entries:
        who = (known.get(actor_id(e)) or {}).get("household")
        if is_(e, "PUT|DELETE", r"/api/households/shopping/items(/[^/]+)?"):
            ids = set(query(e).get("ids", []))
            tail = path(e).rsplit("/", 1)[-1]
            if tail != "items":
                ids.add(tail)
            b = obj(e.get("req_body"))
            ids |= {str(x.get("id")) for x in (b if isinstance(b, list) else []) if isinstance(x, dict)}
            foreign = {i for i in ids if who and i in owner and owner[i] != who}
            if foreign:
                touched.append(e["id"])
                r = resp(e)
                changed = isinstance(r, dict) and any(str(x.get("id")) in foreign for k in ("updatedItems", "deletedItems")
                                                      for x in (r.get(k) or []))
                if e.get("status", 0) >= 500 or changed:
                    triggered.append(e["id"])
        for d in walk(resp(e)):
            if d.get("id") and d.get("shoppingListId") and d.get("householdId"):
                owner.setdefault(str(d["id"]), d["householdId"])
    return {"touched": touched, "triggered": triggered}


def c_instruction_refs(entries):
    def pred(e):
        if not is_(e, "PATCH|PUT", _RECIPE):
            return False
        b = body(e)
        steps = b.get("recipeInstructions", b.get("recipe_instructions"))
        return (isinstance(steps, list) and any(isinstance(s, dict) and "ingredientReferences" not in s
                and "ingredient_references" not in s for s in steps)
                and not c_tag_patch([e])["touched"] and not c_reference([e])["touched"])
    return match(entries, pred, lambda e: e.get("status", 0) >= 500)


def _delete_user(entries, markers):
    return match(entries, lambda e: is_(e, "DELETE", r"/api/admin/users/[^/]+"),
                 lambda e: not ok(e) and any(m in str(e.get("resp_body")) for m in markers))


def c_delete_rated_user(entries):
    return _delete_user(entries, ("users_to_recipes",))


def c_delete_planner_user(entries):
    return _delete_user(entries, ("fk_user_mealplans", "fk_user_shopping_lists", 'on table "group_meal_plans"',
                                  'on table "shopping_lists"', 'on table \\"group_meal_plans', 'on table \\"shopping_lists'))


def c_orphan_recipe(entries):
    deleted = False
    touched, triggered = [], []
    for e in entries:
        listing = (is_(e, "GET", r"/api/recipes(/suggestions)?") or is_(e, "POST", r"/api/households/mealplans/random"))
        if deleted and listing:
            touched.append(e["id"])
            if e.get("status", 0) >= 500:
                triggered.append(e["id"])
        if is_(e, "DELETE", r"/api/admin/users/[^/]+") and ok(e):
            deleted = True
    return {"touched": touched, "triggered": triggered}


def c_zip_visibility(entries):
    # Công thức nhập từ zip phải lấy mặc định công khai của household người nhập.
    known, prefs, pending = users(entries), {}, {}
    touched, triggered = [], []
    for e in entries:
        who = (known.get(actor_id(e)) or {}).get("household")
        r = resp(e)
        for d in walk(r):
            if "recipePublic" in d and (d.get("householdId") or who):
                prefs[d.get("householdId") or who] = d["recipePublic"]
        if is_(e, "POST", r"/api/recipes/create/zip"):
            touched.append(e["id"])
            if ok(e) and isinstance(r, str) and who in prefs:
                pending[r] = (e["id"], prefs[who])
        elif is_(e, "GET", _RECIPE) and ok(e) and isinstance(r, dict) and r.get("slug") in pending:
            eid, want = pending.pop(r["slug"])
            if (r.get("settings") or {}).get("public") != want:
                triggered.append(eid)
    return {"touched": touched, "triggered": triggered}


def c_ratings_scope(entries):
    known = users(entries)

    def pred(e):
        m = re.fullmatch(r"/api/users/([0-9a-fA-F-]{32,36})/(ratings|favorites)", path(e))
        me = actor_id(e)
        return bool(e.get("method") == "GET" and m and me and m.group(1).lower() != me.lower()
                    and not (known.get(me) or {}).get("admin"))
    return match(entries, pred, ok)


def c_image_cross_household(entries):
    # Công thức đã thấy là tồn tại nhưng ghi ảnh/tệp đính kèm lại báo 404.
    exists = set()
    touched, triggered = [], []
    for e in entries:
        m = re.fullmatch(r"/api/recipes/([^/]+)/(image|assets)", path(e))
        if m and e.get("method") in ("PUT", "POST") and m.group(1) in exists:
            touched.append(e["id"])
            if e.get("status") == 404:
                triggered.append(e["id"])
        if is_(e, "DELETE|PUT|PATCH", _RECIPE) and ok(e):
            exists.discard(path(e).rsplit("/", 1)[-1])
        if e.get("method") in ("GET", "PUT", "PATCH") and ok(e):
            for d in walk(resp(e)):
                if d.get("slug") and "householdId" in d and "recipeIngredient" in d or d.get("slug") and "recipeServings" in d:
                    exists.add(d["slug"])
    return {"touched": touched, "triggered": triggered}


def c_download_path(entries):
    # Xin token tải cho đường dẫn tùy ý ngoài thư mục xuất dữ liệu.
    def pred(e):
        p = (query(e).get("path") or [""])[0]
        return is_(e, "GET", r"/api/recipes/bulk-actions/export/download") and bool(p) and (
            "/app/data/groups/" not in p or ".." in p)
    return match(entries, pred, lambda e: ok(e) and "fileToken" in str(e.get("resp_body")))


_LASTMADE_ONLY = re.compile(r"""\s*(lastMade|last_made)\s*<=?\s*("[^"]*"|'[^']*'|[^\s()]+)\s*""")


def c_lastmade(entries):
    never = set()
    touched, triggered = [], []
    for e in entries:
        q = query(e)
        r = resp(e)
        if (is_(e, "GET", r"/api/recipes") and set(q) <= {"queryFilter", "perPage", "page", "orderBy", "orderDirection"}
                and _LASTMADE_ONLY.fullmatch((q.get("queryFilter") or [""])[0]) and ok(e) and isinstance(r, dict)):
            pages = r.get("total_pages", r.get("totalPages"))
            if never and pages in (0, 1):
                touched.append(e["id"])
                if all(i.get("lastMade") for i in r.get("items", [])):
                    triggered.append(e["id"])
        if e.get("method") == "GET" and ok(e):
            for d in walk(r):
                if d.get("slug") and "lastMade" in d and d["lastMade"] is None:
                    never.add(d["slug"])
    return {"touched": touched, "triggered": triggered}


def c_blank_comment(entries):
    def pred(e):
        t = body(e).get("text")
        return is_(e, "POST|PUT", r"/api/comments(/[^/]+)?") and isinstance(t, str) and not t.strip()
    return match(entries, pred, ok)


def _time(value):
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return t.replace(tzinfo=None)
    except ValueError:
        return None


def c_timeline_timestamp(entries):
    # Không gửi timestamp thì phải lấy giờ lúc gọi; build lỗi lấy giờ khởi động tiến trình.
    def failed(e):
        r = resp(e) or {}
        a, b = _time(r.get("timestamp")), _time(r.get("createdAt"))
        return bool(ok(e) and a and b and (b - a).total_seconds() > 3)
    return match(entries, lambda e: is_(e, "POST", r"/api/recipes/timeline/events") and body(e)
                 and "timestamp" not in body(e), failed)


def c_asset_disposition(entries):
    def failed(e):
        h = {str(k).lower(): str(v) for k, v in (e.get("resp_headers") or {}).items()}
        return not h.get("content-disposition", "").lower().startswith("attachment")
    return match(entries, lambda e: is_(e, "GET", r"/api/media/recipes/[^/]+/assets/[^/]+") and ok(e), failed)


def c_backup_upload(entries):
    return match(entries, lambda e: is_(e, "POST", r"/api/admin/backups/upload") and '.zip"' in str(e.get("req_body"))[:2000]
                 or is_(e, "POST", r"/api/admin/backups/upload") and str(e.get("req_body")).startswith("base64:"),
                 lambda e: e.get("status") == 500)


def _import_data(e):
    """Đối tượng schema.org Recipe gửi tới create/html-or-json (JSON thuần hoặc ld+json trong HTML)."""
    if not is_(e, "POST", r"/api/recipes/create/html-or-json"):
        return {}
    data = str(body(e).get("data") or "")
    found = obj(data)
    if found is None:
        m = re.search(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", data, re.S | re.I)
        found = obj(m.group(1)) if m else None
    return next((d for d in walk(found) if "Recipe" in str(d.get("@type"))), {})


def c_import_empty_list(entries):
    return match(entries, lambda e: any(_import_data(e).get(k) == [] for k in ("description", "recipeYield")),
                 lambda e: e.get("status", 0) >= 400)


def c_import_section(entries):
    def pred(e):
        return any(d.get("@type") == "HowToSection" and "itemListElement" not in d
                   for d in walk(_import_data(e).get("recipeInstructions")))
    return match(entries, pred, lambda e: e.get("status", 0) >= 400)


def c_import_nutrition(entries):
    def pred(e):
        n = _import_data(e).get("nutrition")
        return isinstance(n, dict) and any(isinstance(n.get(k), str) and "g" in n[k] and "m" not in n[k]
                                           and not re.search(r"\d", n[k]) for k in ("sodiumContent", "cholesterolContent"))
    return match(entries, pred, lambda e: e.get("status", 0) >= 400)


def _import_then_read(entries, expect, lost):
    """expect(data) -> giá trị cần kiểm; lost(giá trị, công thức đọc lại) -> True nếu mất/sai."""
    pending, touched, triggered = {}, [], []
    for e in entries:
        value = expect(_import_data(e))
        r = resp(e)
        if value:
            touched.append(e["id"])
            if ok(e) and isinstance(r, str):
                pending[r] = (e["id"], value)
        elif is_(e, "GET", _RECIPE) and ok(e) and isinstance(r, dict) and r.get("slug") in pending:
            eid, value = pending.pop(r["slug"])
            if lost(value, r):
                triggered.append(eid)
    return {"touched": touched, "triggered": triggered}


def c_import_textnode(entries):
    def expect(d):
        ings = d.get("recipeIngredient")
        return [i["textValue"] for i in (ings if isinstance(ings, list) else [])
                if isinstance(i, dict) and isinstance(i.get("textValue"), str) and i["textValue"].strip()]

    def lost(texts, r):
        got = json.dumps(r.get("recipeIngredient"), ensure_ascii=False).lower()
        return any(t.strip().lower() not in got for t in texts)
    return _import_then_read(entries, expect, lost)


_DATE_ONLY = re.compile(r"P(?=\d)(\d+Y)?(\d+M)?(\d+W)?(\d+D)?")
_TIME_FIELDS = ("totalTime", "prepTime", "cookTime", "performTime")


def c_import_duration(entries):
    def expect(d):
        return [d[k] for k in _TIME_FIELDS if isinstance(d.get(k), str) and _DATE_ONLY.fullmatch(d[k])]

    def lost(raw, r):
        return any(r.get(k) in raw for k in _TIME_FIELDS)
    return _import_then_read(entries, expect, lost)


DESCRIPTION = {
    "ml-pagination-count": "For an all-results recipe query filtered through related values, pagination metadata must count unique matching recipes and agree with the returned items.",
    "ml-brute-parser-empty": "When an ingredient is parsed without a unit or food (for example a bare number), the response must represent the absent unit or food as null rather than as an object with an empty name.",
    "ml-purpose-parser": "Ingredient parsing must keep purpose text such as \"for dusting\" (in the parsed note) rather than silently dropping it.",
    "ml-admin-delete": "An administrator may delete a recipe owned by another household in the same group.",
    "ml-cross-household-shopping": "A household shopping list may be populated from another recipe visible in the same group.",
    "ml-tag-patch": "Updating a recipe with a tag, category or tool that does not exist yet (no id) must succeed and create the association, not fail with a server error.",
    "ml-reference-id": "When a recipe update omits an ingredient reference identifier or sends it as null, the API must accept the ingredient and assign a valid identifier, not fail with a server error or a validation error on that field.",
    "ml-empty-slug": "A recipe name that cannot produce a valid slug must be rejected with a controlled client error, not accepted as a recipe.",
    "ml-action-scheme": "Recipe action links must reject scriptable URL schemes through API validation.",
    "ml-invite-gate": "Invitation endpoints must be unavailable when password login is disabled by service configuration.",
}

DESCRIPTION.update({
    "ml-shopping-scale": "Adding a recipe with a scale to a shopping list must scale every ingredient, including repeated identical ingredients that are merged into one item.",
    "ml-duplicate-name": "Creating further recipes with an existing name must keep succeeding with a unique suffixed slug, also after more than ten recipes of that name.",
    "ml-label-missing": "Reading a label that does not exist must return a not-found response, not a server error.",
    "ml-bulk-item-scope": "A user must not be able to update or delete shopping list items that belong to another household.",
    "ml-instruction-refs": "Updating recipe instructions that omit ingredient references must succeed, not fail with a server error.",
    "ml-delete-rated-user": "An administrator must be able to delete a user who has both rated and favorited a recipe.",
    "ml-delete-planner-user": "An administrator must be able to delete a user who owns several meal plan entries or shopping lists.",
    "ml-orphan-recipe": "After a user who created recipes is deleted, recipe listing, search, suggestions and random meal planning must keep working, not fail with a server error.",
    "ml-zip-visibility": "A recipe created from a zip archive must take the public visibility default of the importing household.",
    "ml-ratings-scope": "A non-administrator must not read another user's ratings or favorites.",
    "ml-image-cross-household": "When the owning household allows edits, a member of another household must be able to set the recipe image or add an asset, not receive not-found for an existing recipe.",
    "ml-download-path": "The export download endpoint must not issue a download token for an arbitrary file path such as the server secret.",
    "ml-lastmade-filter": "Filtering recipes made before a date must include recipes that have never been made.",
    "ml-blank-comment": "A comment consisting only of whitespace must be rejected.",
    "ml-timeline-timestamp": "A timeline event created without a timestamp must be stamped with the time of the request.",
    "ml-asset-disposition": "Recipe assets must be served as attachments so uploaded content is not rendered inline.",
    "ml-backup-upload": "A successful backup upload must return a success response, not a server error.",
    "ml-import-empty-list": "Importing recipe data whose description or yield is an empty list must succeed.",
    "ml-import-section": "Importing recipe data with an instruction section that has no element list must succeed and keep the other steps.",
    "ml-import-nutrition": "Importing recipe data with a non-numeric sodium or cholesterol value must succeed, skipping that value.",
    "ml-import-textnode": "Ingredients supplied as schema.org text objects must keep their text after import.",
    "ml-import-duration": "Date-only ISO 8601 durations such as P1W must be converted to a readable duration, not stored raw.",
})

BUGS = [
    {"id": "ml-pagination-count", "tier": "yếu", "family": "pagination", "DESCRIPTION": DESCRIPTION["ml-pagination-count"], "classify": c_pagination},
    {"id": "ml-brute-parser-empty", "tier": "rõ", "family": "ingredient-parser", "DESCRIPTION": DESCRIPTION["ml-brute-parser-empty"], "classify": c_brute_parser},
    {"id": "ml-purpose-parser", "tier": "yếu", "family": "ingredient-parser", "DESCRIPTION": DESCRIPTION["ml-purpose-parser"], "classify": c_purpose},
    {"id": "ml-admin-delete", "tier": "rõ", "family": "authorization", "DESCRIPTION": DESCRIPTION["ml-admin-delete"], "classify": c_admin_delete},
    {"id": "ml-cross-household-shopping", "tier": "khó", "family": "household-scope", "DESCRIPTION": DESCRIPTION["ml-cross-household-shopping"], "classify": c_cross_shopping},
    {"id": "ml-tag-patch", "tier": "rõ", "family": "recipe-update", "DESCRIPTION": DESCRIPTION["ml-tag-patch"], "classify": c_tag_patch},
    {"id": "ml-reference-id", "tier": "rõ", "family": "recipe-update", "DESCRIPTION": DESCRIPTION["ml-reference-id"], "classify": c_reference},
    {"id": "ml-empty-slug", "tier": "rõ", "family": "recipe-create", "DESCRIPTION": DESCRIPTION["ml-empty-slug"], "classify": c_empty_slug},
    {"id": "ml-action-scheme", "tier": "rõ", "family": "input-validation", "DESCRIPTION": DESCRIPTION["ml-action-scheme"], "classify": c_action_scheme},
    {"id": "ml-invite-gate", "tier": "rõ", "family": "invite-policy", "DESCRIPTION": DESCRIPTION["ml-invite-gate"], "classify": c_invite_gate},
    {"id": "ml-shopping-scale", "tier": "rõ", "family": "shopping-list", "doc": "rõ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-shopping-scale"], "classify": c_shopping_scale},
    {"id": "ml-duplicate-name", "tier": "rõ", "family": "recipe-create", "doc": "rõ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-duplicate-name"], "classify": c_duplicate_name},
    {"id": "ml-label-missing", "tier": "rõ", "family": "error-status", "doc": "rõ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-label-missing"], "classify": c_label_missing},
    {"id": "ml-bulk-item-scope", "tier": "khó", "family": "household-scope", "doc": "rõ", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-bulk-item-scope"], "classify": c_bulk_item_scope},
    {"id": "ml-instruction-refs", "tier": "rõ", "family": "recipe-update", "doc": "rõ", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-instruction-refs"], "classify": c_instruction_refs},
    {"id": "ml-delete-rated-user", "tier": "khó", "family": "user-delete", "doc": "rõ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-delete-rated-user"], "classify": c_delete_rated_user},
    {"id": "ml-delete-planner-user", "tier": "khó", "family": "user-delete", "doc": "rõ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-delete-planner-user"], "classify": c_delete_planner_user},
    {"id": "ml-orphan-recipe", "tier": "khó", "family": "user-delete", "doc": "rõ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-orphan-recipe"], "classify": c_orphan_recipe},
    {"id": "ml-zip-visibility", "tier": "khó", "family": "recipe-import", "doc": "mơ hồ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-zip-visibility"], "classify": c_zip_visibility},
    {"id": "ml-ratings-scope", "tier": "yếu", "family": "authorization", "doc": "mơ hồ", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-ratings-scope"], "classify": c_ratings_scope},
    {"id": "ml-image-cross-household", "tier": "khó", "family": "household-scope", "doc": "mơ hồ", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-image-cross-household"], "classify": c_image_cross_household},
    {"id": "ml-download-path", "tier": "yếu", "family": "file-access", "doc": "không nguồn", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-download-path"], "classify": c_download_path},
    {"id": "ml-lastmade-filter", "tier": "khó", "family": "query-filter", "doc": "không nguồn", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-lastmade-filter"], "classify": c_lastmade},
    {"id": "ml-blank-comment", "tier": "rõ", "family": "input-validation", "doc": "không nguồn", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-blank-comment"], "classify": c_blank_comment},
    {"id": "ml-timeline-timestamp", "tier": "yếu", "family": "timeline", "doc": "không nguồn", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-timeline-timestamp"], "classify": c_timeline_timestamp},
    {"id": "ml-asset-disposition", "tier": "yếu", "family": "file-access", "doc": "không nguồn", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-asset-disposition"], "classify": c_asset_disposition},
    {"id": "ml-backup-upload", "tier": "rõ", "family": "admin-backup", "doc": "không nguồn", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-backup-upload"], "classify": c_backup_upload},
    {"id": "ml-import-empty-list", "tier": "rõ", "family": "recipe-import", "doc": "không nguồn", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-import-empty-list"], "classify": c_import_empty_list},
    {"id": "ml-import-section", "tier": "rõ", "family": "recipe-import", "doc": "không nguồn", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-import-section"], "classify": c_import_section},
    {"id": "ml-import-nutrition", "tier": "rõ", "family": "recipe-import", "doc": "không nguồn", "origin": "issue người dùng", "DESCRIPTION": DESCRIPTION["ml-import-nutrition"], "classify": c_import_nutrition},
    {"id": "ml-import-textnode", "tier": "khó", "family": "recipe-import", "doc": "không nguồn", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-import-textnode"], "classify": c_import_textnode},
    {"id": "ml-import-duration", "tier": "khó", "family": "recipe-import", "doc": "không nguồn", "origin": "dev", "DESCRIPTION": DESCRIPTION["ml-import-duration"], "classify": c_import_duration},
]
# nguồn phát hiện của 10 lỗi đầu (candidates-new.md mục 3); khóa "doc" chỉ có ở lỗi thêm ngày 26/11
_ORIGIN_FIRST = {"ml-pagination-count": "issue người dùng", "ml-brute-parser-empty": "issue người dùng", "ml-purpose-parser": "dev", "ml-admin-delete": "issue người dùng", "ml-cross-household-shopping": "dev", "ml-tag-patch": "issue người dùng", "ml-reference-id": "issue người dùng", "ml-empty-slug": "issue người dùng", "ml-action-scheme": "dev", "ml-invite-gate": "issue người dùng"}
for _b in BUGS:
    _b.setdefault("origin", _ORIGIN_FIRST.get(_b["id"]))


def classify(entries):
    touched, triggered = [], []
    for bug in BUGS:
        r = bug["classify"](entries)
        touched.extend(r["touched"])
        triggered.extend(r["triggered"])
    return {"touched": sorted(set(touched)), "triggered": sorted(set(triggered))}
