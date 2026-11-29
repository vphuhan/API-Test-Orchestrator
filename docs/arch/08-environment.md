# 08. Môi trường và chạy song song

Bước 8 của kế hoạch kiến trúc, cho vai trò EnvOps (`03-organization.md`). Tài liệu gồm nguyên nhân service treo ở t1 đến t3, hai chế độ có và không có reset, cách cho nhiều tester chạy chung một service, và hợp đồng cho bên nhận.

![Môi trường, proxy và phân loại thao tác](diagrams/environment.svg)

## 1. Nguyên nhân service treo (đã tìm từ traffic, 0 token)
- Ở cả ba lượt, trong khoảng 10 đến 40 giây đầu của bước `kit st-scan`, Schemathesis gọi **`POST /api/admin/backups/{tên}/restore`** với một bản sao lưu nó vừa tạo.
  - t1: 12:29:33. t2: 12:49:04. t3: 13:01:21.
- Ngay sau đó service ngừng trả lời. Các request chậm hơn 20 giây (82 đến 85 mỗi lượt) đều nằm trong khoảng từ lúc gọi restore đến khoảng 6 phút sau.
  - Chúng trả 502 sau 300 giây, hoặc trả lời rất trễ.
  - `authz-matrix` và `lifecycle` chạy đúng trong khoảng này, nên toàn timeout.
- Ở t2, agent bắt đầu lúc 12:55:25, ngay sau khi khoảng treo vừa hết. Đây là lý do nó chỉ còn khoảng 4,6 phút và không làm được gì.
- Restore còn ghi đè dữ liệu của service. Bất kỳ tester nào chạy cùng lúc cũng mất trạng thái.
- **Vì sao lọt:** bộ lọc của `kit st-scan` (`filter_spec` trong `src/agent_kit/lib/stscan.py`) chỉ loại theo method. Nó bỏ `DELETE`, `PUT`, `PATCH`, và bỏ ghi lên tài khoản. `POST .../restore` là một hành động nguy hiểm nhưng dùng method `POST`, nên được giữ lại (`selection.txt` của t3, dòng 139). Lọc theo method là không đủ.
- **Kết luận:** lỗi nằm ở việc quét gọi một thao tác quản trị toàn hệ thống, không phải service quá tải. Đây đúng là loại thao tác `04-human-in-the-loop.md` dòng 18 xếp mức D.
- **Đã xác nhận bằng E0** (27/11/2026, 0 token, `eval/results/e0-e3a-154245`). Chạy `kit st-scan --minutes 3` hai lần từ trạng thái reset:

  | | Như cũ | Loại sao lưu, khôi phục, nhập |
  | --- | --- | --- |
  | Lời gọi restore | 1 (chờ 227 giây, trả 500) | 0 |
  | Request chậm hơn 20 giây | 33 | 0 |
  | 502 | 18 | 0 |
  | Số request quét gửi được | khoảng 1.000 | khoảng 10.000 |
  | Kiểm sức khỏe ngay sau quét | timeout 60 giây | 200 trong 48 ms |

  Ngoài việc làm treo service, restore còn làm quét chỉ gửi được khoảng một phần mười số request.
- **Đã sửa:** `kitcore.system_op` (`src/agent_kit/lib/kitcore.py`) gợi ý system operation từ path, cộng thêm mẫu riêng của dự án trong `/work/input/system-ops.txt`. `kit st-scan` bỏ các thao tác này trừ khi có `--allow-system`. `kit lifecycle` không tạo object ở collection loại này.
  - Trên spec Mealie, gợi ý bắt 15 thao tác: sao lưu, khôi phục, bảo trì, nhập, seed, debug.
  - Gợi ý cũng bắt nhầm vài thao tác chỉ ảnh hưởng một nhóm (seed dữ liệu cho group). Bắt nhầm theo hướng an toàn: quét bỏ qua thao tác đó, tester vẫn kiểm được bằng `kit test`.

## 2. Phân loại thao tác
Mỗi operation được xếp một trong ba loại. Analyst đề xuất (mức C), bên nhận cấu hình được, proxy thực thi.

| Loại | Ví dụ | Chế độ có reset | Chế độ không reset |
| --- | --- | --- | --- |
| Đọc | `GET` không tác dụng phụ | Tự do | Tự do |
| Ghi trong vùng của department | Tạo, sửa, xóa object do department tạo | Tự do | Chỉ trên object trong data zone của tester (mục 3) |
| Toàn hệ thống | Sao lưu, khôi phục, nhập dữ liệu hàng loạt, đổi cấu hình, xóa người dùng | Chỉ chạy như task độc quyền: dừng mọi tester khác, reset sau khi xong | Chặn (mức D) |

Gợi ý ban đầu do code đưa ra, từ tên và path (`admin`, `backup`, `restore`, `import`, `reset`, `settings`, `DELETE` trên user hoặc group). Gợi ý chỉ là đề xuất, không coi là đủ: danh sách cuối là cấu hình của bên nhận.

## 3. Hai chế độ môi trường

| | Có reset (Mealie, Superset trong eval) | Không reset (có thể là hệ thống đích `dev`, `stg`) |
| --- | --- | --- |
| Trạng thái đầu | Reset về fixture trước campaign và trước Verifier | Dữ liệu có sẵn, không ghi đè |
| Data zone của tester | Tiền tố tên cộng tài khoản theo vai trò | Tiền tố tên cộng tài khoản riêng. Có hỗ trợ đa tổ chức thì mỗi tester một tổ chức thử (hệ thống đích `stg` có Organization thử thứ hai) |
| Verifier | Chạy lại hai lần sau reset, delta debugging (`isolation.py`, `minimize.py`) | Chạy lại hai lần trên object mới do test tự dựng. Không thu chuỗi phụ thuộc trạng thái chung |
| Dọn dẹp | Reset | Xóa object department đã tạo, theo object registry (dưới). Xóa lỗi thì ghi tồn dư vào báo cáo |
| System operation | Task độc quyền | Chặn |

**Object registry:**
- Proxy ghi mọi object được tạo (id lấy từ response 201 hoặc 200 của request ghi) kèm tester tạo ra nó.
- Đây là căn cứ để dọn dẹp, và để chặn tester sửa object không phải của mình ở chế độ không reset.
- Request bị timeout thì ghi `data_effect` là không rõ (R 04 §6).

## 4. Chạy song song
- **Proxy là điểm thực thi chung.** Hiện proxy là `eval/harness/proxy.py` (chỉ có trong eval). Proxy phải chuyển vào framework vì bên nhận cũng cần. Proxy làm:
  - chặn host ngoài danh sách;
  - gắn và ghi mã session của từng request;
  - giới hạn tốc độ theo session và tổng;
  - chặn thao tác theo loại ở mục 2;
  - ghi traffic và object registry.
- **Sức chịu tải:** preflight chạy `kit load-probe` để đặt số worker của Scanner và giới hạn tốc độ của proxy (F02). Phép đo dừng ngay khi service chậm hoặc lỗi. Trên Mealie, service sập ở 16 luồng, nên đề xuất là 4 worker.
- **Số tester:** N đặt theo budget, hạn mức model và xung đột dữ liệu (mặc định 3). Trong lúc chạy, N hạ xuống khi độ trễ tăng (mục 5). Scanner chạy đồng thời nhưng chỉ đọc và ghi trong vùng của nó. Phần quét có system operation tách thành task độc quyền.
- **Task độc quyền** (system operation, reset): Dispatcher chờ các task khác xong, khóa toàn department, chạy, reset nếu có, rồi mở khóa.
- **Verifier ở chế độ có reset cần trạng thái sạch.** Nó chạy theo lô, xen giữa các campaign giao việc: lấy khóa, reset, chạy lại, mở khóa. Không reset mỗi khi có một finding.

## 5. Sức khỏe service và circuit breaker
- **Đo:** EnvOps gọi endpoint kiểm sức khỏe theo chu kỳ. Proxy cũng đo độ trễ và tỷ lệ timeout của traffic thật.
- **Circuit breaker:**
  - Mở khi có 3 timeout liên tiếp hoặc tỷ lệ lỗi 5xx vượt ngưỡng.
  - Khi đang mở, Dispatcher ngừng giao task cần service. Analyst và Reviewer vẫn chạy.
  - Thử lại sau 30 giây, rồi giãn dần.
- **Kết quả nhận được trong lúc circuit breaker** được ghi là "không kết luận: môi trường", không thành finding và không thành passed.
- **Treo lặp lại** (mức C, dòng 14): giảm số tester và tốc độ. Ở chế độ có reset, reset rồi chạy tiếp. Proxy đánh dấu request ngay trước lần treo để Analyst xét có phải system operation chưa được phân loại không.

## 6. Hợp đồng cho bên nhận
**File cấu hình dự án** (một department):
- service: URL, nơi lấy spec;
- repo và docs chung: đường dẫn;
- tài khoản theo vai trò, cách xác thực;
- khả năng reset, khả năng đa tổ chức;
- danh sách system operation;
- giới hạn tốc độ;
- ngân sách, cách xác thực model, autonomy level.

**Giao diện `Backend`** (mở rộng `src/pipeline/backend.py`):
- `preflight()`: kiểm cấu hình, model, service, tài khoản; báo thiếu gì.
- `health()`: trạng thái và độ trễ.
- `capabilities()`: có reset, có đa tổ chức, system operation.
- `reset(warm)`: trả về "không hỗ trợ" khi không có reset.
- `provision_zone(tester)`: tài khoản, tiền tố, tổ chức thử.
- `cleanup(zone)`: dọn dữ liệu theo object registry.
- `agent(role, prompt, budget)`: chạy một session trong sandbox theo cách xác thực đã cấu hình.

**Sandbox:**
- Mỗi session LLM một container.
- Mạng chỉ tới proxy và endpoint model.
- Repo của department và docs chung gắn chỉ đọc. Thư mục kết quả của session là nơi duy nhất được ghi.

**Hai cách xác thực model:**
- **API key qua relay:** biến môi trường, như `eval/harness/claude_local.py` hiện nay.
- **Subscription:** gắn thông tin đăng nhập Claude Code chỉ đọc vào container. Quyền tool của agent phải chặn đọc đường dẫn đó (cấu hình chặn trong settings của Claude Code), và phải có phép thử chứng minh việc chặn (R 07 §3).

## 7. Câu còn mở
- Gợi ý system operation từ tên có thể sót, ví dụ restore đặt ở path lạ. Cần phép thử trên Superset để xem gợi ý có sót không.
- Ở chế độ không reset, xóa object department đã tạo có thể bị service chặn, ví dụ xóa mềm hoặc thiếu quyền xóa. Tồn dư được báo, nhưng cần bên nhận cho biết có chấp nhận được không.
- Số tester song song không có con số chung cho mọi dự án. Đo ở E3b. Sức chịu tải của service do department tự đo ở preflight (F02).
