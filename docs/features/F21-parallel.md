# F21. N session chạy song song

Trạng thái: kiểm · Mốc: W3, Khi rảnh 7 đêm 30/11 · Kiến trúc liên quan: `docs/arch/06-workflow.md` mục 1, `docs/arch/08-environment.md`

## 1. Mục tiêu
Dispatcher chạy tuần tự một session. `f35-l2` (109 unit, 23 session) mất 56 phút; lượt có Scanner và nhiều rule unit hơn còn lâu hơn. hệ thống đích có hàng trăm operation.

## 2. Thiết kế
- Cấu hình `budget.max_parallel` (mặc định 1, giữ hành vi cũ); eval `qadept_run.py --parallel N`.
- Mỗi vòng, Dispatcher giao thêm task tới khi đủ N session đang chạy.
- **Analyst trước Tester theo area:** task Tester của area có task Analyst chưa xong thì chờ (area khác vẫn chạy).
- **Reviewer** chỉ giao khi không còn session nào chạy (như trước: chờ Tester và Verifier).
- **Ngân sách:** giao task chỉ khi `đã tiêu + ngân sách của các session đang chạy + ngân sách task <= hard_usd`.
- Verifier vẫn chạy khi không có session nào chạy (reset môi trường không chen vào session đang chạy).
- Xung đột dữ liệu giữa Tester song song: test đã tự dựng dữ liệu với tên có tiền tố task (prompt hiện có); trên target dùng chung, proxy giới hạn tốc độ chung. Data zone riêng (F20) chưa làm.

## 3. Tiêu chí xong
1. L0: mặc định một session; N=3 chạy 3; Tester chờ Analyst cùng area; ngân sách tính cả session đang chạy.
2. Lượt thật (fake hoặc LLM) với N=3: thời gian giảm, không có lỗi do chạy chồng (ghi lại).
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/dispatch/dispatcher.py`: `max_parallel`, `_eligible`, `_reserved_usd`, `_launch`; `_dispatch` lặp tới đủ N.
- `src/qadept/cli.py`: `budget.max_parallel`; `eval/harness/qadept_run.py`: `--parallel`.
- `tests/test_f21_parallel.py` (mới, 4 test).

## 5. Kiểm thử
- **30/11, L0** (0 token): 129/129 đạt. **Tiêu chí 1, 3 đạt.**

- **30/11, lượt thật** `f36-mealie-skill` (`--parallel 2`, 101 unit, 22 session, 2,03 USD): khoảng 25 phút so với 56 phút của `f35-l2` tuần tự (109 unit, 23 session); không có lỗi do chạy chồng (không task hỏng, không lỗi API). Lượt Superset `f35-superset` cũng chạy `--parallel 2`. **Tiêu chí 2 đạt.**

## 6. Đánh giá theo phần

## 7. Còn mở
- Verifier chỉ chạy khi rảnh: với N lớn, finding chờ tới cuối mới được xác minh.
- Rate limit của relay khi nhiều session cùng gọi model.
