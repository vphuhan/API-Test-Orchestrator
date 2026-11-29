# F39. Dọn object department đã tạo trên target không reset (phần dọn dẹp của F20)

Trạng thái: kiểm (L0, dry-run trên traffic thật; chưa chạy `--apply` trên target thật) · Mốc: Khi rảnh 6 đêm 30/11 · Kiến trúc liên quan: `docs/arch/08-environment.md` (no-reset mode, data zone)

## 1. Mục tiêu
- Trên môi trường dùng chung (hệ thống đích stg) department tạo object thử mà không xóa. `f31-l2-mealie`: 121 lần POST thành công (61 recipe, 60 comment), chỉ 34 comment được test tự xóa. RUNBOOK mục 7 ghi "chưa dọn dẹp".
- Proxy F31 đã ghi traffic và `registry.jsonl`. Không dùng được registry để chọn object cần xóa: registry ghi mọi id trong response (kể cả id người dùng, id object cha) để mở write scope.

## 2. Thiết kế
- `qadept cleanup --config <cfg>` liệt kê; `--apply` xóa.
- Chọn object từ `ws/proxy/log/traffic.jsonl`: `POST <collection>` 2xx mà spec có `DELETE <collection>/{tham số}`; id lấy ở response (chuỗi trần, trường trùng tên tham số, `id`, `slug`). Bỏ object đã có `DELETE` 2xx hoặc 404 về sau.
- Xóa ngược thứ tự tạo, bằng đúng tài khoản đã tạo, qua proxy (bật proxy tạm như preflight, `X-QA-Account`); write scope `own` vẫn chặn nếu chọn nhầm.
- Kết quả ghi `ws/proxy/log/cleanup.jsonl`.
- Lệch kiến trúc: `arch/08` để EnvOps dọn theo data zone cuối campaign; bản này là lệnh tay, chưa tự chạy.

## 3. Tiêu chí xong
1. L0: chọn đúng object (bỏ id phụ trong response, bỏ object đã xóa, bỏ POST lỗi, bỏ collection không có DELETE), thứ tự ngược, đúng tài khoản.
2. Dry-run trên traffic của `f31-l2-mealie`: số object hợp lý so với số POST.
3. `--apply` trên target thật: còn mở.

## 4. Thay đổi code
- `src/qadept/proxy/cleanup.py` (mới): `plan`, `apply`.
- `src/qadept/cli.py`: `qadept cleanup [--apply]`.
- `tests/test_f39_cleanup.py` (mới).

## 5. Kiểm thử
- **30/11, L0** (0 token): 125/125 đạt. **Tiêu chí 1 đạt.**
- **30/11, dry-run trên `f31-l2-mealie`** (0 token): 87 object (61 recipe theo slug, 26 comment theo id; 34 comment test đã tự xóa được bỏ); tài khoản alice 79, bob 5, limited 3. Không có id người dùng hay group nào bị chọn. **Tiêu chí 2 đạt.**

## 6. Đánh giá theo phần
- Chọn object chắc với API trả object hoặc id ở response tạo. API trả 201 không body (id ở header `Location`) chưa hỗ trợ.
- Object tạo bằng PUT hoặc qua hành động con (`POST /x/{id}/action`) không được dọn.

## 7. Còn mở
- `--apply` trên target thật. Tự chạy cuối campaign khi `target.cleanup: true` đã có code (30/11, dùng proxy của campaign), chưa chạy thật.
- Id trong header `Location`.
