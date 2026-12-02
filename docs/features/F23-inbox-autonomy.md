# F23 phần 2. Inbox, autonomy level theo cấu hình

Trạng thái: kiểm · Mốc: W4 · Kiến trúc liên quan: `docs/arch/04-human-in-the-loop.md` mục 1 đến 3. Phần human queue ở `docs/features/F23-human-queue.md`.

## 1. Mục tiêu
Bản đầu của F23 coi mọi decision là mức C. Kiến trúc yêu cầu mức là cấu hình của dự án (A tự quyết, B tự quyết có báo, C đề xuất không chặn, D chặn chờ người), và một inbox để người gửi yêu cầu mà không phải gõ lệnh chạy.

## 2. Thiết kế
- **Mức theo cấu hình** (`src/qadept/human/autonomy.py`): `autonomy: {question|budget|escalation|system_op: A|B|C|D}`, mặc định `question` C, `budget` C, `escalation` C, `system_op` D. Giá trị sai thì báo lỗi khi đọc cấu hình.
- **A, B:** Dispatcher mỗi vòng đóng decision mở của loại đó theo mặc định đã ghi (`decision.resolved`, `by: department (A|B)`, `auto: true`). Không ghi `input/decisions.md` (không phải câu trả lời của người, không được dùng làm nguồn expectation). Mức B nêu trong campaign report, mục 8, "Department tự quyết".
- **C:** như bản đầu.
- **D:** việc liên quan dừng tới khi người trả lời. Bản này áp cho `budget`: sau soft cap (F22) không giao task Tester nào, Analyst và Reviewer vẫn chạy. Câu hỏi nghiệp vụ ở mức D không cần thêm gì: unit vẫn `inconclusive` cho tới khi có câu trả lời.
- **Inbox** (`src/qadept/human/inbox.py`): `qadept inbox --config <cfg> "<yêu cầu>"` ghi `inbox.added`; `qadept inbox --config <cfg>` liệt kê; `qadept run --config <cfg> --from-inbox` lấy yêu cầu cũ nhất còn chờ, ghi `inbox.taken`, rồi chạy như `--request` (F45: intake ra run brief, run mới trong campaign).

## 3. Tiêu chí xong
1. L0: đọc mức, báo lỗi mức sai; A, B đóng đúng loại, không ghi `decisions.md`, B có trong report; budget mức D chặn Tester tới khi người trả lời; inbox theo thứ tự, không nhận rỗng, rebuild được.
2. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/human/autonomy.py`, `inbox.py`: mới.
- `src/qadept/dispatch/dispatcher.py`: `autonomy`, `_budget_gate`.
- `src/qadept/cli.py`: `inbox`, `run --from-inbox`, mức từ cấu hình.
- `src/qadept/report/reporter.py`: mục "Department tự quyết (mức B)".
- `src/qadept/ledger/events.py`: `inbox.added`, `inbox.taken`.
- `tests/test_f23_autonomy.py`: 4 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 4 test mới đạt. **Tiêu chí 1, 2 đạt.**

## 6. Đánh giá theo phần
- Mức A, B, C: đúng ở L0. Mức D mới áp cho budget; `system_op` mức D đang được proxy (F31) chặn theo cấu hình, chưa thành decision.
- Inbox: chưa chạy L1 trọn luồng `--from-inbox` (dùng lại đường `--request` đã qua L1 ở F45).

## 7. Còn mở
- UI cho inbox và human queue (mục 4b của kế hoạch đêm 01/12).
