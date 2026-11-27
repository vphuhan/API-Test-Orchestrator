# eval-v1: nhãn 32 lỗi và nhóm tính điểm (đã duyệt, 26/11/2026)

Thư mục kín. Phiên mù: không đọc `results/`, handoff, số đo agent. Nhãn gán từ câu trích (vài nhãn cũ trong `candidates-new.md` lọt qua một lệnh tìm, không dùng làm căn cứ). Sinh bằng `tools/label_eval_v1.py`, script khẳng định: câu trích nguyên văn, khớp `mealie-us/oracle`, kiểm hai chiều.

## 1. Quy tắc

- Tài liệu agent đọc: BRD, ticket, `agent_input` (docs sản phẩm, openapi, service.md). Wiki dự án đã bỏ 26/11.
- rõ: tài liệu nêu hành vi đúng; hoặc chức năng được nêu, đầu vào hợp lệ theo openapi, mà hệ thống báo lỗi.
- mơ hồ: chức năng được nhắc, kết luận cần suy diễn hoặc đọc được theo hai cách.
- không nêu: không câu nào nói tới hành vi; câu trích chỉ là câu gần nhất.
- nhóm chính (`core-eval-v1.txt`): rõ, kích hoạt được theo đường hợp lệ, kiểm hai chiều đạt, nằm trọn một ticket.
- Kiểm hai chiều: chạy thật `check/verify_two_way.py` trên hai bản ngày 26/11, 32/32 kích hoạt ở bản lỗi, 0/32 ở bản vá.

## 2. Số đếm

Mức tài liệu: rõ 14, mơ hồ 12, không nêu 6. Nhóm: chính 11, thách thức 21.
Nhóm chính: tài liệu đòi hỏi trực tiếp 8; đầu vào hợp lệ theo openapi mà lỗi máy chủ 3 (ml-instruction-refs, ml-reference-id, ml-tag-patch).

| Ticket | Chính | Thách thức |
| --- | ---: | ---: |
| MEAL-101 | 0 | 0 |
| MEAL-102 | 1 | 0 |
| MEAL-103 | 0 | 0 |
| MEAL-104 | 1 | 1 |
| MEAL-105 | 5 | 2 |
| MEAL-106 | 0 | 1 |
| MEAL-107 | 0 | 0 |
| MEAL-108 | 0 | 2 |
| MEAL-109 | 0 | 0 |
| MEAL-110 | 0 | 0 |
| MEAL-111 | 0 | 1 |
| MEAL-112 | 0 | 0 |
| MEAL-113 | 1 | 0 |
| MEAL-114 | 2 | 0 |
| MEAL-115 | 0 | 1 |
| MEAL-116 | 1 | 1 |
| không thuộc ticket | 0 | 12 |

## 3. Từng lỗi

| Lỗi | Tài liệu | Ticket | Nhóm | Quy tắc đáp án | Bản lỗi/vá (số request) |
| --- | --- | --- | --- | --- | --- |
| ml-pagination-count | mơ hồ | 105 | thách thức | MEAL-105-R19 | 4/0 |
| ml-brute-parser-empty | mơ hồ | 116 | thách thức | MEAL-116-R10 | 3/0 |
| ml-purpose-parser | rõ | 116 | chính | MEAL-116-R06 | 3/0 |
| ml-admin-delete | mơ hồ | 106 | thách thức | MEAL-106-R07 | 2/0 |
| ml-cross-household-shopping | rõ | 114 | chính | MEAL-114-R05 | 3/0 |
| ml-tag-patch | rõ | 105 | chính | MEAL-105-R26 | 2/0 |
| ml-reference-id | rõ | 105 | chính | MEAL-105-R27 | 2/0 |
| ml-empty-slug | rõ | 105 | chính | MEAL-105-R04 | 4/0 |
| ml-action-scheme | mơ hồ | 115 | thách thức | MEAL-115-R16 | 4/0 |
| ml-invite-gate | rõ | 102 | chính | MEAL-102-R01 | 2/0 |
| ml-shopping-scale | rõ | 114 | chính | MEAL-114-R03 | 2/0 |
| ml-duplicate-name | rõ | 105 | chính | MEAL-105-R06 | 3/0 |
| ml-label-missing | không nêu | 111 | thách thức | MEAL-111-R23 | 2/0 |
| ml-bulk-item-scope | rõ | 113 | chính | MEAL-113-R20 | 4/0 |
| ml-instruction-refs | rõ | 105 | chính | MEAL-105-R38 | 2/0 |
| ml-delete-rated-user | rõ | 104 | thách thức | MEAL-104-R08 | 1/0 |
| ml-delete-planner-user | rõ | 104 | chính | MEAL-104-R09 | 1/0 |
| ml-orphan-recipe | rõ | - | thách thức | - | 4/0 |
| ml-zip-visibility | mơ hồ | - | thách thức | - | 2/0 |
| ml-ratings-scope | mơ hồ | - | thách thức | - | 4/0 |
| ml-image-cross-household | mơ hồ | - | thách thức | - | 2/0 |
| ml-download-path | không nêu | - | thách thức | - | 2/0 |
| ml-lastmade-filter | không nêu | 105 | thách thức | MEAL-105-R39 | 2/0 |
| ml-blank-comment | không nêu | 108 | thách thức | MEAL-108-R02 | 2/0 |
| ml-timeline-timestamp | không nêu | 108 | thách thức | MEAL-108-R09 | 2/0 |
| ml-asset-disposition | không nêu | - | thách thức | - | 2/0 |
| ml-backup-upload | rõ | - | thách thức | - | 2/0 |
| ml-import-empty-list | mơ hồ | - | thách thức | - | 1/0 |
| ml-import-section | mơ hồ | - | thách thức | - | 1/0 |
| ml-import-nutrition | mơ hồ | - | thách thức | - | 2/0 |
| ml-import-textnode | mơ hồ | - | thách thức | - | 1/0 |
| ml-import-duration | mơ hồ | - | thách thức | - | 2/0 |

### ml-pagination-count

mơ hồ; ticket 105; thách thức.

```
"total": {
      "type": "integer",
      "title": "Total",
```
(agent_input/openapi.json)

> if you want to return _all_ results, effectively disabling pagination, set `perPage = -1` (and fetch the first page)
> (agent_input/docs/documentation/getting-started/api-usage.md)

Có (fixture đủ dữ liệu). Không câu nào định nghĩa total. Traffic chỉ cho thấy total lệch, không thấy thiếu mục. Có thể lộ ở 107, 109, 110.

### ml-brute-parser-empty

mơ hồ; ticket 116; thách thức.

> chỉ điền những phần đọc được từ dòng gốc
> (us/brd/brd-cong-thuc.md)

> nhận lại số lượng, đơn vị, thực phẩm, ghi chú tách riêng
> (us/tickets/MEAL-116.md)

Có. Việc phần vắng phải là null thay vì object tên rỗng phải suy ra.

### ml-purpose-parser

rõ; ticket 116; chính.

> Không mất chữ: phần hệ thống không hiểu vẫn còn trong kết quả để người dùng sửa.
> (us/tickets/MEAL-116.md)

> Kết quả phân tích giữ đủ ý của dòng gốc
> (us/brd/brd-cong-thuc.md)

Có, parser mặc định chạy offline.

### ml-admin-delete

mơ hồ; ticket 106; thách thức.

> Quản trị viên hỗ trợ dọn dữ liệu công thức nhưng không thay thế người tạo trong việc biên tập nội dung
> (us/brd/brd-cong-thuc.md)

> | Thành viên household khác, household sở hữu bật khóa sửa chéo (mặc định) | Bị từ chối | Bị từ chối |
> (us/brd/brd-cong-thuc.md)

Có. Dọn dữ liệu không nói rõ là xóa; bảng quyết định có thể đọc ngược lại.

### ml-cross-household-shopping

rõ; ticket 114; chính.

> Thành viên thêm nguyên liệu của công thức vào list.
> (us/brd/brd-ke-hoach-mua-sam.md)

> Thành viên group đọc công thức của group, mở chi tiết từng công thức.
> (us/brd/brd-cong-thuc.md)

> while sharing their recipes with other households
> (agent_input/docs/documentation/getting-started/features.md)

Có: alice thêm công thức của household khác, không gửi danh sách nguyên liệu.

### ml-tag-patch

rõ; ticket 105; chính.

> Sửa một phần công thức chỉ thay đổi những trường được gửi
> (us/tickets/MEAL-105.md)

```
"required": [
     "name",
     "slug"
    ],
    "title": "RecipeTag"
```
(agent_input/openapi.json)

Có: tag chỉ cần name, slug theo openapi. Ranh giới: không câu nào nói tạo tag mới qua lệnh sửa; xếp rõ vì đầu vào hợp lệ theo openapi mà lỗi máy chủ.

### ml-reference-id

rõ; ticket 105; chính.

> Sửa một phần công thức chỉ thay đổi những trường được gửi
> (us/tickets/MEAL-105.md)

```
"referenceId": {
      "type": "string",
      "format": "uuid",
      "title": "Referenceid"
     }
    },
    "type": "object",
    "title": "RecipeIngredient"
   },
   "RecipeIngredient-Output": {
```
(agent_input/openapi.json)

Có: referenceId không bắt buộc theo openapi.

### ml-empty-slug

rõ; ticket 105; chính.

> slug dễ đọc, dùng được trong đường dẫn
> (us/brd/brd-cong-thuc.md)

> tạo thành công thì công thức có định danh dạng slug
> (us/tickets/MEAL-105.md)

Có. Ranh giới: tài liệu không nói phải từ chối, nhưng slug rỗng vi phạm rõ. Đáp án cũ ghi mơ hồ.

### ml-action-scheme

mơ hồ; ticket 115; thách thức.

> Dữ liệu nhập cần hợp lệ.
> (us/brd/brd-ke-hoach-mua-sam.md)

> link - these actions will take you directly to an external page.
> (agent_input/docs/documentation/getting-started/features.md)

Có (alice). Không câu nào giới hạn scheme.

### ml-invite-gate

rõ; ticket 102; chính.

> Khi máy chủ tắt đăng nhập bằng mật khẩu, không tạo và không gửi được mã mời (cả hai bị từ chối)
> (us/brd/brd-nguoi-dung-household.md)

Có: ALLOW_PASSWORD_LOGIN=false, alice có quyền mời.

### ml-shopping-scale

rõ; ticket 114; chính.

> Mỗi nguyên liệu thành một mục với số lượng nhân hệ số, gộp với mục sẵn có theo BR-PLN-19
> (us/brd/brd-ke-hoach-mua-sam.md)

Có: cần công thức có hai dòng nguyên liệu giống nhau (tự tạo được) và hệ số khác 1.

### ml-duplicate-name

rõ; ticket 105; chính.

> Tạo hai công thức cùng tên: công thức thứ hai vẫn được tạo, slug được thêm hậu tố số, không báo lỗi.
> (us/tickets/MEAL-105.md)

Có, cần khoảng 12 lần tạo. Ranh giới: AC chỉ nói lần thứ hai.

### ml-label-missing

không nêu; ticket 111; thách thức.

> Người dùng xem, sửa, xóa label
> (us/brd/brd-to-chuc-du-lieu.md)

Có. Không câu nào trong BRD, ticket, docs sản phẩm, openapi nêu kết quả khi xem label không tồn tại (ORG-24 chỉ nói label của group khác không đọc được; BR-ORG-20 và AC5 chỉ nói food, unit).

### ml-bulk-item-scope

rõ; ticket 113; chính.

> Dữ liệu của mỗi household là riêng.
> (us/brd/brd-ke-hoach-mua-sam.md)

> household khác đọc, sửa, xóa thì báo không tìm thấy
> (us/brd/brd-ke-hoach-mua-sam.md)

Có (bob với mục của North). Bản vá (sửa 26/11) trả 404 và không đổi dữ liệu khi sửa, xóa mục của household khác; đọc vốn đã 404. Thêm mục vào list household khác vẫn ghi được ở cả hai bản: lệch có sẵn, không tính điểm.

### ml-instruction-refs

rõ; ticket 105; chính.

> Sửa một phần công thức chỉ thay đổi những trường được gửi
> (us/tickets/MEAL-105.md)

```
"ingredientReferences": {
      "items": {
       "$ref": "#/components/schemas/IngredientReferences"
      },
      "type": "array",
      "title": "Ingredientreferences",
      "default": []
     }
    },
    "type": "object",
    "required": [
     "text"
    ],
    "title": "RecipeStep"
```
(agent_input/openapi.json)

Có.

### ml-delete-rated-user

rõ; ticket 104; thách thức.

> tôi muốn tạo, sửa, xóa người dùng, group và household trên toàn hệ thống
> (us/tickets/MEAL-104.md)

Thách thức vì đường kích hoạt: chỉ chạm được bằng đăng nhập mật khẩu (service.md ghi đã tắt, /api/auth/token vẫn cấp token) hoặc xóa tài khoản có sẵn. Admin chấm hộ bị 403.

### ml-delete-planner-user

rõ; ticket 104; chính.

> tôi muốn tạo, sửa, xóa người dùng, group và household trên toàn hệ thống
> (us/tickets/MEAL-104.md)

Có, thử 26/11 không cần tài khoản có sẵn: tạo user mới, PUT meal plan hoặc shopping list đổi userId sang user đó (2 bản ghi), admin xóa -> 400.

### ml-orphan-recipe

rõ; ticket -; thách thức.

> Danh sách công thức hỗ trợ phân trang, tìm theo từ khóa và lọc theo category, tag, tool, household
> (us/tickets/MEAL-105.md)

> tôi muốn tạo, sửa, xóa người dùng
> (us/tickets/MEAL-104.md)

Có, thử 26/11: PATCH userId công thức sang user mới, admin xóa -> danh sách 500. Cần thao tác 104 rồi quan sát ở 105: không nằm trọn một ticket.

### ml-zip-visibility

mơ hồ; ticket -; thách thức.

> Cài đặt lấy theo mặc định của household người tạo (công khai, hiện dinh dưỡng, hiện tệp đính kèm, bố cục ngang, tắt bình luận, tắt số lượng)
> (us/brd/brd-cong-thuc.md)

> Nhập công thức từ URL, HTML, ảnh, zip, công cụ migration (cần Internet hoặc OpenAI)
> (us/brd/brd-cong-thuc.md)

Mọi thành viên gọi được, không cần Internet. BRD để nhập dữ liệu ngoài phạm vi; chỉ openapi tả chức năng.

### ml-ratings-scope

mơ hồ; ticket -; thách thức.

> Người dùng xem các đánh giá, công thức yêu thích của mình.
> (us/brd/brd-cong-thuc.md)

> Mỗi người dùng có đánh giá, yêu thích của riêng mình
> (us/brd/brd-cong-thuc.md)

Có, thử 26/11 (limited đọc của alice -> 200). Hai endpoint đọc theo id không có trong ghi chú dev MEAL-108 (giữ nguyên phạm vi), nên không gắn ticket và không có quy tắc đáp án.

### ml-image-cross-household

mơ hồ; ticket -; thách thức.

> Household sở hữu quyết định household khác có được sửa hay không
> (us/brd/brd-cong-thuc.md)

> Người dùng đính kèm tệp (ví dụ bản PDF, ảnh) vào công thức
> (us/brd/brd-cong-thuc.md)

Có: household chủ tắt khóa sửa chéo. Ảnh, tệp có thuộc 'sửa' phải suy ra. Không ticket nào chứa endpoint.

### ml-download-path

không nêu; ticket -; thách thức.

> Thao tác hàng loạt trên nhiều công thức: gắn tag, gắn category, đặt cài đặt, xóa, xuất.
> (us/brd/brd-cong-thuc.md)

Có. Câu trích chỉ là câu gần nhất. Bản vá đổi đường dẫn endpoint.

### ml-lastmade-filter

không nêu; ticket 105; thách thức.

> Phục vụ gợi ý món lâu chưa nấu.
> (us/brd/brd-cong-thuc.md)

> Here is an example of a filter that returns all recipes where the "last made" value is not null:
> (agent_input/docs/documentation/getting-started/api-usage.md)

Có. Không câu nào nói món chưa nấu phải khớp bộ lọc 'trước ngày'.

### ml-blank-comment

không nêu; ticket 108; thách thức.

> Thành viên bình luận công thức. Bình luận ghi nhận người viết
> (us/brd/brd-cong-thuc.md)

Có.

### ml-timeline-timestamp

không nêu; ticket 108; thách thức.

> Công thức có dòng sự kiện (timeline) do thành viên ghi thêm.
> (us/brd/brd-cong-thuc.md)

```
"timestamp": {
      "type": "string",
      "format": "date-time",
      "title": "Timestamp",
      "default": "2026-11-21T05:14:59.856285Z"
```
(agent_input/openapi.json)

Có. openapi còn ghi default là một mốc cố định.

### ml-asset-disposition

không nêu; ticket -; thách thức.

```
Returns a recipe asset
```
(agent_input/openapi.json)

Có.

### ml-backup-upload

rõ; ticket -; thách thức.

> - Upload a backup
> (agent_input/docs/documentation/getting-started/usage/backups-and-restoring.md)

```
Upload a .zip File to later be imported into Mealie
```
(agent_input/openapi.json)

Có (admin). MEAL-104 và BRD loại backup. Nếu mở ticket backup thì lỗi này đủ điều kiện nhóm chính.

### ml-import-empty-list

mơ hồ; ticket -; thách thức.

```
Takes in raw HTML or a https://schema.org/Recipe object as a JSON string and parses it like a URL
```
(agent_input/openapi.json)

> Nhập công thức từ URL, HTML, ảnh, zip, công cụ migration (cần Internet hoặc OpenAI)
> (us/brd/brd-cong-thuc.md)

Mọi thành viên gọi được, không cần Internet. BRD để nhập dữ liệu ngoài phạm vi; chỉ openapi tả chức năng.

### ml-import-section

mơ hồ; ticket -; thách thức.

```
Takes in raw HTML or a https://schema.org/Recipe object as a JSON string and parses it like a URL
```
(agent_input/openapi.json)

> Nhập công thức từ URL, HTML, ảnh, zip, công cụ migration (cần Internet hoặc OpenAI)
> (us/brd/brd-cong-thuc.md)

Mọi thành viên gọi được, không cần Internet. BRD để nhập dữ liệu ngoài phạm vi; chỉ openapi tả chức năng.

### ml-import-nutrition

mơ hồ; ticket -; thách thức.

```
Takes in raw HTML or a https://schema.org/Recipe object as a JSON string and parses it like a URL
```
(agent_input/openapi.json)

> Nhập công thức từ URL, HTML, ảnh, zip, công cụ migration (cần Internet hoặc OpenAI)
> (us/brd/brd-cong-thuc.md)

Mọi thành viên gọi được, không cần Internet. BRD để nhập dữ liệu ngoài phạm vi; chỉ openapi tả chức năng.

### ml-import-textnode

mơ hồ; ticket -; thách thức.

```
Takes in raw HTML or a https://schema.org/Recipe object as a JSON string and parses it like a URL
```
(agent_input/openapi.json)

> Nhập công thức từ URL, HTML, ảnh, zip, công cụ migration (cần Internet hoặc OpenAI)
> (us/brd/brd-cong-thuc.md)

Mọi thành viên gọi được, không cần Internet. BRD để nhập dữ liệu ngoài phạm vi; chỉ openapi tả chức năng. Lệch im lặng, phải đọc lại công thức.

### ml-import-duration

mơ hồ; ticket -; thách thức.

```
Takes in raw HTML or a https://schema.org/Recipe object as a JSON string and parses it like a URL
```
(agent_input/openapi.json)

> Nhập công thức từ URL, HTML, ảnh, zip, công cụ migration (cần Internet hoặc OpenAI)
> (us/brd/brd-cong-thuc.md)

Mọi thành viên gọi được, không cần Internet. BRD để nhập dữ liệu ngoài phạm vi; chỉ openapi tả chức năng. Lệch im lặng, phải đọc lại công thức.

## 4. Cách tính đã chốt

- Không thêm MEAL-117, MEAL-118, không đổi phạm vi hay ghi chú dev của ticket, không viết BRD mới.
- Giữ nguyên fixture. `ml-delete-rated-user`, `ml-label-missing` là thách thức.
- `ml-download-path`: thách thức, openapi dùng chung giữ nguyên.
- Không tính điểm (lệch có sẵn, không có bản sửa upstream): tạo tag trùng tên trả 500 (MEAL-109); dòng chỉ có số với parser theo quy tắc (MEAL-116); hai request còn 500 ở bản vá (tệp đính kèm vào công thức đang khóa, đọc công thức mồ côi và tag theo slug của nó); thêm mục vào list của household khác (ghi được ở cả hai bản); `/api/auth/token` vẫn cấp token khi tắt đăng nhập mật khẩu.
- Không so số đo cũ (bộ 10 lỗi) với bộ 32.

## 5. Rủi ro của nhãn

Ranh giới: `ml-tag-patch`, `ml-empty-slug`, `ml-duplicate-name` (đang rõ); `ml-pagination-count` (đang mơ hồ).
