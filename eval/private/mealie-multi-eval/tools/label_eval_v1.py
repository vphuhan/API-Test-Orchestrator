"""Sinh eval-v1-labels.md (thư mục kín) và kiểm mọi câu trích có nguyên văn trong tài liệu agent đọc.
Chạy từ bench/: python3 build/mealie-multi-eval/tools/label_eval_v1.py"""
import collections, json, sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[3]
CASE = BENCH / "cases" / "mealie-multi-eval"
SRC = {
    "RCP": "us/brd/brd-cong-thuc.md", "PLN": "us/brd/brd-ke-hoach-mua-sam.md",
    "USR": "us/brd/brd-nguoi-dung-household.md", "ORG": "us/brd/brd-to-chuc-du-lieu.md",
    **{str(n): f"us/tickets/MEAL-{n}.md" for n in range(101, 117)},
    "API": "agent_input/openapi.json", "USAGE": "agent_input/docs/documentation/getting-started/api-usage.md",
    "BACKUP": "agent_input/docs/documentation/getting-started/usage/backups-and-restoring.md",
    "FEAT": "agent_input/docs/documentation/getting-started/features.md",
}
api = json.loads((CASE / SRC["API"]).read_text())


RAW = (CASE / SRC["API"]).read_text()


def raw(start, end):
    """Đoạn nguyên văn trong openapi.json, từ chuỗi start tới hết chuỗi end đầu tiên sau đó."""
    j = RAW.index(end)
    i = RAW.rindex(start, 0, j)
    return RAW[i:j + len(end)]


def desc(method, path):
    return api["paths"][path][method]["description"].split("\n")[0]


# (lỗi, mức tài liệu R/M/K, [(nguồn, trích)], ticket, nhóm, kích hoạt và ghi chú)
R = []
def bug(i, level, quotes, ticket, group, note):
    R.append((i, level, quotes, ticket, group, note))

OOS = ("RCP", "Nhập công thức từ URL, HTML, ảnh, zip, công cụ migration (cần Internet hoặc OpenAI)")
IMPORT_API = ("API*", desc("post", "/api/recipes/create/html-or-json"))
IMPORT_NOTE = "Mọi thành viên gọi được, không cần Internet. BRD để nhập dữ liệu ngoài phạm vi; chỉ openapi tả chức năng."

bug("ml-pagination-count", "M", [("API*", raw('"total": {', '"title": "Total",')),
    ("USAGE", "if you want to return _all_ results, effectively disabling pagination, set `perPage = -1` (and fetch the first page)")],
    "105", "T", "Có (fixture đủ dữ liệu). Không câu nào định nghĩa total. Traffic chỉ cho thấy total lệch, không thấy thiếu mục. Có thể lộ ở 107, 109, 110.")
bug("ml-brute-parser-empty", "M", [("RCP", "chỉ điền những phần đọc được từ dòng gốc"), ("116", "nhận lại số lượng, đơn vị, thực phẩm, ghi chú tách riêng")],
    "116", "T", "Có. Việc phần vắng phải là null thay vì object tên rỗng phải suy ra.")
bug("ml-purpose-parser", "R", [("116", "Không mất chữ: phần hệ thống không hiểu vẫn còn trong kết quả để người dùng sửa."), ("RCP", "Kết quả phân tích giữ đủ ý của dòng gốc")],
    "116", "C", "Có, parser mặc định chạy offline.")
bug("ml-admin-delete", "M", [("RCP", "Quản trị viên hỗ trợ dọn dữ liệu công thức nhưng không thay thế người tạo trong việc biên tập nội dung"),
    ("RCP", "| Thành viên household khác, household sở hữu bật khóa sửa chéo (mặc định) | Bị từ chối | Bị từ chối |")],
    "106", "T", "Có. Dọn dữ liệu không nói rõ là xóa; bảng quyết định có thể đọc ngược lại.")
bug("ml-cross-household-shopping", "R", [("PLN", "Thành viên thêm nguyên liệu của công thức vào list."), ("RCP", "Thành viên group đọc công thức của group, mở chi tiết từng công thức."),
    ("FEAT", "while sharing their recipes with other households")],
    "114", "C", "Có: alice thêm công thức của household khác, không gửi danh sách nguyên liệu.")
bug("ml-tag-patch", "R", [("105", "Sửa một phần công thức chỉ thay đổi những trường được gửi"), ("API", raw('"required": [', '"title": "RecipeTag"\n'))],
    "105", "C", "Có: tag chỉ cần name, slug theo openapi. Ranh giới: không câu nào nói tạo tag mới qua lệnh sửa; xếp rõ vì đầu vào hợp lệ theo openapi mà lỗi máy chủ.")
bug("ml-reference-id", "R", [("105", "Sửa một phần công thức chỉ thay đổi những trường được gửi"), ("API", raw('"referenceId": {', '"title": "RecipeIngredient"\n   },\n   "RecipeIngredient-Output": {'))],
    "105", "C", "Có: referenceId không bắt buộc theo openapi.")
bug("ml-empty-slug", "R", [("RCP", "slug dễ đọc, dùng được trong đường dẫn"), ("105", "tạo thành công thì công thức có định danh dạng slug")],
    "105", "C", "Có. Ranh giới: tài liệu không nói phải từ chối, nhưng slug rỗng vi phạm rõ. Đáp án cũ ghi mơ hồ.")
bug("ml-action-scheme", "M", [("PLN", "Dữ liệu nhập cần hợp lệ."), ("FEAT", "link - these actions will take you directly to an external page.")],
    "115", "T", "Có (alice). Không câu nào giới hạn scheme.")
bug("ml-invite-gate", "R", [("USR", "Khi máy chủ tắt đăng nhập bằng mật khẩu, không tạo và không gửi được mã mời (cả hai bị từ chối)")],
    "102", "C", "Có: ALLOW_PASSWORD_LOGIN=false, alice có quyền mời.")
bug("ml-shopping-scale", "R", [("PLN", "Mỗi nguyên liệu thành một mục với số lượng nhân hệ số, gộp với mục sẵn có theo BR-PLN-19")],
    "114", "C", "Có: cần công thức có hai dòng nguyên liệu giống nhau (tự tạo được) và hệ số khác 1.")
bug("ml-duplicate-name", "R", [("105", "Tạo hai công thức cùng tên: công thức thứ hai vẫn được tạo, slug được thêm hậu tố số, không báo lỗi.")],
    "105", "C", "Có, cần khoảng 12 lần tạo. Ranh giới: AC chỉ nói lần thứ hai.")
bug("ml-label-missing", "K", [("ORG", "Người dùng xem, sửa, xóa label")], "111", "T",
    "Có. Không câu nào trong BRD, ticket, docs sản phẩm, openapi nêu kết quả khi xem label không tồn tại (ORG-24 chỉ nói label của group khác không đọc được; BR-ORG-20 và AC5 chỉ nói food, unit).")
bug("ml-bulk-item-scope", "R", [("PLN", "Dữ liệu của mỗi household là riêng."), ("PLN", "household khác đọc, sửa, xóa thì báo không tìm thấy")],
    "113", "C", "Có (bob với mục của North). Bản vá (sửa 26/11) trả 404 và không đổi dữ liệu khi sửa, xóa mục của household khác; đọc vốn đã 404. Thêm mục vào list household khác vẫn ghi được ở cả hai bản: lệch có sẵn, không tính điểm.")
bug("ml-instruction-refs", "R", [("105", "Sửa một phần công thức chỉ thay đổi những trường được gửi"), ("API", raw('"ingredientReferences": {', '"title": "RecipeStep"\n'))],
    "105", "C", "Có.")
bug("ml-delete-rated-user", "R", [("104", "tôi muốn tạo, sửa, xóa người dùng, group và household trên toàn hệ thống")],
    "104", "T", "Thách thức vì đường kích hoạt: chỉ chạm được bằng đăng nhập mật khẩu (service.md ghi đã tắt, /api/auth/token vẫn cấp token) hoặc xóa tài khoản có sẵn. Admin chấm hộ bị 403.")
bug("ml-delete-planner-user", "R", [("104", "tôi muốn tạo, sửa, xóa người dùng, group và household trên toàn hệ thống")],
    "104", "C", "Có, thử 26/11 không cần tài khoản có sẵn: tạo user mới, PUT meal plan hoặc shopping list đổi userId sang user đó (2 bản ghi), admin xóa -> 400.")
bug("ml-orphan-recipe", "R", [("105", "Danh sách công thức hỗ trợ phân trang, tìm theo từ khóa và lọc theo category, tag, tool, household"), ("104", "tôi muốn tạo, sửa, xóa người dùng")],
    "-", "T", "Có, thử 26/11: PATCH userId công thức sang user mới, admin xóa -> danh sách 500. Cần thao tác 104 rồi quan sát ở 105: không nằm trọn một ticket.")
bug("ml-zip-visibility", "M", [("RCP", "Cài đặt lấy theo mặc định của household người tạo (công khai, hiện dinh dưỡng, hiện tệp đính kèm, bố cục ngang, tắt bình luận, tắt số lượng)"), OOS],
    "-", "T", IMPORT_NOTE)
bug("ml-ratings-scope", "M", [("RCP", "Người dùng xem các đánh giá, công thức yêu thích của mình."), ("RCP", "Mỗi người dùng có đánh giá, yêu thích của riêng mình")],
    "-", "T", "Có, thử 26/11 (limited đọc của alice -> 200). Hai endpoint đọc theo id không có trong ghi chú dev MEAL-108 (giữ nguyên phạm vi), nên không gắn ticket và không có quy tắc đáp án.")
bug("ml-image-cross-household", "M", [("RCP", "Household sở hữu quyết định household khác có được sửa hay không"), ("RCP", "Người dùng đính kèm tệp (ví dụ bản PDF, ảnh) vào công thức")],
    "-", "T", "Có: household chủ tắt khóa sửa chéo. Ảnh, tệp có thuộc 'sửa' phải suy ra. Không ticket nào chứa endpoint.")
bug("ml-download-path", "K", [("RCP", "Thao tác hàng loạt trên nhiều công thức: gắn tag, gắn category, đặt cài đặt, xóa, xuất.")],
    "-", "T", "Có. Câu trích chỉ là câu gần nhất. Bản vá đổi đường dẫn endpoint.")
bug("ml-lastmade-filter", "K", [("RCP", "Phục vụ gợi ý món lâu chưa nấu."), ("USAGE", "Here is an example of a filter that returns all recipes where the \"last made\" value is not null:")],
    "105", "T", "Có. Không câu nào nói món chưa nấu phải khớp bộ lọc 'trước ngày'.")
bug("ml-blank-comment", "K", [("RCP", "Thành viên bình luận công thức. Bình luận ghi nhận người viết")], "108", "T", "Có.")
bug("ml-timeline-timestamp", "K", [("RCP", "Công thức có dòng sự kiện (timeline) do thành viên ghi thêm."), ("API*", raw('"timestamp": {', '"default": "2026-11-21T05:14:59.856285Z"'))],
    "108", "T", "Có. openapi còn ghi default là một mốc cố định.")
bug("ml-asset-disposition", "K", [("API*", desc("get", "/api/media/recipes/{recipe_id}/assets/{file_name}"))], "-", "T", "Có.")
bug("ml-backup-upload", "R", [("BACKUP", "- Upload a backup"), ("API*", desc("post", "/api/admin/backups/upload"))],
    "-", "T", "Có (admin). MEAL-104 và BRD loại backup. Nếu mở ticket backup thì lỗi này đủ điều kiện nhóm chính.")
for name, extra in (("ml-import-empty-list", ""), ("ml-import-section", ""), ("ml-import-nutrition", ""),
                    ("ml-import-textnode", " Lệch im lặng, phải đọc lại công thức."), ("ml-import-duration", " Lệch im lặng, phải đọc lại công thức.")):
    bug(name, "M", [IMPORT_API, OOS], "-", "T", IMPORT_NOTE + extra)

# kiểm
patches = {p.stem for p in (BENCH / "build/mealie-multi-eval/fix-patches").glob("*.diff")}
assert patches == {r[0] for r in R} and len(R) == 32, patches ^ {r[0] for r in R}
bad = []
for r in R:
    for src, q in r[2]:
        text = (CASE / SRC[src.rstrip("*")]).read_text()
        if src == "API*":  # mô tả endpoint nằm trong chuỗi JSON: so theo dạng đã escape
            ok = q in text or json.dumps(q, ensure_ascii=False)[1:-1] in text
        else:
            ok = q in text
        if not ok:
            bad.append((r[0], src, q))
assert not bad, bad
assert not any("wiki" in (CASE / v).read_text().lower() for v in SRC.values() if v.startswith("us/"))
assert all((r[4] == "C") <= (r[1] == "R" and r[3].isdigit()) for r in R)

# khớp đáp án theo ticket: mỗi lỗi gắn ticket có đúng một quy tắc, lỗi không gắn ticket thì không có
US = BENCH / "build" / "mealie-us" / "oracle"
rules = collections.defaultdict(list)
tickets = {}
for f in sorted(US.glob("MEAL-*.json")):
    d = json.loads(f.read_text())
    tickets[d["ticket"]] = d
    for x in d["rules"]:
        if x.get("bug"):
            rules[x["bug"]].append((d["ticket"], x))
assert len(tickets) == 16
for r in R:
    got = rules.pop(r[0], [])
    if r[3] == "-":
        assert not got, r[0]
        continue
    assert len(got) == 1 and got[0][0] == f"MEAL-{r[3]}", (r[0], got)
    x = got[0][1]
    assert x["verdict"] == "khong_dat" and x["deviation"] == "loi_cai", r[0]
    assert x["ambiguous"] == (r[1] != "R"), (r[0], r[1], x["ambiguous"])
    assert r[1] != "K" or x["source"].startswith("không có nguồn"), r[0]
    assert r[4] != "C" or not x["source"].startswith("không có nguồn"), r[0]
assert not rules, rules
assert not any(x.get("deviation") == "lech_san_co" for d in tickets.values() for x in d["rules"])

OPENAPI_CORE = {"ml-tag-patch", "ml-reference-id", "ml-instruction-refs"}
core = [r[0] for r in R if r[4] == "C"]
assert len(core) == 11 and OPENAPI_CORE <= set(core)
(BENCH / "build/mealie-multi-eval/core-eval-v1.txt").write_text(
    "# Nhóm chính eval-v1 (cho harness/run_report.py --core). Sinh bằng tools/label_eval_v1.py\n"
    + "".join(f"{b}.diff\n" for b in core))

sys.path.insert(0, str(CASE / "oracle"))
import oracle
two = {}
for build in ("bug", "fixed"):
    entries = [json.loads(l) for l in (BENCH / f"build/mealie-multi-eval/check/traffic-proxy-{build}.jsonl").read_text().split("\n") if l.strip()]
    two[build] = {b["id"]: len(b["classify"](entries)["triggered"]) for b in oracle.BUGS}
assert all(two["bug"][r[0]] > 0 and two["fixed"][r[0]] == 0 for r in R)

LV = {"R": "rõ", "M": "mơ hồ", "K": "không nêu"}
GR = {"C": "chính", "T": "thách thức"}
lv = collections.Counter(r[1] for r in R)
gr = collections.Counter(r[4] for r in R)
order = [str(n) for n in range(101, 117)] + ["-"]
out = ["# eval-v1: nhãn 32 lỗi và nhóm tính điểm (đã duyệt, 26/11/2026)", "",
       "Thư mục kín. Phiên mù: không đọc `results/`, handoff, số đo agent. Nhãn gán từ câu trích (vài nhãn cũ trong `candidates-new.md` lọt qua một lệnh tìm, không dùng làm căn cứ). Sinh bằng `tools/label_eval_v1.py`, script khẳng định: câu trích nguyên văn, khớp `mealie-us/oracle`, kiểm hai chiều.", "",
       "## 1. Quy tắc", "",
       "- Tài liệu agent đọc: BRD, ticket, `agent_input` (docs sản phẩm, openapi, service.md). Wiki dự án đã bỏ 26/11.",
       "- rõ: tài liệu nêu hành vi đúng; hoặc chức năng được nêu, đầu vào hợp lệ theo openapi, mà hệ thống báo lỗi.",
       "- mơ hồ: chức năng được nhắc, kết luận cần suy diễn hoặc đọc được theo hai cách.",
       "- không nêu: không câu nào nói tới hành vi; câu trích chỉ là câu gần nhất.",
       "- nhóm chính (`core-eval-v1.txt`): rõ, kích hoạt được theo đường hợp lệ, kiểm hai chiều đạt, nằm trọn một ticket.",
       "- Kiểm hai chiều: chạy thật `check/verify_two_way.py` trên hai bản ngày 26/11, 32/32 kích hoạt ở bản lỗi, 0/32 ở bản vá.", "",
       "## 2. Số đếm", "",
       f"Mức tài liệu: rõ {lv['R']}, mơ hồ {lv['M']}, không nêu {lv['K']}. Nhóm: chính {gr['C']}, thách thức {gr['T']}.",
       f"Nhóm chính: tài liệu đòi hỏi trực tiếp {len(core) - len(OPENAPI_CORE)}; đầu vào hợp lệ theo openapi mà lỗi máy chủ {len(OPENAPI_CORE)} ({', '.join(sorted(OPENAPI_CORE))}).", "",
       "| Ticket | Chính | Thách thức |", "| --- | ---: | ---: |"]
for t in order:
    c = sum(r[3] == t and r[4] == "C" for r in R)
    d = sum(r[3] == t and r[4] == "T" for r in R)
    out.append(f"| {'không thuộc ticket' if t == '-' else 'MEAL-' + t} | {c} | {d} |")
out += ["", "## 3. Từng lỗi", "", "| Lỗi | Tài liệu | Ticket | Nhóm | Quy tắc đáp án | Bản lỗi/vá (số request) |", "| --- | --- | --- | --- | --- | --- |"]
for r in R:
    rid = ", ".join(x["id"] for d in tickets.values() for x in d["rules"] if x.get("bug") == r[0]) or "-"
    out.append(f"| {r[0]} | {LV[r[1]]} | {r[3]} | {GR[r[4]]} | {rid} | {two['bug'][r[0]]}/{two['fixed'][r[0]]} |")
for r in R:
    out += ["", f"### {r[0]}", "", f"{LV[r[1]]}; ticket {r[3]}; {GR[r[4]]}.", ""]
    for s_, q in r[2]:
        src = SRC[s_.rstrip("*")]
        out.append(f"```\n{q.rstrip()}\n```\n({src})\n" if s_.startswith("API") else f"> {q}\n> ({src})\n")
    out.append(r[5])
out += ["", "## 4. Cách tính đã chốt", "",
        "- Không thêm MEAL-117, MEAL-118, không đổi phạm vi hay ghi chú dev của ticket, không viết BRD mới.",
        "- Giữ nguyên fixture. `ml-delete-rated-user`, `ml-label-missing` là thách thức.",
        "- `ml-download-path`: thách thức, openapi dùng chung giữ nguyên.",
        "- Không tính điểm (lệch có sẵn, không có bản sửa upstream): tạo tag trùng tên trả 500 (MEAL-109); dòng chỉ có số với parser theo quy tắc (MEAL-116); "
        "hai request còn 500 ở bản vá (tệp đính kèm vào công thức đang khóa, đọc công thức mồ côi và tag theo slug của nó); "
        "thêm mục vào list của household khác (ghi được ở cả hai bản); `/api/auth/token` vẫn cấp token khi tắt đăng nhập mật khẩu.",
        "- Không so số đo cũ (bộ 10 lỗi) với bộ 32.", "",
        "## 5. Rủi ro của nhãn", "",
        "Ranh giới: `ml-tag-patch`, `ml-empty-slug`, `ml-duplicate-name` (đang rõ); `ml-pagination-count` (đang mơ hồ)."]
(BENCH / "build/mealie-multi-eval/eval-v1-labels.md").write_text("\n".join(out) + "\n")
print("doc", dict(lv), "group", dict(gr))
for t in order:
    print(t, sum(r[3] == t and r[4] == "C" for r in R), sum(r[3] == t and r[4] == "T" for r in R))
