# F33. Report đưa lỗi logic lên đầu, gom finding 5xx

Trạng thái: kiểm · Mốc: sau bàn giao 30/11 · Kiến trúc liên quan: `docs/arch/09-quality.md` mục 5, `docs/arch/12-entry-points.md` mục 3.1

## 1. Mục tiêu
- Finding đã xác minh gần như toàn là 5xx: 29/32 finding Reviewer chấp nhận có bước hỏng trả 5xx (`w1-l2c` 20/23, `f31-l2-mealie` 9/9). Report xếp theo độ tin nên trang đầu toàn 500. Dev đọc sẽ coi tool là fuzzer và bỏ qua cả finding đáng giá (DECISIONS 30/11).
- Mục tiêu của department là lỗi mà Schemathesis và tool tương tự bỏ sót. Report cần làm nổi phần đó: lỗi logic trước, 5xx sau và gom gọn; trong 5xx tách loại chỉ lộ khi có kịch bản (tool khó bắt) khỏi loại một request cũng thấy.

## 2. Thiết kế
### 2.1. Phân loại (code, `src/qadept/report/kind.py`)
- **`kind`**: `robustness` khi status ở bước hỏng (theo `repro_steps`) là 5xx; finding không có bước thì đọc mã 5xx trong `observed`. Còn lại là `logic`.
- **`reach`** (độ khó với tool quét):
  - `single`: test đơn, hoặc hỏng ở bước 1. Tool quét theo spec cũng có thể bắt.
  - `chain`: hỏng ở bước sau, mọi bước tới bước hỏng cùng một tài khoản. Tool quét có trạng thái (stateful) có thể bắt một phần.
  - `multi_account`: tới bước hỏng có từ hai tài khoản. Tool quét không bắt được.
- Không xét "dữ liệu có bị ghi hay không" (đề xuất ban đầu): ledger không có lần đọc lại sau bước hỏng, đoán từ response thì không chắc. Để sau.

### 2.2. Nhóm cùng gốc
Dùng chung `groups(findings, reviews)` (thành phần liên thông theo `merge_with`), chuyển từ `html.py` sang `kind.py`. `kind` và `reach` của nhóm lấy theo finding đứng đầu nhóm.

### 2.3. Markdown
- Mục 1 Tóm tắt thêm dòng: finding đã xác minh theo `kind`, và 5xx theo `reach`.
- **Mục 3 Lỗi logic:** finding `logic` đã xác minh, dạng bug ticket như F32.
- **Mục 4 Lỗi 5xx (độ bền):** theo nhóm cùng gốc, nhóm `multi_account` trước rồi `chain`, `single`. Mỗi nhóm: một bug ticket đầy đủ cho finding đại diện (độ tin cao nhất), các finding còn lại trong nhóm thành bảng một dòng (mã, tiêu đề, request lỗi).
- Mục 5 trở đi giữ như cũ (chưa xác minh hoặc bị trả về, unit không kết luận, session).

### 2.4. HTML
- Bảng finding chia hai phần có tiêu đề: "Lỗi logic" rồi "Lỗi 5xx (độ bền)"; trong phần 5xx, nhóm xếp theo `reach` như Markdown.
- Mỗi dòng có nhãn `reach` cho finding 5xx ("nhiều tài khoản", "chuỗi bước", "một request").
- Ô số liệu đầu trang: số lỗi logic và số nhóm 5xx đã xác minh.
- Lọc theo trạng thái giữ nguyên.

## 3. Tiêu chí xong
1. Trên `w1-l2c`: 3 finding logic đã accepted nằm ở mục 3, 20 finding 5xx accepted ở mục 4; mỗi nhóm 5xx có đúng một ticket đầy đủ.
2. Trên `f31-l2-mealie`: mục 3 ghi "(không có)", mục 4 gom 9 finding thành số nhóm bằng số thành phần `merge_with`.
3. `reach` đúng trên test L0: test đơn là `single`, scenario hỏng ở bước có tài khoản khác là `multi_account`.
4. HTML có hai phần, nhãn `reach`, bộ lọc và nút mở vẫn chạy.
5. Test cũ vẫn đạt; sinh lại report 0 token.

## 4. Thay đổi code
- `src/qadept/report/kind.py` (mới): `classify` (`kind`, `reach`), `groups` (nhóm cùng gốc, chuyển từ `html.py`), `last_review`.
- `src/qadept/report/reporter.py`: tóm tắt theo `kind` và `reach`; mục 3 lỗi logic, mục 4 nhóm 5xx (một ticket đại diện, bảng "Cùng gốc"), đánh số lại mục 5 đến 7.
- `src/qadept/report/html.py`: ba phần trong bảng finding (lỗi logic, 5xx, chưa xác minh), nhãn `reach`, ô "Lỗi logic đã xác minh"; bộ lọc ẩn tiêu đề phần khi phần đó không còn dòng.
- `tests/test_f33_report.py` (mới, 3 test); `tests/test_w0_parts.py`: tên mục mới.

## 5. Kiểm thử
- **30/11, L0** (0 token): 104/104 đạt. `test_phan_loai_kind_va_reach` (bốn trường hợp: nhiều tài khoản, một request, chuỗi bước, logic), `test_markdown_logic_truoc_5xx_gom_nhom`, `test_html_hai_phan_va_nhan_reach`. **Tiêu chí 3, 5 đạt.**
- **30/11, sinh lại report từ bản chép ledger** (0 token):
  - `w1-l2c`: 3 lỗi logic ở mục 3 (`t0008.a1.F004` đến `F006`), 20 finding 5xx trong 12 nhóm (nhiều tài khoản 2, chuỗi bước 7, một request 3), 12 ticket đầy đủ. **Tiêu chí 1 đạt.**
  - `f31-l2-mealie`: mục 3 "(không có)"; 9 finding 5xx trong 3 nhóm (nhiều tài khoản 3 finding, chuỗi bước 4, một request 2), khớp ba nguyên nhân gốc ghi ở F31. **Tiêu chí 2 đạt.**
  - `f31-l1`: 1 nhóm một request.
  - Ghi đè `eval/results/f31-l2-mealie/ws/reports/c01.{md,html}`, HTML của `w1-l2c` và `f31-l1`.
- **30/11, mở HTML `w1-l2c` trên trình duyệt:** đủ ba phần; lọc "Reviewer loại" còn 1 dòng và chỉ còn tiêu đề phần "Chưa xác minh"; "Tất cả" hiện lại ba phần; "Mở tất cả" mở 33/33. **Tiêu chí 4 đạt.**

## 6. Đánh giá theo phần
- **`kind`:** chắc khi có lần chạy lại của Verifier; finding không có bước thì dựa vào mã 5xx trong `observed` (chữ do Tester viết).
- **`reach`:** là ước lượng theo cấu trúc test, chưa đối chiếu với kết quả Schemathesis thật. Một 500 ở bước 1 vẫn có thể cần dữ liệu đặc biệt mà tool không sinh ra. Đối chiếu thật để F35.
- **Nhóm 5xx:** phụ thuộc `merge_with` của Reviewer; Reviewer không gộp thì mỗi finding một nhóm.
- Tỷ lệ trên dữ liệu cũ: chỉ 3/23 finding đã xác minh là lỗi logic. Report chỉ làm nổi phần này; tăng số lỗi logic là việc của F34, F35.

## 7. Còn mở
- Mức nghiêm trọng theo việc dữ liệu có bị ghi (cần Verifier đọc lại sau bước hỏng).
- Đếm chính xác finding nào Schemathesis bắt được bằng cách chạy Schemathesis trên cùng area (F35).
