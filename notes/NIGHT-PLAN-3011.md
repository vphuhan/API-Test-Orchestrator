# Kế hoạch làm đêm 29/11 đến 8h30 sáng 30/11/2026 (giờ Việt Nam)

## Luật chạy
- Không kết thúc trước 8h30. Xong một việc thì sang việc kế tiếp; hết danh sách thì làm mục "Khi rảnh".
- Gặp vướng thì không ngồi chờ:
  - Relay rate limit hoặc lỗi: ghi lại, làm việc 0 token; cứ 10 phút thử lại, tới 8h.
  - Hết token hoặc hạn mức: đợi reset rồi làm tiếp từ chỗ dừng (đọc file này, `notes/HANDOFF.md`, `notes/NIGHT-3011.md`).
  - Sửa một lỗi quá 30 phút chưa xong: ghi vào mục "Còn mở" của tài liệu tính năng, chuyển việc.
- Theo `CLAUDE.md`: 4 bước mỗi tính năng (thiết kế, build, kiểm có ghi, cập nhật PLAN, DECISIONS, HANDOFF); term theo glossary; không overfit Mealie; Superset là case giữ lại.
- Git: làm trên `develop`, commit theo tính năng (message mở đầu bằng mã), push `origin develop` sau mỗi tính năng xong. Không đụng `main`. Prompt và skill cần đo thì làm trên `feature/<mã>-<tên>`.
- Chi phí LLM: tổng tối đa 50 USD cả đêm, chỉ qua relay. Relay hết hạn mức hoặc rate limit thì đợi và thử lại, làm việc 0 token trong lúc chờ. Tuyệt đối không dùng subscription của anh. Không chạy judge LLM (DECISIONS 30/11): bằng chứng lỗi thật là test FAIL trên bản cũ, PASS trên bản vá.
- Sau mỗi mốc ghi 3 đến 5 dòng vào `notes/NIGHT-3011.md` (đã làm, số đo, chi phí, vướng gì). 8h viết tóm tắt ở đầu file.

## Việc 1: Scanner (F17, F18)
Scanner là code, không phải agent.
- F17: chạy `kit st-scan` (qua proxy, mặc định GET và POST) và `kit st-triage` theo area. 5xx tái hiện được qua Verifier thành finding thẳng (nhãn Scanner, không qua Reviewer). Tín hiệu dễ báo nhầm (đầu vào sai vẫn được nhận, role thấp nhận 2xx, lệch schema) thành triage unit cho Tester, có trần mỗi area.
- F18: rà traffic sau lô Tester; 5xx chưa thuộc finding nào thành triage unit, một lần mỗi campaign.
- Kiểm: L0; quét thật trên Mealie (0 token); một lượt L2 nhỏ nếu còn ngân sách. Đo thêm: bao nhiêu finding của `f35-l2` mà Schemathesis không bắt được.

## Việc 2: Manager bản gọn (F22, F23 phần cần trước)
- Human queue: unit `inconclusive` cùng lý do (ví dụ K3 `ambiguous_expectation`) gom theo resource thành một câu hỏi; `qadept queue` xem, `qadept decide` trả lời; trả lời xong unit về `ready` kèm expectation nguồn "người".
- Intake: từ một câu yêu cầu của dev (cộng diff hoặc ticket nếu có) ra test brief (`docs/arch/12-entry-points.md` mục 5); người duyệt rồi campaign chạy theo brief. Thêm term mới vào glossary trước.
- Kiểm: L0; thử intake trên Mealie với 2 đến 3 yêu cầu mẫu.

## Việc 3: Bộ skill theo aspect, có cơ sở
- Research trước, trích nguồn, ghi ở `research_notes/aspects/<aspect>.md`: OWASP API Security Top 10 (2023), OWASP ASVS (Access Control), OWASP WSTG (Authorization testing), CWE liên quan, tool và paper về kiểm quyền tự động (kiểu Autorize, RESTler, ZAP, BOLA/IDOR detection).
- Skill cho K3, K4, K5, K6, K7, K8 trong kit: khi nào áp dụng, checklist ca kiểm, dựng dữ liệu hai tài khoản và hai tenant, oracle, lỗi hay gặp khi kết luận, nguồn. Không mang tên trường hay path của Mealie.
- Tool tất định hỗ trợ, ví dụ: phát lại request của tài khoản A bằng tài khoản B và tenant khác rồi so kết quả; kiểm mass assignment bằng trường ngoài schema. Làm thành tính năng riêng nếu đáng.
- Bench có lỗi bảo mật và phân quyền rõ: khảo sát OWASP crAPI, VAmPI, DVWS-node hoặc tương tự; chọn một cái có danh sách lỗi công bố, dựng được bằng Docker; tạo case `eval/cases/<tên>/`. Không tune skill theo case này.
- Đo: có skill so với không skill trên cùng area (Mealie và bench mới), trong ngân sách.

## Việc 4: UI cho luồng qadept (làm sau việc 1 đến 3)
- Đọc bản UI đã tích hợp trong repo cũ `API Test Orchestrator` (**chỉ đọc**, không sửa repo đó): `prototype/v2-qc/` (HTML, JS tĩnh) được `src/orchestrator/web.py` (FastAPI, lệnh `python -m orchestrator serve`) phục vụ, kèm JSON API `/api/live/*` (begin, answer, assume, dev claim, ready, fix, ac confirm, ask) và `/api/scoped/*`; `src/orchestrator/live.py` dịch DB sang `window.DATA` cho `app.js`. Thiết kế liên quan: `handoffs/PROPOSAL_TO_CHUC_QUAN_LY_MODULE_2026-11-11.md`, `docs/reports/mvp-agent-tich-hop.md`. Bản `prototype/app` (10/11, ba vùng Nguồn, Review, Chat) chỉ tham khảo bố cục.
- Bản cũ tổ chức theo user story và ticket (dev nhận, Ready to test, sửa); luồng mới theo campaign, test brief, area, work unit, finding, human queue.
- Viết thiết kế trước (`docs/features/F<mã>-ui.md`): giữ gì từ prototype (stack, component, cách hiển thị), đổi gì để khớp luồng: tạo campaign (analyze hoặc full, intake ra test brief), duyệt brief, theo dõi tiến độ unit theo area, danh sách finding (dùng lại phần dữ liệu của report F32, F33), trả lời human queue, xem chi phí.
- UI chỉ đọc ledger và gọi lệnh `qadept`, không có logic riêng; chép phần dùng được sang repo này, không import từ repo cũ.
- Build bản chạy được tối thiểu nếu kịp: xem campaign, unit, finding, queue. Kiểm bằng trình duyệt trên ledger của `f35-l2`.

## Khi rảnh (làm lần lượt, hết thì quay lại đo thêm lượt cho việc 1 đến 3)
1. Tách phần chấm cơ học (lỗi cài sẵn kích hoạt trên traffic) khỏi judge trong `blind_grade.py`.
2. Chạy `upstream_check.py` cho mọi lượt cũ chưa kiểm (ví dụ `w1-l2e`, `f31-l2-mealie`); cập nhật tỷ lệ lỗi thật trong `notes/REPORT-2811.md`.
3. Lượt lặp lại cấu hình F35 trên Mealie để đo độ dao động (cùng 3 area), rồi một lượt trên 4 area của L2e.
4. Chạy cấu hình hiện tại trên Superset (case giữ lại) một lượt để kiểm tính di động; chỉ ghi số, không tune.
5. F29 lỗi xuyên area: build theo thiết kế đã có.
6. Dọn object đã tạo sau campaign (phần dọn dẹp của F20) dựa trên `registry.jsonl` của proxy.
7. Chạy song song N session (F21): thiết kế, build nếu kịp.
8. Thiết kế F25 (kiểm tăng dần, regression suite chạy lại finding cũ).
9. Analysis report dạng HTML (F32 còn mở).
10. Rà RUNBOOK, HANDOFF, ARCHITECTURE cho khớp `develop`; sửa chỗ lệch.
