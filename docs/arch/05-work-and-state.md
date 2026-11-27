# 05. Work unit và ledger của department

Bước 5 của kế hoạch kiến trúc. Tài liệu định nghĩa "một thứ cần test", cách liệt kê, và ledger mà các vai trò ở `03-organization.md` dùng để làm việc với nhau. Áp cho một department, tức một repo.

## 1. Work unit
Một **work unit** là cặp (subject, aspect), có thể gắn thêm một expectation cụ thể. Cách này trả lời câu hỏi ở `00-prior-art.md`: nó gộp cách "operation và loại kiểm tra" của repo này với cách "câu luật" của prototype Phase 3.

**Subject:**
- **operation:** method và path;
- **resource:** một loại dữ liệu cùng các operation trên nó;
- **luồng:** chuỗi operation trong cùng service.

**Aspect:**

| Mã | Aspect | Liệt kê từ | Ai thường kết luận |
| --- | --- | --- | --- |
| K1 | Hợp đồng: status, schema, header | Spec | Scanner (Schemathesis) |
| K2 | Kiểm tra dữ liệu: bắt buộc, kiểu, biên, trùng | Spec, validator trong code | Scanner trước, tester cho phần quét không kết luận được |
| K3 | Quyền theo vai trò | Spec (`security`), điểm kiểm quyền trong code, docs | Scanner (`authz-matrix`) trước, tester cho phần còn lại |
| K4 | Cô lập phạm vi dữ liệu: tổ chức, household, chủ sở hữu | Trường phạm vi trong schema và code | Tester |
| K5 | Vòng đời và trạng thái: tạo, đọc lại, sửa, xóa, chuyển trạng thái | Resource có đủ tạo, đọc, sửa | Scanner (`lifecycle`) trước, tester cho phần chuyển trạng thái |
| K6 | Quan hệ và toàn vẹn: tham chiếu, xóa theo, hành vi giữa các operation anh em | Quan hệ trong schema và model | Tester |
| K7 | Luật nghiệp vụ từ docs | Câu luật do Analyst tách từ docs và wiki | Tester |
| K8 | Chống trùng, bất đồng bộ | Header như `X-Request-Id`, job, event trong code | Tester (không có trên Mealie) |

**Ba nguồn sinh work unit:**
1. **Skeleton (code, 0 token):** từ spec và bản đồ code, sinh mọi cặp (subject, aspect) áp dụng được. Ví dụ: K3 cho mọi operation có `security`, K5 cho mọi resource có đủ tạo, đọc và sửa.
2. **Luật và giả thuyết (Analyst):** mỗi expectation có trích dẫn (K7) hoặc mỗi chỗ code lệch expectation (giả thuyết) thành một unit gắn mã expectation.
3. **Phân loại (Scanner):** mỗi nhóm lỗi của quét (ví dụ một nhóm 5xx) thành một unit "phân loại".

Ước lượng cỡ:
- Mealie có 247 operation, nên skeleton ra khoảng 700 đến 1.000 unit.
- Phần lớn K1 và K2 do Scanner kết luận, không tốn token.
- Unit cần LLM gom lại theo resource thành task (bước 6).

## 2. Trạng thái của work unit

```mermaid
stateDiagram-v2
  [*] --> new
  new --> ready: đủ tiền đề
  new --> waiting: thiếu dữ liệu, quyền
  waiting --> ready
  ready --> in_progress: Dispatcher cấp lease
  in_progress --> ready: hết lease, lỗi session
  in_progress --> passed
  in_progress --> defect
  in_progress --> inconclusive
  in_progress --> blocked
  ready --> dropped: Manager hoặc người quyết, có lý do
  passed --> stale: basis đổi (bước 7)
  defect --> stale
  inconclusive --> ready: thử lại có giới hạn
  blocked --> ready: hết lý do chặn
  stale --> ready
```

Ý nghĩa các kết luận:
- **passed:** có test chạy lại được và PASS.
- **defect:** gắn với một hoặc nhiều finding.
- **inconclusive:** có lý do, ví dụ service lỗi hoặc expectation mơ hồ.
- **blocked:** có mã lý do (thiếu dữ liệu, thiếu quyền, thao tác mức D, service khác).
- "inconclusive" và "bị chặn" chưa phải xong (`03-organization.md` mục 6).
- **stale:** kết luận còn giữ trong lịch sử, nhưng unit phải làm lại vì basis đã đổi.

## 3. Các đối tượng trong ledger

| Đối tượng | Nội dung chính | Ai tạo | Ghi chú |
| --- | --- | --- | --- |
| Campaign | Mục tiêu, yêu cầu gốc, ngân sách, autonomy level (revision), trạng thái | Manager | Một department có nhiều campaign nối tiếp |
| Work unit | Mã ổn định, đối tượng, aspect, mã expectation, mức rủi ro, ưu tiên, **basis** (xem dưới), trạng thái, kết luận, bằng chứng | Skeleton, Analyst, Scanner | Mã ổn định = hash của (service, đối tượng, aspect, mã expectation) |
| Expectation | Mã ổn định, câu trích, nguồn (`file:dòng` và hash revision của file), loại nguồn, trạng thái (đề xuất, dùng, mâu thuẫn, người đã trả lời) | Analyst; câu trả lời của người | Mã giữ nguyên khi câu trích không đổi (P) |
| Task | Gói work unit, vai trò nhận, ngân sách, lease (hạn và số lần thử), kết quả | Dispatcher | Một task có thể gom nhiều unit cùng resource |
| Session | Vai trò, model, cách xác thực, task, chi phí, thời gian, log, mã thoát | Dispatcher | Để đối soát chi phí và gỡ lỗi |
| Test | Tên, request hoặc kịch bản, work unit nó phủ, kết quả các lần chạy, trạng thái hồi quy | Tester | Giữ định dạng `kit test`, `kit scenario` hiện có |
| Finding | Như `kit finding` hiện có, cộng trạng thái xác nhận, phân loại, độ tin, minimal chain, trạng thái retest | Tester; Verifier, Reviewer, người cập nhật | Gộp trạng thái của R 05 §6 với `review.json` |
| Knowledge | Một điều đã biết về service, kèm nguồn, phạm vi và basis | Tester đề xuất, Analyst gộp, người (khi loại finding) | Hết hạn khi basis đổi |
| Quyết định | Loại (theo `04-human-in-the-loop.md` mục 2), mức, mặc định đã áp, lý do, người hoặc vai trò quyết | Mọi vai trò | Human queue đọc từ đây |
| Sự kiện | Nhật ký chỉ ghi nối của mọi thay đổi trên | Dispatcher | Nguồn sự thật để dựng lại trạng thái |

**Basis của một work unit** là thứ quyết định khi nào kết luận cũ còn dùng được (bước 7). Gồm:
- hash phần spec của operation;
- dấu vân tay của các file code liên quan (do Analyst ghi khi lập bản đồ);
- hash các câu trích expectation;
- phiên bản service đã quan sát.

**Knowledge** gồm các loại sau:
- công thức dựng dữ liệu, ví dụ "tạo household cần gọi X rồi Y";
- đặc tính của service: cách xác thực, kiểu phân trang;
- luật "không báo" do người đặt;
- điều lạ đã gặp.

Tester không đọc toàn bộ knowledge. Dispatcher chỉ đưa vào task phần có phạm vi khớp.

## 4. Lưu và ghi
- **Một người ghi:**
  - Chỉ Dispatcher ghi vào ledger.
  - Các session LLM ghi vào thư mục kết quả của mình, như hiện nay (`findings.jsonl`, `tests/`, `decisions.tsv`, cộng file kết quả task). Dispatcher nạp, kiểm hợp lệ, rồi mới ghi vào ledger khi session kết thúc và theo định kỳ trong lúc chạy.
  - Cách này tránh khóa giữa nhiều container, giữ được định dạng của kit, và cho phép từ chối đầu ra sai.
- **Định dạng:**
  - Mỗi department một file SQLite: bảng sự kiện chỉ ghi nối, các bảng trạng thái dựng từ sự kiện.
  - Xuất JSON và Markdown cho người đọc và cho giao diện về sau.
  - Không cần server, mang đi được, sao lưu bằng cách chép file.
- **Lease và số lần thử:**
  - Mỗi lần giao một task tăng số lần thử.
  - Kết quả của một lần thử đã hết hạn chỉ được nhận nếu chưa có lần thử mới hơn ghi kết quả. Nếu có, kết quả cũ được đánh dấu và giữ lại, không ghi đè (R 04 §6, fencing).
  - Request mà session cũ đã gửi thì không thu hồi được. Dispatcher ghi `data_effect` là không rõ cho data zone đó (bước 8).
- **Bất biến** (`00-prior-art.md` dòng 1 đến 4): không sửa kết luận cũ, chỉ thêm kết luận mới. Expectation đổi thì tạo revision mới.

## 5. Tiếp tục qua session
- **Ledger là sự thật duy nhất.** Một session mới không dựa vào bộ nhớ của session cũ. Nó nhận một gói gồm:
  - task;
  - work unit;
  - expectation liên quan;
  - area map;
  - knowledge có phạm vi khớp;
  - ghi chú của các lần thử trước cho cùng task.
- **Resume của Claude Code** chỉ dùng trong cùng một task, ví dụ khi cổng `kit done` trả về hoặc khi bị chặn vì hết hạn mức subscription. Khi resume không được, session mới nhận gói như trên.
- **Dừng cả department rồi chạy lại** (máy tắt, hết ngân sách, người tạm dừng): Dispatcher dựng lại trạng thái từ ledger.
  - Task đang làm mà hết lease thì quay về ready.
  - Campaign tiếp tục từ chỗ dừng.

## 6. Cái gì là code, cái gì là LLM
- **Code:** sinh skeleton, cấp mã ổn định, chuyển trạng thái, gom gói, nạp và kiểm đầu ra, tính basis, đánh dấu stale.
- **LLM:**
  - Analyst tách expectation và giả thuyết.
  - Tester kết luận work unit.
  - Reviewer phán quyết.
  - Manager quyết việc bỏ unit.

## 7. Câu còn mở
- Skeleton 700 đến 1.000 unit có quá vụn để báo cáo không. Có thể báo theo resource và aspect, chi tiết khi cần (bước 10).
- Dấu vân tay code liên quan do Analyst ghi có thể thiếu file. Bước 7 phải có quy tắc an toàn khi không chắc, tức là coi là đổi.
- Cách tester báo "unit đạt" mà không viết test riêng cho từng unit, khi một test phủ nhiều unit.
