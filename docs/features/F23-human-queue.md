# F23. Human queue bản gọn: gom câu hỏi theo resource, `qadept queue` và `qadept decide`

Trạng thái: kiểm · Mốc: W4 · Kiến trúc liên quan: `docs/arch/04-human-in-the-loop.md` mục 1 đến 4 (mức C, gom mục, trần queue)

## 1. Mục tiêu
- Ở `f35-l2`, 29/109 unit `inconclusive`; 22 vì `ambiguous_expectation` (K3 17, K6 3, K7 2): docs không nói role nào được làm gì. Một câu trả lời cho mỗi resource kết luận được nhiều unit (REPORT-2811 mục 4).
- Kiến trúc đã định mức C cho câu hỏi nghiệp vụ (dòng 7): department làm tiếp theo mặc định, câu hỏi vào human queue, người trả lời bất đồng bộ. Chưa có code.

## 2. Thiết kế
### 2.1. Tạo decision (code, 0 token)
- Nguồn: unit `inconclusive` với `reason_code` `ambiguous_expectation`, chưa thuộc decision nào.
- Gom theo (resource, aspect). Resource là phần path trước tham số đầu tiên (`/a/b/{id}/c` thành `/a/b`).
- Câu hỏi sinh bằng mẫu theo aspect (K3: role nào được làm các thao tác; K4: phạm vi dữ liệu; khác: hành vi đúng là gì), kèm danh sách operation và ghi chú của Tester (cắt 200 ký tự mỗi unit). Mặc định đang áp: "unit giữ `inconclusive`, không báo finding".
- Trần 20 decision mở mỗi campaign (`arch/04` mục 4), xếp theo số unit bị ảnh hưởng.
- Chạy tự động khi campaign kết thúc (trước khi viết report) và bằng `qadept queue --refresh`.
- Event `decision.raised` (bảng `decisions` có sẵn trong schema, cộng bảng mới `decision_units`).

### 2.2. Trả lời
`qadept decide --config <cfg> <id> "<câu trả lời>"`:
- Event `decision.resolved` (người, câu trả lời).
- Câu trả lời được ghi nối vào `input/decisions.md` (thư mục input của department): `## <id> (<aspect>, <resource>)` rồi nguyên văn câu trả lời. File này nằm trong input nên Tester đọc được và Verifier kiểm câu trích được như mọi docs (`expect_from: docs`).
- Các unit của decision về `ready`. Campaign sau (`qadept run --new ...`) giao lại cho Tester; task của unit có trường `human_answer`.
- Prompt Tester: `input/decisions.md` là câu trả lời của người phụ trách sản phẩm, là nguồn kỳ vọng hợp lệ, trích nguyên văn.

### 2.3. Hiển thị
- `qadept queue --config <cfg>`: in decision mở (id, aspect, resource, số unit, câu hỏi), và đã trả lời nếu `--all`.
- Campaign report Markdown thêm mục "Câu hỏi chờ người".

## 3. Tiêu chí xong
1. L0: unit `ambiguous_expectation` cùng resource gom một decision; aspect khác tách; unit đã thuộc decision không gom lại; trần hoạt động.
2. L0: `decide` ghi `decisions.md`, unit về `ready`, task Tester có `human_answer`; trả lời lại decision đã resolved bị từ chối.
3. Trên bản chép ledger `f35-l2` (0 token): số decision, số unit được gom, mẫu câu hỏi.
4. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/human/queue.py` (mới): `raise_decisions`, `open_decisions`, `answer`, `human_answers`, `resource`.
- `src/qadept/ledger/db.py`: bảng `decision_units`; `events.py`: `decision.raised`, `decision.resolved` (từ chối trả lời lần hai).
- `src/qadept/cli.py`: `qadept queue [--refresh] [--all]`, `qadept decide <id> "<trả lời>" [--by]`; tạo decision khi campaign full kết thúc.
- `src/qadept/roles/tester.py`: unit có `human_answer`; `prompts/tester.md`: `input/decisions.md` là nguồn kỳ vọng.
- `src/qadept/report/reporter.py`: mục 8 "Câu hỏi chờ người".
- `docs/GLOSSARY.md`: term Decision.
- `tests/test_f23_queue.py` (mới, 5 test).

## 5. Kiểm thử
- **30/11, L0** (0 token): 117/117 đạt. Gom theo resource, không gom lại unit đã thuộc decision, trần 0 thì không tạo; `answer` ghi `decisions.md`, unit về `ready`, task Tester có `human_answer`, trả lời lần hai bị từ chối, report có mục 8; rebuild ledger giữ nguyên decision. **Tiêu chí 1, 2, 4 đạt.**
- **30/11, bản chép ledger `f35-l2`** (0 token): 22 unit `ambiguous_expectation` gom thành **7 câu hỏi**; 4 câu đầu phủ 19 unit (Q001 K3 shopping lists 9 unit, Q002 K3 cookbooks 4, Q003 K6 cookbooks 3, Q004 K3 comments 3). **Tiêu chí 3 đạt.**

## 6. Đánh giá theo phần
- **Gom:** giảm 22 unit xuống 7 câu hỏi. Ghi chú Tester đưa vào câu hỏi khá dài và lặp; Manager viết lại gọn hơn là việc sau.
- **Trả lời:** đi qua `decisions.md` nên Verifier kiểm câu trích được mà không cần cơ chế mới. Chưa thử vòng Tester thật kiểm lại theo câu trả lời.

## 7. Còn mở
- Câu hỏi do LLM viết gọn hơn (Manager); bản này dùng mẫu.
- Người loại finding kèm lý do thành knowledge (`arch/04` mục 3).
- Hỏi qua UI (Việc 4).
