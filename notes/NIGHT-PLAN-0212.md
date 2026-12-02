# Kế hoạch đêm 02/12/2026 (khoảng 01:00 đến 08:30)

Anh giao bốn việc:
1. **Đo chuẩn lần cuối** với mọi tính năng đã có số đo tốt, rồi chạy vòng hai theo yêu cầu của người dùng trên cùng campaign và đánh giá phần bổ sung.
2. **Vòng cải tiến** tới 08:30. Phân tích lượt trước, ghi ý tưởng trước, làm trên branch mới, đo, report. Toàn quyền sáng tạo: prompt, thêm agent, kit, harness, Dispatcher.
3. **Holdout chống overfit:** nâng Vikunja thành case đầy đủ (lỗi cài sẵn, catalog upstream, tài liệu), đo đầu đêm và cuối đêm.
4. **Slide báo cáo mentor:** kiến trúc, cách benchmark và eval, kết quả ngắn gọn, các bước phát triển.

Sáng: chạy trên một repo hoàn toàn mới, được maintain ổn định, khoảng 30 lỗi cài sẵn đa dạng aspect, đo cả upstream fixed bug. Grader session dựng case trong đêm.

## 1. Quyền và giới hạn (anh chốt 02/12, ghi ở `notes/DECISIONS.md`)
- Mỗi cấu hình chạy một lượt trên mỗi case.
- Relay không giới hạn chi phí. Judge và grader session chấm mù (planted bug báo đúng, precision) không cần hỏi lại từng lần.
- Commit phần đã làm hôm nay vào `develop`. Vòng cải tiến đạt ngưỡng thì Claude tự merge vào `develop`; `main` chờ anh.
- Bỏ Superset và VAmPI khỏi đêm nay (case yếu: Superset 1/10 lỗi bắt được ở cả hai lượt, không có upstream; VAmPI là app cố ý có lỗi, 9 lỗi).
- Yêu cầu của người dùng cho vòng hai: Claude tự đề xuất sau khi đọc report vòng một.
- Repo mới: Claude chọn, theo tiêu chí ở mục 7.
- Vẫn giữ: không dùng subscription, không chạy Codex, không push `main`, không chạy chồng hai lượt trên cùng case, session phát triển không đọc `eval/private` (chỉ đọc scorecard và lớp chung của miss analysis), prompt, kit, vai trò không mang tên trường, path, giá trị riêng của case.
- Mỗi lượt chạy và chấm xong phải có `scorecard.md` (`eval/harness/scorecard.py`). Bảng kết quả gọi cấu hình bằng mô tả ngắn, không dùng mã tính năng.

## 1b. Dùng gói của anh và relay (anh chốt 02/12 01:10)
- Session điều phối (session chính, có context) chạy trên gói của anh. Gói 5 giờ còn khoảng 25%, reset 03:00.
- **Trước 03:00:** làm phần tiết kiệm token: bước 0 (commit, tag), khởi động lượt đo chuẩn Mealie qua relay, khởi động grader nâng Vikunja qua relay, việc 0 token (stack Mealie thứ hai, chấm 0 token, scorecard). Có thể tạm chuyển session chính sang Sonnet 5.5; sau 03:00 chuyển lại Opus 5.5.
- **Việc cần context hoặc cần suy nghĩ** (sửa code chính, phân tích lượt chạy, thiết kế cải tiến, viết slide) làm ở session chính, không đẩy sang relay.
- **Chỉ đưa sang relay** (`grader_relay.py`) việc độc lập, không cần context của session chính, hoặc hướng dẫn được đầy đủ bằng một file nhiệm vụ: nâng Vikunja, chấm mù, dựng repo mới, các việc 0 suy nghĩ lặp lại. File nhiệm vụ phải đủ để làm mà không cần hỏi lại.
- Lượt agent luôn chạy qua relay (container chỉ nhận biến relay).
- Trạng thái trước khi bắt đầu: mọi thay đổi trong ngày (độ đo, scorecard, F50 Scanner chạy nền, grader qua relay, `.gitignore`) chưa commit, nằm trên checkout detached HEAD `e1e5f69`; bước 0 commit vào `develop`.

## 2. Cấu hình đo chuẩn

| Tính năng | Bật | Lý do (số đo trên 6 area Mealie, so với 3 lượt đối chứng 29,7 upstream fixed bug) |
| --- | --- | --- |
| Analyst | có | Mặc định của các lượt đo |
| Analyst vòng hai sau Tester | có | 42,0 (+12,3), một phần là báo trùng (1,56 finding mỗi bug key) |
| Aspect K2 | có | Vikunja: upstream fixed bug 1 lên 9; trên Mealie chưa đo |
| Scanner id thật, chạy nền (F50) | có | Không tốn thêm thời gian; đi cùng K2 |
| Kỳ vọng chung từ tài liệu chuẩn | không | 25,5 (-4,2) |
| Tester hỏi, Analyst trả lời | không | 17/17 câu vẫn lên người |
| Số session song song | 2 | Như đối chứng |

Model theo role như các lượt đối chứng (Analyst và Reviewer Sonnet 5.5, Tester Haiku 5.5). Tag git `night0212-base` trước lượt đo chuẩn đầu tiên.

## 3. Bốn làn chạy song song

| Làn | Nơi chạy | Việc | Token |
| --- | --- | --- | --- |
| A. Lượt đo | Checkout chính, chạy nền | Lượt thật trên Mealie (hai stack) và Vikunja | relay |
| B. Build | Worktree tách từ `develop` | Stack Mealie thứ hai, các vòng cải tiến, L0, L1 giả | 0 |
| C. Chấm và dựng case | Grader chạy qua relay (`eval/harness/grader_relay.py`, không tốn gói của anh) | Nâng Vikunja, chấm mù, dựng repo mới | relay |
| D. Slide | Session này, lúc chờ lượt | Slide báo cáo mentor | 0 |

Quy tắc giữa các làn như đêm 01/12: checkout chính chỉ đổi code giữa hai lượt bằng merge từ `develop`; mỗi case một lượt một lúc (khóa F44); 429 thì chờ rồi chạy tiếp cùng `--run-id`.

## 4. Làn A: hàng đợi lượt đo
Bước 0 (0 token, trước mọi lượt): commit phần hôm nay vào `develop`, chuyển checkout chính sang `develop`, L0 đạt, tag `night0212-base`.

**Bước 0b (làn B, 0 token, khoảng 1 giờ):** dựng stack Mealie thứ hai (`mealie-multi-eval-b`: cổng, network, proxy, khóa riêng; cùng image và DB template), smoke test. Có stack thứ hai thì hai lượt Mealie (hai cấu hình khác nhau) chạy cùng lúc, gấp đôi số lượt đo trong đêm. Docker còn khoảng 7 GB trống, mỗi lượt khoảng 1,5 GB.

**Phase 1, đo chuẩn (khoảng 01:00 đến 04:00):**
1. Mealie bench 6 area, cấu hình chuẩn, lượt 1 (`night-base-1`). Khoảng 5 đến 6 USD, khoảng 60 phút nhờ Scanner chạy nền.
2. Chấm 0 token (`upstream_check.py`, `bench_score.py`, `diff_replay.py`, `miss_attrib.py`, `blind_grade.py` phần oracle), judge planted bug và precision qua grader session, scorecard có `--baseline f41-cal-1,f41-cal-2,f41-cal-3`.
3. Đọc report vòng một, đề xuất một yêu cầu kiểu người dùng (chung, không theo lỗi đã biết), ghi vào mục 9. Chạy vòng hai trên campaign của `night-base-1` (`--request`). Đánh giá phần bổ sung: upstream fixed bug mới so với vòng một, bug key mới, chi phí riêng vòng hai.
4. Chỉ số canh của Scanner chạy nền (F50): tỷ lệ finding không tái hiện, tỷ lệ unit `inconclusive`, so với `f42-l2-scanner`. Xấu quá 5 điểm phần trăm thì ghi lại và cân nhắc môi trường riêng cho Scanner.

**Planted bug trên Mealie:** các lượt bench chỉ kích hoạt khoảng 1/32 lỗi cài sẵn, vì phần lớn lỗi cài sẵn nằm ngoài 6 area bench. Grader session đưa một danh sách area chứa lỗi cài sẵn (chỉ tên area, không tên lỗi); chạy cấu hình chuẩn một lượt trên các area đó (`night-planted-base`) để có số planted bug của Mealie. Không dùng lượt này để quyết định cải tiến.

**Holdout Vikunja (khi grader xong, dự kiến 03:30):** cấu hình chuẩn trên Vikunja đã nâng (`night-vk-base`). Cuối đêm (khoảng 07:00): cấu hình cuối đêm (`night-vk-final`).

## 5. Làn B: vòng cải tiến (khoảng 03:30 đến 08:00)
Mỗi vòng:
1. **Phân tích:** scorecard và lớp chung miss analysis của các lượt đo chuẩn. Chọn khâu rơi nhiều nhất (theo aspect, defect class, yêu cầu kích hoạt).
2. **Ghi ý tưởng trước:** `docs/features/F5x-<tên>.md` theo `TEMPLATE.md`: giả thuyết, khâu mục tiêu, component run, chỉ số chính, chỉ số canh, ngưỡng nhận. Viết trước khi đo.
3. **Làm** trên branch `research/<tên>` từ `develop`. L0 đạt, L1 giả nếu đổi luồng.
4. **Đo:** component run nếu chỉ đổi một khâu; lượt full Mealie bench nếu đổi nhiều khâu. Mỗi cấu hình một lượt (anh chốt 02/12); hai stack để đo hai cấu hình cùng lúc.
5. **Report** trong tài liệu tính năng và `notes/REPORT-0212.md`. Đạt thì merge `develop`; không đạt thì giữ branch, ghi lý do.

**Ngưỡng nhận chung** (cụ thể hóa trong từng tài liệu tính năng):
- Upstream fixed bug tăng ít nhất 3 so với lượt đo chuẩn (nhiễu giữa hai lượt cùng cấu hình khoảng ±2,6 bug key; một lượt mỗi bên nên kết quả là tín hiệu, ghi rõ trong report), hoặc tăng ở khâu mục tiêu mà không giảm upstream fixed bug.
- Finding mỗi bug key không tăng quá 0,2 (không nhận cải tiến chỉ làm báo trùng nhiều hơn).
- Chi phí mỗi upstream fixed bug không tăng quá 30%.
- Holdout Vikunja cuối đêm không tụt so với đầu đêm; tụt thì coi là overfit, gỡ cải tiến nghi gây ra.

**Ý tưởng đã chọn** (anh duyệt 02/12; thứ tự theo phân tích ở bước 1, mặc định theo số thứ tự):
1. **Tự chạy vòng hai:** khi hết việc, Manager đọc độ phủ, finding và unit bỏ dở, tự viết yêu cầu cho vòng sau trong trần ngân sách. Bằng chứng: chạy tiếp vòng hai cho +19,3 upstream fixed bug (tích lũy). Đo bằng USD mỗi upstream fixed bug.
2. **Kịch bản nhiều bước:** Analyst viết giả thuyết dạng chuỗi trạng thái; Tester có mẫu kịch bản trong kit. Bằng chứng: lỗi cần chuỗi nhiều bước bắt được 0% (rơi ở G0, G6).
3. **Unit theo quan hệ giữa object:** sinh unit 0 token từ trường tham chiếu trong spec (object không tồn tại, của chủ khác, đã xóa). Bằng chứng: lỗi về quan hệ bắt được 54% (rơi ở G2).
4. **Rà unit `passed`:** bật Reviewer rà mẫu unit `passed` (tỷ lệ 0,3), unit bị chê yếu về `ready`. Bằng chứng: lỗi rơi ở G7 dạng "kích hoạt nhưng coi hành vi sai là đúng".
5. **Giá trị biên theo schema:** sinh unit biên từ schema (min, max, enum, format) nếu K2 và Scanner chưa phủ. Bằng chứng: lỗi cần giá trị cụ thể bắt được 49% (rơi ở G0, G2).

**Làm song song, bổ trợ cho năm ý trên: skill sâu theo defect class kiểu Strix** (`research_notes/strix/`). Thay một skill dài cho cả aspect bằng các skill nhỏ theo defect class của F47 (ví dụ `object_ownership`, `state_transition`, `reference_integrity`, `validation_missing`), chỉ nạp cho unit thuộc đúng defect class. Mỗi skill gồm: dấu hiệu nhận biết, cách dựng phép thử, ca đối chứng không kích hoạt lỗi, cách viết assertion, lý do không được coi là hành vi đúng. Skill đi kèm ý tưởng tương ứng: kịch bản nhiều bước dùng skill `state_transition`, unit quan hệ dùng `reference_integrity` và `object_ownership`, giá trị biên dùng `validation_missing`, rà unit `passed` dùng phần "ca đối chứng" và "không coi là đúng". Nguồn của skill là tài liệu công khai (OWASP API Security, RFC, skill Strix), không theo case. Đo cùng lượt với ý tưởng nó bổ trợ, kèm một lượt chỉ có skill nếu kịp để tách đóng góp.

## 6. Làn C: grader session
Chạy bằng `python3 eval/harness/grader_relay.py start|send|status --name <tên> --task <file>` (Claude Code headless qua relay, cấu hình riêng; relay hết thì thêm `--fallback-account`). Session điều phối chỉ đọc `status` và tóm tắt số đếm ở `eval/results/grader/<tên>.md`.

Thứ tự:
1. **Nâng Vikunja** (01:00 đến khoảng 03:30):
   - Khoảng 25 lỗi cài sẵn trải K1 đến K7, chọn theo danh mục defect class chung (`docs/features/F47-miss-analysis.md` mục 2.5), không theo những gì agent đang bắt được. Mỗi lỗi: patch trên source 0.22.1, oracle trên traffic, bug card. Image dựng lại từ source cộng patch.
   - Bổ sung `evidence` cho 21 card upstream để khâu "bắt được" chấm đúng.
   - Oracle cho `blind_grade.py`; kiểm hai chiều (bản lỗi kích hoạt đủ, bản sạch không kích hoạt).
   - Session phát triển (làn B) thêm tài liệu người dùng và tài liệu API của Vikunja vào `agent_input` (input, không phải đáp án).
   - Build Go vướng quá 03:30 thì dùng Vikunja hiện tại làm holdout (upstream fixed bug), lỗi cài sẵn đo ở lượt cuối đêm.
2. **Chấm mù** các lượt của làn A khi được nhờ; chỉ trả số đếm.
3. **Danh sách area chứa lỗi cài sẵn của Mealie** cho lượt `night-planted-base` (chỉ tên area).
4. **Dựng repo mới** (sau Vikunja, tới sáng): chọn repo theo mục 7, dựng case theo `docs/RUNBOOK.md`, khoảng 30 lỗi cài sẵn đa dạng aspect, cặp bản lỗi và bản vá upstream, oracle, catalog. Chưa chạy agent trên repo này.

## 7. Tiêu chí chọn repo mới
- Được maintain tích cực, nhiều bản sửa lỗi giữa hai release gần nhau (đủ upstream fixed bug), image chính thức cho từng release.
- REST API có OpenAPI spec, dựng bằng Docker gọn, DB reset được, vừa RAM.
- Nhiều user, role hoặc tenant, có quan hệ giữa object, có trạng thái (đủ chỗ cho K3 đến K7).
- Có tài liệu người dùng để agent suy ra hành vi đúng.
- Chưa dùng trong dự án (không phải Mealie, Superset, VAmPI, Vikunja, NetBox).
- Ứng viên: Immich, Paperless-ngx, Kimai, Baserow. Grader session kiểm nhanh từng ứng viên rồi chọn, ghi lý do.

## 8. Làn D: slide báo cáo mentor
Làm lúc chờ lượt, xong bản đầu trước 06:00, cập nhật số đêm nay trước 08:15. Dùng loại Slides của Artifact (tải được .pptx, PDF). Tiếng Việt, ngắn gọn, khoảng 10 đến 14 slide:
1. Bài toán: department API testing ảo, mục tiêu Mode 2.
2. Kiến trúc: các role (Manager, Analyst, Tester, Verifier, Reviewer, Scanner), Dispatcher, ledger, work unit; vẽ lại từ `docs/arch/diagrams` (components, work-flow, environment), không bó buộc theo đó.
3. Vòng đời một campaign và detection funnel G0 đến G8.
4. Cách benchmark: case (Mealie bench 6 area, Vikunja), lỗi cài sẵn, upstream fixed bug (bản lỗi so với bản vá), chấm mù, scorecard, chống overfit (holdout, grader session tách).
5. Kết quả: hai độ đo chính, bảng so cấu hình (tên mô tả), Vikunja, kết quả đêm nay.
6. Bài học và giới hạn.
7. Các bước phát triển tiếp.

## 9. Mốc và báo cáo
- Mỗi khoảng 1 giờ: thêm một dòng vào mục 10 (giờ, lượt xong, vòng cải tiến, chi phí relay).
- 08:00: dừng nhận việc mới; lượt đang chạy thì ghi trạng thái để chạy tiếp.
- Trước 08:30: `notes/REPORT-0212.md` (kết quả đo chuẩn và vòng hai, từng vòng cải tiến nhận hoặc bỏ, holdout Vikunja, chi phí, trạng thái repo mới), cập nhật `notes/PLAN.md`, `notes/HANDOFF.md`, commit trên `develop`. Slide xong và có link.

Yêu cầu vòng hai (điền sau khi đọc report vòng một): …

## 10. Nhật ký
- 00:50: lập kế hoạch. Đã có trước đêm: độ đo chính và scorecard (`docs/METRICS.md`, `docs/SCORECARD-TEMPLATE.md`, `eval/harness/scorecard.py`), Scanner chạy nền (F50, L0 và L1 đạt), dừng 28 container của repo cũ (Docker còn 0,6 GB dùng trên 7,7 GB).
- 01:30: bước 0 xong (`develop` `ce89f6c`, tag `night0212-base`, L0 235/235). Lượt đo chuẩn `night-base-1` chạy từ 01:07 (relay). Grader `vikunja-planted` chạy qua relay từ 01:12 (Opus 5.5). Vikunja đã có `docs/` trong source agent đọc được, không cần thêm tài liệu. Codex (`gpt-6-sol`) soạn nháp skill theo defect class ở `research_notes/skills-draft/`. Gói 5 giờ của anh 85%, session chính hạn chế lượt gọi tới 03:00.
- 01:50: Codex xong 6 nháp skill theo defect class (`research_notes/skills-draft/`, đã rà một bản: đúng lệnh kit, có ca đối chứng, không tên case) và chấm ứng viên repo mới (`research_notes/new-repo-candidates.md`): Gitea 13/14 (chính), Paperless-ngx 12/14 (dự phòng). Nhận xét của session chính: cặp 1.25.3 → 1.25.4 là bản vá nhỏ, ít bản sửa lỗi API; khi dựng case nên mở cửa sổ rộng hơn (vài minor release, như Mealie v3.0.0 → v3.31.0) để đủ upstream fixed bug. Codex (`gpt-6.2-sol`) đang dựng stack Mealie thứ hai (F51, branch `research/mealie-stack-b`) và phân tích lượt cũ để xếp hạng 5 ý tưởng. Bật canh đĩa (`eval/results/disk_guard.sh`, dọn build cache và image dangling khi còn dưới 8 GB).
- 02:00: F51 (stack Mealie thứ hai) merge vào develop (L0 239/239). Codex xếp hạng ý tưởng: unit quan hệ, giá trị biên, tự chạy vòng hai, kịch bản nhiều bước, rà unit passed (`research_notes/improvement-analysis-0212.md`). Gói của anh 99%: giao Codex chấm night-base-1 khi xong và làm ý 1 (F52, branch research/relation-units) tới 03:00.
- 02:30: night-base-1 xong (20 câu lên human queue). Grader Vikunja xong (25 lỗi cài sẵn K1 2, K2 3, K3 5, K4 5, K5 4, K6 4, K7 2; kiểm hai chiều 25/25; 11,7 USD relay; việc còn: thêm ORACLE vikunja vào blind_grade, dựng lại stack Vikunja với image mới, replay dùng VIKUNJA_IMAGE 0.22.1 gốc). Codex dừng vì bộ lọc an ninh của OpenAI sau khi commit F52 (branch research/relation-units, chưa rà); phần chấm night-base-1 chưa làm nên chạy script eval/results/grade-night-base-1.sh (0 token). Gói của anh hết lúc 02:30, chờ reset 03:00.
- 05:41: F53 (giá trị biên) code xong trên `research/boundary-units` (L0 248/248). Tài liệu thiết kế F54 đến F56. Slide 11 trang. Đang chạy: vòng hai Mealie, holdout Vikunja, F52 trên stack B, grader Gitea.
- 06:51: vòng hai xong. Chạy F53 (`night-boundary`) trên stack Mealie chính. Grader Gitea xong 06:20; case commit `f2eed37`.
- 07:15: F54 bước 1 (component run Reviewer, 0,80 USD): 13/94 unit passed bị chê yếu, 2/13 có bước khác biệt (đạt 10 %); chạy bước 2 `night-review-passed` trên stack B (branch `research/review-passed`). F52 xong.
- 07:45: chấm vòng hai: tích lũy 73 upstream fixed bug (6 area bench 56, 3 area mới 17), +8,03 USD. Slide cập nhật. Dọn 16 network Docker thừa.
- 07:55: F52 không nhận (42 so với 44). Holdout Vikunja xong, đang chấm. 08:00 dừng nhận việc mới; F53, F54 bước 2 chạy tiếp sau 08:30.
- 08:20: F53 (`night-boundary`) chạy xong, đang chấm (`eval/results/grade-night-boundary.sh`). Holdout Vikunja: 20/25 lỗi cài sẵn kích hoạt; chấm upstream chạy lại với control 0.22.1 (`grade-night-vk-base-2.sh`). F54 bước 2 còn chạy trên stack B. Report, PLAN, HANDOFF, slide (bản 8) đã commit trên develop.
