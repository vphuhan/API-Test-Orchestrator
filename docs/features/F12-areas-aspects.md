# F12. Area vừa cỡ và skeleton unit K1 đến K6

Trạng thái: xong · Mốc: W1 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1 và 2, `docs/arch/06-workflow.md` mục 2

## 1. Mục tiêu
F04 lập area theo tag đầu tiên và chỉ sinh K3, K5. Trên spec của case 1 (247 operation) ra 54 area, cỡ từ 1 tới 20 operation (đo 28/11): 23 area dưới 5 operation, một area 20 operation. `GLOSSARY` định nghĩa area là nhóm 5 đến 15 operation. Area quá nhỏ làm task ít unit (session tốn chi phí khởi động cho ít việc); area quá lớn làm area map dài và task không chung ngữ cảnh.

W1 còn cần mọi aspect có thể sinh bằng code (`arch/05` mục 1).

## 2. Thiết kế

### 2.1. Cỡ area (`planning/areas.py`, `size`)
Đầu vào là area theo tag (F04). Hằng `MIN_OPS = 5`, `MAX_OPS = 15`.
1. **Tách** area trên `MAX_OPS`: nhóm operation theo đoạn path đầu tiên sau phần chung của area (sub-resource), xếp nhóm theo thứ tự vào các phần không quá `MAX_OPS`. Một nhóm lớn hơn `MAX_OPS` thì cắt theo thứ tự path. Id: `<area>-1`, `<area>-2`...
2. **Gộp** area dưới `MIN_OPS` cùng họ: họ là từ đầu của tag (trước dấu `:` hoặc khoảng trắng, ví dụ tag dạng `Họ: Tên`); không có thì là đoạn path đầu sau phần chung. Trong một họ, area nhỏ được xếp theo id rồi gộp lần lượt cho tới khi đủ `MIN_OPS` mà không quá `MAX_OPS`. Id: `<họ>-group-<n>`, tên liệt kê tên các area gốc.
3. Area nhỏ không có bạn cùng họ để nguyên (không gộp khác họ: khác nghiệp vụ thì gộp chỉ làm loãng ngữ cảnh).
4. Area giữ trường `parts`: danh sách id area theo tag đã gộp vào nó, để cấu hình cũ chọn area theo id tag vẫn chạy (`plan_skeleton` đổi id tag thành area chứa nó).

Kết quả tất định: cùng spec cho cùng area.

### 2.2. Thông tin schema (`planning/spec.py`)
`Operation` thêm `body_fields` (tên trường của request body, đã giải `$ref`, `allOf`, mảng) và `response_fields` (tên trường của response 2xx đầu tiên). Chỉ lấy cấp đầu, không đi sâu.

### 2.3. Aspect mới (`planning/units.py`)
| Aspect | Subject | Sinh khi | Basis |
| --- | --- | --- | --- |
| K1 Hợp đồng | operation | mọi operation | `owner: scanner` (W2 Scanner kết luận) |
| K2 Kiểm tra dữ liệu | operation | operation có request body | `fields` |
| K4 Cô lập phạm vi | resource | resource (luật K5) có trường phạm vi trong response hoặc body | `scope_fields` |
| K6 Quan hệ và toàn vẹn | resource | resource có trường tham chiếu trong body tạo hoặc sửa | `ref_fields` |

- **Trường phạm vi:** tên (bỏ `_`, chữ thường) kết thúc bằng một trong `groupid`, `orgid`, `organizationid`, `tenantid`, `workspaceid`, `teamid`, `accountid`, `projectid`, `ownerid`, `userid`, `createdby`. Danh sách chung cho dịch vụ nhiều tenant, không lấy từ case.
- **Trường tham chiếu:** tên kết thúc bằng `id` hoặc `ids` (sau khi bỏ `_`, chữ thường), khác `id`, không phải trường phạm vi.
- K7 (luật từ docs) do Analyst sinh (F13). K8 không áp dụng khi không có dấu hiệu bất đồng bộ.
- Mặc định của `plan_skeleton` vẫn là K3, K5. Cấu hình `aspects` chọn thêm. K1 chỉ nên bật khi có Scanner (W2), vì giao K1 cho Tester tốn token cho việc Schemathesis làm được.

### 2.4. Lệch kiến trúc
Không lệch. `arch/05` mục 1 nói skeleton sinh "mọi cặp (subject, aspect) áp dụng được"; luật áp dụng được ở 2.3 là heuristic trên spec, Analyst (F13) sẽ bổ sung và loại.

## 3. Tiêu chí xong
1. L0: area quá lớn bị tách, area nhỏ cùng họ được gộp, area nhỏ không bạn cùng họ giữ nguyên; mỗi operation thuộc đúng một area; tất định.
2. L0: chọn area theo id tag cũ vẫn chạy.
3. L0: K1, K2, K4, K6 đúng trên spec mẫu có `$ref`.
4. Trên spec case 1 (`tests/fixtures/specs/case1-openapi.json`): ghi số area trước và sau, phân bố cỡ, số unit theo aspect.
5. 62 test cũ vẫn đạt; không tên riêng của case trong code.

## 4. Thay đổi code
- `src/qadept/planning/spec.py`: `Operation.body_fields`, `Operation.response_fields`; `schema_fields` giải `$ref`, `allOf`, `anyOf`, `oneOf`, mảng.
- `src/qadept/planning/areas.py`: `size` (tách, gộp cùng họ, nhập area lẻ loi vào area nhỏ nhất cùng họ), `_split`, `_family`; trường `parts`.
- `src/qadept/planning/units.py`: K1, K2, K4, K6; `scope_fields`, `ref_fields`.
- `src/qadept/planning/__init__.py`: `plan_skeleton(..., sizing=False)`; khi bật, `area_ids` nhận cả id area theo tag.
- `src/qadept/cli.py`: cấu hình `area_sizing`.
- `eval/harness/qadept_run.py`: `--aspects`, `--sizing`.
- `tests/test_f12_areas.py` (mới): 4 test.

**Đổi thiết kế khi build** (đã sửa mục 2.1):
- Lần đầu tách tham lam cho ra 15 và 2 operation ở area 17 operation; đổi sang chia đều theo `ceil(n / 15)` phần.
- Lần hai tách theo thứ tự path làm collection và path chi tiết của một resource rơi vào hai phần, mất 1 unit K4 và 1 unit K5. Đổi: đoạn path là tham số thuộc nhóm của collection.
- Area nhỏ lẻ loi trong họ nhập vào area nhỏ nhất cùng họ nếu tổng không quá 15 (thêm so với thiết kế đầu, vốn để nguyên).

## 5. Kiểm thử
- **28/11, L0** (`pytest`, 0 token): 66/66 đạt (62 cũ, 4 mới).
  - `test_tach_gop_va_giu_nguyen`: area 20 operation thành 10 và 10; hai area nhỏ cùng họ gộp thành 5; area nhỏ khác họ giữ nguyên; mỗi operation thuộc đúng một area; hai lần chạy cho cùng kết quả. **Tiêu chí 1 đạt.**
  - `test_tach_giu_resource_chung_phan`: collection và path chi tiết nằm chung phần sau khi tách.
  - `test_chon_area_theo_id_tag_cu`: chọn `fam-b` ra area gộp `fam-group-1`. **Tiêu chí 2 đạt.**
  - `test_aspect_moi_tu_schema`: `$ref` và `allOf` được giải; K1 4, K2 1, K3 4, K4 1, K5 1, K6 1; basis đúng; mã unit không trùng. **Tiêu chí 3 đạt.**
- **28/11, spec case 1** (`tests/fixtures/specs/case1-openapi.json`, 247 operation, 0 token):

  | | Theo tag (F04) | Sau `size` (F12) |
  | --- | --- | --- |
  | Số area | 54 | 39 |
  | Dưới 5 operation | 25 | 3 (1, 3, 4 operation; không có bạn cùng họ) |
  | 5 đến 15 | 28 | 36 |
  | Trên 15 | 1 (17) | 0 (tách 10 và 7) |

  Unit theo aspect khi bật cả sáu: K1 247, K2 96, K3 216, K4 17, K5 22, K6 10; tổng 608. Số K4, K5 như nhau trước và sau `size`. **Tiêu chí 4 đạt.**
  - Lần đếm đầu (K6 6) dùng danh sách hậu tố phạm vi có một tên em đã thấy trong spec của case. Đã bỏ tên đó theo quy tắc chống overfit; K4 không đổi (17), K6 tăng lên 10 vì trường đó giờ được tính là tham chiếu.
- **Tiêu chí 5 đạt:** 62 test cũ đạt; `test_no_case_names` đạt.

## 6. Đánh giá theo phần
- **Gộp và tách:** đúng trên L0 và trên spec thật. Giới hạn: "họ" lấy từ từ đầu của tag, nên gộp được khi spec đặt tag dạng `Họ: Tên`; spec khác cách đặt tag sẽ gộp ít hơn. Gộp theo họ đôi khi ghép hai nghiệp vụ không gần nhau (lời mời vào household nhập vào luật thực đơn của household). Analyst (F13) nên được sửa area map.
- **K2:** 96 unit, đúng là operation có body. Phần lớn nên do Scanner kết luận (W2); giao hết cho Tester sẽ tốn.
- **K4:** 17 resource có trường phạm vi. Danh sách hậu tố là chung cho dịch vụ nhiều tenant; dịch vụ dùng tên khác (ví dụ `realm`) sẽ bị sót.
- **K6:** chỉ 10 resource, vì luật chỉ xét trường tham chiếu dạng `...Id` trong body. Quan hệ lồng (mảng object con) không được nhận. Đây là chỗ yếu nhất, cần Analyst.
- **K1:** sinh được nhưng chưa nên bật khi chưa có Scanner.
- **L2 với K4 (L2h, 28/11, `docs/features/F08-tester-prompt.md` mục 9):** 3 unit K4, 2 `blocked`, 1 `passed`, không finding. Basis `scope_fields` chỉ có `groupId` nên Tester đi sai phạm vi (cần tài khoản group khác). K4 skeleton hữu ích ít hơn K4 của Analyst; nên ghi basis là đoán, hoặc để Analyst sửa trường phạm vi.

## 7. Còn mở
- Code review 28/11: area nhận thêm area lẻ loi giữ id cũ nhưng đổi danh sách operation; ledger đã lập area đó theo tag (trước khi bật `area_sizing`) sẽ không cập nhật operation (`area.created` là `INSERT OR IGNORE`). Chỉ ảnh hưởng khi bật sizing trên ledger cũ.
- Ngưỡng 5 và 15 lấy từ `GLOSSARY`, chưa đo. E1 (`arch/11`) đo cỡ task và chi phí area.
