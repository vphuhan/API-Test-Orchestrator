# Handoff: mode2-explore

Đọc `README.md`, `docs/DESIGN.md`, `notes/REVIEW.md` trước. Người dùng là anh, em là Claude; trao đổi tiếng Việt, xưng anh/em, giải thích thuật ngữ, hỏi theo nhóm, không dùng em dash. Tài liệu dự án giọng trang trọng.

## Trạng thái (27/11/2026)
- Source Mealie v3.0.0 đã có ở `eval/cases/mealie-multi-eval/source` (32 bản vá áp sạch). Chưa kiểm trực tiếp với image.
- Kit (`src/agent_kit`), pipeline skeleton (`src/pipeline`, 1 test với Backend giả) đã viết. Chưa chạy với agent thật.
- Quyết định đã chốt: `notes/DECISIONS.md`. Còn mở: `notes/REVIEW.md` mục A (4, 5), C, D.

## Kiến trúc department API testing ảo (27/11, đang làm)
- Kế hoạch 13 bước (0 đến 12), mỗi bước một tài liệu trong `docs/arch/`, 4 điểm duyệt. Bản kế hoạch: `~/.claude/plans/pasted-content-id-acb4-l-n-k-graceful-pearl-of-dd8930ce-66ed-4f1a-b0c0-ae889da98c74.md`.
- Đã xong bước 0 đến 2 (`00-prior-art.md`, `01-requirements.md`, `02-baseline.md`). Anh đã trả lời 5 câu (ghi ở `01-requirements.md` mục 6): hai cách xác thực (relay, subscription), luôn có sandbox, nhiều repo cộng wiki, chưa cho chạy code, case thứ hai là Superset.
- Đã xong bước 3 và 4 (`03-organization.md`: 9 vai trò, điều phối ngoài sinh session, một department cho một repo; `04-human-in-the-loop.md`: 4 autonomy level A đến D, 21 loại quyết định). Anh đã duyệt 2 và chốt luồng xuyên service nằm ngoài bản đầu.
- Đã xong bước 5 đến 10 (`05-work-and-state.md` đến `10-observability-eval.md`). Chờ duyệt 3.
- Finding quan trọng ở bước 8: service treo ở t1 đến t3 là do `kit st-scan` gọi `POST /api/admin/backups/{tên}/restore` khoảng 30 giây đầu lượt. Chưa kiểm xác nhận bằng lượt quét loại trừ restore.
- Anh đã duyệt 3. Đã xong bước 11 (`11-experiments.md`: E0, E3a 0 token; E1, E2, E3b tốn token, khoảng 90 USD) và bước 12 (`ARCHITECTURE.md`, có thứ tự dựng 13 việc). Chờ duyệt cuối.
- Lượt t1 đến t3 đã chạy (0,64, 0,17, 1,03 USD). Đã sửa `src/pipeline/pipeline.py`: parser `_results`, postscan sau review trả về, báo cáo có mục chưa chấp nhận, reset sau quét sẵn. Chưa commit.

## Build (từ 27/11)
- Quy ước ở `CLAUDE.md`: term tiếng Anh theo `docs/GLOSSARY.md`; mỗi tính năng một file ở `docs/features/`; tiến độ ở `notes/PLAN.md`.
- Kiến trúc kỹ thuật ở `docs/tech/` (00 đến 07), chờ anh duyệt. Build theo walking skeleton: W0 rồi W1 đến W7.
- F01 xong. F02 đã đổi mục đích (số worker của Scanner và giới hạn tốc độ của proxy). Luật mới qua L0, chưa chạy lại L1. Phát hiện: Mealie sập ở 16 luồng.
- **W0 xong (27/11).** `python3 -m qadept run` chạy trọn campaign. L1 với fake tester, dừng rồi chạy tiếp đều đạt. L2 với Tester Haiku qua subscription của anh trên `organizer-tags` (`eval/results/w0-l2c`): 8/8 unit có kết luận, 6 finding, 6/6 verified sau khi sửa hai lỗi của Verifier. Có 2 finding (F002, F003) verified vì sai lý do: test gọi id bịa. Đây là việc đầu của W1 (F14).
- 50/50 test L0. Commit đầu `88dc97d`; phần W0 sau đó chưa commit.
- Xác thực: relay hoạt động lại từ 28/11 (có cả opus). Token subscription nằm trong Keychain `claude-subscription-token`, chỉ dùng khi anh cho phép từng lượt.

## W1 trên branch `explore/w1-quality-2811` (28/11, session tự làm khi anh vắng, chưa commit)
- Báo cáo đầy đủ: `notes/REPORT-2811.md`. Quyết định chờ anh duyệt: `notes/DECISIONS.md` mục 28/11.
- Relay hoạt động lại (Haiku, Sonnet, Opus 5.5 đều 200). Mọi lượt hôm nay qua relay, không dùng subscription.
- **F14 xong:** task gate nhận scenario (gốc của test id bịa ở W0); Verifier kiểm status (chỉ khi assertion về status FAIL), câu trích (`found`, `near`, `not_found`; bỏ tiền tố đường dẫn và tên hàm), vị trí code; suy loại test theo nội dung spec.
- **F15 xong:** Reviewer theo lô, trần độ tin, model theo role (`role_models`), rà mẫu passed (`review_passed_sample`), vòng làm lại (`reopen_returned`, `qadept_run.py --rework`).
- **F12 xong:** `area_sizing` (54 thành 39 area), K1, K2, K4, K6.
- **F13 kiểm:** Analyst tối thiểu (`--analyst`), expectation kiểm nguyên văn trong đúng file dẫn. Chưa có basis, xếp hạng luật, cập nhật bản đồ.
- **F16 xong:** case Superset, smoke 12/12; `spec_path` trong `case.yaml`; `kit doctor` chọn endpoint dò có nhiều tài khoản đọc được nhất.
- Lượt L2: `w1-l2a` đến `w1-l2h` (bảng ở `notes/REPORT-2811.md` mục 3). Lặp lại một cấu hình (L2b, L2g) cho thấy dao động lớn: so sánh một lượt chỉ là tín hiệu. Thí nghiệm Reviewer trên bộ cài sẵn: `w1-l2b-weak`, `w1-l2b-falsefind`, `w1-l2b-falsefind2`; đồng thuận: `w1-l2c-agree`.
- Công cụ mới 0 token: `eval/harness/compare_runs.py` (so lượt), `review_run.py` (chạy riêng Reviewer trên bản sao ledger), `score_planted.py` (chấm bộ cài sẵn), `reverify_session.py` (chạy lại Verifier trên output cũ, nay chép cả unit của Analyst).
- Prompt Tester đã sửa sau các lượt so sánh: định dạng `--quote` (dùng ở L2g, L2h) và K3 chặt hơn (dùng ở L2h).
- 77 test L0 đạt (`python3 -m pytest -q tests`). L1 trọn luồng cuối ngày với `--analyst --rework --sizing` và session giả (`eval/results/w1-l1-final`) chạy hết, campaign `done`. Smoke Mealie và Superset đều 12/12.

## Bàn giao hệ thống đích (29/11 tối, branch `explore/w1-quality-2811`, chưa commit)
- Bối cảnh: 30/11 anh giao project cho một thành viên trong team có quyền đọc GitLab, Jira, Confluence của hệ thống đích. Người đó dựng môi trường test; module phải chạy đúng khi có môi trường. Mục tiêu: chứng minh bắt được lỗi thật, không phủ hết (`notes/DECISIONS.md` 29/11).
- **F30** (`docs/features/F30-analyze-handover.md`): analyze mode, `sources` nhiều repo và docs, `qadept preflight`, `qadept prepare-docs`, analysis report có xếp hạng area, campaign chỉ làm trong area đã chọn. L0, L1, L2 đạt (L2: analyze 3 area Superset qua relay, 0,69 USD, 33 expectation, 35 rule unit).
- **F31** (`docs/features/F31-target-proxy.md`): proxy cho target thật trong `src/qadept/proxy/`: tài khoản ngoài tầm agent, làm mới token, write scope `own`, chặn system operation, giới hạn tốc độ; preflight mức C. L0, L1 (service giả) đạt. L2 đạt (`eval/harness/f31_l2.py`, 0,49 USD): Mealie đóng vai stg, Tester LLM thật qua proxy, không reset, 9 finding verified và được Reviewer chấp nhận. Hai lỗi tìm được trong lúc kiểm, đã sửa: proxy không vào mạng campaign (comment nuốt `--network`); registry bỏ sót id trả dạng chuỗi trần. Chưa chạy trên hệ thống đích.
- Chưa có bước duyệt plan giữa analyze và full: người dùng đọc analysis report rồi sửa tay `areas` trong cấu hình (F22, F23 chưa làm).
- **F32** (`docs/features/F32-report-html.md`): campaign report có bảng bước tái hiện (trước đây dòng Request gần như luôn trống) và bản HTML `ws/reports/<campaign>.html` sinh cùng lúc. Mẫu: `eval/results/f31-l2-mealie/ws/reports/c01.html`. Markdown viết finding đã xác minh theo dạng bug ticket: bảng thông tin, response thực tế ở bước hỏng, đoạn `bash` với `curl` chạy lại được qua proxy (`BASE`, `X-QA-Account`); bản HTML có cùng đoạn lệnh, nút "Chép".
- **Hướng dẫn cho người nhận:** `docs/RUNBOOK.md`. Đầu vào hệ thống đích: `targets/example/` (spec ba service, wiki đã chuyển văn bản, cấu hình mẫu, mẫu file tài khoản và lệnh đăng nhập cookie cộng CSRF).
- Thư mục Drive nền tảng nội bộ anh gửi: không có tài liệu dựng môi trường test hệ thống đích. Có sơ đồ sandbox của nền tảng nội bộ (egress proxy chèn model key, sandbox không có Docker: module hiện cần Docker để chạy session), user story mẫu `US-1.txt` (AC Given/When/Then, nguồn expectation tốt), bản nháp `04-workflow-and-orchestration.md`. Zip `ai-sdlc-poc` chưa tải (anh bảo không cần).
- Từ spec hệ thống đích: `service-c` là API nội bộ; `service-b` dùng cookie `app_sid` cộng `X-CSRF-Token` cộng `Origin`; `service-a` dùng bearer, Organization từ claim `oid`.
- Bản nháp kiến trúc entry point (`docs/arch/12-entry-points.md`, 29/11, chưa chốt, chưa code): người dùng chính là dev; dev gọi tay qua intake ra test brief, hoặc CI theo MR; kiểm trên target branch (thường `develop`) sau khi code xong. Term mới đã thêm vào glossary.
- 112 test L0 đạt (trên `develop`) (`python3 -m pytest -q tests`).

## Sau bàn giao (30/11, `develop`)
- Git: `main` là bản bàn giao (commit `f8bce88`), `develop` là nhánh làm tiếp; remote `github.com/vphuhan/mode2-explore` (private). Quy ước ở `CLAUDE.md` mục Git.
- **F33** (`docs/features/F33-report-logic-first.md`, kiểm): report đưa lỗi logic lên đầu, 5xx gom theo nhóm cùng gốc và độ khó với tool quét (`reach`).
- **F34** (`docs/features/F34-rule-unit-ranking.md`, kiểm L0): Analyst trần 40 unit, cắt theo hạng nguồn (docs > spec, tests > không nguồn) và rủi ro; Dispatcher chạy task theo hạng trên toàn campaign; Analyst không sinh K2 khi cấu hình không có.
- **F35** (`docs/features/F35-logic-focus.md`, đã merge vào `develop`): prompt Tester và Analyst hướng vào lỗi tool quét bỏ sót. Lượt `f35-l2` (2,11 USD): lỗi logic accepted 3 lên 8, 5xx "một request" 4 xuống 1; trên Mealie v3.31.0, 12/24 finding accepted đã được sửa (lỗi logic 5/8). Gốc lỗi giảm 15 xuống 11 (5xx do đầu vào sai để cho Scanner, chưa làm). 12 finding còn FAIL trên cả hai bản chưa phân loại.
- **F17, F18** (`docs/features/F17-scanner.md`, `F18-traffic-review.md`, kiểm, mặc định tắt): Scanner chạy Schemathesis theo area, 5xx thành finding thẳng qua Verifier, phần cần phán đoán thành triage unit; rà traffic cuối campaign. `f17-l1` (0 token): 4 finding Scanner đều xác minh, 13 triage unit; Scanner chỉ chạm 1/9 operation có lỗi của `f35-l2`. Chưa chạy với Tester thật.
- **Đêm 30/11 (`notes/NIGHT-3011.md`):** F23 human queue (`qadept queue`, `decide`), F22 intake (`qadept intake`, `brief`, `run --brief`), F37 `kit cross-account`, `kit mass-assign`, F38 UI `qadept serve`, F39 `qadept cleanup`, F21 `budget.max_parallel`, F25 phần 1 `qadept retest`, analysis report HTML, `blind_grade.py --mechanical-only`, case `vampi-eval` (bench lỗi bảo mật công bố, bản vá đối chứng). Research theo aspect ở `research_notes/aspects/`; skill K3 đến K8 trên branch `feature/F36-aspect-skills` (đã đo, không merge).
- `scripts/setup.sh`, `pyproject.toml` (lệnh `qadept`), `docker/agent.Dockerfile`: cài một lệnh cho người nhận; đã vào `main`.

## Việc tiếp theo (theo thứ tự)
0. (30/11, xong) Anh duyệt không merge F36 (bản dài và bản ngắn) và đưa `develop` (F17 đến F39) vào `main`; 8 mạng Docker không dùng đã dọn.
0b. Bench phân biệt tốt hơn cho đo prompt và skill: trên Mealie, hai lượt cùng cấu hình chênh khoảng 5 lỗi thật; cần nhiều lượt hơn hoặc nhiều area hơn mỗi lượt. Bằng chứng lỗi thật dùng `upstream_check.py` (Mealie v3.31.0) và `qadept retest`.
0c. Lượt Scanner (`f17-l2`) có ít lỗi logic hơn (4 so với 8, 9). Đã xem (0 token): Scanner không lấy ngân sách Tester (mọi unit đều chạy, không chạm trần, chi phí Tester 0,54 so với 0,49 và 0,51); unit Analyst ra defect 20 so với 25 và 22, trong mức dao động. Lượt lặp `f17-l2-rep`: 7 lỗi logic, 9 lỗi thật; Scanner không làm giảm rõ lỗi logic, cũng chưa làm tăng lỗi thật. Giữ mặc định tắt.
1. Anh xem branch `explore/w1-quality-2811`, duyệt quyết định 28/11, quyết cách commit.
2. Chấm mù 29/11 đã chạy (`eval/harness/blind_grade.py`, 0,35 USD, F15 mục 5): chỉ 4 trong 63 finding khớp lỗi cài sẵn (2 lỗi khác nhau, đều thuộc nhóm chính, không bị Reviewer loại); 44/47 finding accept nằm ngoài bộ cài sẵn vì 7 area đã chạy chỉ chạm 3 đến 4 lỗi. Đã chạy test trên Mealie v3.31.0 (`eval/harness/upstream_check.py`, image đã tải, stack đã hạ): 18/47 finding accept đã được upstream sửa (cận dưới 38%), 3/4 finding khớp lỗi cài sẵn PASS (kiểm chứng phương pháp). Việc tiếp: xem mẫu 29 finding accept FAIL trên cả hai bản.
3. Human queue cho câu hỏi quyền theo resource (nhiều unit K3 `ambiguous_expectation`), gom một câu hỏi cho nhiều unit (W4).
4. F13: basis, xếp hạng luật; tách "Verifier trả về oan" (chạy lại bằng Verifier mới) khỏi "Reviewer trả về" (Tester làm lại).
5. Review chống overfit (`arch/09` mục 6) rồi lượt đo đầu trên Superset.
6. E1 (task size 4 so với 8) và phần knowledge của E2; mỗi cấu hình ít nhất hai lượt.
7. K4 skeleton dẫn Tester sai phạm vi (basis chỉ `groupId`): ghi basis là đoán, hoặc để Analyst sửa trường phạm vi.

Đã kiểm (27/11, 0 token, `eval/harness/smoke.py`): 12/12 gồm cô lập (agent chỉ thấy proxy, repo chỉ đọc, không thấy private/env/bản vá), `/openapi.json` qua proxy, traffic ghi đúng vào `eval/results`, `kit doctor`, `kit surface`, `kit done`, `claude` có trong container. Project dùng tiền tố `m2-` và cổng proxy 19027 nên chạy song song được với stack của repo cũ.

## Cần biết trước khi làm
- Đọc theo thứ tự: `README.md`, `notes/DECISIONS.md` (mọi quyết định đã chốt), `docs/DESIGN.md` (đầu vào, điều kiện A/B/C, cách đo, delta debugging), `notes/REVIEW.md` (việc mở), `src/pipeline/README.md`.
- Repo cũ (`/path/to/API Test Orchestrator`) chỉ đọc, đang có stack Mealie của nó chạy (cổng 18027). Project này dùng tiền tố `m2-` và cổng 19027 để không đụng.
- `git`: `main` có 2 commit (W0); phần W1 nằm ở branch `explore/w1-quality-2811`, chưa commit.
- Xác thực model: relay (`ATO_RELAY_BASE_URL`, token trong Keychain `claude-relay`) qua `eval/harness/claude_local.py`; không dùng subscription.
- Chưa kiểm: định dạng đầu ra `kit test run` (giai đoạn 2 đang đoán), proxy với `/openapi.json` đã qua smoke test, source khớp image mới suy ra từ 32 bản vá áp sạch.
- Ba điểm anh nhấn mạnh: delta debugging thuộc pipeline (agent không có reset); luật thiết kế do agent đề xuất, người duyệt; review là session LLM độc lập.

## Quy tắc
- Tiết kiệm token: chỉ chạy test nhỏ; lượt đo lớn phải hỏi anh.
- Không tự chạy Codex, judge hay `codex exec` khi anh chưa bảo; session chấm gọi qua relay của module.
- Chạy benchmark phải log chi tiết agent.
- Session chấm mù: không đọc kết quả lượt hay số đo.
- 29/11: khi tìm cách chấm, session chỉnh agent đã lỡ đọc `eval/private/mealie-multi-eval/README.md` (thấy tên và cơ chế 10 lỗi đầu). Không dùng cho prompt, kit hay chọn area; review chống overfit nên tính đến điều này.
- Báo về một đầu mối là session chính.

## 30/11 chiều (phiên chính F41 đến F44, working tree trên branch `feature/F40-analyst-followup`, chưa commit)
- **Chưa commit:** thay đổi của F41, F42, F43, F44 và dòng F40 trong `notes/PLAN.md` nằm chung working tree. Khi commit: chuyển sang `develop` hoặc branch riêng, tách commit theo mã tính năng, không để lẫn vào branch F40 (đã push 47e8593).
- **F40:** kiểm; giữ tắt. Anh muốn đo lại, sẽ đo bằng component run `followup` trên ledger của bước hiệu chỉnh F41 (6 area bench v2). `f40-l2-rep` hỏng (chạy chồng), không tính.
- **F41:** L1 replay `tester`, `followup` đạt sau khi sửa mã task trùng (`last_task_seq`). Việc tiếp: hiệu chỉnh bước 1, 3 lượt full trên 6 area, khoảng 12 USD, **chờ anh duyệt**.
- **F42:** kiểm; L1 sạch `f42-l1c` đạt (2xx của Scanner 1% lên 56%, 422 46% xuống 17%). Chưa L2. Scanner vẫn mặc định tắt.
- **F43:** build, L0 đạt, chưa đo bench. Vi phạm mức `DEF` qua Reviewer như finding thường (anh chốt).
- **F44:** kiểm; tool container theo workspace, `qadept_run.py` khóa theo case (`eval/results/.locks/`). Sự cố gốc: `f42-l1`, `f42-l1b` chạy chồng `f40-l2-rep` (F42 mục 5).
- Việc để sau: `notes/PLAN.md` mục "Việc để sau".
- Test L0: `python3 -m pytest -q tests` 157/157.

## 30/11 chiều muộn (session "Kiểm tra toàn project", F46)
- Anh hỏi các agent có trao đổi để làm rõ yêu cầu không. Hiện chỉ qua ledger, một chiều; `f41-cal-1` có 39/192 unit `ambiguous_expectation` (K3 33), 17 câu chờ người.
- **F46 clarification** (`docs/features/F46-clarification.md`, anh chốt theo đề xuất, ghi ở `notes/DECISIONS.md`): Tester ghi câu hỏi (`kit unit set --ask --searched`), Analyst trả lời theo lô với câu trích từ docs, test hoặc spec (không nhận code ứng dụng), `lead` cho Tester thử, câu không trả lời được lên human queue F23 với câu hỏi viết lại. Cờ `clarify`, mặc định tắt. Đã sửa `arch/03` mục 5, glossary (Clarification).
- **Code F46 chưa ở repo:** build trên bản chép dựng từ bản chép F45 (cùng file với F45), vì `f41-cal-3` đang chạy.
  - Bản build: `/private/tmp/claude-501/-Users-vophuhan--claude-spares-spare-ep5zX0/1ea595df-1a0f-4f00-af90-4ea89ba11dad/scratchpad/f46/`
  - Patch so với F45: `/private/tmp/claude-501/-Users-vophuhan--claude-spares-spare-ep5zX0/1ea595df-1a0f-4f00-af90-4ea89ba11dad/scratchpad/F46-on-F45.patch` (20 file)
  - Bản sao lưu F45 lấy lúc 30/11 16:59: `.../scratchpad/f45-backup/` cùng thư mục trên. Scratchpad mất khi khởi động lại máy.
  - Thứ tự: chép F45 về repo (việc của session chạy hiệu chỉnh), rồi `patch -p1` F46 trong repo, rồi L0.
- Kiểm: L0 174/174 trên bản build; L1 trên VAmPI với session giả `eval/results/f46-l1`, `f46-l1b` đạt (Mealie đang bị khóa bởi `f41-cal-3`). L2 chưa chạy, khoảng 3 USD, chờ anh.

## 30/11 tối: anh về, việc chờ anh check
1. **Tách branch** (chưa commit gì): working tree trên branch F40 chứa F41 đến F44; code F45 đã chép về repo (chưa commit). Đề xuất: merge F40 vào `develop` (mặc định tắt) rồi commit `develop` mỗi tính năng một commit; hoặc branch gom `feature/F41-F45`. Cần anh duyệt.
2. **Số session song song** cho lượt đo sau: 2 hay 3.
3. **Duyệt chi phí đo:** F45 run 2 (khoảng 4 USD), F40 `followup` (khoảng 3 USD), F43 `tester` có `--standards` (khoảng 3 USD), F42 L2 (khoảng 4 USD).
4. **Hiệu chỉnh F41 xong** (10,93 USD): bug key mỗi lượt 22, 20, 23 (trung bình 21,7), mọi lượt đủ 15/15 core, tail 5 đến 8; core 43% (đạt), nhiễu ±2,6 bug key (hơi trên ngưỡng 2): so cấu hình cần 3 lượt mỗi bên hoặc so theo tail và area. Chi tiết F41 mục 5.
5. **F45:** code trong repo, L0 165/165, L1 `f45-l1b` đạt (sửa trần chi phí theo run). Chờ anh duyệt L2 (khoảng 4 USD).

## 30/11 tối (session F47 miss analysis, làm tiếp việc dở theo yêu cầu của anh)
- **F47 miss analysis** trên worktree `.claude/worktrees/F47`, branch `feature/F47-miss-analysis` tách từ `develop`, chưa commit. Tài liệu ở worktree: `docs/features/F47-miss-analysis.md`; quyết định, TEMPLATE (mục "Đo tác động"), `CLAUDE.md`, glossary (mục Đo) cũng sửa trên worktree.
  - Công cụ (0 token): `eval/harness/miss_lib.py`, `miss_attrib.py` (`cards-from-pool`, `attrib`, `compare`), `diff_replay.py` (stack `dr-upstream`, `dr-control`, cổng 19041, 19042, không đụng `upstream_check.py`). Script trong worktree tự đọc và ghi dữ liệu ở checkout chính.
  - Card từ bug pool ở `eval/private/mealie-multi-eval/catalog/pool-cards.json`; chi tiết từng lỗi ở `eval/private/.../miss/<lượt>/`; lớp chung `eval/results/<lượt>/mealie-multi-eval/miss-summary.{json,md}`.
  - Phát hiện cho F41: bug key tách một gốc lỗi thành nhiều key theo aspect (F41 mục 7).
- **F46 đã về repo:** áp `F46-on-F45.patch` (bản sao ở `eval/results/F46-on-F45.patch`), L0 175/175, L1 Mealie `f46-l1-mealie` đạt. `src/qadept/dispatch/dispatcher.py.orig` có từ 17:29 (không phải của lần áp này), chưa xóa.
- Chưa làm vì cần anh: các lượt đo tốn token ở `notes/PLAN.md` mục 3; commit tách theo tính năng (F41 đến F47); grader session điền card và chuyển card lỗi cài sẵn; catalog lỗi upstream chưa ai tìm ra (F47 phần E).
- F47 đã commit trên `feature/F47-miss-analysis` (`623810c`, `39d3692`, chưa push). Replay đủ 13 lượt của pool: gộp lỗi báo dưới key khác thì các cấu hình trên 3 area cũ gần như ngang nhau (18 đến 19,5 trên 24; skill dài 15); lỗi bỏ sót còn lại nằm ở G7 (kích hoạt mà không thành finding) và G8. Kiểm tay 15 nhãn: khâu 15/15, nhãn phụ 13/15 (đã sửa).


## 01/12 đêm (kế hoạch `notes/NIGHT-PLAN-0112.md`, báo cáo `notes/REPORT-0112.md`)
- **Git:** mọi việc đêm nay trên `develop` (worktree `.claude/worktrees/dev`); F40 đến F47 đã gộp vào `develop`; `main` chưa đổi. Checkout chính (`mode2-explore/`) là bản chạy lượt đo, HEAD detached ở tag `final-freeze`. Các branch `feature/F41-F46-bench`, `feature/F47-miss-analysis` đã vào `develop`, còn giữ. Chưa push.
- **Tính năng mới (vào `develop`):** F24, F25 phần 2 (basis F13), F20, F22 phần 2 (checkpoint, soft cap, Manager ở mốc 50%/75%), F23 phần 2 (inbox, autonomy), F26, F28, F27, F19, F29 phần 1 và 2 (đồ thị quan hệ, `analyst_cross`), F48 (UI cả pipeline). Mỗi cái có tài liệu ở `docs/features/` và test L0; L0 cả bộ đạt ở commit cuối.
- **Số đo chính:** F45 run 2 đạt (30 bug key tích lũy so với 26 đến 27); F40 đạt (+5,3, khoảng tin 90% không chứa 0), đề xuất bật mặc định chờ anh; F43 lượt đầu +2,3 (lượt 2 xem báo cáo); F46 L2 không đạt (giữ tắt); M5 Superset độ chính xác 12/12; M2 VAmPI department hơn Scanner một mình (2 đến 3 so với 0 lỗi báo đúng); lượt cuối NetBox 3/3 finding báo đúng, 3 lỗi thật nữa mất vì reset của case (đã sửa case, không chạy lại).
- **Grader session** `grader-f47` (local_9cf67a9b…): dựng catalog Mealie 117 lỗi (32 cài sẵn, 60 pool, 25 upstream chưa ai tìm), card VAmPI 9, oracle VAmPI, chấm M5, M2, NetBox. Chi tiết ở `eval/private/`; session phát triển chỉ đọc lớp chung và số đếm.
- **Môi trường:** Docker VM 7,7 GB; stack của repo cũ (AWX, Mealie `bench-*`) vẫn chạy và chiếm khoảng 3,5 GB, làm SUT Mealie bị kill vì hết bộ nhớ một lần (03:06). Không đụng stack của repo cũ; anh cân nhắc dừng chúng trước lượt đo dài.
- **Còn lại cho anh:** duyệt bật F40 mặc định; duyệt tiêu chí M1 đến M6; merge `develop` vào `main`; L2 của F29 phần 2 và Manager; E1, E2, E3b, M1, M3, M4, M6 chưa đo.

## 01/12 chiều (session báo cáo đêm, F49)
- Phát hiện: quyết định 30/11 giao K1, K2 cho Scanner nhưng Scanner mặc định tắt, nên cấu hình mặc định (kể cả lượt cuối `vikunja-1`) không ai kiểm K1, K2 có chủ đích. Kết luận "Scanner không thêm lỗi thật" của F42 L2 dùng bench K3 đến K6 nên không chấm phần việc của Scanner (6 finding 500 của Scanner vẫn FAIL trên Mealie v3.31.0).
- **F49** (`docs/features/F49-k2-scanner-together.md`, anh duyệt chạy): K1 để Scanner, K2 Scanner quét trước rồi Analyst và Tester kiểm theo luật, Scanner bật. Chỉ đổi cấu hình. Lượt `vikunja-2-k2scan` (tag `vikunja-freeze`, như `vikunja-1` thêm `--aspects K2,K3,K4,K5,K6 --scanner`) xong 16:12, 5,43 USD. Chờ phiên "last run" (local_a70869db…) chấm cả hai lượt theo F49 mục 3.
- Chấm mù: session này lỡ mở `eval/private/vikunja-eval/catalog/` (README, card UP-01), không đọc thêm; ghi ở F49 mục 5.
- Chưa commit: F49, dòng F49 trong `notes/PLAN.md`, mục này.

## 02/12 đêm (kế hoạch `notes/NIGHT-PLAN-0212.md`, báo cáo `notes/REPORT-0212.md`)
- **Git:** `develop` (worktree `.claude/worktrees/dev`) nhận F41, F50, độ đo và scorecard, grader qua relay (`ce89f6c`, tag `night0212-base`), F51, holdout Vikunja, case Gitea (`f2eed37`), tài liệu F54 đến F56, report. `main` chưa đổi, chưa push. Checkout chính detached ở develop, dùng chạy lượt. Branch đo: `research/relation-units` (F52, không nhận), `research/boundary-units` (F53), `research/review-passed` (F54), mỗi cái một worktree cùng tên trong `.claude/worktrees/`.
- **Worktree chạy lượt:** cần chép `eval/cases/<case>/env/secret` và nối `eval/cases/mealie-multi-eval/source` về checkout chính (không nằm trong git), nếu không Mealie sập hoặc agent không có code. Kết quả lượt nằm trong `eval/results/` của worktree; nối symlink về `eval/results/` của checkout chính để chấm (`night-relation` đã làm vậy).
- **Số chính:** đo chuẩn 44 upstream fixed bug (đối chứng 29,7); vòng hai tích lũy 56 trên 6 area bench (73 tính cả 3 area intake mở thêm); F52 42 (không nhận).
- **Đang chạy lúc 08:00:** `night-boundary` (F53, stack chính, từ worktree boundary), `night-review-passed` (F54 bước 2, stack B, từ worktree review-passed), chấm `night-vk-base` (`eval/results/grade-night-vk-base.sh`, log cùng tên). Chấm F53, F54 theo mẫu `eval/results/grade-night-relation.sh` (case B: bỏ `--baseline` vì scorecard tìm lượt đối chứng trong thư mục case B).
- **Grader:** `eval/harness/grader_relay.py` chạy `claude -p` qua relay với config riêng (bỏ mọi biến `CLAUDE*`, `ANTHROPIC*` của app). Tóm tắt grader ở `eval/results/grader/<tên>.md`; chi tiết ở `eval/private/`, session phát triển không đọc.
- **Gitea:** case `gitea-eval` sẵn sàng, chưa chạy agent. Máy hay hết pool địa chỉ network Docker; chạy `docker network prune -f` trước lượt.
- **Slide mentor:** https://claude.ai/artifact/3ew1UmSFcuMLgB8ASbhB71 (11 trang, bản 8; nguồn ở `notes/slides-0212/project/`).
- **Việc tiếp:** mục 8 của `notes/REPORT-0212.md`.
- **Cập nhật 09:45:** F53 merge develop (`6feee45`, kèm code F52 mặc định tắt), sửa đọc Swagger 2.0 (`e3d5bdb`); checkout chính detached ở `e3d5bdb`. Đang chạy: `night-vk-final` (Vikunja, cấu hình cuối, checkout chính) và `night-review-passed-2` (F54 bước 2 chạy lại, stack B, worktree review-passed). Chấm tự động theo `eval/results/chain-0212-morning.sh` (log `chain-0212-morning.log`, `grade-night-*.log`). Slide đã được một session khác sửa (thêm trang hai repo); bản trong `notes/slides-0212/` lấy theo bản live.
- **Cập nhật 14:10:** `main` nhận develop (`9ad823c`, L0 252/252, chưa push). Cấu hình tốt nhất (K2 đến K6, Analyst vòng hai, Scanner id thật chạy nền, unit giá trị biên, unit chuỗi trạng thái) là mặc định ở `qadept init`, cấu hình mẫu hệ thống đích và `qadept_run.py` (RUNBOOK mục 5d). Còn chạy: F56 `night-auto-runs` (stack B), diff replay Vikunja cuối đêm.

## Bàn giao 02/12 15:30
- **Git:** `main` và `develop` trùng nhau, đã push. Branch `research/*` của đêm (relation, boundary, review-passed, multistep, auto-next-run) chỉ ở máy, mỗi cái một worktree trong `.claude/worktrees/`. Checkout chính detached, dùng chạy lượt.
- **Kết quả:** `notes/REPORT-0212.md`. Nhận: giá trị biên (49), kịch bản nhiều bước (51), so với đo chuẩn 44; không nhận: quan hệ (42), rà unit passed (39). Holdout Vikunja: đầu đêm 19/25 lỗi cài sẵn báo đúng, cuối đêm 19/25 (kích hoạt 20 lên 23). Cấu hình tốt nhất là mặc định (RUNBOOK mục 5d).
- **Đang chạy nền** (tự xong, không cần can thiệp): F56 `night-auto-runs` rồi chấm; diff replay và scorecard của `night-vk-final`. Việc tiếp: mục 8 của report.
- **Bài học vận hành:** chạy lượt từ worktree thì xóa proxy của stack trước (`docker rm -f m2-<case>-proxy`) để traffic ghi vào worktree; kiểm kích thước và mount trước khi xóa thư mục kết quả; chấm song song thì dùng `--port-offset` khác nhau; image gốc Vikunja là `vikunja/api:0.22.1`; relay có lúc trả `Credit balance is too low` cho Sonnet (08:34 đến 09:05), canh session lỗi liên tục và dừng lượt.

