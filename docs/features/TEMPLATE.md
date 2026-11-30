# F<mã>. <Tên tính năng>

Trạng thái: thiết kế | build | kiểm | xong · Mốc: M<n> · Kiến trúc liên quan: `docs/arch/<file>` mục <n>

## 1. Mục tiêu
Vấn đề cần giải, bằng chứng của vấn đề (lượt, số đo, đường dẫn).

## 2. Thiết kế
Cách làm, các thành phần, lựa chọn đã cân nhắc và lý do chọn. Chỗ lệch kiến trúc (nếu có) và lý do.

## 3. Tiêu chí xong
Danh sách kiểm được, đo được. Viết trước khi build.

### Đo tác động (tính năng tác động lên khả năng bắt lỗi)
Bỏ mục này nếu tính năng không đổi hành vi của agent (công cụ, hạ tầng). Theo `docs/features/F47-miss-analysis.md` mục 2.12:
- Khâu mục tiêu: khâu nào của detection funnel (G0 đến G8) tính năng định cải thiện.
- Component run (F41): loại nào bỏ được nhiễu của phần không đổi.
- Chỉ số chính: số lỗi rơi ở khâu mục tiêu giảm, tách theo trục liên quan (aspect, defect class, mức tài liệu).
- Chỉ số canh: khâu khác không xấu đi; precision và chi phí trong ngưỡng.
- Ngưỡng nhận, viết trước khi đo.

## 4. Thay đổi code
File đã thêm hoặc sửa, mỗi file một dòng nói làm gì.

## 5. Kiểm thử
Mỗi lần kiểm một mục, cả lần không đạt:
- Ngày, lệnh hoặc script, case, chi phí (token, USD, thời gian).
- Kết quả: số đo, đường dẫn `eval/results/...`.
- Đạt hay không theo từng tiêu chí ở mục 3.

## 6. Đánh giá theo phần
Từng phần của tính năng: đã chắc tới đâu, còn yếu ở đâu, chưa kiểm được gì.

## 7. Còn mở
Việc để sau, câu hỏi cho anh.
