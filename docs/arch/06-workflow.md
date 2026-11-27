# 06. Quy trình làm việc của department và cách chia việc

Bước 6 của kế hoạch kiến trúc. Tài liệu chọn cách chia việc và mô tả một campaign chạy từ đầu đến cuối. Vai trò ở `03-organization.md`, work unit và ledger ở `05-work-and-state.md`.

## 1. So sánh cách chia việc

| | A. Theo area (module, tag, resource) | B. Theo aspect (quyền, kiểm tra dữ liệu, vòng đời...) | C. Queue chung theo rủi ro |
| --- | --- | --- | --- |
| Ngữ cảnh mỗi session | Hẹp và liền: một resource, code của nó, luật của nó | Rộng: một aspect trải trên nhiều resource; phải đọc lại code nhiều nơi | Ngẫu nhiên: mỗi gói một nơi, khó dùng lại ngữ cảnh |
| Dùng lại công thức dựng dữ liệu | Cao | Thấp | Thấp |
| Gộp finding trùng | Dễ (cùng resource) | Dễ trong aspect, khó giữa aspect | Khó |
| Bắt lỗi "anh em lệch nhau" (t3: tags lệch categories) | Tốt nếu area gồm cả resource anh em | Tốt cho aspect đó | Kém |
| Ưu tiên theo rủi ro toàn service | Kém nếu chỉ chia area | Trung bình | Tốt |
| Chi phí ước (bước 2) | Thấp nhất vì ngữ cảnh dùng lại | Cao hơn vì đọc lại | Cao nhất |
| Bằng chứng | Phase 3 chia 48 nhóm cho 470 API, chạy thật | Chưa có | Chưa có |

**Chọn: A làm khung, C làm thứ tự.**
- Analyst và task đi theo area.
- Dispatcher xếp các gói của mọi area vào một queue chung theo rủi ro và ưu tiên của campaign.
- Riêng K4 (cô lập dữ liệu) cần hai data zone của hai chủ khác nhau. Nó vẫn thuộc area của resource, nhưng gói K4 được Dispatcher cấp hai data zone (bước 8).

Không đảo quyết định bỏ `kit spawn` (DECISIONS 27/11). Agent vẫn không tự sinh child session. Dispatcher là code ở ngoài, sinh session theo task (`03-organization.md` mục 1, nguyên tắc 4).

## 2. Area
- Dựng bằng code từ tag của spec và cấu trúc module trong code. Analyst được gộp hoặc tách area có lý do (mức B).
- Cỡ mục tiêu: 5 đến 15 operation, theo P (10 đến 15 API mỗi nhóm). Resource anh em, tức các resource có cùng mixin hoặc base class trong code, nên ở cùng area.
- Mỗi area có **area map** do Analyst viết: operation, code liên quan (`file:dòng`), expectation, điểm kiểm quyền, vòng đời, giả thuyết, công thức dựng dữ liệu.
- Khi tester báo bản đồ sai lặp lại (mặc định 2 lần trong cùng area), Dispatcher tạo task "cập nhật bản đồ" cho Analyst.

## 3. Một campaign
1. **Khởi động** (code):
   - preflight: cấu hình, xác thực model, service sống, tài khoản;
   - dựng area và skeleton unit việc;
   - nạp ledger cũ nếu department đã chạy trước đó.
2. **Lập kế hoạch** (Manager, một session ngắn):
   - đọc yêu cầu, độ phủ hiện có, chi phí ước;
   - ra phạm vi, thứ tự area, chia ngân sách.
   - Không có yêu cầu thì đi theo rủi ro (mức B).
3. **Song song từ đầu** (khắc phục việc quét sẵn chặn agent mất khoảng 50% thời gian, `02-baseline.md`):
   - Scanner chạy theo lịch, có giới hạn tốc độ. Kết quả về đến đâu thì ra triage unit đến đó.
   - Analyst chạy cho các area theo thứ tự kế hoạch, không chờ quét. Analyst xong area nào thì sinh task test cho area đó.
   - Tester bắt đầu ngay khi có gói đầu tiên.
4. **Vòng làm việc** (Dispatcher):
   - Giao gói cho tối đa N tester song song (mặc định 3 với API key, 2 với subscription, và không vượt mức EnvOps cho phép).
   - Draft finding đi ngay sang Verifier. Đã kiểm chứng thì vào lô review. Lô được review khi đủ 5 finding, hoặc 15 phút một lần.
   - Verifier hoặc Reviewer trả về thì tạo task sửa cho tester. Task sửa không đổi expectation (`00-prior-art.md` dòng 18).
5. **Budget checkpoint** (25%, 50%, 75%):
   - Manager xem tiến độ và chi phí theo area, chỉnh phân bổ, xử lý escalation.
   - Progress report được dựng ở mỗi mốc.
6. **Kết thúc:**
   - Điều kiện: đạt mục tiêu, chạm hard cap, hoặc không còn unit ready có ưu tiên trên ngưỡng.
   - Campaign report, diagnostic bundle, cập nhật regression suite.
   - Campaign sau tiếp tục từ ledger.

## 4. Task cho tester
- **Gồm:**
  - một resource, hoặc một cặp anh em khi aspect là K6;
  - tối đa khoảng 8 work unit;
  - trần 2 USD hoặc 20 phút.
- **Thứ tự trong gói:** giả thuyết và luật K7 trước, skeleton sau. Triage unit của Scanner đi cùng gói của resource đó.
- **Đầu vào:** như `05-work-and-state.md` mục 5, cộng data zone được cấp.
- **Đầu ra bắt buộc:** một kết luận cho từng unit. Unit không có kết luận thì quay lại queue. Cổng `kit done` được sửa để kiểm điều này thay vì kiểm `todo.md` của cả playbook.

## 5. Khi có trục trặc
- **Session chết hoặc hết lease:** giao lại, tối đa 2 lần. Sau đó các unit thành "không kết luận: lỗi session" và Manager được báo.
- **Gói tốn quá trần:** session dừng ở unit hiện tại. Phần còn lại thành gói mới, nối ghi chú.
- **Hết hạn mức subscription:** Dispatcher tạm dừng mọi session mới, ghi thời điểm có thể chạy lại, rồi chạy tiếp từ ledger.
- **Service treo:** EnvOps circuit breaker, Dispatcher ngừng giao việc cần service. Analyst và Reviewer vẫn chạy vì không cần service (bước 8).

## 6. Gộp finding trùng
- **Code gộp thô** theo khóa (operation, nhóm status, vị trí code nếu có, mã expectation).
- **Reviewer gộp tinh** trong lô: cùng nguyên nhân thì thành một finding, giữ mọi test và work unit liên quan (R 05 §5, bất biến 6).
- Gộp giữa các campaign dùng cùng khóa, cộng với trạng thái retest.

## 7. Ước lượng cho một campaign trên Mealie
- Khoảng 20 đến 25 area.
- Analyst khoảng 2 đến 4 USD mỗi area, theo P. Gói tester khoảng 1 đến 2 USD.
- Phủ hết ước 150 đến 400 USD, vượt soft cap 50 USD của một campaign. Vì vậy một campaign 50 USD phủ các area rủi ro cao trước, và phủ hết qua nhiều campaign. Đây là cách department được thiết kế để làm việc.
- Con số cần đo lại ở thí nghiệm E1 và E2 (bước 11).

## 8. Câu còn mở
- **N mặc định là 3:** chỉ là giá trị khởi đầu. N đặt theo budget, hạn mức model và xung đột dữ liệu, không theo sức chịu của service: một tester gửi rất ít request (`docs/features/F02-load-probe.md`). Kiểm ở E3b. Task size tự chỉnh theo chi phí thực tế của vài task đầu.
- **Có cần thí nghiệm E1 so A với B không:** em đề xuất không. A có bằng chứng từ P và lý do ngữ cảnh rõ. E1 nên dành để đo task size và chi phí thật của cách A.
