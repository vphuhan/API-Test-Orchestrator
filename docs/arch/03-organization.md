# 03. Mô hình tổ chức của department

Bước 3 của kế hoạch kiến trúc. Tài liệu đề xuất các vai trò, việc của từng vai trò và cách chúng làm việc với nhau. Ledger và work unit chi tiết ở bước 5. Autonomy level và chỗ người can thiệp ở bước 4.

## 1. Nguyên tắc
0. **Một department cho một repo (một service).** Mỗi department có ledger, ngân sách và báo cáo riêng. Agent của department chỉ thấy repo của department mình, cộng bộ docs chung (wiki) ở chế độ chỉ đọc. Nhiều service thì có nhiều department chạy độc lập (`01-requirements.md` mục 6, câu 3).
1. **Việc tất định do code làm, việc cần phán đoán do LLM làm** (R 04 §9.1). Một vai trò là code thì không tốn token và không dao động.
2. **Các vai trò trao đổi qua ledger có cấu trúc**, không chat với nhau. Mỗi vai trò chỉ ghi vào phần ledger của mình. Mọi việc nằm trong ledger, nên session nào chết thì việc vẫn còn.
3. **Mỗi session LLM nhận một task nhỏ, có ngân sách và tiêu chí xong.** Không có session ôm cả campaign như agent hiện nay (`02-baseline.md` mục 6).
4. **Bộ điều phối ngoài sinh session**, không dùng subagent bên trong Claude Code. Lý do:
   - đo và chặn ngân sách cho từng session;
   - tiếp tục được khi session chết hoặc hết hạn mức subscription;
   - cô lập sự cố giữa các session;
   - không phụ thuộc chi tiết bên trong của Claude Code.

   Mỗi session là một lần gọi Claude Code headless trong sandbox, có prompt và quyền tool riêng theo vai trò, theo một trong hai cách xác thực (`01-requirements.md` mục 6).
5. **Tách người làm và người kiểm.** Tester không tự chấp nhận finding của mình. Reviewer không có ngữ cảnh của tester.

## 2. Đơn vị thời gian
- **Campaign:** một lần department làm việc cho một mục tiêu, ví dụ "kiểm toàn bộ bản 3.0" hoặc "kiểm lại sau bản sửa". Một campaign có thể kéo dài nhiều giờ hoặc nhiều ngày, qua nhiều lần dừng và chạy tiếp.
- **Task:** một việc trong ledger, giao cho một vai trò.
- **Session:** một lần chạy LLM để làm một hoặc vài task.

## 3. Các vai trò

| Vai trò | Làm bằng | Việc chính | Đầu vào | Đầu ra (ghi vào ledger) | Sống |
| --- | --- | --- | --- | --- | --- |
| **Manager** | LLM, model mạnh, ít lần gọi | Nhận yêu cầu của người, lập kế hoạch campaign (phạm vi, ưu tiên, chia ngân sách theo area), xử lý escalation, viết tóm tắt cho người | Yêu cầu, ledger tổng hợp, báo cáo độ phủ và chi phí | Kế hoạch campaign, phân bổ ngân sách, quyết định có lý do, tóm tắt | Mỗi mốc của campaign: bắt đầu, khi có escalation, cuối campaign |
| **Analyst** | LLM, mỗi session một area (nhóm nghiệp vụ hoặc một service) | Đọc spec, repo của department, docs chung. Lập area map: operation, luật và expectation có trích dẫn, điểm kiểm quyền, vòng đời trạng thái, giả thuyết. Biến chúng thành task test | Spec, repo của department, docs chung, kết quả quét, knowledge đã có | Area map, expectation (mã ổn định), task test mới, luật thiết kế đề xuất | Theo area; chạy lại khi area đổi |
| **Dispatcher** | Code | Xếp hàng task theo ưu tiên và rủi ro, gom gói vừa ngân sách, cấp lease, giao lại task hết lease, chặn khi hết ngân sách hoặc service treo, gọi Manager khi cần phán đoán | Ledger, ngân sách, trạng thái môi trường | Lịch giao việc, lease, sự kiện escalation | Thường trực trong campaign |
| **Tester** | LLM, mỗi session một task (`worker.md` mở rộng) | Viết và chạy test, kịch bản bằng kit; kết luận từng task: đã phủ, có finding, không kết luận được, bị chặn (kèm lý do); ghi điều đã học | Task, area map, knowledge, data zone được cấp | Kết quả task, test, draft finding, knowledge đề xuất, task đề xuất | Theo gói |
| **Scanner** | Code | Chạy Schemathesis, `authz-matrix`, `lifecycle`, `surface`; rà toàn bộ traffic bằng oracle tất định (5xx, lệch schema); biến kết quả thành task phân loại | Spec, tài khoản, giới hạn tốc độ | Kết quả quét, task phân loại | Chạy song song với Analyst, theo lịch của Dispatcher |
| **Verifier** | Code | Chạy lại test của finding từ trạng thái sạch hai lần; kiểm tự chứa; thu minimal chain bằng delta debugging khi có reset; cổng `kit done` | Draft finding, test, khả năng reset | Finding đã kiểm chứng hoặc trả về tester kèm lý do | Theo sự kiện "có draft finding" |
| **Reviewer** | LLM độc lập, context sạch, theo lô | Xét từng finding đã kiểm chứng: nguồn expectation có đúng ý không, có phải lỗi thật không. Ra phán quyết chấp nhận, loại hoặc trả về; phân loại (lỗi API, test sai, môi trường, docs không rõ); gắn độ tin | Lô finding, nguồn trích, code được dẫn | Phán quyết có lý do | Theo lô |
| **EnvOps** | Code | Theo dõi sức khỏe service, giới hạn tốc độ qua proxy, reset hoặc cấp data zone riêng cho mỗi tester, dọn dữ liệu, circuit breaker khi service treo | Cấu hình dự án, Backend | Trạng thái môi trường, data zone, sự cố | Thường trực trong campaign |
| **Reporter** | Code dựng số liệu; Manager viết lời | Dựng progress report, độ phủ, finding theo độ tin, phần làm theo giả định, chi phí, queue cần người | Ledger | Báo cáo campaign, diagnostic bundle | Định kỳ và cuối campaign |

Chưa đặt thành vai trò riêng:
- **Knowledge.** Điều đã học do tester đề xuất, phân tích gộp vào area map ở lần chạy sau. Bước 5 sẽ xét có cần tách không.
- **Phân tích thay đổi khi có bản mới.** Đây là việc của Analyst ở chế độ "bản phát hành" (diff bằng code, LLM chỉ xét chỗ mơ hồ), làm ở bước 7.

## 4. Luồng việc

![Luồng việc giữa các vai trò](diagrams/work-flow.svg)

## 5. Escalation
- **Tester** gặp việc ngoài gói (cần tiền đề chưa có, thấy area khác có vấn đề): ghi task đề xuất, không tự làm.
  - Bị chặn: ghi lý do có mã (thiếu dữ liệu, thiếu quyền, service lỗi, expectation mơ hồ), không hỏi người trực tiếp.
  - Expectation mơ hồ: Tester ghi câu hỏi thành clarification trong ledger. Analyst trả lời theo lô, mỗi câu trả lời phải có câu trích từ nguồn ngoài code của chính operation; unit được trả lời quay lại queue. Câu Analyst không trả lời được mới lên Manager hoặc human queue (F46, thêm 30/11).
- **Dispatcher** xử lý theo luật những gì có luật: giao lại, chia nhỏ, chờ môi trường. Còn lại thì gọi Manager. Ví dụ: hai expectation mâu thuẫn, area tốn gấp đôi dự kiến, nhiều task bị chặn cùng lý do.
- **Manager** tự quyết hoặc đưa việc vào human queue, theo autonomy level ở bước 4.

## 6. Tiêu chí xong
- **Task test:** có kết luận và bằng chứng. "Không kết luận được" và "bị chặn" là kết luận hợp lệ nếu có lý do, không phải xong. Không có kết luận thì task quay lại queue.
- **Area:** mọi work unit của area có kết luận, hoặc phần còn lại được Manager quyết dừng có lý do.
- **Campaign:** đạt mục tiêu, hết ngân sách, hoặc không còn việc có giá trị. Báo cáo cuối luôn nêu phần chưa làm.

## 7. Ánh xạ với thành phần hiện có (M)

| Vai trò | Thành phần hiện có | Thay đổi |
| --- | --- | --- |
| Manager | Chưa có | Mới |
| Analyst | Playbook B1 đến B4, `repo-map.md`, `expectations.md`, `hypotheses.md` | Tách khỏi tester; đầu ra thành task trong ledger, không chỉ là file ghi chú |
| Dispatcher | `Pipeline` trong `src/pipeline/pipeline.py` (tuần tự) | Viết lại thành bộ xếp hàng có lease và ngân sách |
| Tester | `agent_stage`, kit, `worker.md`, playbook B5 đến B7 | Nhận task thay vì cả service |
| Scanner | `prescan` | Chạy song song, có giới hạn tốc độ, ra task thay vì file |
| Verifier | `postscan`, `chains`, `minimize.py`, `isolation.py`, `kit done` | Chạy theo từng finding thay vì cuối lượt |
| Reviewer | `review_stage`, `prompts/review.md` | Theo lô, thêm phân loại và độ tin |
| EnvOps | `Backend`, `eval/harness/proxy.py`, `reset` | Thêm theo dõi sức khỏe, circuit breaker, cấp data zone |
| Reporter | `report()` | Progress report và cuối campaign, diagnostic bundle |

## 8. Câu còn mở cho các bước sau
- Model cho từng vai trò. Mặc định là model mạnh cho mọi vai trò, cấu hình được. Có nên dùng model rẻ hơn cho tester không là câu hỏi cho thí nghiệm E2 (bước 11).
- Số session song song tối đa và cách chia data zone (bước 6, 8).
- Analyst có nên chạy lại giữa campaign khi tester báo bản đồ sai không (bước 6).
- **Đã chốt (27/11/2026):** luồng đi qua nhiều service nằm ngoài phạm vi bản đầu. Department ghi phụ thuộc vào service khác như một tiền đề. Nghi vấn ở service khác được ghi thành mục "nghi vấn ở service X" trong báo cáo, department không tự kiểm.


**Bổ sung 01/12 (F29 phần 2):** thêm một lượt Analyst cấp campaign (`analyst_cross`), chạy một lần khi mọi area trong phạm vi đã có area map. Lượt này đọc các area map và cạnh nối giữa area, sinh unit cho hành vi trải qua nhiều area; unit gắn vào area sở hữu operation và giao cho Tester như unit thường. Mặc định tắt.
