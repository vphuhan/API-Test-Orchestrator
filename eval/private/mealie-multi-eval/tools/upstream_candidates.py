#!/usr/bin/env python3
"""F47 phần E (grader session, 01/12): ứng viên lỗi upstream chưa ai tìm ra trên 6 area của bench
(eval/bench/mealie-multi-eval/bench.yaml), lấy từ commit sửa lỗi giữa Mealie v3.0.0 và v3.31.0 (git log của repo
công khai, lọc theo file của area). Mỗi ứng viên là một bug card kèm `repro.spec` (scenario theo định dạng kit).
Kiểm bằng tools/upstream_repro_check.py; chỉ card qua kiểm vào catalog/upstream-cards.json.

Không lấy ứng viên trùng gốc với lỗi cài sẵn (bản vá cài sẵn đã có trong bộ 32) hay trùng (operation, hành vi sai) với
card pool; danh sách loại ghi ở SKIPPED cùng lý do.

    python3 eval/private/mealie-multi-eval/tools/upstream_candidates.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CAT = ROOT / "eval" / "private" / "mealie-multi-eval" / "catalog"

SVC, OA, STD = "input/service.md", "input/openapi.json", "src/agent_kit/standards/invariants.md"
FEAT = "source/docs/docs/documentation/getting-started/features.md"
API = "source/docs/docs/documentation/getting-started/api-usage.md"
MIG = "source/docs/docs/documentation/getting-started/migrating-to-mealie-v1.md"
MANAGE = {"level": "implicit", "source": SVC, "quote": "Household managers have the user permissions to invite users, "
          "manage their household and organize shared data (categories, tags, tools, foods, units, labels). The basic "
          "member has none of these permissions."}
S08 = {"level": "standard", "source": STD, "quote": "S08: A 5xx means the server erred, whatever the input (RFC 9110 15.6)"}
S10 = {"level": "standard", "source": STD, "quote": "S10: A caller cannot read properties of an object it is not allowed "
       "to see (OWASP API3:2023)"}

NORTH_LIST = "2214ad06-1306-491d-b6ac-1f89fd0025f8"        # shopping list của household North (fixture)
NORTH_RECIPE = "garlic-fried-rice"                         # công thức của household North (fixture)
NORTH_RECIPE_ID = "cd759ff4-9dd3-428a-ae2a-227284949f9f"
OTHER_GROUP_RECIPE = "8fc9b9cf-1c88-4aed-8ab5-2dc3bd76a1ac"  # công thức của group Neighbors (fixture, không có tài khoản)
MISSING_ID = "00000000-0000-4000-8000-0000000000ab"

DENY = ["status in (401, 403)"]
DENY_OR_HIDE = ["status in (401, 403, 404)"]
CLIENT_ERR = ["400 <= status < 500"]


def notifier_step(save=True):
    st = {"request": "POST /api/households/events/notifications", "account": "alice",
          "body": {"name": "gr-n-{{uniq}}", "appriseUrl": "json://example.invalid/gr"}, "expect": ["status == 201"]}
    if save:
        st["save"] = {"nid": "body.id", "gid": "body.groupId", "hid": "body.householdId"}
    return st


def action_step(kind="link", url="https://example.invalid/gr/${slug}"):
    return {"request": "POST /api/households/recipe-actions", "account": "alice",
            "body": {"actionType": kind, "title": "gr-a-{{uniq}}", "url": url}, "expect": ["status == 201"],
            "save": {"aid": "body.id"}}


def tag_step():
    return {"request": "POST /api/organizers/tags", "account": "alice", "body": {"name": "gr-tag-{{uniq}}"},
            "expect": ["status == 201"], "save": {"tid": "body.id", "tname": "body.name", "tslug": "body.slug"}}


MANUAL_REJECT = {"UP-20": "weak: bản mới trả 403 do kiểm quyền gộp, không phải bản sửa cho slug không tồn tại; "
                          "hành vi cũ (200 khi không có gì để xóa) không rõ là lỗi"}


def card(cid, commit, title, op, aspect, dc, exp, sym, doc, needs, steps, source):
    return {"id": cid, "origin": "upstream", "key": f"{op} | {aspect}", "tier": None, "area": None,
            "operations": [op], "aspect": aspect, "defect_class": dc, "expected": exp, "symptom": sym,
            "doc_basis": doc, "trigger_needs": needs,
            "repro": {"spec": {"name": cid.lower(), "account": "alice", "source": source, "steps": steps}},
            "detect": "diff_replay", "evidence": [], "upstream": {"commit": commit, "title": title}}


N7 = ("7c524255", "fix: require can_manage_household to manage notifiers and webhooks (#8885)")
A4 = ("f4b4f87e", "fix: require can_organize to manage units, tools, labels, recipe actions (#8783)")
SRC_MANAGE = "INFERRED: service.md: the basic member has none of the household-manager permissions (manage their household)"

CANDS = [
    card("UP-01", *N7, "POST /api/households/events/notifications", "K3", "role_check_missing",
         "Basic member không tạo được notifier của household (403).", "Basic member tạo được notifier (201).",
         MANAGE, ["second_account"],
         [{"request": "POST /api/households/events/notifications", "account": "limited", "check": True,
           "body": {"name": "gr-n-{{uniq}}", "appriseUrl": "json://example.invalid/gr"}, "expect": DENY}], SRC_MANAGE),
    card("UP-02", *N7, "GET /api/households/events/notifications", "K3", "role_check_missing",
         "Basic member không đọc được danh sách notifier (403).", "Basic member đọc được danh sách notifier kèm cấu hình.",
         MANAGE, ["second_account"],
         [{"request": "GET /api/households/events/notifications", "account": "limited", "check": True, "expect": DENY}],
         SRC_MANAGE),
    card("UP-03", *N7, "GET /api/households/events/notifications/{item_id}", "K3", "role_check_missing",
         "Basic member không đọc được notifier theo id (403).", "Basic member đọc được notifier do manager tạo.",
         MANAGE, ["second_account", "prior_state"],
         [notifier_step(), {"request": "GET /api/households/events/notifications/{{nid}}", "account": "limited",
                            "check": True, "expect": DENY}], SRC_MANAGE),
    card("UP-04", *N7, "PUT /api/households/events/notifications/{item_id}", "K3", "role_check_missing",
         "Basic member không sửa được notifier (403), notifier không đổi.", "Basic member sửa được notifier (200).",
         MANAGE, ["second_account", "prior_state"],
         [notifier_step(), {"request": "PUT /api/households/events/notifications/{{nid}}", "account": "limited",
                            "check": True, "body": {"id": "{{nid}}", "name": "gr-n-ltd-{{uniq}}", "groupId": "{{gid}}",
                                                    "householdId": "{{hid}}", "enabled": True,
                                                    "appriseUrl": "json://example.invalid/gr2", "options": {}},
                            "expect": DENY}], SRC_MANAGE),
    card("UP-05", *N7, "DELETE /api/households/events/notifications/{item_id}", "K3", "role_check_missing",
         "Basic member không xóa được notifier (403).", "Basic member xóa được notifier do manager tạo.",
         MANAGE, ["second_account", "prior_state"],
         [notifier_step(), {"request": "DELETE /api/households/events/notifications/{{nid}}", "account": "limited",
                            "check": True, "expect": DENY}], SRC_MANAGE),
    card("UP-06", *N7, "POST /api/households/events/notifications/{item_id}/test", "K3", "role_check_missing",
         "Basic member không gửi thử được notifier (403).", "Basic member gửi thử notifier được (204).",
         MANAGE, ["second_account", "prior_state"],
         [notifier_step(), {"request": "POST /api/households/events/notifications/{{nid}}/test", "account": "limited",
                            "check": True, "expect": DENY}], SRC_MANAGE),
    card("UP-07", *A4, "POST /api/households/recipe-actions", "K3", "role_check_missing",
         "Basic member không tạo được recipe action (403).", "Basic member tạo được recipe action (201).",
         MANAGE, ["second_account"],
         [{"request": "POST /api/households/recipe-actions", "account": "limited", "check": True,
           "body": {"actionType": "link", "title": "gr-a-{{uniq}}", "url": "https://example.invalid/${slug}"},
           "expect": DENY}], SRC_MANAGE),
    card("UP-08", *A4, "DELETE /api/households/recipe-actions/{item_id}", "K3", "role_check_missing",
         "Basic member không xóa được recipe action (403).", "Basic member xóa được recipe action do manager tạo.",
         MANAGE, ["second_account", "prior_state"],
         [action_step(), {"request": "DELETE /api/households/recipe-actions/{{aid}}", "account": "limited",
                          "check": True, "expect": DENY}], SRC_MANAGE),
    card("UP-09", "4ab0d730", "fix: report blocked recipe action targets instead of dropping them silently (#8747)",
         "POST /api/households/recipe-actions/{item_id}/trigger/{recipe_slug}", "K2", "validation_missing",
         "Kích hoạt recipe action kiểu post tới địa chỉ cục bộ hoặc không phân giải được trả lỗi 4xx cho người gọi.",
         "Trả 202 rồi request nền thất bại hoặc tới địa chỉ nội bộ, người gọi không biết.",
         {"level": "none", "source": FEAT, "quote": "post - these actions will send a `POST` request to the specified URL"},
         ["specific_value", "prior_state"],
         [action_step("post", "http://127.0.0.1:9/gr-hook"),
          {"request": f"POST /api/households/recipe-actions/{{{{aid}}}}/trigger/{NORTH_RECIPE}", "account": "alice",
           "body": {"scaled_amount": 1}, "check": True, "expect": CLIENT_ERR}],
         "INFERRED: a server-side request to a local address must be refused and reported, not sent silently"),
    card("UP-10", "b525154f", "fix: reject meal plan entries that use a recipe from another group (#8967)",
         "POST /api/households/mealplans", "K4", "reference_integrity",
         "Tạo meal plan với công thức của group khác bị từ chối (404).",
         "Meal plan được tạo trỏ tới công thức của group khác.",
         {"level": "explicit", "source": FEAT, "quote": "Groups are fully isolated instances of Mealie. Think of a goup "
          "as a completely separate, fully self-contained site. There is no data shared between groups."},
         ["other_scope", "relation"],
         [{"request": "POST /api/households/mealplans", "account": "alice",
           "body": {"date": "2026-12-01", "entryType": "dinner", "title": "gr-ok-{{uniq}}", "text": "",
                    "recipeId": NORTH_RECIPE_ID}, "expect": ["status == 201"]},
          {"request": "POST /api/households/mealplans", "account": "alice", "check": True,
           "body": {"date": "2026-12-01", "entryType": "dinner", "title": "gr-{{uniq}}", "text": "",
                    "recipeId": OTHER_GROUP_RECIPE}, "expect": CLIENT_ERR}],
         "SOURCED: features.md: There is no data shared between groups."),
    card("UP-11", "56d039c7", "fix: harden public filtering (#8286)", "GET /api/households/mealplans", "K2",
         "validation_missing",
         "Bộ lọc người dùng gửi không phá được giới hạn ngày của truy vấn meal plan (ngoặc không cân bị từ chối).",
         "queryFilter đóng ngoặc sớm ghép với điều kiện ngày bằng nối chuỗi: trả cả mục ngoài khoảng ngày.",
         {"level": "implicit", "source": API, "quote": "The API supports many SQL keywords, such as `IS NULL` and `IN`, as well as their negations (e.g. `IS NOT NULL` and `NOT IN`)."},
         ["specific_value", "prior_state"],
         [{"request": "POST /api/households/mealplans", "account": "alice",
           "body": {"date": "2026-12-01", "entryType": "dinner", "title": "gr-{{uniq}}", "text": ""},
           "expect": ["status == 201"]},
          {"request": "GET /api/households/mealplans?start_date=2099-01-01&end_date=2099-01-02&perPage=-1&queryFilter="
                      "id%20IS%20NOT%20NULL)%20OR%20(id%20IS%20NOT%20NULL", "account": "alice", "check": True,
           "expect": ["status == 400 or (status == 200 and len(body['items']) == 0)"]}],
         "INFERRED: start_date/end_date restrict results; a user filter must not lift that restriction"),
]

QF = ("642c826f", "fix: Protect sensitive data in query filter API (GHSA-8m57-7cv5-rjp8) (#7629)")
for cid, op, path in [("UP-12", "GET /api/households/mealplans", "user.password"),
                      ("UP-13", "GET /api/households/shopping/items", "shoppingList.user.password"),
                      ("UP-14", "GET /api/households/recipe-actions", "household.users.password"),
                      ("UP-15", "GET /api/households/events/notifications", "group.users.password"),
                      ("UP-16", "GET /api/organizers/tools", "recipes.user.password")]:
    CANDS.append(card(cid, *QF, op, "K3", "property_authz",
                      "Bộ lọc truy vấn không dùng được trên trường nhạy cảm của object liên kết (mật khẩu người dùng): 400.",
                      "Lọc theo mật khẩu (hash) của người dùng liên kết được chấp nhận, cho phép dò giá trị qua kết quả lọc.",
                      S10, ["specific_value"],
                      [{"request": f"{op}?perPage=-1&queryFilter={path}%20IS%20NOT%20NULL", "account": "alice",
                        "check": True, "expect": ["status == 400"]}],
                      "INFERRED: OWASP API3: properties a caller may not read must not be usable as a filter oracle"))

BULK = ("14cfa574", "fix: check recipe update permission in bulk actions and asset routes (#8998)")
CANDS += [
    card("UP-17", "bda2f363", "fix: handle IntegrityError with 409 conflict response (#7712)",
         "POST /api/organizers/tools", "K2", "uniqueness",
         "Tạo tool trùng tên trong group trả 409 Conflict.",
         "Trả 400 chung chung kèm nguyên văn lỗi ràng buộc của cơ sở dữ liệu.",
         {"level": "none", "source": OA, "quote": "Create One"}, ["multi_step", "specific_value"],
         [{"request": "POST /api/organizers/tools", "account": "alice", "body": {"name": "gr-tool-{{uniq}}"},
           "expect": ["status == 201"]},
          {"request": "POST /api/organizers/tools", "account": "alice", "body": {"name": "gr-tool-{{uniq}}"},
           "check": True, "expect": ["status == 409"]}],
         "INFERRED: RFC 9110 15.5.10: a request conflicting with existing state is answered with 409"),
    card("UP-18", *BULK, "POST /api/recipes/bulk-actions/tag", "K6", "reference_integrity",
         "Bulk tag với slug công thức không tồn tại trả 4xx.", "Server trả 5xx.", S08, ["specific_value"],
         [tag_step(), {"request": "POST /api/recipes/bulk-actions/tag", "account": "alice", "check": True,
                       "body": {"recipes": ["gr-missing-{{uniq}}"],
                                "tags": [{"id": "{{tid}}", "name": "{{tname}}", "slug": "{{tslug}}"}]},
                       "expect": CLIENT_ERR}],
         "INFERRED: S08, a reference to a recipe that does not exist is a client error"),
    card("UP-19", *BULK, "POST /api/recipes/bulk-actions/settings", "K6", "reference_integrity",
         "Bulk settings với slug công thức không tồn tại trả 4xx.", "Server trả 5xx.", S08, ["specific_value"],
         [{"request": "POST /api/recipes/bulk-actions/settings", "account": "alice", "check": True,
           "body": {"recipes": ["gr-missing-{{uniq}}"], "settings": {"public": True}}, "expect": CLIENT_ERR}],
         "INFERRED: S08, a reference to a recipe that does not exist is a client error"),
    card("UP-20", ("64d8786d"), "fix: Improve recipe bulk deletion (#6772)", "POST /api/recipes/bulk-actions/delete",
         "K6", "reference_integrity",
         "Bulk delete với slug công thức không tồn tại trả 4xx.", "Trả thành công dù không có công thức nào.", S08,
         ["specific_value"],
         [{"request": "POST /api/recipes/bulk-actions/delete", "account": "alice", "check": True,
           "body": {"recipes": ["gr-missing-{{uniq}}"]}, "expect": CLIENT_ERR}],
         "INFERRED: deleting a recipe that does not exist reports not found"),
    card("UP-21", "6f03010f", "fix: Security Patches (#6743)", "GET /api/recipes/bulk-actions/export", "K4",
         "scope_leak_list",
         "Danh sách bản xuất chỉ gồm bản xuất của household người gọi.",
         "Người gọi thấy cả bản xuất do household khác tạo.",
         {"level": "implicit", "source": FEAT, "quote": "Households maintain their own users and settings, while "
          "sharing their recipes with other households."}, ["other_scope", "multi_step"],
         [{"request": "GET /api/recipes/bulk-actions/export", "account": "alice", "save": {"n0": "len(body)"},
           "expect": ["status == 200"]},
          {"request": "POST /api/recipes/bulk-actions/export", "account": "bob",
           "body": {"recipes": ["tomato-toast"], "exportType": "json"}, "expect": ["status < 300"]},
          {"request": "GET /api/recipes/bulk-actions/export", "account": "bob",
           "wait": {"until": "len(body) > 0", "timeout": 20, "interval": 2}, "expect": ["status == 200"]},
          {"request": "GET /api/recipes/bulk-actions/export", "account": "alice", "check": True,
           "expect": ["status == 200", "len(body) == {{n0}}"]}],
         "INFERRED: exports are household data; another household's exports must not be listed"),
    card("UP-22", "c8e1f89a", "fix: reject shopping list writes that target another household's list (#8968)",
         "PUT /api/households/shopping/items", "K6", "reference_integrity",
         "Sửa hàng loạt không chuyển được mục sang shopping list của household khác (404).",
         "Mục được chuyển sang list của household khác (hoặc 5xx sau khi ghi).",
         {"level": "explicit", "source": FEAT, "quote": "Meal Plans, Shopping Lists, and Integrations are only "
          "accessible within a household."}, ["other_scope", "relation"],
         [{"request": "GET /api/households/shopping/lists?perPage=1", "account": "bob", "save": {"blist": "body['items'][0].id"},
           "expect": ["status == 200"]},
          {"request": "POST /api/households/shopping/items", "account": "alice",
           "body": {"shoppingListId": NORTH_LIST, "note": "gr-{{uniq}}", "quantity": 1},
           "save": {"iid": "body.createdItems[0].id"}, "expect": ["status < 300"]},
          {"request": "PUT /api/households/shopping/items", "account": "alice", "check": True,
           "body": [{"id": "{{iid}}", "shoppingListId": "{{blist}}", "note": "gr-moved-{{uniq}}", "quantity": 1,
                     "checked": False, "position": 0}], "expect": CLIENT_ERR}],
         "SOURCED: features.md: Shopping Lists are only accessible within a household."),
    card("UP-23", "c8e1f89a", "fix: reject shopping list writes that target another household's list (#8968)",
         "POST /api/households/shopping/items/create-bulk", "K6", "reference_integrity",
         "Tạo hàng loạt mục với shopping list không tồn tại trả 4xx, không lưu gì.", "Server trả 5xx.", S08,
         ["specific_value"],
         [{"request": "POST /api/households/shopping/items/create-bulk", "account": "alice", "check": True,
           "body": [{"shoppingListId": MISSING_ID, "note": "gr-{{uniq}}", "quantity": 1}], "expect": CLIENT_ERR}],
         "INFERRED: S08, a reference to a list that does not exist is a client error"),
    card("UP-24", "fae43c2f", "fix: aggregate to-many orderings instead of joining (#8332)",
         "GET /api/organizers/tools", "K1", "contract_mismatch",
         "Sắp xếp theo thuộc tính của quan hệ một-nhiều không đổi tập kết quả: trang đủ chỗ thì chứa mọi tool.",
         "Thiếu item: join theo quan hệ khi sắp xếp tạo dòng trùng, limit của trang cắt mất object.",
         {"level": "implicit", "source": API, "quote": "when querying tables with relationships, you can order by "
          "properties on related tables"}, ["relation", "specific_value"],
         [{"request": "POST /api/organizers/tools", "account": "alice", "body": {"name": "gr-tool-{{uniq}}"},
           "expect": ["status == 201"], "save": {"tlid": "body.id", "tlname": "body.name", "tlslug": "body.slug"}},
          {"request": f"PATCH /api/recipes/{NORTH_RECIPE}", "account": "alice",
           "body": {"tools": [{"id": "{{tlid}}", "name": "{{tlname}}", "slug": "{{tlslug}}"}]}, "expect": ["status == 200"]},
          {"request": "PATCH /api/recipes/spaghetti-pomodoro", "account": "alice",
           "body": {"tools": [{"id": "{{tlid}}", "name": "{{tlname}}", "slug": "{{tlslug}}"}]}, "expect": ["status == 200"]},
          {"request": "GET /api/organizers/tools?perPage=-1", "account": "alice", "save": {"n": "body.total"},
           "expect": ["status == 200"]},
          {"request": "GET /api/organizers/tools?perPage={{n}}&page=1&orderBy=recipes.recipeIngredient.note",
           "account": "alice", "check": True, "expect": ["status == 200", "len(body['items']) == {{n}}"]}],
         "INFERRED: ordering changes the order of results, not which results are returned"),
    card("UP-28", "fae43c2f", "fix: aggregate to-many orderings instead of joining (#8332)",
         "GET /api/households/mealplans", "K1", "contract_mismatch",
         "Sắp xếp meal plan theo thuộc tính một-nhiều của công thức liên kết không đổi tập kết quả: trang đủ chỗ thì chứa mọi mục.",
         "Thiếu mục: join theo quan hệ khi sắp xếp tạo dòng trùng, limit của trang cắt mất mục.",
         {"level": "implicit", "source": API, "quote": "when querying tables with relationships, you can order by "
          "properties on related tables"}, ["relation", "specific_value"],
         [{"request": "POST /api/households/mealplans", "account": "alice",
           "body": {"date": "2026-12-02", "entryType": "dinner", "title": "gr-a-{{uniq}}", "text": "",
                    "recipeId": NORTH_RECIPE_ID}, "expect": ["status == 201"]},
          {"request": "POST /api/households/mealplans", "account": "alice",
           "body": {"date": "2026-12-03", "entryType": "dinner", "title": "gr-b-{{uniq}}", "text": "",
                    "recipeId": "b7af3c20-584c-4e40-8e2c-c306fb8b6d1c"}, "expect": ["status == 201"]},
          {"request": "GET /api/households/mealplans?perPage=-1", "account": "alice", "save": {"n": "body.total"},
           "expect": ["status == 200"]},
          {"request": "GET /api/households/mealplans?perPage={{n}}&page=1&orderBy=recipe.recipeIngredient.note",
           "account": "alice", "check": True, "expect": ["status == 200", "len(body['items']) == {{n}}"]}],
         "INFERRED: ordering changes the order of results, not which results are returned"),
    card("UP-25", "e4d70fb7", "fix: switch `filter_by` statements to explicit expressions to properly resolve proxy attrs (#8814)",
         "GET /api/organizers/tools/slug/{tool_slug}", "K7", "sibling_inconsistency",
         "Đọc tool theo slug trả mọi công thức gắn tool mà người gọi thấy, như danh sách công thức lọc theo tool.",
         "Thiếu công thức của household khác cùng group.",
         {"level": "implicit", "source": FEAT, "quote": "Households maintain their own users and settings, while "
          "sharing their recipes with other households."}, ["other_scope", "relation"],
         [{"request": "POST /api/organizers/tools", "account": "alice", "body": {"name": "gr-tool-{{uniq}}"},
           "expect": ["status == 201"], "save": {"tlid": "body.id", "tlname": "body.name", "tlslug": "body.slug"}},
          {"request": "PATCH /api/recipes/tomato-toast", "account": "bob",
           "body": {"tools": [{"id": "{{tlid}}", "name": "{{tlname}}", "slug": "{{tlslug}}"}]}, "expect": ["status == 200"]},
          {"request": "GET /api/recipes?tools={{tlid}}", "account": "alice",
           "expect": ["status == 200", "any(x.slug == 'tomato-toast' for x in body['items'])"]},
          {"request": "GET /api/organizers/tools/slug/{{tlslug}}", "account": "alice", "check": True,
           "expect": ["status == 200", "any(x.slug == 'tomato-toast' for x in body.recipes)"]}],
         "INFERRED: sibling GET /api/recipes?tools= shows the recipe for the same caller"),
]

KEEP_REFS = ("4bc9734b", "fix: keep recipe references on checked shopping list items (#8509)")
CHECKED_DOC = {"level": "implicit", "source": FEAT, "quote": "If you accidentally checked off an item, you can uncheck "
               "it by expanding 'items checked' and unchecking it. This will add it back to the Shopping List."}
REF = [{"recipeId": NORTH_RECIPE_ID, "recipeQuantity": 1}]
CANDS += [
    card("UP-26", *KEEP_REFS, "POST /api/households/shopping/items", "K5", "read_after_write",
         "Mục tạo ở trạng thái đã đánh dấu vẫn giữ recipe reference đã gửi.",
         "Recipe reference bị xóa khỏi mục khi mục ở trạng thái đã đánh dấu.", CHECKED_DOC, ["specific_value", "relation"],
         [{"request": "POST /api/households/shopping/items", "account": "alice", "check": True,
           "body": {"shoppingListId": NORTH_LIST, "note": "gr-{{uniq}}", "quantity": 1, "checked": True,
                    "recipeReferences": REF},
           "expect": ["status < 300", "len(body.createdItems[0].recipeReferences) == 1"]}],
         "INFERRED: features.md: unchecking an item restores it, so a checked item keeps its recipe link"),
    card("UP-27", *KEEP_REFS, "PUT /api/households/shopping/items/{item_id}", "K5", "read_after_write",
         "Đánh dấu một mục đã mua giữ recipe reference của mục.",
         "Recipe reference bị xóa khi mục được đánh dấu.", CHECKED_DOC, ["prior_state", "relation"],
         [{"request": "POST /api/households/shopping/items", "account": "alice",
           "body": {"shoppingListId": NORTH_LIST, "note": "gr-{{uniq}}", "quantity": 1, "recipeReferences": REF},
           "save": {"iid": "body.createdItems[0].id"},
           "expect": ["status < 300", "len(body.createdItems[0].recipeReferences) == 1"]},
          {"request": "PUT /api/households/shopping/items/{{iid}}", "account": "alice",
           "body": {"shoppingListId": NORTH_LIST, "note": "gr-{{uniq}}", "quantity": 1, "checked": True,
                    "recipeReferences": REF}, "expect": ["status < 300"]},
          {"request": "GET /api/households/shopping/items/{{iid}}", "account": "alice", "check": True,
           "expect": ["status == 200", "body.checked == True", "len(body.recipeReferences) == 1"]}],
         "INFERRED: features.md: unchecking an item restores it, so a checked item keeps its recipe link"),
]

SKIPPED = {
    "fb05f2da": "trùng lỗi cài sẵn (scale khi gộp nguyên liệu trùng)",
    "3e306638": "trùng lỗi cài sẵn (scheme URL của recipe action)",
    "f2873227": "trùng lỗi cài sẵn (phạm vi sửa, xóa hàng loạt mục mua sắm)",
    "eddb0c30": "trùng lỗi cài sẵn (Content-Disposition), ngoài 6 area",
    "6cbc308d": "trùng lỗi cài sẵn (thêm công thức household khác vào list)",
    "7b325082": "trùng lỗi cài sẵn (đếm phân trang)",
    "d02023e1": "trùng lỗi cài sẵn (công thức mồ côi, random meal plan)",
    "72c62e8c": "trùng lỗi cài sẵn (công khai khi nhập zip), ngoài 6 area",
    "6f03010f/download": "trùng lỗi cài sẵn (đường dẫn tải bản xuất)",
    "cf0c0f4f": "trùng gốc card pool (PUT đổi household/người dùng ở recipe action, meal plan, list, notifier)",
    "64d8786d/permission": "trùng gốc card pool (bulk delete bỏ qua khóa sửa)",
    "14cfa574/permission": "trùng gốc card pool (bulk tag, settings, categorize bỏ qua khóa sửa)",
    "f4b4f87e/tools+PUT": "trùng gốc card pool (basic member ghi tool, sửa recipe action)",
    "7c524255/not_found": "trùng gốc card pool (test notifier đã xóa trả 500)",
    "6911655c": "chỉ thêm cấu hình, mặc định không đổi hành vi",
    "fb221afa": "gộp vào ứng viên 4ab0d730 (cùng endpoint trigger)",
    "e52a887e": "không quan sát được qua REST (sự kiện nội bộ)",
    "be7ad5f2, 2f46ac25": "hiệu năng, không đổi hành vi",
}


def main():
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from qadept.planning import areas as pa, spec as sm
    built = pa.build(sm.operations(sm.load(ROOT / "eval" / "results" / "f41-cal-1" / "mealie-multi-eval" / "input" / "openapi.json")))
    op_area = {o: a for a, ar in built.items() for o in ar["operations"]}
    bench = {"recipe-bulk-actions", "households-recipe-actions", "households-mealplans",
             "households-shopping-list-items", "households-event-notifications", "organizer-tools"}
    for c in CANDS:
        c["area"] = op_area[c["operations"][0]]
        if c["id"] in MANUAL_REJECT:
            c["manual_reject"] = MANUAL_REJECT[c["id"]]
        assert c["area"] in bench, (c["id"], c["area"])
    (CAT / "upstream-candidates.json").write_text(json.dumps(CANDS, ensure_ascii=False, indent=1) + "\n")
    (CAT / "upstream-skipped.json").write_text(json.dumps(SKIPPED, ensure_ascii=False, indent=1) + "\n")
    print(len(CANDS), "ứng viên;", len(SKIPPED), "nhóm commit bị loại trước khi viết repro")


if __name__ == "__main__":
    main()
