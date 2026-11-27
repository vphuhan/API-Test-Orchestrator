# F01. Phân loại system operation trong kit

Trạng thái: xong · Mốc: M1 · Kiến trúc liên quan: `docs/arch/08-environment.md` mục 1 và 2

## 1. Mục tiêu
Ở t1 đến t3, service treo khoảng 6 phút mỗi lượt. Hệ quả: `authz-matrix` toàn timeout, `lifecycle` trả `rc=1`, và agent của t2 gần như không làm được gì.

Analyst traffic cho thấy nguyên nhân: `kit st-scan` gọi `POST /api/admin/backups/{tên}/restore`. Bộ lọc cũ (`filter_spec`) chỉ loại theo method (`DELETE`, `PUT`, `PATCH`), nên hành động nguy hiểm dùng `POST` lọt qua.

## 2. Thiết kế
- **Một hàm dùng chung `kitcore.system_op(method, path)`:**
  - Thao tác đọc (GET, HEAD, OPTIONS) không bao giờ bị tính.
  - Thao tác ghi bị tính khi path khớp gợi ý chung (backup, restore, import, migrat, reset, seed, purge, maintenance, settings, config, debug, flush, wipe, shutdown, reindex, rebuild), hoặc khớp mẫu riêng của dự án.
  - Mẫu riêng đặt trong `/work/input/system-ops.txt` (mỗi dòng một regex, khớp với chuỗi "METHOD /path") hoặc biến `KIT_SYSTEM_OPS`.
- **`kit st-scan`:** loại các thao tác này khỏi spec trước khi đưa cho Schemathesis, trừ khi có `--allow-system`. Lý do loại được ghi trong `selection.txt`.
- **`kit lifecycle`:** không tạo object ở collection mà lệnh `POST` là system operation.
- **Đã cân nhắc và không chọn:** lọc theo method (không đủ, đã chứng minh) và danh sách path cố định của Mealie (overfit). Gợi ý theo từ khóa chung cộng mẫu do dự án cấu hình là cách di động hơn. Tới bước proxy (F14), proxy sẽ thực thi cùng phân loại này.

## 3. Tiêu chí xong
1. Quét trên Mealie không có lời gọi restore, không có request chậm hơn 20 giây, không có 502.
2. `kit lifecycle` chạy xong (`rc=0`) sau quét.
3. Service khỏe ngay sau quét.
4. Không có tên riêng của Mealie trong code.

## 4. Thay đổi code
- `src/agent_kit/lib/kitcore.py`: thêm `SYSTEM_OP_RE`, `_system_patterns()`, `system_op()`.
- `src/agent_kit/lib/stscan.py`: `filter_spec(..., allow_system=False)` loại system operation; cập nhật docstring.
- `src/agent_kit/lib/lifecycle.py`: bỏ collection có `POST` là system operation.
- `src/agent_kit/bin/kit`: thêm cờ `--allow-system` cho `st-scan`.
- `eval/harness/exp_e0_e3a.py`: script thí nghiệm E0 và E3a.

## 5. Kiểm thử
- **27/11, E0** (`eval/harness/exp_e0_e3a.py`, Mealie, 0 token, khoảng 8 phút; `eval/results/e0-e3a-154245`). Đây là bằng chứng nguyên nhân, chạy trước khi sửa code.

  | | Như cũ | Loại bằng `--exclude` |
  | --- | --- | --- |
  | Lời gọi restore | 1 (chờ 227 giây, trả 500) | 0 |
  | Request chậm hơn 20 giây | 33 | 0 |
  | 502 | 18 | 0 |
  | Số request quét gửi được | khoảng 1.000 | khoảng 10.000 |
  | Sức khỏe sau quét | timeout 60 giây | 200 |

- **27/11, kiểm sau sửa** (script tạm trong scratchpad, Mealie, 0 token, khoảng 5 phút; `eval/results/verify-fix-155249`). Chạy `kit surface`, `kit st-scan --minutes 3` với bộ lọc mới (không dùng `--exclude`), `kit lifecycle --minutes 2`.
  - `st-scan` giữ 158 operation, bỏ 89. Restore bị loại tự động.
  - Traffic: 10.050 request, 0 chậm hơn 20 giây, 0 lỗi 502, 0 lời gọi restore.
  - `lifecycle` trả `rc=0`. Ở t1 đến t3 nó luôn trả `rc=1`.
  - Sức khỏe sau quét: 200 trong 39 ms.
  - **Đạt** tiêu chí 1, 2, 3.
- **27/11, rà spec Mealie** (0 token, trên máy host): gợi ý bắt 15 thao tác.
  - Đúng: sao lưu, khôi phục, tải lên bản sao lưu, bảo trì, migration, debug.
  - Bắt nhầm theo hướng an toàn: seed dữ liệu cho group, cài đặt bulk-action, reset-password (đã bị loại sẵn vì là thao tác tài khoản).
  - Tiêu chí 4: code chỉ chứa từ khóa chung. **Đạt.**

## 6. Đánh giá theo phần
- **Gợi ý theo từ khóa:** chắc với Mealie. Chưa kiểm trên framework khác. Thao tác nguy hiểm có tên lạ sẽ lọt, nên đây chỉ là gợi ý, cần mẫu riêng của dự án (F22) và proxy chặn (F14).
- **`st-scan`:** chắc. Bỏ 89 operation, trong đó phần lớn vì `DELETE`, `PUT`, `PATCH` như trước.
- **`lifecycle`:** chạy được, nhưng chưa xem lại chất lượng kết quả. Chỉ mới kiểm là nó không còn timeout.
- **`authz-matrix`:** chỉ gửi GET nên không cần sửa. Chưa chạy lại để xác nhận nó hết timeout.

## 7. Còn mở
- Kiểm gợi ý trên Superset khi có F23.
- Chạy lại `authz-matrix` sau quét để xác nhận ma trận có dữ liệu thật.
