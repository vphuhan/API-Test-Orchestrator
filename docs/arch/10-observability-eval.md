# 10. Quan sát, ngân sách, báo cáo và cách đo

Bước 10 của kế hoạch kiến trúc. Ba phần: department tự ghi lại gì để người và ta đọc được, ngân sách được giữ thế nào, và đo kiến trúc này ra sao trên Mealie và Superset.

## 1. Ghi lại
- **Theo session:**
  - prompt, task nhận vào, sự kiện của agent (`agent-events-*.jsonl` như hiện nay), đầu ra, chi phí, thời gian, mã thoát;
  - mã session được gắn vào mọi request qua proxy.
- **Theo department:** nhật ký sự kiện của ledger (`05-work-and-state.md` mục 3), log của Dispatcher (giao, thu, escalation, circuit breaker), và traffic có mã session.
- **Lọc bí mật trước khi lưu:** dùng lại bước `scrub` của harness hiện có, mở rộng cho cả hai cách xác thực.

## 2. Coverage ledger
- **Ma trận area × aspect**, đếm unit theo trạng thái (passed, defect, inconclusive, blocked, Bỏ, stale, chưa làm). Đây là bảng người đọc đầu tiên.
- **Theo operation:**
  - tỷ lệ operation có ít nhất một 2xx, từ traffic (`eval/harness/process_metrics.py`, chuyển vào framework);
  - tỷ lệ operation có ít nhất một unit đã kết luận.
- **Độ phủ code** (chỉ trong eval, không giao bên nhận): `coverage.py` nạp vào service, phục hồi từ repo cũ (DESIGN mục 4).

## 3. Ngân sách
- **Phân cấp:**
  - campaign (soft cap và cứng);
  - area (Manager chia);
  - task (trần của gói);
  - session (dừng ở trần của task).
- **Đơn vị đo theo cách xác thực:**
  - API key: USD do relay báo, cộng token.
  - Subscription: số session, phút làm việc và số session song song. Không có USD.
  - Bộ điều khiển giữ cả hai loại ledger. Trần đặt theo loại đang dùng.
- **Thực thi:**
  - Mỗi session có hạn giờ (cơ chế `deadline` của harness hiện có) và trần chi phí. Dispatcher theo dõi chi phí trong lúc session chạy và dừng session khi vượt.
  - Chạm soft cap hoặc cứng của campaign thì xử lý theo `04-human-in-the-loop.md` dòng 3 và 4.
- **Hết hạn mức subscription:**
  - Dispatcher nhận ra thông báo giới hạn của Claude Code, ghi thời điểm có thể chạy lại, rồi tạm dừng giao việc LLM.
  - Việc code vẫn chạy: hồi quy, Verifier, rà traffic. Department tiếp tục khi hạn mức mở lại.
- **Chỉ số trong báo cáo:**
  - chi phí theo vai trò và theo area;
  - chi phí cho mỗi unit đã kết luận và cho mỗi finding được chấp nhận;
  - phần ngân sách mất vào session lỗi.

## 4. Báo cáo
- **Progress report** (ở mỗi budget checkpoint): độ phủ, finding mới, chi phí, sự cố môi trường, các mục mới trong human queue.
- **Campaign report:**
  - tóm tắt do Manager viết;
  - finding theo độ tin, rồi theo rủi ro, mỗi cái có request tái hiện, minimal chain và nguồn expectation;
  - giả định đã dùng;
  - việc department tự quyết (mức B) và việc chờ người (mức C, D);
  - phần chưa làm và lý do;
  - nghi vấn ở service khác;
  - chi phí;
  - thay đổi của regression suite.
- **Định dạng:** Markdown cho người, JSON cho máy và cho giao diện về sau.
- **Diagnostic bundle gửi về ta:** ledger (SQLite), log Dispatcher, log session, traffic đã lọc, cấu hình (không bí mật), kết quả preflight, phiên bản framework, kit và model. Bên nhận chỉ cần gửi một file.

## 5. Đo kiến trúc
**Quy trình** (DESIGN mục 4): chạy khô, đóng băng (tag git), chạy thật, chấm mù, review chống overfit. Mealie là tập phát triển. Superset là tập giữ lại, không tune theo.

| # | Phép đo | Cách làm | Câu hỏi trả lời |
| --- | --- | --- | --- |
| M1 | Department so với một agent tuần tự | Cùng ngân sách trên Mealie bản lỗi: pipeline hiện tại (kiểu t3) và department | Kiến trúc mới có phủ rộng hơn và bắt nhiều lỗi thật hơn không |
| M2 | Department so với mốc công cụ | Schemathesis chạy hết sức, EvoMaster (mốc cũ: 22 lỗi gốc thật) | Có đạt hoặc vượt mốc mạnh nhất không |
| M3 | Tăng dần, bản lỗi sang bản vá | `07-incremental.md` mục 6 | Có đóng đúng finding đã vá không, campaign 2 tốn bao nhiêu |
| M4 | Tăng dần, bản vá sang bản lỗi | `07-incremental.md` mục 6 | Có bắt lỗi mới mà không chạy lại toàn bộ không |
| M5 | Di động | Superset, không chỉnh gì sau khi đóng băng | Kết quả có giữ được trên framework khác không |
| M6 | Nhiều campaign | Mealie, 2 hoặc 3 campaign nối tiếp với trần 50 USD mỗi campaign | Ledger và tiếp tục qua session có làm độ phủ tăng đều không |

**Chỉ số cho mọi phép đo:**
- tầng 1: phủ operation, phủ code;
- tầng 3: số lỗi thật khác nhau, độ chính xác;
- tầng 4: số lỗi đã cài bị bắt, tách theo nhóm chính và thách thức, và theo mức tài liệu;
- chi phí, thời gian, số mục trong human queue.

**Đánh giá chẩn đoán** (F47, thêm 01/12): ngoài đếm lỗi, mỗi lỗi đã biết bị bỏ sót được gán khâu đầu tiên làm rơi nó trong detection funnel: G0 nguồn, G1 phạm vi, G2 nhắm tới, G3 luật, G4 thực thi, G5 chạm, G6 kích hoạt, G7 nhận ra, G8 giữ được. Kích hoạt lỗi upstream xác định bằng differential replay (chạy lại mọi test của lượt trên bản lỗi và bản vá). Lớp chung chỉ có số đếm theo khâu, aspect, defect class, mức tài liệu, yêu cầu kích hoạt; chi tiết từng lỗi ở `eval/private`. Scorecard mỗi lượt: recall theo catalog, miss cause, precision, độ phủ (F24), chi phí (F24), độ ổn định qua lượt lặp. Mỗi tính năng đổi hành vi agent khai khâu mục tiêu và đo bằng component run (F41) trên khâu đó (`docs/features/TEMPLATE.md`, mục "Đo tác động").

**Tiêu chí đề xuất** (chốt trước khi đo):

| Phép đo | Tiêu chí |
| --- | --- |
| Độ chính xác | Ít nhất 0,80 |
| M1 | Lỗi thật nhiều hơn agent tuần tự, cùng ngân sách |
| M2 | Lỗi thật không kém mốc mạnh nhất |
| M4 | Bắt ít nhất 80% số lỗi mà một campaign đầy đủ bắt được, với chi phí không quá 30% |
| M5 | Độ chính xác ít nhất 0,80, và lỗi thật không kém Schemathesis trên cùng case |

**Lặp lại:** dao động giữa các lần chạy khoảng 3 điểm (P), nên mỗi phép đo cần ít nhất 2 lượt trước khi kết luận. Đây là chi phí lớn, sẽ hỏi anh trước từng phép đo.

**Quan hệ với điều kiện A, B, C** (DESIGN mục 3): A/B/C đo giá trị của source và kit trong một agent. M1 đến M6 đo kiến trúc department. Có thể giữ A/B/C như phép đo phụ. Em đề xuất dừng A/B/C tới khi có mẫu thử department, để không tốn token cho kiến trúc cũ.

## 6. Câu còn mở
- Tiêu chí ở mục 5 là đề xuất, cần anh chốt trước khi đo.
- Đo độ phủ code trên Superset (Python, gunicorn) cần thử cách nạp `coverage.py`.
