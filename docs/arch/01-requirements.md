# 01. Yêu cầu và quy mô

Bước 1 của kế hoạch kiến trúc department API testing ảo. Tài liệu chỉ ghi yêu cầu và ràng buộc, chưa thiết kế.

## 1. Bối cảnh
- Framework là **một department QC/QA hoàn chỉnh, chỉ trong phạm vi API testing**, gồm các vai trò quản lý, phân tích, phân công, tester, reviewer, môi trường và báo cáo (chi tiết ở bước 3).
- Con người can thiệp khi muốn: ra yêu cầu, xem báo cáo, review, đổi ưu tiên. Department không dừng chờ người ở mỗi bước hay mỗi quyết định.
- Giao nhận: ta làm và kiểm trên Mealie, rồi giao cho bên khác chạy trên hệ thống đích. Ta không truy cập được source hay môi trường hệ thống đích, và không có mặt lúc chạy.

## 2. Dự án đích
Phần mô tả hệ thống đích đã được lược bỏ khỏi bản công khai.

## 3. Yêu cầu chức năng
- **F1. Phủ rộng có kiểm soát.** Mọi work unit (bước 5) có trạng thái và bằng chứng. Không để một tester tự chọn vài mục rồi dừng. Department biết phần nào đã phủ, phần nào chưa, và vì sao.
- **F2. Nhận yêu cầu từ người.** Yêu cầu có thể là phạm vi ("test kỹ IAM"), ưu tiên, câu hỏi, hoặc "test lại sau bản sửa". Không có yêu cầu thì department tự lập kế hoạch theo rủi ro.
- **F3. Làm việc qua nhiều session.** Ghi bền việc đang làm, điều đã học và việc còn lại. Session sau tiếp tục, không làm lại từ đầu. Một vai trò hỏng giữa chừng thì việc của nó được giao lại.
- **F4. Kiểm thử tăng dần.** Khi spec, source hoặc docs đổi, chỉ chạy lại phần bị ảnh hưởng và phần phụ thuộc. Test hồi quy chạy lại bằng code, không tốn token. Có quy tắc khi nào buộc chạy lại cả nhóm. Finding cũ được đóng khi lỗi đã sửa.
- **F5. Finding có bằng chứng.**
  - Expectation từ nguồn ngoài code: docs, RFC, hành vi anh em, test của repo.
  - Tái hiện được.
  - Có minimal chain khi môi trường cho phép.
  - Có phân loại (lỗi API, test sai, môi trường, docs không rõ) và độ tin.
- **F6. Ngân sách là bộ điều khiển.** Dùng tối đa trong khung cho phép: token, giờ, số session song song. Có trần cho mỗi vai trò, mỗi session và tổng. Báo đã tiêu bao nhiêu, dừng đúng khi hết.
- **F7. Chạy song song an toàn.** Nhiều tester chung một service không giẫm lên nhau (dữ liệu, tài khoản, giới hạn tốc độ). Service treo được finding và xử lý.
- **F8. Hai chế độ môi trường.** Có reset thì dùng delta debugging. Không reset thì mỗi tester có data zone riêng và tự dọn.
- **F9. Review ở quy mô hàng trăm finding.** Gộp trùng, lọc báo sai bằng kiểm tất định trước, xếp theo độ tin, có giới hạn công người duyệt.
- **F10. Báo cáo cho người.** Tiến độ, độ phủ, finding theo độ tin, phần làm theo giả định, việc cần người quyết, và chi phí.

## 4. Yêu cầu phi chức năng
- **N1. Di động.** Không tên trường, đường dẫn hay giá trị riêng của Mealie trong kit, prompt hay vai trò. Mọi thứ riêng của dự án nằm trong cấu hình.
- **N2. Cấu hình tối thiểu cho bên nhận.** Một file mô tả dự án:
  - địa chỉ và tài khoản;
  - cách xác thực;
  - có reset không;
  - đường tới source và docs;
  - giới hạn tốc độ;
  - ngân sách.
  - Kèm một lệnh preflight báo thiếu gì trước khi chạy.
- **N3. Tự chẩn đoán và gỡ từ xa.** Log từng vai trò, coverage ledger, cost ledger, diagnostic bundle. Bên nhận gửi về là đủ để ta gỡ mà không cần chạy lại.
- **N4. An toàn dữ liệu.** Chỉ đụng môi trường test. Không ghi đè dữ liệu có sẵn của người khác. Tự dọn khi không reset được. Việc có thể gây hại thì chặn chờ người (bước 4).
- **N5. Tiết kiệm token.** Việc tất định (liệt kê, so spec, chạy lại test, gộp trùng thô) làm bằng code (R 04 §9.1).
- **N6. Bất biến dữ liệu.** Không sửa verdict cũ, nguồn mới tạo revision mới (`00-prior-art.md` dòng 1 đến 4).

## 5. Kiểm trên Mealie
- **Case:** `mealie-multi-eval`, 32 lỗi cài sẵn từ commit sửa lỗi thật, đo theo DESIGN mục 4 (tầng 1, 3, 4).
- **Cặp bản lỗi và bản vá** (`env/overlay-fixed`, chỉ phía chấm thấy) dùng làm "bản phát hành mới" mô phỏng cho F4.
- **Phần hệ thống đích mà Mealie đại diện được:**
  - quyền theo vai trò (admin, household manager, basic member);
  - cô lập giữa household và group (giống cô lập tổ chức);
  - CRUD và quan hệ giữa resource;
  - upload, xuất file.
- **Phần không kiểm được trên Mealie:** luồng bất đồng bộ qua Kafka, đồng bộ offline, idempotency theo header, hệ ngoài sandbox, quy mô 470 operation. Kiến trúc phải nêu rõ các phần này chưa được kiểm.
- **Rủi ro overfit:** Mealie là case để phát triển. Superset là case thứ hai, chỉ dùng để đo tính di động, không tune theo nó (mục 6, câu 5). Vẫn cần review chống overfit (N1).

## 6. Câu đã trả lời (27/11/2026)
1. **Cách chạy agent:** hỗ trợ cả hai cách, API key qua relay (như hiện nay) và gói subscription cá nhân (đăng nhập Claude Code). Luôn chạy trong sandbox container.
   - Hệ quả: lớp gọi model phải đổi được giữa hai cách bằng cấu hình.
   - Bộ điều khiển ngân sách phải đo được cả USD (API key) lẫn hạn mức theo khung giờ (subscription). Nó cũng phải xử lý được việc bị chặn vì hết hạn mức: tạm dừng, chờ, rồi tiếp tục từ ledger bền, không mất việc (F3, F6).
2. **Ngân sách:** anh để em quyết. Đề xuất mặc định, đều là cấu hình:
   - **Task của tester:** trần 2 USD hoặc 20 phút.
   - **Session phân tích một area:** trần 5 USD.
   - **Một campaign làm việc:** soft cap 50 USD, hard cap 100 USD trên Mealie. Chạm soft cap thì báo, chỉ làm tiếp việc ưu tiên cao. Chạm hard cap thì dừng giao việc.
   - **Trên hệ thống đích:** bên nhận đặt con số. Mặc định đề xuất là soft cap 200 USD mỗi campaign, theo ước lượng ở `02-baseline.md` mục 5.
   - **Subscription:** trần tính theo số session và thời gian, kèm số session song song tối đa (mặc định 2), để không cạn hạn mức của chủ tài khoản.
3. **Source:** cả repo. Mỗi service hệ thống đích là một repo riêng và được quản lý riêng. hệ thống đích wiki cũng là một nguồn lúc chạy thật.
   - Hệ quả: **một department cho một repo** (một service). Mỗi department có ledger, ngân sách và báo cáo riêng. Mọi agent của department chỉ thấy repo của department mình, cộng bộ docs chung (wiki) ở chế độ chỉ đọc.
   - Department được gọi API của service khác để dựng dữ liệu tiền đề nếu cấu hình cho phép, nhưng không đọc source của service đó và không viết test cho nó.
   - Luồng đi qua nhiều service (ví dụ Core gọi IAM) chưa có chủ. Đây là câu còn mở.
4. **Chạy code của repo:** chưa cho. Giữ quyết định 27/11.
5. **Case thứ hai:** Superset (`superset-multi-eval`, đã dựng ở repo cũ ngày 23/11).
   - Apache Superset 5.0.0, 239 operation, 10 lỗi cài sẵn, kiểm hai chiều 10/10.
   - Khác Mealie về framework: Flask-AppBuilder, Marshmallow, tham số Rison. Phân quyền theo chủ sở hữu, theo vai trò và theo dòng.
   - Dùng để kiểm tính di động, không dùng để tune.

Câu còn mở cho nhóm nền tảng hệ thống đích (không chặn thiết kế): có reset được `dev`/`stg` không, có ai dùng chung không, giới hạn tốc độ thật là bao nhiêu.
