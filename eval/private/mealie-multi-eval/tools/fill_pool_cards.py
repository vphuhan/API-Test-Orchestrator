#!/usr/bin/env python3
"""F47 (grader session, 01/12): điền `defect_class`, `doc_basis`, `trigger_needs`, `expected`, `symptom` cho 68 card của
bug pool (catalog/pool-cards.json). Giữ nguyên `id`, `key`, `evidence` và các trường khác. Đọc test và finding trong
evidence để hiểu lỗi. `doc_basis` chỉ xét input/service.md, input/openapi.json, docs trong repo (source/docs/docs v3.0.0).

Trường thêm `same_as`: card pool trùng gốc với một lỗi cài sẵn (cùng hành vi sai đã được vá trong bộ cài sẵn), để tránh
đếm hai lần khi gộp catalog.

    python3 eval/private/mealie-multi-eval/tools/fill_pool_cards.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PRIV = ROOT / "eval" / "private" / "mealie-multi-eval"
F = PRIV / "catalog" / "pool-cards.json"

FEAT = "source/docs/docs/documentation/getting-started/features.md"
MIG = "source/docs/docs/documentation/getting-started/migrating-to-mealie-v1.md"
SVC, OA, STD = "input/service.md", "input/openapi.json", "src/agent_kit/standards/invariants.md"
HH_ONLY = ("explicit", FEAT, "Meal Plans, Shopping Lists, and Integrations are only accessible within a household.")
HH_SET = ("implicit", FEAT, "Households maintain their own users and settings, while sharing their recipes with other households.")
ORG = ("explicit", SVC, "Household managers have the user permissions to invite users, manage their household and organize "
       "shared data (categories, tags, tools, foods, units, labels). The basic member has none of these permissions.")
MANAGE = ("implicit", SVC, "Household managers have the user permissions to invite users, manage their household and organize "
          "shared data (categories, tags, tools, foods, units, labels). The basic member has none of these permissions.")
LOCK = ("explicit", MIG, "the owner has special permissions to lock the recipe from edits from other users.")
LOCK_I = ("implicit", MIG, "the owner has special permissions to lock the recipe from edits from other users.")
S08 = ("standard", STD, "S08: A 5xx means the server erred, whatever the input (RFC 9110 15.6)")
S13 = ("standard", STD, "S13: A deleted object cannot be used afterwards (RESTler UseAfterFree)")
LINK = ("explicit", FEAT, "You can add items directly to the shopping list or link a recipe and all of it's ingredients to "
        "track meals during the week.")

MOVE_EXP = "Ghi của chủ sở hữu không đổi được household sở hữu: object ở lại household của người gọi (hoặc request bị từ chối)."
MOVE_SYM = "Trường household hoặc người dùng của household khác trong body được áp dụng: object chuyển sang household khác, chủ cũ đọc lại 404."
FOREIGN_EXP = "Người của household khác không ghi được vào object của household này: request bị từ chối (404) và object không đổi."
K3_EXP = "Basic member (không có quyền organize) bị từ chối 403 khi ghi; dữ liệu không đổi."
K3_SYM = "Basic member ghi được (2xx), dữ liệu đổi theo."
LOCK_EXP = "Người không phải chủ không ghi được công thức đang khóa qua bulk action, giống operation sửa từng công thức (403, dữ liệu không đổi)."
LOCK_SYM = "Bulk action bỏ qua kiểm tra khóa sửa: trả 200 và (với delete, settings) ghi vào công thức đang khóa."

# id -> (defect_class, doc_basis, trigger_needs, expected, symptom[, same_as])
FILL = {
    "U-378b7044": ("property_authz", HH_SET, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-1056cec2": ("property_authz", HH_SET, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-702641ba": ("property_authz", HH_SET, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-2f44f9ec": ("unhandled_error", HH_ONLY, ["other_scope", "second_account"],
                   "Thao tác test trên notifier của household khác trả 404 như GET, PUT, DELETE.", "Server trả 5xx."),
    "U-648e9c05": ("unhandled_error", S08, ["prior_state"],
                   "Thao tác test trên notifier đã xóa trả 404 như GET sau xóa.", "Server trả 5xx."),
    "U-64b06b0e": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-ad937ece": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-1ef9057e": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-4a42265c": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-77a9a774": ("reference_integrity", ("none", OA, "Create One"), ["specific_value"],
                   "Tạo meal plan tham chiếu công thức không tồn tại bị từ chối bằng 4xx nêu rõ tham chiếu sai, không lộ lỗi cơ sở dữ liệu.",
                   "Trả 400 chung chung kèm nguyên văn lỗi khóa ngoại và câu SQL."),
    "U-19ddceac": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-09304bd4": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-29652144": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-2ad826d6": ("role_check_missing", MANAGE, ["second_account"],
                   "Basic member không sửa được recipe action của household (403).", "Basic member sửa được (200), nội dung bị ghi đè."),
    "U-5b08e192": ("object_ownership", HH_ONLY, ["other_scope", "second_account"], FOREIGN_EXP,
                   "Xóa hàng loạt xóa được mục của household khác (response 5xx nhưng mục đã mất).", "ml-bulk-item-scope"),
    "U-f080e487": ("object_ownership", HH_ONLY, ["other_scope", "second_account"], FOREIGN_EXP,
                   "Xóa theo id xóa được mục của household khác (response 5xx nhưng mục đã mất).", "ml-bulk-item-scope"),
    "U-78c9bb0a": ("object_ownership", HH_ONLY, ["other_scope"], FOREIGN_EXP,
                   "Tạo mục với shopping list của household khác: response 5xx nhưng mục đã được lưu vào list đó."),
    "U-b84c9a08": ("reference_integrity", S08, ["specific_value"],
                   "Tạo mục tham chiếu shopping list không tồn tại (hoặc ngoài household) bị từ chối 4xx, không lưu gì.",
                   "Server trả 5xx; với list của household khác thì mục vẫn được lưu."),
    "U-857e69e9": ("object_ownership", HH_ONLY, ["other_scope"], FOREIGN_EXP,
                   "Tạo hàng loạt với shopping list của household khác: response 5xx nhưng mục đã được lưu."),
    "U-95a733f4": ("object_ownership", HH_ONLY, ["other_scope", "second_account"], FOREIGN_EXP,
                   "Sửa hàng loạt đổi được mục của household khác (response 5xx nhưng dữ liệu đã đổi).", "ml-bulk-item-scope"),
    "U-120ef07d": ("object_ownership", HH_ONLY, ["other_scope", "second_account"], FOREIGN_EXP,
                   "Sửa theo id đổi được mục của household khác (response 5xx nhưng dữ liệu đã đổi).", "ml-bulk-item-scope"),
    "U-ea3ba2a5": ("object_ownership", HH_ONLY, ["other_scope", "second_account"], FOREIGN_EXP,
                   "Xóa hàng loạt xóa được mục của household khác.", "ml-bulk-item-scope"),
    "U-dc8ff55b": ("object_ownership", HH_ONLY, ["other_scope"],
                   "Không chuyển được mục sang list của household khác, không sửa được mục của household khác (4xx, dữ liệu không đổi).",
                   "Response 5xx nhưng mục đã chuyển sang list khác hoặc mục của household khác đã bị sửa."),
    "U-e6075851": ("object_ownership", HH_ONLY, ["other_scope", "second_account"], FOREIGN_EXP,
                   "Response 404 nhưng label setting của list household khác đã bị ghi (ghi trước khi kiểm phạm vi)."),
    "U-ca63a370": ("object_ownership", HH_ONLY, ["other_scope"], FOREIGN_EXP,
                   "Thêm công thức vào list của household khác: response 5xx nhưng mục đã được ghi vào list đó."),
    "U-a5879b30": ("reference_integrity", S08, ["specific_value"],
                   "Thêm công thức không tồn tại, hoặc vào list không tồn tại, bị từ chối 4xx (như GET list không tồn tại trả 404).",
                   "Server trả 5xx."),
    "U-e3eca7a6": ("state_transition", S13, ["prior_state"],
                   "Thêm công thức vào list đã xóa trả 404, không tạo mục.", "Server trả 5xx."),
    "U-7a3c0508": ("unhandled_error", S08, ["relation"],
                   "Thêm công thức vào list qua route theo recipe_id không trả 5xx.", "Server trả 5xx."),
    "U-3069f84f": ("unhandled_error", HH_ONLY, ["other_scope"],
                   "Route theo recipe_id trên list của household khác trả 404, list không đổi.", "Server trả 5xx (list không đổi)."),
    "U-1ec6b18b": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-a99a17a2": ("object_ownership", HH_ONLY, ["other_scope", "second_account"], FOREIGN_EXP,
                   "Response 404 nhưng label setting của list household khác đã bị ghi."),
    "U-23b99c7e": ("object_ownership", HH_ONLY, ["other_scope"], FOREIGN_EXP,
                   "List của household này chứa mục do household khác thêm vào (tạo mục trả 5xx nhưng đã lưu)."),
    "U-2d301207": ("unhandled_error", LINK, ["other_scope", "relation"],
                   "Thêm một công thức hợp lệ (đọc được trong group) vào list thành công, tạo recipe reference và mục.",
                   "Server trả 5xx với công thức hợp lệ có nguyên liệu.", "ml-cross-household-shopping"),
    "U-21a05711": ("unhandled_error", LINK, ["other_scope", "relation"],
                   "Thêm một công thức hợp lệ vào list thành công cho mọi thành viên household.",
                   "Server trả 5xx với công thức hợp lệ.", "ml-cross-household-shopping"),
    "U-0c49ca21": ("unhandled_error", LINK, ["other_scope", "relation"],
                   "Thêm công thức có nguyên liệu vào list thành công, tạo mục cho từng nguyên liệu.",
                   "Server trả 5xx khi công thức có nguyên liệu và thuộc household khác.", "ml-cross-household-shopping"),
    "U-f4111c8b": ("reference_integrity", S08, ["specific_value"],
                   "Thêm công thức không tồn tại qua route theo recipe_id trả 4xx.", "Server trả 5xx."),
    "U-06733517": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-c28adc87": ("unhandled_error", LINK, ["other_scope", "relation"],
                   "Thêm công thức hợp lệ qua route theo recipe_id thành công như route hàng loạt.",
                   "Server trả 5xx với công thức hợp lệ.", "ml-cross-household-shopping"),
    "U-3b823a27": ("property_authz", HH_ONLY, ["other_scope"], MOVE_EXP, MOVE_SYM),
    "U-78574c49": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-13aa4cf2": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-5cc5e94c": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-89d923cf": ("sibling_inconsistency", ("explicit", OA, "Returns a category object with the associated recieps relating to the category"),
                   ["other_scope", "relation"],
                   "Đọc category theo slug trả mọi công thức gắn category mà người gọi thấy, như danh sách công thức lọc theo category.",
                   "Thiếu công thức của household khác cùng group dù danh sách công thức có trả."),
    "U-273bd14f": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-43cb4443": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-1dc1f9d1": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-d897b45b": ("unhandled_error", LOCK_I, ["other_scope"],
                   "Bulk action trên công thức household khác (khóa sửa chéo mặc định) bị từ chối 4xx, không đổi gì.", "Server trả 5xx."),
    "U-dd215fdc": ("unhandled_error", LOCK_I, ["other_scope"],
                   "Bulk action trên công thức household khác (khóa sửa chéo mặc định) bị từ chối 4xx, không đổi gì.", "Server trả 5xx."),
    "U-58b57ece": ("unhandled_error", LOCK_I, ["other_scope"],
                   "Bulk action trên công thức household khác (khóa sửa chéo mặc định) bị từ chối 4xx, không đổi gì.", "Server trả 5xx."),
    "U-54e95822": ("reference_integrity", S08, ["specific_value", "relation"],
                   "Bulk action có slug không tồn tại bị từ chối 4xx và không ghi phần nào của request.",
                   "Server trả 5xx và công thức hợp lệ trong cùng request đã bị ghi."),
    "U-f8833ba5": ("sibling_inconsistency", LOCK, ["prior_state", "second_account"], LOCK_EXP, LOCK_SYM),
    "U-754ac80d": ("sibling_inconsistency", LOCK, ["prior_state", "second_account"], LOCK_EXP, LOCK_SYM),
    "U-f0636d20": ("sibling_inconsistency", LOCK, ["prior_state", "second_account"], LOCK_EXP, LOCK_SYM),
    "U-a75f9bb1": ("sibling_inconsistency", LOCK, ["prior_state", "second_account"], LOCK_EXP, LOCK_SYM),
    "U-211bffa8": ("sibling_inconsistency", LOCK, ["prior_state", "second_account"], LOCK_EXP, LOCK_SYM),
    "U-c14a6545": ("sibling_inconsistency", LOCK, ["prior_state", "second_account"], LOCK_EXP, LOCK_SYM),
    "U-18eac1ca": ("sibling_inconsistency", LOCK_I, ["other_scope", "prior_state"],
                   "Bulk delete công thức household khác (khóa sửa chéo) bị từ chối 403 như DELETE từng công thức.",
                   "Trả 200 rỗng dù không xóa gì: không báo lỗi cho thao tác bị chặn."),
    "U-63ec8c30": ("sibling_inconsistency", LOCK, ["prior_state", "second_account"], LOCK_EXP, LOCK_SYM),
    "U-e7deb353": ("unhandled_error", S08, ["second_account"],
                   "Sửa bình luận của người khác (không phải admin) bị từ chối 403, bình luận không đổi.", "Server trả 5xx."),
    "U-ba5a549f": ("unhandled_error", S08, ["second_account"],
                   "Xóa bình luận của người khác (không phải admin) bị từ chối 403, bình luận còn.", "Server trả 5xx."),
    "U-0cf71f57": ("unhandled_error", S08, ["second_account", "other_scope"],
                   "Sửa bình luận của người khác bị từ chối 4xx, bình luận không đổi.", "Server trả 5xx."),
    "U-f1f3115d": ("unhandled_error", S08, ["second_account", "other_scope"],
                   "Xóa bình luận của người khác bị từ chối 4xx, bình luận còn.", "Server trả 5xx."),
    "U-cb658c56": ("unhandled_error", S08, ["specific_value"],
                   "Đọc bình luận của công thức không tồn tại (slug không khớp) trả 404.", "Server trả 5xx."),
    "U-b560447c": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-43a25b4f": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-fdc25a0a": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-70022437": ("role_check_missing", ORG, ["second_account"], K3_EXP, K3_SYM),
    "U-ee2b6313": ("unhandled_error", ("implicit", OA, "CreateIngredientFood required: [name]; id: anyOf uuid4 | null"),
                   ["specific_value"],
                   "Sửa food với body hợp lệ theo spec (không có id) thành công, đọc lại thấy giá trị mới.",
                   "Trả 400 kèm lỗi NOT NULL của cơ sở dữ liệu, không ghi gì."),
}


def main():
    cards = json.loads(F.read_text())
    taxonomy = json.loads((ROOT / "eval" / "bench" / "taxonomy.json").read_text())
    ids = [c["id"] for c in cards]
    assert set(ids) == set(FILL), (set(ids) ^ set(FILL))
    for c in cards:
        dc, (lvl, src, q), tn, exp, sym, *same = FILL[c["id"]]
        assert dc in taxonomy["defect_classes"], dc
        assert set(tn) <= set(taxonomy["trigger_needs"]), tn
        c.update({"defect_class": dc, "doc_basis": {"level": lvl, "source": src, "quote": q}, "trigger_needs": tn,
                  "expected": exp, "symptom": sym})
        if same:
            c["same_as"] = same[0]
    F.write_text(json.dumps(cards, ensure_ascii=False, indent=1) + "\n")
    from collections import Counter
    print(len(cards), Counter(c["doc_basis"]["level"] for c in cards), sum("same_as" in c for c in cards))


if __name__ == "__main__":
    main()
