# F56. Tự chạy vòng tiếp theo trong campaign

Trạng thái: đo · Mốc: W5 · Kiến trúc liên quan: `docs/features/F45-continuation.md`, `docs/features/F22-budget-checkpoint.md` (Manager)

## 1. Mục tiêu
Chạy thêm vòng trong cùng campaign (F45) cho mức tăng lớn nhất từng đo: +19,3 upstream fixed bug tích lũy so với đối chứng (`f45-l2-run2`). Hiện vòng sau chỉ chạy khi người dùng viết yêu cầu (`qadept run --request`). Mục tiêu là department tự quyết có chạy vòng tiếp không và tự viết yêu cầu, trong trần ngân sách.

## 2. Thiết kế
- Thực hiện (02/12): cổng 0 token trước, session viết yêu cầu (role `next_run`, model của Analyst) sau; không dùng session Manager của F22 vì Manager chỉ chia ngân sách trong run. Thiết kế ban đầu: khi campaign hết việc và còn ngân sách, Manager (session LLM, đã có ở F22) đọc: độ phủ area × aspect, unit `inconclusive` và lý do, finding theo area, chi phí mỗi upstream fixed bug của vòng vừa xong (ước bằng finding verified mỗi USD vì upstream chưa có lúc chạy). Manager trả về `{continue: bool, request, areas, budget_usd}`.
- `continue` chỉ khi vòng vừa xong còn hiệu quả (finding mới mỗi USD trên ngưỡng cấu hình) và còn ngân sách; tối đa N vòng (mặc định 2).
- Yêu cầu Manager viết đi qua intake (F22) như yêu cầu của người dùng, tự duyệt ở autonomy mức A hoặc B, lên human queue ở mức C, D.
- Cờ `auto_runs: {enabled, max_runs, min_findings_per_usd}` mặc định tắt.

## 3. Tiêu chí xong và đo tác động
- Bằng chứng trước khi build: vòng hai `night-base-1` (yêu cầu do session chính viết, không phải Manager) cho phần bổ sung và chi phí riêng vòng hai; nếu chi phí mỗi upstream fixed bug của vòng hai không quá 2 lần vòng một thì làm F56.
- Đo: lượt full Mealie bench có `auto_runs`, so với `night-base-1` hai vòng. Chỉ số chính: upstream fixed bug tích lũy, chi phí mỗi upstream fixed bug. Chỉ số canh: finding mỗi bug key, số câu lên human queue.
- Ngưỡng nhận: đạt ít nhất 80% phần bổ sung của vòng hai do người viết yêu cầu, với chi phí không quá 120%.

## 4. Thay đổi code
- `src/qadept/roles/next_run.py` (mới): `last_run_stats` (finding báo mới và chi phí của run gần nhất, theo seq của event); `decide` (cổng 0 token: số run dưới `max_runs`, ngân sách còn ít nhất `min_usd_left` trên trần `total_usd`, mặc định `hard_usd` nhân `max_runs`, finding báo mới mỗi USD của run vừa xong ít nhất `min_findings_per_usd`); `write_request` (một session đọc campaign summary, ghi `request.json`); `validate`.
- `src/qadept/roles/prompts/next_run.md` (mới): yêu cầu nhắm chỗ yếu của summary (operation chưa chạm, aspect thiếu unit, unit `inconclusive` sửa được, area nhiều giả thuyết ít kết luận), không lặp yêu cầu và finding đã có.
- `src/qadept/cli.py`: `run_request` (tách từ nhánh `--request`), `auto_next_request`; lệnh `run` lặp: run xong mà campaign `done` thì hỏi cổng, qua cổng thì yêu cầu mới đi qua intake (tự duyệt) rồi chạy run mới.
- `eval/harness/qadept_run.py`: `--auto-runs N` bật `auto_runs` và tự duyệt run brief.

## 5. Kiểm thử
- **02/12, L0** (0 token): `tests/test_f56_auto_next_run.py` 4/4 (cổng theo từng điều kiện, kiểm yêu cầu, số đo run gần nhất, prompt); `pytest tests` 253/253.
- **02/12, L1** (relay, 0,10 USD): `auto_next_request` trên bản chép ledger `night-base-1` sau vòng hai: cổng cho chạy tiếp (run r02: 58 finding báo mới, 7,22 mỗi USD); session ra yêu cầu hợp lệ nhắm `recipe-crud`, chuỗi nhiều bước của shopping list và quan hệ mealplan với công thức đã xóa, và nêu rõ không lặp các lỗi đã báo. **Đạt.**
- **02/12, bằng chứng trước khi build:** vòng hai `night-base-1` thêm 29 upstream fixed bug (12 trên 6 area bench, 17 ở 3 area intake mở thêm) với 8,03 USD; 0,28 USD mỗi upstream fixed bug, bằng 1,86 lần vòng một. **Đạt điều kiện làm F56** (không quá 2 lần).

## 7. Còn mở
- Ước lợi ích trên chi phí: 1,84 nếu tính mọi finding, 0,23 nếu chỉ tính phần đã qua Reviewer (`research_notes/improvement-analysis-0212.md`); vòng hai đêm nay sẽ cho số thật.
