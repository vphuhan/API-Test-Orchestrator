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
