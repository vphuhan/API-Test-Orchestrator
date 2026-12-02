# F56. Tự chạy vòng tiếp theo trong campaign

Trạng thái: thiết kế · Mốc: W5 · Kiến trúc liên quan: `docs/features/F45-continuation.md`, `docs/features/F22-budget-checkpoint.md` (Manager)

## 1. Mục tiêu
Chạy thêm vòng trong cùng campaign (F45) cho mức tăng lớn nhất từng đo: +19,3 upstream fixed bug tích lũy so với đối chứng (`f45-l2-run2`). Hiện vòng sau chỉ chạy khi người dùng viết yêu cầu (`qadept run --request`). Mục tiêu là department tự quyết có chạy vòng tiếp không và tự viết yêu cầu, trong trần ngân sách.

## 2. Thiết kế
- Khi campaign hết việc và còn ngân sách, Manager (session LLM, đã có ở F22) đọc: độ phủ area × aspect, unit `inconclusive` và lý do, finding theo area, chi phí mỗi upstream fixed bug của vòng vừa xong (ước bằng finding verified mỗi USD vì upstream chưa có lúc chạy). Manager trả về `{continue: bool, request, areas, budget_usd}`.
- `continue` chỉ khi vòng vừa xong còn hiệu quả (finding mới mỗi USD trên ngưỡng cấu hình) và còn ngân sách; tối đa N vòng (mặc định 2).
- Yêu cầu Manager viết đi qua intake (F22) như yêu cầu của người dùng, tự duyệt ở autonomy mức A hoặc B, lên human queue ở mức C, D.
- Cờ `auto_runs: {enabled, max_runs, min_findings_per_usd}` mặc định tắt.

## 3. Tiêu chí xong và đo tác động
- Bằng chứng trước khi build: vòng hai `night-base-1` (yêu cầu do session chính viết, không phải Manager) cho phần bổ sung và chi phí riêng vòng hai; nếu chi phí mỗi upstream fixed bug của vòng hai không quá 2 lần vòng một thì làm F56.
- Đo: lượt full Mealie bench có `auto_runs`, so với `night-base-1` hai vòng. Chỉ số chính: upstream fixed bug tích lũy, chi phí mỗi upstream fixed bug. Chỉ số canh: finding mỗi bug key, số câu lên human queue.
- Ngưỡng nhận: đạt ít nhất 80% phần bổ sung của vòng hai do người viết yêu cầu, với chi phí không quá 120%.

## 4. Thay đổi code
(chưa làm đêm 02/12; chờ số của vòng hai)

## 5. Kiểm thử
- **02/12, bằng chứng trước khi build:** vòng hai `night-base-1` thêm 29 upstream fixed bug (12 trên 6 area bench, 17 ở 3 area intake mở thêm) với 8,03 USD; 0,28 USD mỗi upstream fixed bug, bằng 1,86 lần vòng một. **Đạt điều kiện làm F56** (không quá 2 lần).

## 7. Còn mở
- Ước lợi ích trên chi phí: 1,84 nếu tính mọi finding, 0,23 nếu chỉ tính phần đã qua Reviewer (`research_notes/improvement-analysis-0212.md`); vòng hai đêm nay sẽ cho số thật.
