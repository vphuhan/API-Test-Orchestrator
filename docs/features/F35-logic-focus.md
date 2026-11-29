# F35. Prompt Tester và Analyst hướng vào lỗi tool quét bỏ sót

Trạng thái: build (branch `feature/F35-logic-focus`, chờ đo) · Mốc: sau bàn giao 30/11 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1 (aspect), `docs/arch/09-quality.md` mục 3

## 1. Mục tiêu
- 29/32 finding được chấp nhận ở `w1-l2c` và `f31-l2-mealie` có bước hỏng là 5xx; chỉ 3 lỗi logic. Phần lớn 5xx do đầu vào sai, loại Schemathesis cũng bắt được (F33 mục 1).
- Hướng đã chốt (DECISIONS 30/11): department tìm lỗi tool quét theo spec bỏ sót: quyền theo vai trò và chủ sở hữu, chuyển trạng thái, nhất quán giữa operation, luật nghiệp vụ, lộ dữ liệu.
- Tester hiện được dặn thử "invalid body phải 4xx, không 5xx" ở K5 và K2, và kết luận phần lớn bằng `status`, ít kiểm giá trị đọc lại.

## 2. Thiết kế
Chỉ đổi prompt, không đổi code. Làm trên branch riêng vì đổi hành vi agent; merge vào `develop` khi số đo đạt.

### 2.1. Prompt Tester (`src/qadept/roles/prompts/tester.md`)
- Mục mới "What you are looking for": mục đích là lỗi tool quét bỏ sót, kèm năm loại ví dụ.
- **Kiểm giá trị, không chỉ status:** sau mỗi lần ghi, đọc lại và kiểm các trường đã ghi và các trường luật nói tới.
- **Không đi tìm 5xx bằng đầu vào sai** (sai kiểu, thiếu trường, id rác). 5xx chỉ thành finding khi kịch bản của unit dẫn tới nó (tài khoản khác, trạng thái trước, chuỗi lời gọi); 5xx chỉ do request sai dạng thì ghi vào ghi chú của unit.
- K2: chỉ khi được giao; kiểm giới hạn nghiệp vụ và trạng thái đã lưu.
- K5: bỏ câu "thử invalid body, phải 4xx"; thêm luật trạng thái: hành động bị docs hoặc operation anh em cấm ở một trạng thái phải bị từ chối và không đổi object.

### 2.2. Prompt Analyst (`src/qadept/roles/prompts/analyst.md`, tách từ F34)
- Giả thuyết hướng vào các loại trên; không sinh unit chỉ để thử đầu vào sai.
- Sinh unit cho **mọi** luật có nguồn trước, rồi giả thuyết mạnh; chỉ dùng aspect trong `aspects` của task; gắn expectation khi có (để hạng F34 có tác dụng).

## 3. Tiêu chí xong (đo trước khi merge)
Lượt L2 trên Mealie, cùng cấu hình `w1-l2c` để so: 3 area (`households-shopping-lists`, `recipe-comments`, `households-cookbooks`), Analyst Sonnet, Tester Haiku, Reviewer Sonnet; khác L2c ở `aspects` K3, K4, K5, K6 (không K2) và có F33, F34.

| # | Chỉ số | L2c | Đạt khi |
| --- | --- | --- | --- |
| 1 | Lỗi logic đã xác minh (F33 `kind`) | 3 | ít nhất 6 |
| 2 | Tỷ lệ logic trong finding đã xác minh | 3/23 | ít nhất 30% |
| 3 | Finding 5xx loại "một request" (F33 `reach`) | 3 nhóm | không tăng |
| 4 | Lỗi cài sẵn được kích hoạt trên traffic (phần cơ học của `blind_grade.py`, 0 token) | ghi lại | không giảm |
| 5 | Chi phí | 1,78 USD | không quá 3 USD |

Một lượt chỉ là tín hiệu (REPORT-2811 mục 3: lặp lại một cấu hình dao động lớn). Đạt 1 và 2 rõ ràng thì merge; sát ngưỡng thì chạy lượt thứ hai.

Ước chi phí: 2 đến 2,5 USD qua relay (L2c 1,78 USD; Analyst sinh nhiều unit hơn). Phần judge của chấm mù (khoảng 0,35 USD) chỉ chạy khi anh bảo.

## 4. Thay đổi code
- `src/qadept/roles/prompts/tester.md`: như 2.1.
- `src/qadept/roles/prompts/analyst.md`: như 2.2.

## 5. Kiểm thử
- **30/11, L0** (0 token): 108/108 đạt trên branch. Không có test nào phụ thuộc câu chữ prompt đã đổi.
- Lượt L2: chưa chạy, chờ anh duyệt chi phí.

## 6. Đánh giá theo phần

## 7. Còn mở
- Đối chiếu thật với Schemathesis: chạy Schemathesis trên cùng 3 area (0 token) và đếm finding của department mà Schemathesis không có. Cần Scanner (W2) hoặc chạy tay `kit st-scan`.
