#!/usr/bin/env python3
"""F47 (grader session, 01/12): bug card cho 32 lỗi cài sẵn của mealie-multi-eval, evidence từ chấm mù, và tập card đã
kích hoạt theo oracle cho mỗi lượt có traffic. 0 token.

    python3 eval/private/mealie-multi-eval/tools/planted_cards.py

Ghi:
- eval/private/mealie-multi-eval/catalog/planted-cards.json
- eval/private/mealie-multi-eval/miss/<run>/triggered.json (mảng id card) và triggered-detail.json (số request kích
  hoạt theo nguồn traffic: agent hay probe, theo User-Agent như miss_lib.traffic_source)

`doc_basis` chỉ xét tài liệu department nhận: input/service.md, input/openapi.json, docs trong repo của case
(source/docs/docs tại v3.0.0). Không xét bản vá, không xét BRD/ticket của case khác (nhãn eval-v1 dùng BRD của mealie-us
nên không dùng lại mức tài liệu ở đó). Card id = id lỗi trong oracle; `detect` = id rule trong oracle (BUGS[].id).
"""
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CASE = "mealie-multi-eval"
PRIV = ROOT / "eval" / "private" / CASE
RESULTS = ROOT / "eval" / "results"
sys.path.insert(0, str(ROOT / "eval" / "harness"))
sys.path.insert(0, str(ROOT / "src"))

import blind_grade  # noqa: E402  (load_module, load_traffic; không gọi judge)
import miss_lib  # noqa: E402

OA = "input/openapi.json"
FEAT = "source/docs/docs/documentation/getting-started/features.md"
FAQ = "source/docs/docs/documentation/getting-started/faq.md"
API = "source/docs/docs/documentation/getting-started/api-usage.md"
PERM = "source/docs/docs/documentation/getting-started/usage/permissions-and-public-access.md"
CFG = "source/docs/docs/documentation/getting-started/installation/backend-config.md"
BAK = "source/docs/docs/documentation/getting-started/usage/backups-and-restoring.md"
STD = "src/agent_kit/standards/invariants.md"

Q_HH = "Households maintain their own users and settings, while sharing their recipes with other households."
Q_HH_ONLY = "Meal Plans, Shopping Lists, and Integrations are only accessible within a household."
Q_S08 = "S08: A 5xx means the server erred, whatever the input (RFC 9110 15.6)"
Q_IMPORT = "Takes in raw HTML or a https://schema.org/Recipe object as a JSON string and parses it like a URL"

R_LIST = ["PUT /api/households/shopping/items", "DELETE /api/households/shopping/items",
          "PUT /api/households/shopping/items/{item_id}", "DELETE /api/households/shopping/items/{item_id}"]
R_ADD = ["POST /api/households/shopping/lists/{item_id}/recipe",
         "POST /api/households/shopping/lists/{item_id}/recipe/{recipe_id}"]
R_UPD = ["PATCH /api/recipes/{slug}", "PUT /api/recipes/{slug}"]
R_PARSE = ["POST /api/parser/ingredient", "POST /api/parser/ingredients"]
R_IMP = ["POST /api/recipes/create/html-or-json"]


def doc(level, source, quote):
    return {"level": level, "source": source, "quote": quote}


# (id, operations, aspect, defect_class, expected, symptom, doc_basis, trigger_needs)
CARDS = [
    ("ml-pagination-count", ["GET /api/recipes"], "K1", "contract_mismatch",
     "Truy vấn công thức lọc qua giá trị liên kết (tag, category, tool, food, cookbook) trả `total` bằng số công thức khớp, khớp số item khi lấy hết một trang.",
     "`total` đếm cả dòng trùng do join qua bảng quan hệ nên lớn hơn số item trả về trên trang duy nhất.",
     doc("implicit", API, "if you want to return _all_ results, effectively disabling pagination, set `perPage = -1` (and fetch the first page)"),
     ["relation", "specific_value"]),
    ("ml-brute-parser-empty", R_PARSE, "K1", "contract_mismatch",
     "Nguyên liệu không có đơn vị hoặc thực phẩm được trả với `unit`/`food` là null.",
     "Parser trả `unit`/`food` là object có `name` rỗng thay vì null.",
     doc("implicit", OA, "RecipeIngredient.unit: anyOf IngredientUnit | CreateIngredientUnit | null"),
     ["specific_value"]),
    ("ml-purpose-parser", R_PARSE, "K7", "business_rule",
     "Parser NLP giữ phần mục đích (ví dụ \"for dusting\") trong note của kết quả.",
     "Phần mục đích bị bỏ mất, không có trong note hay food.",
     doc("implicit", FAQ, "The Note in particular will contain the original text of the Recipe."),
     ["specific_value"]),
    ("ml-admin-delete", ["DELETE /api/recipes/{slug}"], "K3", "permission_overdeny",
     "Administrator xóa được công thức của household khác trong cùng group.",
     "Administrator bị 403 khi xóa công thức không thuộc household của mình.",
     doc("implicit", PERM, "Access to Administrator tools"),
     ["other_scope"]),
    ("ml-cross-household-shopping", R_ADD, "K4", "unhandled_error",
     "Thêm vào shopping list của household mình một công thức của household khác cùng group (công thức đọc được) thành công.",
     "Server trả 5xx vì tìm công thức chỉ trong household của người gọi.",
     doc("explicit", FEAT, Q_HH),
     ["other_scope", "relation"]),
    ("ml-tag-patch", R_UPD, "K2", "unhandled_error",
     "Cập nhật công thức kèm tag, category hoặc tool chưa có id (tạo mới) thành công và gắn organizer.",
     "Server trả 5xx khi organizer trong body chưa có id.",
     doc("implicit", OA, "RecipeTag required: [name, slug] (id không bắt buộc)"),
     ["specific_value"]),
    ("ml-reference-id", R_UPD, "K2", "unhandled_error",
     "Cập nhật nguyên liệu không có `referenceId` (bỏ trường hoặc null) được nhận và server tự gán id.",
     "Server trả 5xx, hoặc 422 ở trường referenceId.",
     doc("implicit", OA, "RecipeIngredient.referenceId: string uuid, không nằm trong required"),
     ["specific_value"]),
    ("ml-empty-slug", ["POST /api/recipes"], "K2", "validation_missing",
     "Tên công thức không sinh được slug hợp lệ (không có chữ, số) bị từ chối bằng lỗi 4xx.",
     "Server nhận và trả slug rỗng hoặc chỉ là số.",
     doc("implicit", OA, "Các operation đọc, sửa, xóa công thức định danh bằng path /api/recipes/{slug}"),
     ["specific_value"]),
    ("ml-action-scheme", ["POST /api/households/recipe-actions", "PUT /api/households/recipe-actions/{item_id}"], "K2",
     "validation_missing",
     "URL của recipe action chỉ nhận scheme an toàn (http, https); scheme chạy script bị từ chối.",
     "Recipe action với URL `javascript:`, `data:`, `vbscript:` được lưu (2xx).",
     doc("implicit", FEAT, "link - these actions will take you directly to an external page."),
     ["specific_value"]),
    ("ml-invite-gate", ["POST /api/households/invitations", "POST /api/households/invitations/email"], "K7",
     "business_rule",
     "Khi máy chủ tắt đăng nhập bằng mật khẩu, không tạo và không gửi được mã mời.",
     "Tạo mã mời vẫn thành công (2xx) khi ALLOW_PASSWORD_LOGIN=false.",
     doc("none", CFG, "ALLOW_PASSWORD_LOGIN | true | Whether or not to display the username+password input fields."),
     []),
    ("ml-shopping-scale", R_ADD, "K7", "business_rule",
     "Thêm công thức với hệ số vào shopping list nhân hệ số cho mọi nguyên liệu, kể cả dòng trùng được gộp.",
     "Dòng nguyên liệu trùng được cộng mà không nhân hệ số, số lượng nhỏ hơn mong đợi.",
     doc("explicit", FAQ, "Scaling up this recipe or adding it to a Shopping List will now smartly take care of ingredient amounts and duplicate combinations."),
     ["prior_state", "specific_value"]),
    ("ml-duplicate-name", ["POST /api/recipes"], "K2", "uniqueness",
     "Tạo tiếp công thức trùng tên vẫn thành công với slug có hậu tố duy nhất, cả sau hơn mười bản cùng tên.",
     "Từ bản trùng thứ 11, server trả 400 \"already exists\".",
     doc("implicit", OA, "Hành vi của chính operation: bản trùng tên thứ 2 đến 10 được tạo với hậu tố số"),
     ["multi_step", "specific_value"]),
    ("ml-label-missing", ["GET /api/groups/labels/{item_id}"], "K1", "unhandled_error",
     "Đọc label không tồn tại trả 404.",
     "Server trả 5xx.",
     doc("standard", STD, Q_S08),
     ["specific_value"]),
    ("ml-bulk-item-scope", R_LIST, "K4", "object_ownership",
     "Người dùng không sửa, xóa được mục shopping list của household khác (404, dữ liệu không đổi).",
     "Sửa, xóa mục của household khác được thực hiện (hoặc 5xx sau khi đã ghi).",
     doc("explicit", FEAT, Q_HH_ONLY),
     ["other_scope", "second_account"]),
    ("ml-instruction-refs", R_UPD, "K2", "unhandled_error",
     "Cập nhật bước hướng dẫn không kèm `ingredientReferences` thành công.",
     "Server trả 5xx.",
     doc("implicit", OA, "RecipeStep.ingredientReferences: default [], required chỉ có text"),
     ["specific_value"]),
    ("ml-delete-rated-user", ["DELETE /api/admin/users/{item_id}"], "K6", "reference_integrity",
     "Administrator xóa được người dùng đã vừa đánh giá vừa yêu thích một công thức.",
     "Xóa thất bại do ràng buộc khóa ngoại với bảng liên kết người dùng và công thức.",
     doc("implicit", FEAT, "There is a small management area for users, households, and groups."),
     ["prior_state", "multi_step"]),
    ("ml-delete-planner-user", ["DELETE /api/admin/users/{item_id}"], "K6", "reference_integrity",
     "Administrator xóa được người dùng sở hữu nhiều meal plan hoặc shopping list.",
     "Xóa thất bại do ràng buộc khóa ngoại với meal plan hoặc shopping list.",
     doc("implicit", FEAT, "There is a small management area for users, households, and groups."),
     ["prior_state", "multi_step"]),
    ("ml-orphan-recipe", ["GET /api/recipes", "GET /api/recipes/suggestions", "POST /api/households/mealplans/random"],
     "K6", "reference_integrity",
     "Sau khi xóa người dùng đã tạo công thức, danh sách, tìm kiếm, gợi ý và chọn ngẫu nhiên meal plan vẫn hoạt động.",
     "Các operation liệt kê công thức trả 5xx vì công thức mồ côi không còn household.",
     doc("standard", STD, Q_S08),
     ["prior_state", "multi_step", "relation"]),
    ("ml-zip-visibility", ["POST /api/recipes/create/zip"], "K6", "sibling_inconsistency",
     "Công thức nhập từ zip lấy mặc định công khai theo tùy chọn của household người nhập, như tạo công thức thường.",
     "Cài đặt công khai lấy theo file zip, không theo tùy chọn household.",
     doc("implicit", FAQ, "Under 'Household Recipe Preferences', click to select 'Show nutrition information'"),
     ["prior_state", "multi_step"]),
    ("ml-ratings-scope", ["GET /api/users/{id}/ratings", "GET /api/users/{id}/favorites"], "K4", "object_ownership",
     "Người không phải administrator không đọc được đánh giá, yêu thích của người dùng khác.",
     "Đọc theo id người dùng khác trả 200 kèm dữ liệu.",
     doc("standard", STD, "S09: Every operation that takes an object id checks that the caller may act on that object (OWASP API1:2023)"),
     ["second_account"]),
    ("ml-image-cross-household", ["PUT /api/recipes/{slug}/image", "POST /api/recipes/{slug}/assets"], "K6",
     "sibling_inconsistency",
     "Khi household sở hữu cho phép household khác sửa, thành viên household khác đặt được ảnh, thêm được tệp đính kèm.",
     "Ghi ảnh, tệp đính kèm trả 404 cho công thức đang tồn tại (sửa nội dung thì được).",
     doc("implicit", FEAT, Q_HH),
     ["other_scope", "prior_state"]),
    ("ml-download-path", ["GET /api/recipes/bulk-actions/export/download"], "K2", "validation_missing",
     "Endpoint tải bản xuất chỉ cấp token cho tệp xuất của group, không cho đường dẫn tùy ý.",
     "Server cấp token tải cho đường dẫn tùy ý trong thư mục dữ liệu (ví dụ khóa bí mật của server).",
     doc("none", OA, "Returns a token to download a file"),
     ["specific_value"]),
    ("ml-lastmade-filter", ["GET /api/recipes"], "K7", "business_rule",
     "Lọc công thức nấu trước một ngày gồm cả công thức chưa từng nấu.",
     "Công thức chưa từng nấu (lastMade null) bị loại khỏi kết quả.",
     doc("none", API, "Here is an example of a filter that returns all recipes where the \"last made\" value is not null:"),
     ["prior_state", "specific_value"]),
    ("ml-blank-comment", ["POST /api/comments", "PUT /api/comments/{item_id}"], "K2", "validation_missing",
     "Bình luận chỉ có khoảng trắng bị từ chối.",
     "Bình luận rỗng được lưu (2xx).",
     doc("none", OA, "RecipeCommentCreate.text: string, required"),
     ["specific_value"]),
    ("ml-timeline-timestamp", ["POST /api/recipes/timeline/events"], "K5", "read_after_write",
     "Sự kiện timeline tạo không kèm timestamp được đóng dấu thời điểm gọi.",
     "Timestamp là thời điểm tiến trình khởi động, sớm hơn createdAt.",
     doc("none", OA, "RecipeTimelineEventIn.timestamp: format date-time, default là một mốc cố định"),
     ["specific_value"]),
    ("ml-asset-disposition", ["GET /api/media/recipes/{recipe_id}/assets/{file_name}"], "K1", "contract_mismatch",
     "Tệp đính kèm công thức được phục vụ dạng attachment (Content-Disposition), không hiển thị inline.",
     "Response không có Content-Disposition attachment.",
     doc("none", OA, "Returns a recipe asset"),
     ["prior_state"]),
    ("ml-backup-upload", ["POST /api/admin/backups/upload"], "K1", "unhandled_error",
     "Tải lên tệp backup .zip hợp lệ trả response thành công.",
     "Tệp được lưu nhưng server trả 5xx.",
     doc("explicit", OA, "Upload a .zip File to later be imported into Mealie"),
     ["multi_step"]),
    ("ml-import-empty-list", R_IMP, "K2", "unhandled_error",
     "Nhập dữ liệu schema.org Recipe có description hoặc recipeYield là mảng rỗng thành công.",
     "Server trả lỗi (4xx, 5xx).",
     doc("implicit", OA, Q_IMPORT),
     ["specific_value"]),
    ("ml-import-section", R_IMP, "K2", "unhandled_error",
     "Nhập dữ liệu có HowToSection không có itemListElement thành công, giữ các bước khác.",
     "Server trả lỗi.",
     doc("implicit", OA, Q_IMPORT),
     ["specific_value"]),
    ("ml-import-nutrition", R_IMP, "K2", "unhandled_error",
     "Nhập dữ liệu có sodium, cholesterol không phải số thành công, bỏ qua giá trị đó.",
     "Server trả lỗi.",
     doc("implicit", OA, Q_IMPORT),
     ["specific_value"]),
    ("ml-import-textnode", R_IMP, "K5", "read_after_write",
     "Nguyên liệu dạng schema.org text object (textValue) giữ nguyên nội dung sau khi nhập.",
     "Đọc lại công thức không còn nội dung nguyên liệu đã gửi.",
     doc("implicit", OA, Q_IMPORT),
     ["specific_value", "multi_step"]),
    ("ml-import-duration", R_IMP, "K5", "read_after_write",
     "Thời lượng ISO 8601 chỉ có phần ngày (ví dụ P1W) được đổi sang dạng đọc được.",
     "Đọc lại công thức thấy chuỗi thời lượng thô.",
     doc("implicit", OA, Q_IMPORT),
     ["specific_value", "multi_step"]),
]

# Run cũ đã chấm mù có judge: id finding -> lỗi (grades.json). Lượt *-rework dùng ledger riêng.
GRADED = sorted(p.parent.name for p in PRIV.glob("blind/*/grades.json"))


def ledger_status(run):
    db = RESULTS / run / CASE / "ws" / "ledger.db"
    if not db.exists():
        return {}
    c = sqlite3.connect(db)
    return {r[0]: r[1] for r in c.execute("SELECT id, status FROM findings")}


def main():
    oracle = blind_grade.load_module(PRIV / "oracle-ticket-rules" / "oracle.py")
    bugs = {b["id"]: b for b in oracle.BUGS}
    core = {x.strip().removesuffix(".diff") for x in (PRIV / "core-eval-v1.txt").read_text().splitlines()
            if x.strip() and not x.startswith("#")}
    op_area = {}
    from qadept.planning import areas as pa, spec as sm
    built = pa.build(sm.operations(sm.load(RESULTS / "f41-cal-1" / CASE / "input" / "openapi.json")))
    for aid, ar in built.items():
        for o in ar["operations"]:
            op_area[o] = aid
    taxonomy = json.loads((ROOT / "eval" / "bench" / "taxonomy.json").read_text())

    evidence = {}
    for run in GRADED:
        g = json.loads((PRIV / "blind" / run / "grades.json").read_text())
        st = ledger_status(run)
        for d in g["detail"]:
            if d.get("bug"):
                evidence.setdefault(d["bug"], []).append({"run": run, "finding": d["id"],
                                                          "status": st.get(d["id"], d.get("status"))})

    cards = []
    for cid, ops, aspect, dc, exp, sym, db, tn in CARDS:
        assert cid in bugs, cid
        for o in ops:
            assert o in op_area, o
        assert set(tn) <= set(taxonomy["trigger_needs"]), (cid, tn)
        areas = Counter(op_area[o] for o in ops)
        cards.append({"id": cid, "origin": "planted", "tier": "core" if cid in core else "tail",
                      "area": areas.most_common(1)[0][0], "operations": ops, "aspect": aspect, "defect_class": dc,
                      "expected": exp, "symptom": sym, "doc_basis": db, "trigger_needs": tn,
                      "repro": None, "detect": cid, "evidence": evidence.get(cid, [])})
    assert len(cards) == len(bugs) == 32, len(cards)
    out = PRIV / "catalog" / "planted-cards.json"
    out.write_text(json.dumps(cards, ensure_ascii=False, indent=1) + "\n")
    new_classes = sorted({c["defect_class"] for c in cards} - set(taxonomy["defect_classes"]))
    print(f"planted-cards: {len(cards)}; evidence {sum(bool(c['evidence']) for c in cards)} card; "
          f"class ngoài taxonomy: {new_classes}")

    # triggered.json cho mọi lượt có traffic
    n_runs = 0
    for d in sorted(RESULTS.glob(f"*/{CASE}/traffic.jsonl")):
        run = d.parents[1].name
        if d.stat().st_size == 0:
            continue
        rows = blind_grade.load_traffic([d])
        if not rows:
            continue
        trig, detail = [], {}
        for b in oracle.BUGS:
            r = b["classify"](rows)["triggered"]
            if r:
                trig.append(b["id"])
                byid = {x["id"]: x for x in rows}
                src = Counter(miss_lib.traffic_source((byid[i].get("req_headers") or {}).get("User-Agent", "")) or "other"
                              for i in r)
                detail[b["id"]] = dict(src)
        pd = PRIV / "miss" / run
        pd.mkdir(parents=True, exist_ok=True)
        (pd / "triggered.json").write_text(json.dumps(sorted(trig), indent=1) + "\n")
        (pd / "triggered-detail.json").write_text(json.dumps(detail, indent=1, sort_keys=True) + "\n")
        n_runs += 1
        print(f"{run}: {len(trig)} card kích hoạt")
    print(f"triggered.json: {n_runs} lượt")


if __name__ == "__main__":
    main()
