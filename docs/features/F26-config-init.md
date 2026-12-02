# F26. `qadept.yaml`, `qadept init`, preflight thêm

Trạng thái: kiểm · Mốc: W6 · Kiến trúc liên quan: `docs/tech/05-cli-config.md` mục 1 đến 3

## 1. Mục tiêu
Người nhận phải viết `qadept.json` bằng tay theo mẫu ở `targets/example/`. Không có lệnh tạo cấu hình mẫu; JSON không có chú thích nên khó đọc; preflight chưa kiểm workspace ghi được, autonomy level, URL health.

## 2. Thiết kế
- **`qadept.yaml`:** `load_config` nhận `.yaml`, `.yml` (PyYAML `safe_load`), **cùng schema với `qadept.json`**. Đường dẫn tương đối tính theo thư mục của file như JSON.
- **Lệch `tech/05` mục 1:** schema ở đó (`service`, `source`, `accounts` trong config, `models`) là bản thiết kế sớm; code đã đi theo schema JSON hiện có (`sandbox`, `sources`, `target`, `role_models`, `budget`) từ W0 đến F31. Giữ một schema để không có hai đường nạp cấu hình. Tài khoản vẫn ở file riêng ngoài repo (`target.accounts_file`, F31), bí mật qua biến môi trường. Cập nhật `tech/05` theo schema hiện có là việc để sau.
- **`qadept init --dir <thư mục> --name <department>`:** tạo `qadept.yaml` mẫu có chú thích (analyze mode, sources, sandbox, role_models, budget có `soft_usd`, autonomy, phần `target` và `health` để bỏ ghi chú), thư mục `input/`, `ws/`. Không ghi đè file đã có.
- **Preflight thêm:** workspace ghi được; autonomy level hợp lệ (F23); `health.url` gọi được (F20, mức warn). Kiểm biến môi trường của target đã có ở `check_target` (F31).

## 3. Tiêu chí xong
1. L0: `init` tạo đủ, không ghi đè, file đọc được; YAML và JSON cùng nội dung cho cùng cấu hình; YAML không phải mapping bị từ chối; preflight báo autonomy sai, workspace ghi được.
2. Thử tay: `init` rồi `preflight` trên thư mục mới.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/cli.py`: YAML trong `load_config`, `INIT_TEMPLATE`, `cmd_init`, lệnh `init`.
- `src/qadept/preflight.py`: workspace, autonomy, health.
- `tests/test_f26_config.py`: 4 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 4 test mới đạt; cả bộ 215/215. Lần đầu test preflight lỗi `KeyError` vì `check_target` cần `target.upstream`, và kiểm biến môi trường thêm vào trùng với `check_target`; đã bỏ phần trùng. **Tiêu chí 1, 3 đạt.**
- **01/12, thử tay** (scratchpad, spec VAmPI): `qadept init --name demo` rồi `qadept preflight --config qadept.yaml`: docker, image, workspace, autonomy, kit, spec (13 operation, 3 area) đạt; báo đúng thiếu biến xác thực, thiếu repo `../repo`, thiếu `service.md`; mức B liệt kê việc còn thiếu. **Tiêu chí 2 đạt.**

## 6. Đánh giá theo phần
- Đủ cho người nhận bắt đầu từ một lệnh. Chưa kiểm gọi model thật (một lời gọi nhỏ) trong preflight để tránh tốn token ngoài ý muốn.

## 7. Còn mở
- Viết lại `tech/05` mục 1 theo schema hiện có.
- `--json` cho mọi lệnh (`tech/05` mục 2).
