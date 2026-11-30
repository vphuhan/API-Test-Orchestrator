# F22 phần 2. Budget checkpoint, soft cap, escalation theo luật

Trạng thái: kiểm · Mốc: W4 · Kiến trúc liên quan: `docs/arch/06-workflow.md` mục 5 (checkpoint 25, 50, 75%), `docs/arch/04-human-in-the-loop.md` dòng 3, 4, `docs/arch/03-organization.md` mục 5. Phần intake ở `docs/features/F22-intake.md`.

## 1. Mục tiêu
Campaign chỉ có trần cứng (`hard_usd`): chạm thì dừng. Người không thấy gì giữa chừng, và không có điểm để chỉnh hướng trước khi hết tiền. Kiến trúc yêu cầu progress report ở 25, 50, 75% budget và soft cap (mức C: báo người, mặc định chỉ làm việc ưu tiên cao tới hard cap).

## 2. Thiết kế
- **Checkpoint** (Dispatcher, mỗi vòng): chi phí của run hiện tại (cùng cách tính với `hard_usd`, F45) vượt 25, 50, 75% `hard_usd` thì ghi `budget.checkpoint` một lần mỗi mốc mỗi run và gọi `checkpoint_hook`; CLI nối hook với progress report F24 (`ws/reports/<campaign>-progress-NN.md`, nhãn "checkpoint 50%").
- **Soft cap** (`budget.soft_usd`, mặc định không có): chạm thì ghi `budget.soft_cap` và một decision `kind: budget`, mức C, với mặc định "chỉ làm tiếp unit rủi ro cao tới hard cap". Từ đó Dispatcher chỉ giao task Tester có ít nhất một unit `risk = high`; Analyst, Reviewer vẫn chạy. Người trả lời bằng `qadept decide` (F23); câu trả lời chưa đổi hành vi tự động ở bản này.
- **Escalation theo luật:** những gì có luật do Dispatcher làm (giao lại, tạm dừng khi lỗi API, breaker F20, soft cap); câu hỏi nghiệp vụ gom qua human queue (F23, F46).
- **Manager ở checkpoint** (`src/qadept/roles/manager.py`, cấu hình `manager: true`, harness `--manager`, mặc định tắt): ở mốc 50% và 75%, một session Manager (model của Analyst) đọc progress report và campaign summary, viết `plan.json`: mỗi area `continue`, `deprioritize` hoặc `pause`, ưu tiên 1 đến 5, lý do. Code bỏ area lạ và hành động lạ, ghi `manager.planned`. Dispatcher giao task Tester theo kế hoạch mới nhất: area `pause` không giao thêm, `deprioritize` làm sau. Mức C: áp ngay, người xem trong report. Chưa chia lại `budget_share` theo USD.
- Harness: `qadept_run.py --soft-usd`.

## 3. Tiêu chí xong
1. L0: mỗi mốc ghi một lần, mốc mới khi trần đổi; soft cap ghi một decision mức C, không hỏi lại; sau soft cap task Tester không có unit rủi ro cao bị bỏ qua, task có unit rủi ro cao vẫn giao.
2. Lượt thật: progress report xuất hiện ở các mốc.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/dispatch/dispatcher.py`: `soft_usd`, `checkpoints`, `checkpoint_hook`, `_budget_marks`, lọc sau soft cap.
- `src/qadept/cli.py`: `_checkpoint_report`, cấu hình `budget.soft_usd`.
- `src/qadept/ledger/events.py`: `budget.checkpoint`, `budget.soft_cap`.
- `eval/harness/qadept_run.py`: `--soft-usd`.
- `tests/test_f22_budget.py`: 2 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 2 test mới đạt. **Tiêu chí 1 đạt.**
- **01/12, lượt thật** (`f40-c-followup-2`, relay, `hard_usd` 10): progress report tự dựng ở mốc 25% (`ws/reports/c01-progress-01.md`) và 50% (`c01-progress-02.md`), log in đường dẫn. **Tiêu chí 2 đạt.**

- **01/12, Manager, L0** (0 token): 2 test (task ở mốc 50%, 75% một lần, không ở 25%; ingest bỏ area lạ; area bị `pause` không được giao). L1 với session giả không áp dụng được vì session giả tốn 0 USD nên không chạm mốc; cần L2.

## 6. Đánh giá theo phần
- Checkpoint và soft cap: đúng ở L0. Lọc theo `risk = high` phụ thuộc Analyst ghi risk; skeleton unit không có risk nên sau soft cap chỉ còn rule unit rủi ro cao.

## 7. Còn mở
- Manager chia lại budget theo USD từng area (`areas.budget_share`); L2 của Manager.
- Câu trả lời của người cho decision budget đổi hành vi (tiếp toàn bộ, dừng).
