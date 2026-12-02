# F20. Sức khỏe service, circuit breaker, data zone

Trạng thái: kiểm · Mốc: W3 · Kiến trúc liên quan: `docs/arch/08-environment.md` mục 3, 5

## 1. Mục tiêu
Khi service treo hoặc sập giữa campaign (đã gặp ở t1 đến t3 do system operation, `notes/HANDOFF.md`; Mealie sập ở 16 luồng, F02), Tester vẫn được giao việc và kết luận trên một service hỏng: unit thành `blocked` hoặc `passed` sai, tốn budget. Cần đo sức khỏe, ngừng giao việc cần service, và không dùng kết quả thu trong lúc hỏng.

## 2. Thiết kế
- **Circuit breaker** (`src/qadept/env/health.py`): hàm kiểm `http_probe(url)` (đạt khi có trả lời dưới 500 trong `timeout`). Mở khi `fail_threshold` (3) lần kiểm hỏng liên tiếp; thử lại sau `retry_seconds` (30) rồi giãn gấp đôi tới 300 giây; đạt thì đóng. Event `circuit.opened`, `circuit.closed` (chỉ ghi; progress report F24 đọc làm "sự cố môi trường").
- **Dispatcher:** mỗi vòng gọi `tick()`. Khi mở: không giao task Tester, không chạy Verifier; Analyst, Reviewer, clarify vẫn chạy. Task Tester chạy trong lúc breaker mở (mở sau lúc task bắt đầu): unit đã kết luận hoặc `blocked` của task về `ready` với lý do "không kết luận: môi trường". Mở quá `max_open_minutes` (30) thì campaign tạm dừng (`campaign.paused`) để người xem môi trường.
- **Cấu hình:** `health: {url, interval_seconds, timeout, fail_threshold, retry_seconds, max_open_minutes}`. Không có `url` thì tắt (như cũ). URL phải gọi được từ máy chạy `qadept` (ví dụ cổng proxy trên host). Harness: `qadept_run.py --health-url`.
- **Data zone:** chế độ có reset dùng tiền tố tên theo task (prompt Tester đã yêu cầu) và tài khoản theo vai trò; chế độ không reset dùng write scope `own` và object registry của proxy (F31); dọn bằng `qadept cleanup` (F39). F20 không thêm cơ chế mới cho phần này.
- **Chưa làm:** đo thụ động từ traffic (tỷ lệ timeout, 5xx của request thật), hạ số tester khi độ trễ tăng.

## 3. Tiêu chí xong
1. L0: breaker mở sau 3 lần hỏng, không kiểm trước hạn, giãn thời gian tới trần, đóng khi đạt; Dispatcher không chọn task Tester khi mở; unit của task chạy lúc mở về ready; mở quá lâu thì tạm dừng.
2. L1 (session giả, URL kiểm không gọi được): event `circuit.opened`, task Tester thứ hai không được giao, unit của task đang chạy về `ready`.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/env/health.py`: mới.
- `src/qadept/dispatch/dispatcher.py`: `health`, lọc task, bỏ Verifier khi mở, `_env_requeue`, tạm dừng khi mở quá lâu.
- `src/qadept/cli.py`: dựng breaker từ cấu hình `health`.
- `src/qadept/ledger/events.py`: `circuit.opened`, `circuit.closed`.
- `eval/harness/qadept_run.py`: `--health-url`.
- `tests/test_f20_health.py`: 4 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 4 test mới đạt; cả bộ 205/205. **Tiêu chí 1, 3 đạt.**
- **01/12, L1 lần một** (VAmPI, session giả, URL kiểm `http://127.0.0.1:9/`, `--fake-delay 25`): `circuit.opened` sau 3 lần kiểm (12 giây sau khi session đầu bắt đầu), task Tester thứ hai giữ `ready`; nhưng 2 unit `blocked` của task đầu không về ready vì `_env_requeue` chỉ nhận passed, defect, inconclusive. **Không đạt.** Sửa: nhận cả `blocked`.
- **01/12, L1 lần hai** (như trên): `circuit.opened`, 2 `unit.requeued` lý do môi trường, 6/6 unit `ready`, không task Tester nào giao thêm. Campaign chờ tới khi hết `timeout` của lệnh (đúng thiết kế lúc đó; sau đó thêm trần `max_open_minutes`). **Tiêu chí 2 đạt.** Kết quả `eval/results/f20-l1/` trong worktree `dev`.

## 6. Đánh giá theo phần
- Breaker và nối Dispatcher: đúng ở L0, L1. Chưa chạy trên lượt thật có service treo thật.
- Data zone: dựa vào cơ chế đã có (F31, F39), chưa có kiểm riêng cho nhiều tester song song cùng tài khoản.

## 7. Còn mở
- Đo thụ động từ traffic của proxy, hạ `max_parallel` khi độ trễ tăng.
- Đặt `health.url` mặc định từ preflight (F26).
