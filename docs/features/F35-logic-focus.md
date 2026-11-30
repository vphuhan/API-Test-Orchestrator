# F35. Prompt Tester và Analyst hướng vào lỗi tool quét bỏ sót

Trạng thái: xong (merge vào `develop` 30/11, anh duyệt) · Mốc: sau bàn giao 30/11 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1 (aspect), `docs/arch/09-quality.md` mục 3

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
- **30/11, L2 lần 1 `f35-l2`, không đạt (lỗi cấu hình của em):** `--hard-usd 3` bằng ngân sách một task Tester (`--task-usd` mặc định 3), mà Dispatcher chỉ giao task khi `đã tiêu + ngân sách task <= trần`. Sau 3 session Analyst (0,97 USD) không giao được task Tester nào; campaign dừng `budget`. Analyst sinh 81 rule unit (L2c: khoảng 31), tổng 109 unit (L2c 59): K4 28, K6 24, K3 22, K7 18, K5 17, không K2.
- **30/11, L2 lần 2:** chạy tiếp cùng ledger (`campaign.resumed` ghi tay), `--hard-usd 4.5 --task-usd 1`; 56 phút cả hai lần, tổng **2,11 USD** (Analyst 0,97, Tester 0,49, Reviewer 0,65), 23 session. Kết quả `eval/results/f35-l2/`, report `ws/reports/c01.{md,html}`.
  - Unit: 109; passed 49, defect 29, inconclusive 29 (phần lớn K3 `ambiguous_expectation` như L2c), blocked 2. Finding 27: accepted 24, rejected 2, review_returned 1.
  - So với L2c (`compare_runs.py`, phân loại theo F33):

    | # | Chỉ số | L2c | F35 | Tiêu chí |
    | --- | --- | --- | --- | --- |
    | 1 | Lỗi logic accepted | 3 | 8 | đạt (từ 6) |
    | 2 | Tỷ lệ logic | 3/23 (13%) | 8/24 (33%) | đạt (từ 30%) |
    | 3 | Finding 5xx loại "một request" | 4 | 1 | đạt |
    | 4 | Lỗi cài sẵn kích hoạt trên traffic | 2 (1 nhóm chính) | 2 (2 nhóm chính) | đạt (đo 30/11 bằng `blind_grade.py --mechanical-only`, 0 token) |
    | 5 | Chi phí | 1,78 USD | 2,11 USD | đạt |
    | | Gốc lỗi (gộp `merge_with`) | 15 | 11 | giảm |

  - 7/8 lỗi logic là `multi_account`: ghi xuyên household mà request bị từ chối (404 hoặc 500) nhưng dữ liệu vẫn đổi (label-settings, thêm item, thêm recipe vào list của household khác), bulk PUT cookbook trả 404 nhưng đổi tên, cookbook chuyển sang household khác. Hai finding label-settings (`t0002.a1.F001`, `t0013.a1.F001`) là một lỗi mà Reviewer không gộp.
- **30/11, kiểm trên Mealie v3.31.0** (`upstream_check.py --run f35-l2`, 0 token, `eval/results/upstream-v3.31.0/f35-l2.json`): **12/24 finding accepted đã được upstream sửa** (bằng chứng lỗi thật), trong đó **5/8 lỗi logic**; 12 còn FAIL trên cả hai bản. Đối chiếu `w1-l2c-rework` (L2c cộng vòng làm lại, 30 accepted): 11/30 đã sửa, lỗi logic 1/5. Số lỗi chứng minh được là thật tăng (11 lên 12) dù số accepted ít hơn; lỗi logic chứng minh được tăng từ 1 lên 5.

- **30/11, 4 area khác** (`f35-l2e-areas`: organizer-categories, households-mealplans, recipes-foods, households-webhooks; cấu hình develop, song song 2, 2,01 USD): 16 accepted (14 logic), **12 đã được upstream sửa** (75%); lỗi cài sẵn kích hoạt 1 (1 chính). Lượt `w1-l2e` cũ trên cùng 4 area (prompt trước F35, có vòng làm lại): 17 accepted, 7 đã sửa. Cấu hình mới mang sang area khác vẫn tốt hơn.

## 6. Đánh giá theo phần
- **Hướng vào lỗi logic:** đạt rõ trên một lượt: lỗi logic gấp gần 3 lần, 5/8 có bằng chứng thật từ upstream. Một lượt chỉ là tín hiệu (REPORT-2811 mục 3), nhưng mức chênh lớn hơn dao động đã thấy.
- **Giảm 5xx do đầu vào sai:** đạt (4 xuống 1).
- **Gốc lỗi giảm (15 xuống 11):** phần mất chủ yếu là 5xx do đầu vào sai mà prompt mới bỏ (đúng chủ ý, để cho Scanner). Khi chưa có Scanner, các lỗi đó không còn ai bắt.
- **Analyst sinh nhiều unit hơn** (81 so với khoảng 31): chi phí Tester chỉ 0,49 USD cho 109 unit nhờ Haiku; chi phí lớn nhất là Analyst và Reviewer.
- **Lỗi cài sẵn kích hoạt** (đo sau, 30/11, 0 token): 2 ở cả hai lượt; F35 kích hoạt 2 lỗi thuộc nhóm chính (L2c 1). Bộ cài sẵn chỉ có 3 đến 4 lỗi trong 3 area này nên số này ít phân biệt.
- **Độ dao động** (đo 30/11, lượt lặp `f35-l2-rep`, cùng cấu hình, chạy song song 2 session, 2,06 USD): 25 accepted (9 logic), **12 đã được upstream sửa** (logic 6), lỗi cài sẵn kích hoạt 2 (2 chính). Lượt đầu: 24 (8), 12 (5), 2 (2). Kết quả ổn định.

## 7. Còn mở
- Đối chiếu thật với Schemathesis: chạy Schemathesis trên cùng 3 area (0 token) và đếm finding của department mà Schemathesis không có. Cần Scanner (W2) hoặc chạy tay `kit st-scan`.
