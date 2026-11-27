# 11. Thí nghiệm kiểm chứng

Bước 11 của kế hoạch kiến trúc. Tài liệu chỉ thiết kế thí nghiệm, chưa chạy. Mỗi thí nghiệm có câu hỏi, chi phí, tiêu chí quyết định viết trước, và thời điểm chạy. Thí nghiệm tốn token sẽ được hỏi anh trước từng cái.

## 1. Đánh giá chung
Phần lớn quyết định ở bước 3 đến 10 chốt được trên giấy, nhờ bằng chứng từ P, R và t1 đến t3. Những gì giấy không trả lời được thường là **con số**: task size, chi phí thật, số tester song song.

Các con số đo trên Mealie **không dùng chung được cho dự án khác**, vì chúng phụ thuộc phần cứng, DB, cách dựng service và cỡ của area. Vì vậy mỗi thí nghiệm được gắn một trong ba nhãn:

| Nhãn | Nghĩa | Kết quả dùng thế nào |
| --- | --- | --- |
| **Kiểm cơ chế** | Kiểm một cơ chế của department có chạy đúng không. Mealie phù hợp vì đã biết trước 32 lỗi để chấm | Kết luận đúng hoặc sai cho cơ chế, dùng được ở mọi dự án |
| **Xu hướng** | Cho biết hướng (tốt hơn hay kém hơn), chưa đủ chắc với một case | Chọn mặc định ban đầu. Cần thêm Superset hoặc dự án thật để chắc |
| **Chốt mặc định** | Chỉ ra một con số khởi đầu cho Mealie | Không mang sang dự án khác. Trên dự án thật, department tự đo lại (mục 3) |

Thí nghiệm chia hai nhóm theo thời điểm:
- **Trước mẫu thử, 0 token LLM:** E0, E3a. Chạy được ngay.
- **Sau khi có khung mẫu thử, tốn token:** E1, E2, E3b.

## 2. Các thí nghiệm

### E0. System operation làm treo service (0 token LLM)
**Nhãn: kiểm cơ chế.**
- Kết luận chung, dùng được mọi nơi: quét tự động gọi system operation (khôi phục, nhập dữ liệu) có thể làm service treo, nên phải phân loại thao tác.
- Danh sách path cụ thể của Mealie thì không dùng chung được.
- **Câu hỏi:** loại `POST .../restore` (và các system operation khác) khỏi `kit st-scan` thì service có hết treo không?
- **Cách làm:**
  - Dựng stack Mealie như smoke test.
  - Chạy `kit st-scan --minutes 3` hai lần: một lần như cũ, một lần với `--exclude` cho các path sao lưu, khôi phục và nhập.
  - Đo số request chậm hơn 20 giây và số 502.
- **Tiêu chí:**
  - Lần loại trừ có 0 request chậm hơn 20 giây thì chốt cơ chế ở `08-environment.md` mục 1 và mục 2.
  - Còn request chậm thì còn nguyên nhân khác, phải tìm tiếp trước khi dựng phần EnvOps.
- **Chi phí:** khoảng 10 phút máy, 0 USD.

### E3a. Service chịu được bao nhiêu tải song song (0 token LLM)
**Nhãn: chốt mặc định** (phụ thuộc phần cứng, DB, cách dựng).
- **Câu hỏi:** trên Mealie, ở bao nhiêu luồng request đồng thời thì độ trễ còn ổn định?
- **Cách làm:**
  - Phát lại traffic đọc và ghi trong vùng của t3 (không có system operation) với 1, 2, 4 và 8 luồng.
  - Đo độ trễ p95 và tỷ lệ lỗi.
- **Tiêu chí:** số luồng lớn nhất mà p95 không quá gấp đôi mức của 1 luồng. Số này là N mặc định cho Mealie.
- **Giá trị chính là chính phép đo:** viết thành bước tự động để department tự chạy trên mọi dự án (mục 3).
- **Chi phí:** khoảng 15 phút máy, 0 USD.

### Kết quả E0 và E3a (27/11/2026, `eval/results/e0-e3a-154245`)
- **E0: đạt.** Loại system operation thì service hết treo: 0 request chậm, 0 lỗi 502, số request quét gửi được tăng khoảng 10 lần. Chi tiết và phần đã sửa ở `08-environment.md` mục 1.
- **E3a: N mặc định cho Mealie là 2.** Phát lại 150 GET, mỗi mức luồng 300 request, không lỗi:

  | Luồng | p50 (ms) | p95 (ms) | Request/giây |
  | --- | --- | --- | --- |
  | 1 | 6,9 | 13,7 | 125 |
  | 2 | 9,9 | 18,2 | 186 |
  | 4 | 18,4 | 33,2 | 203 |
  | 8 | 42,0 | 70,8 | 180 |

  - 4 luồng cho thông lượng cao nhất, nhưng p95 vượt ngưỡng gấp đôi của 1 luồng (27,4 ms). Vì vậy N = 2.
  - Con số chỉ đúng cho máy và cách dựng hiện tại.
  - Phép đo đã thành lệnh `kit load-probe` (F02). Lệnh chạy ở preflight trên mọi dự án và chỉ gửi GET.
  - Sau khi kiểm, mục đích đổi (anh duyệt 27/11): số đo dùng để đặt số worker của Scanner và giới hạn tốc độ của proxy, không để đặt N tester. Tester gửi rất ít request, nên N phụ thuộc budget và xung đột dữ liệu.

### E1. Task size và chi phí của cách chia theo area (tốn token)
**Nhãn: chốt mặc định** (cỡ area và chi phí phụ thuộc dự án).
- **Câu hỏi:** trên Mealie, gói 4 hay gói 8 work unit cho số unit kết luận trên mỗi USD tốt hơn? Analyst một area tốn bao nhiêu?
- **Cách làm:**
  - Chọn 3 area của Mealie có lỗi cài sẵn.
  - Chạy Analyst một lần cho mỗi area.
  - Chạy tester với gói 4 và gói 8, mỗi cỡ hai lượt.
- **Tiêu chí:**
  - Chọn task size có số unit kết luận trên mỗi USD cao hơn, với độ chính xác không thấp hơn, làm mặc định khởi đầu.
  - Đồng thời kiểm xem cơ chế tự chỉnh task size (mục 3) có hội tụ về cùng hướng không.
- **Chi phí ước:** khoảng 35 USD (3 area × (3 USD Analyst + 4 lượt × 2 USD)).

### E2. Model và bộ nhớ của tester (tốn token)
**Nhãn: xu hướng** (một case chưa đủ chắc).
- **Câu hỏi:**
  - Tester dùng model rẻ hơn có giữ được chất lượng không?
  - Knowledge từ các session trước có giảm chi phí cho mỗi gói không?
- **Cách làm:** cùng bộ gói của E1, chạy bốn cấu hình:
  - model mạnh, có knowledge;
  - model mạnh, không knowledge;
  - model rẻ hơn, có knowledge;
  - model rẻ hơn, không knowledge.
- **Tiêu chí:**
  - Đặt mặc định là model rẻ hơn cho tester nếu độ chính xác sau review giảm không quá 0,05 và số lỗi thật không giảm.
  - Bật knowledge mặc định nếu nó giảm ít nhất 20% chi phí mỗi gói mà không làm giảm độ chính xác.
  - Cả hai chỉ là mặc định: kiểm lại trên Superset trước khi coi là chắc.
- **Chi phí ước:** khoảng 40 USD.

### E3b. Nhiều tester song song (tốn token)
**Nhãn: kiểm cơ chế** (cơ chế cấp data zone riêng).
- **Câu hỏi:** các tester có giẫm lên nhau không? Có test không tự chứa, hay finding sai do dữ liệu của tester khác không?
- **Cách làm:**
  - Chạy N tester (N lấy từ E3a) trên N area trong một campaign ngắn, mỗi tester một data zone riêng.
  - Đếm số test bị Verifier trả về vì phụ thuộc dữ liệu ngoài vùng.
- **Tiêu chí:** 0 finding sai do dữ liệu của tester khác. Có thì sửa cách cấp data zone trước khi tăng N.
- **Chi phí ước:** khoảng 15 USD.

## 3. Department tự đo lại trên dự án thật
Vì các con số "chốt mặc định" không dùng chung được, department tự hiệu chỉnh ở đầu mỗi campaign và trong lúc chạy:
- **Sức chịu tải của service** (F02, `kit load-probe`):
  - Chạy ở preflight: 0 token, vài phút, chỉ gửi GET, dừng ngay khi service chậm hoặc lỗi.
  - Kết quả đặt số worker của Scanner và giới hạn tốc độ của proxy, có trần do cấu hình đặt.
  - Campaign sau dùng lại số cũ nếu phiên bản service và cấu hình môi trường không đổi.
- **Số tester song song:**
  - Đặt theo budget, hạn mức model và xung đột dữ liệu, không theo sức chịu của service (tester gửi rất ít request).
  - Trong lúc chạy, circuit breaker và theo dõi độ trễ vẫn hạ N khi cần (`08-environment.md` mục 5).
- **Task size và chi phí area:**
  - Vài gói đầu dùng cỡ mặc định.
  - Sau đó Dispatcher chỉnh task size theo chi phí thực tế trên mỗi unit kết luận, trong giới hạn cấu hình.
  - Manager dùng chi phí thực tế của các area đầu để chia lại ngân sách ở mốc 25%.
- **Reporter** ghi rõ các con số đã hiệu chỉnh và căn cứ, để bên nhận và ta đọc được.

Mealie và Superset vẫn cần cho các thí nghiệm kiểm cơ chế (E0, E3b) và để kiểm việc tự hiệu chỉnh này có chạy đúng không, vì ta biết trước lỗi để chấm.

## 4. Thứ tự đề xuất
1. **E0 và E3a ngay** (0 token). Kết quả bổ sung vào `08-environment.md`. E3a được viết sẵn thành bước preflight tự động.
2. **Dựng khung mẫu thử tối thiểu:** ledger, Dispatcher, một Analyst, một Tester, Verifier hiện có.
3. **E1, rồi E2 và E3b.** Hỏi anh trước từng cái.
4. **Sau đó mới tới các phép đo M1 đến M6** (`10-observability-eval.md`).

Tổng chi phí của các thí nghiệm tốn token ước khoảng 90 USD, chưa gồm M1 đến M6.
