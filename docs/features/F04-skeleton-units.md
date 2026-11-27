# F04. Area và skeleton unit tối thiểu

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1, `docs/arch/06-workflow.md` mục 2, `docs/tech/01-code-layout.md` (`planning/`)

## 1. Mục tiêu
W0 cần một danh sách work unit có mã ổn định cho một area, sinh bằng code từ spec, không tốn token. Đây là phần skeleton của `arch/05` mục 1. W0 chỉ cần hai aspect: K3 (quyền) và K5 (vòng đời). Các aspect còn lại và việc gộp area cho vừa cỡ thuộc F12 (W1).

## 2. Thiết kế
- **`planning/spec.py`:** đọc spec OpenAPI (JSON hoặc YAML), liệt kê operation `(method, path, tags, secured)`. Một operation là `secured` khi có `security` riêng, hoặc spec có `security` chung mà operation không ghi đè bằng `security: []`. Không suy từ việc spec có `securitySchemes` (xem mục 5, lần 1).
- **`planning/areas.py`:**
  - Mỗi tag đầu tiên của operation là một area. Operation không có tag thì vào area theo đoạn path đầu tiên sau phần chung.
  - Area id là slug của tag.
  - Gộp hay tách area cho vừa cỡ 5 đến 15 operation để F12.
- **`planning/units.py`:**
  - **K3:** mỗi operation `secured` trong area là một unit, subject kind `operation`, subject `METHOD /path`.
  - **K5:** mỗi resource trong area là một unit, subject kind `resource`, subject là path của collection. Resource được nhận khi có `POST` trên collection, và path chi tiết (`collection/{tham số}`) có `GET` cùng ít nhất một trong `PUT`, `PATCH`, `DELETE`. Luật này giống `lifecycle.targets` của kit, viết lại phía host để không phụ thuộc kit.
  - Mã unit theo `ledger.unit_id` (F03), nên chạy lại cho cùng mã.
- **`planning/__init__.py`:**
  - Hàm `plan_skeleton(ledger, department, spec, areas=None, aspects=("K3", "K5"))` ghi `area.created` và `unit.created` cho những gì chưa có trong ledger, rồi chuyển unit mới sang `ready`.
  - Chạy lại không sinh event thừa.
  - Trả về số đếm theo area và aspect.

## 3. Tiêu chí xong
1. Mọi operation có tag thuộc đúng một area.
2. K3 và K5 đúng trên spec mẫu nhỏ (L0): đếm đúng, subject đúng.
3. Chạy hai lần cho cùng mã và không sinh event thừa.
4. Chạy trên spec Mealie (đặt trong `tests/fixtures/`) không lỗi; số đếm được ghi lại.
5. Không có tên riêng của case trong code.

## 4. Thay đổi code
- `src/qadept/planning/spec.py`: `Operation`, `load`, `operations`.
- `src/qadept/planning/areas.py`: `build` (area theo tag; không tag thì theo đoạn path đầu sau phần chung), `slug`.
- `src/qadept/planning/units.py`: `resources`, `skeleton` (K3, K5).
- `src/qadept/planning/__init__.py`: `plan_skeleton` ghi `area.created`, `unit.created`, `unit.status` vào ledger.
- `tests/test_planning.py`: 5 test. `tests/fixtures/specs/case1-openapi.json`: spec chụp từ case 1 (Mealie). Dữ liệu của case được phép nằm trong fixture của test, không được nằm trong `src/`.

## 5. Kiểm thử
- **27/11, L0 lần 1:** 1 test hỏng. Operation không tag tên `/api/notes` và `/api/notes/{nid}` bị chia thành hai area (`path-root`, `path-nid`), vì tiền tố chung được tính từ chính các path không tag. Sửa: tính tiền tố từ mọi path; nếu tiền tố đó là path của một operation thì bỏ đoạn cuối.
- **27/11, L0 lần 2:** đạt hết, nhưng K3 trên spec Mealie ra 247/247 operation. Luật cũ "spec có `securitySchemes` thì operation không khai báo coi như có bảo vệ" đếm thừa 31 endpoint công khai, vì FastAPI bỏ trống `security` ở endpoint công khai. Sửa thành luật chặt (mục 2).
- **27/11, L0 lần 3** (`python3 -m pytest -q tests`, 0 token): 22/22 đạt, trong đó 5 test của F04.

  | Tiêu chí | Test | Kết quả |
  | --- | --- | --- |
  | 1. Mỗi operation đúng một area | `test_moi_operation_dung_mot_area`, `test_spec_that_cua_case` | đạt |
  | 2. K3, K5 đúng trên spec nhỏ | `test_k3_k5_tren_spec_nho` | đạt |
  | 3. Chạy lại cùng mã, không event thừa | `test_chay_lai_cung_ma_khong_event_thua` | đạt |
  | 4. Spec Mealie | `test_spec_that_cua_case`: 247 operation (216 có bảo vệ), 54 area, 216 unit K3, 22 unit K5 | đạt |
  | 5. Không tên riêng của case | `test_no_case_names.py` | đạt |

## 6. Đánh giá theo phần
- **Area theo tag:** đúng với Mealie. 54 area, nhiều area chỉ có 1 đến 3 operation (ví dụ `Explore: Tags`), nhỏ hơn cỡ mục tiêu 5 đến 15. Gộp area là việc của F12.
- **K3:** phụ thuộc spec khai báo `security` đúng. Spec khai báo thiếu thì K3 thiếu. Analyst (F13) bù bằng điểm kiểm quyền đọc từ code.
- **K5:** luật "collection có POST, chi tiết có GET và sửa hoặc xóa" bắt 22 resource trên Mealie. Chưa đối chiếu tay xem có sót resource nào không. Resource có path chi tiết theo slug thay vì id vẫn được bắt, vì luật chỉ cần một tham số path.
- **Chưa kiểm:** spec YAML, Swagger 2, spec không có tag. Kiểm ở F16 (Superset).

## 7. Còn mở
- Spec không có tag (nhiều dự án Spring sinh tag theo controller, nên có thể vẫn ổn) cần kiểm trên Superset (F16).
