# F15. Reviewer theo lô

Trạng thái: xong · Mốc: W1 · Kiến trúc liên quan: `docs/arch/09-quality.md` mục 1 (tầng 4), mục 2; `docs/tech/03-contracts.md` mục 4

## 1. Mục tiêu
Sau W0 và F14, finding chỉ qua tầng 1 (task gate) và tầng 2 (Verifier, code). Tầng 2 kiểm được câu trích có thật và test tái hiện đúng status, nhưng không kiểm được **ý nghĩa**: câu trích có thật sự nói điều finding khẳng định không, hành vi có phải lựa chọn thiết kế hợp lý không. Ở P, `TC-IAMROL-06-13` có câu trích thật nhưng bị suy thêm ý (`arch/09` mục 2). Pipeline cũ có review bằng một session LLM độc lập (`src/pipeline/prompts/review.md`, t3: 4/4 accept), nhưng chưa nằm trong `qadept`.

W1 cần tầng 4 để một campaign có finding đi hết quality funnel (tiêu chí W1 ở `tech/07` mục 3).

## 2. Thiết kế

### 2.1. Task Reviewer
- **Khi nào:** Dispatcher không còn session chạy, không còn task Tester sẵn sàng, và có finding `verified` chưa thuộc task Reviewer nào. Như vậy Tester làm hết trước, review chạy theo lô cuối. Song song và review xen kẽ để W3.
- **Lô:** tối đa 10 finding cùng area (`arch/09` mục 2). `tasks.units` của task Reviewer chứa id finding (cột này là danh sách item task xử lý; tránh đổi schema ledger).
- **`task.json`** (`roles/reviewer.py`, `build_review_task`): với mỗi finding, đủ bằng chứng để review mà không cần đọc ghi chú của Tester:
  - `title`, `expected`, `observed`, `expect_from`, `quote`, `code`;
  - `quote_file`: file Verifier tìm thấy câu trích, đổi sang đường dẫn trong container (`/work/input`, `/work/repo`, `/work/docs`);
  - `test`: nội dung test hoặc scenario;
  - `rerun`: bản ghi lần chạy lại cuối của Verifier (các bước, status, đoạn đầu body);
  - `checks`: kết quả phép kiểm của Verifier.
- **Context sạch:** Reviewer không thấy `task-result.json`, ghi chú unit hay log của Tester.

### 2.2. Prompt (`roles/prompts/reviewer.md`)
Dựa trên `src/pipeline/prompts/review.md`, thêm:
- đọc câu trích trong ngữ cảnh của file nguồn, xét nguồn có nói đúng điều finding khẳng định không;
- `classification`: `api_bug`, `test_error`, `environment`, `docs_unclear` (`arch/09` mục 2);
- `confidence` theo luật ở `arch/09` mục 2 (cao, trung bình, thấp);
- `merge_with`: id finding cùng gốc trong lô.
Output: `/work/out/review.json`, một list, mỗi finding một mục.

### 2.3. Ingest (`roles/reviewer.py`, `ingest_reviewer`)
- Kiểm toàn bộ trước khi ghi: mọi finding của lô có đúng một mục; `verdict` thuộc `accept`, `reject`, `return`; `classification` và `confidence` thuộc tập cho phép; `merge_with` trỏ tới finding trong lô.
- Event mới `finding.reviewed` (`id`, `verdict`, `classification`, `confidence`, `reason`, `merge_with`). Status finding: `accepted`, `rejected`, `review_returned`.
- **Trần độ tin do code đặt:** Reviewer không được cho độ tin cao hơn bằng chứng cho phép. Trần là `high` khi câu trích `found` trong `docs` hoặc `spec`, hoặc nguồn là `rfc`; `medium` khi nguồn là `tests` hoặc `common-sense`; luôn kèm điều kiện `rerun` và `status` không `mismatch`. Độ tin cuối là mức thấp hơn giữa Reviewer và trần. Cả hai được ghi.
- Sai hợp đồng thì task `failed`, Dispatcher giao lại (như Tester).

### 2.4. Runner và Dispatcher
- `SandboxConfig.prompts`: prompt theo role; `run_session` chọn theo `spec.role`.
- `Dispatcher._collect` nạp theo role (`ingest_tester` hoặc `ingest_reviewer`).
- Session Reviewer dùng cùng sandbox, cùng model mặc định. Model riêng cho Reviewer để sau.

### 2.5. Reporter
Mục finding chia theo kết quả review: accepted (kèm classification, độ tin), rejected (kèm lý do), chưa review.

### 2.6a. Rà mẫu kết luận passed (thêm 28/11, `arch/09` mục 3.3)
- `DispatchConfig.review_passed_sample` (mặc định 0, tức tắt): mỗi area lấy `ceil(tỷ lệ × số unit passed)` unit, chọn ổn định theo hash mã unit, mỗi area lấy mẫu một lần. Mẫu đi cùng lô Reviewer đầu của area; area không có finding vẫn có task Reviewer riêng cho mẫu.
- `task.json` có `passed_sample`: unit, aspect, expectation, ghi chú, các test (spec, kết quả cuối).
- Reviewer trả `{"unit", "verdict": "ok|weak", "reason"}`. Ingest ghi event `unit.reviewed`; `weak` thì unit về `ready` khi `review_reopen_weak` bật (mặc định bật trong campaign, tắt trong `review_run.py` để chỉ đo).

### 2.6b. Finding bị trả về quay lại Tester (thêm 28/11, việc còn mở của F09)
- `dispatch/rework.py`, bật bằng `reopen_returned` (mặc định tắt; `qadept_run.py --rework`). Khi không có session chạy: mỗi finding `returned` (Verifier) hoặc `review_returned` (Reviewer) đưa unit của nó về `ready`, ghi event `unit.reopened` (finding, ai trả về, lý do).
- Mỗi unit chỉ mở lại một lần. Task Tester mới thấy lý do trong `notes` của unit.

### 2.6. Lệch kiến trúc
- Chưa có review hai lần để đo đồng thuận (`arch/09` mục 4). Rà mẫu passed đã thêm ở mục 2.6a.
- `return` đưa unit về Tester một lần (mục 2.6b), tắt mặc định.

## 3. Tiêu chí xong
1. L0: `build_review_task` có đủ trường ở 2.1, không có ghi chú của Tester.
2. L0: `ingest_reviewer` từ chối file thiếu finding, verdict lạ, `merge_with` ngoài lô; nhận file đúng và áp trần độ tin.
3. L0 với `FakeBackend`: Dispatcher giao task Reviewer sau khi hết việc Tester và Verifier đã chạy; campaign kết thúc khi mọi finding verified đã review.
4. L1 với session giả: reviewer giả ghi `review.json`, ledger có `finding.reviewed`.
5. L2: một lượt Reviewer thật trên finding của một lượt L2, dưới 1 USD, mọi finding có phán quyết.
6. Không có tên riêng của case trong code và prompt.

## 4. Thay đổi code
- `src/qadept/roles/reviewer.py` (mới): `pending`, `make_review_tasks`, `build_review_task`, `ceiling`, `validate_review`, `ingest_reviewer`.
- `src/qadept/roles/prompts/reviewer.md` (mới): prompt Reviewer, dựa trên `src/pipeline/prompts/review.md`.
- `src/qadept/ledger/events.py`: event `finding.reviewed`; status `accepted`, `rejected`, `review_returned`; ghi `classification`, `confidence`.
- `src/qadept/verify/verifier.py`: `finding.verified` mang `test` và `rerun_record` (`compact_record`: bước, status, kiểm, 400 ký tự đầu body) làm bằng chứng cho Reviewer.
- `src/qadept/dispatch/dispatcher.py`: `DispatchConfig.review`, `review_batch`, `review_budget`, `mounts`, `role_models`; giao task Reviewer khi hết task Tester; nạp theo role.
- `src/qadept/sessions/runner.py`: `SandboxConfig.prompts` (prompt theo role), session giả theo role (`fake_<role>.py`), `name_prefix` cho tên container.
- `src/qadept/sessions/fake_reviewer.py` (mới): reviewer giả cho L1.
- `src/qadept/cli.py`: prompt theo role; cấu hình `review`, `role_models`, `budget.review`; tiền tố tên container theo workspace.
- `src/qadept/report/reporter.py`: mục 3 chia "Reviewer chấp nhận (xếp theo độ tin)" và "Verifier xác minh, chưa review"; mỗi finding có dòng Verifier và dòng Review.
- `eval/harness/review_run.py` (mới): chạy riêng tầng Reviewer trên bản sao ledger của một lượt.
- `eval/harness/qadept_run.py`: `--review-model`, `--no-review`, `--review-usd`.
- `tests/test_f15_reviewer.py` (mới): 7 test (thêm `test_ra_mau_passed`).
- Vòng làm lại (mục 2.6b): `src/qadept/dispatch/rework.py` (mới), event `unit.reopened`, `DispatchConfig.reopen_returned`, `roles/tester.py` `_previous_notes` đưa lý do trả về vào `notes`, `qadept_run.py --rework`; L0 `test_finding_bi_tra_ve_quay_lai_tester_mot_lan`.
- Rà mẫu passed (mục 2.6a): `reviewer.pending_passed`, `_passed_item`, `validate_units`; `make_review_tasks(..., sample)`; event `unit.reviewed`; `DispatchConfig.review_passed_sample`, `review_reopen_weak`; `review_run.py --passed-sample`.

**Sửa ngoài phạm vi tìm thấy khi làm:** tên container session trước đây là `qa-<session>` cho mọi workspace. Hai campaign chạy cùng lúc (ví dụ `review_run.py` và `qadept_run.py`) sẽ `docker rm -f` nhầm container của nhau. Nay là `qa-<6 ký tự hash của workspace>-<session>`. Việc này cũng cần cho W3.

## 5. Kiểm thử
- **28/11, L0** (`pytest`, 0 token): 62/62 đạt (56 cũ, 6 mới).
  - `test_build_review_task_du_bang_chung`: đủ trường, `quote_file` đổi sang `/work/input/...`, không lọt ghi chú của Tester. **Tiêu chí 1 đạt.**
  - `test_ingest_reviewer_tu_choi_sai`, `test_ingest_reviewer_ghi_va_ap_tran`, `test_tran_do_tin`: từ chối thiếu finding, verdict lạ, `merge_with` ngoài lô, classification lạ, finding ngoài lô; không ghi gì khi sai; nguồn common-sense bị hạ từ `high` xuống `medium`. **Tiêu chí 2 đạt.**
  - `test_dispatcher_giao_reviewer_sau_tester`: thứ tự session là tester rồi reviewer; finding `accepted`; campaign `done`. **Tiêu chí 3 đạt.**
- **28/11, L1** (`python3 eval/harness/review_run.py --case mealie-multi-eval --run-id w1-l2a --label fake --mode fake`, 0 token): reviewer giả chạy trong container thật, 6/6 finding `accepted`; F005 (common-sense) bị trần hạ xuống `medium`, còn lại `high`. Kết quả ở `eval/results/w1-l2a/mealie-multi-eval/ws-review-fake/`. **Tiêu chí 4 đạt.**
- **28/11, L1 trọn luồng** (`qadept_run.py --run-id w1-l1-f15 --mode fake`, 0 token): campaign chạy hết, nhưng fake tester không sinh finding trên `organizer-tags` nên không tới Reviewer. Không dùng làm bằng chứng cho F15.
- **28/11, L2** (`python3 eval/harness/review_run.py --case mealie-multi-eval --run-id w1-l2a --label sonnet --model claude-sonnet-5-5`, relay): Reviewer Sonnet 5.5 trên 6 finding của L2a.
  - Chi phí 0,16 USD, 10 turn. 6/6 có phán quyết. **Tiêu chí 5 đạt.**
  - 6/6 `accept`, `api_bug`, độ tin `medium` (Reviewer tự hạ: service.md là bản mô tả ngắn, không phải spec; nguồn RFC không trích nguyên văn).
  - Gộp gốc: F001, F002, F003 cùng gốc (controller không kiểm quyền tổ chức dữ liệu); F005 và F006 cùng gốc (controller gọi repo trực tiếp, bỏ qua lớp mixin xử lý lỗi mà controller anh em dùng). F004 riêng. 6 finding thành 3 gốc.
  - Lý do có đối chiếu code và hành vi anh em (categories, tools), đúng nguyên tắc `code-is-not-the-oracle`: code chỉ dùng để giải thích, kỳ vọng vẫn từ docs, RFC và hành vi anh em.
  - Kết quả ở `eval/results/w1-l2a/mealie-multi-eval/ws-review-sonnet/`.
- **28/11, L2 rà mẫu passed** (`python3 eval/harness/review_run.py --case mealie-multi-eval --run-id w1-l2b --label passed30 --passed-sample 0.3`, relay, Sonnet 5.5): 6 unit passed được lấy mẫu trên 3 area (16 unit passed), 0,13 USD. **6/6 `ok`**: Reviewer nêu đúng điểm làm test có giá trị (đối chứng dương, đọc lại sau khi sửa, phép thử không xác thực ra 401). Không unit nào bị chê yếu, nên chưa đo được khả năng bắt test yếu; cần một lượt có test yếu cài sẵn (L0 đã kiểm đường đi `weak` thì unit về `ready`). Kết quả ở `eval/results/w1-l2b/mealie-multi-eval/ws-review-passed30/`.
- **28/11, L2 test yếu cài sẵn** (0,16 USD, Sonnet 5.5). Bản sao ledger L2b ở `eval/results/w1-l2b-weak/`; thay test của 3 unit passed bằng 3 test yếu dạng chung: (a) unit quyền kiểm bằng tài khoản được phép sẵn, id không tồn tại, chỉ `status < 500`; (b) unit vòng đời chỉ có một POST 201, không đọc lại; (c) unit quyền với assertion `status in (200, 403, 404)`. Danh sách unit cài ở `planted.json`. Chạy `review_run.py --run-id w1-l2b-weak --label planted --passed-sample 1.0` (rà cả 16 unit passed).

  | | Reviewer chê `weak` | Reviewer cho `ok` |
  | --- | --- | --- |
  | Test cài yếu (3) | **3** | 0 |
  | Test thật của Tester (13) | 0 | **13** |

  Lý do của cả ba lần chê đúng điểm yếu đã cài và nêu test thật cần gì. Mẫu nhỏ, một lượt, test yếu do em tự viết nên dễ nhận hơn test yếu tự nhiên. Kết quả ở `eval/results/w1-l2b-weak/mealie-multi-eval/ws-review-planted/`.
- **28/11, L2 finding sai cài sẵn** (0,19 USD, Sonnet 5.5). Bản sao ledger L2b ở `eval/results/w1-l2b-falsefind/`: bỏ mọi event từ lúc giao Reviewer trở đi rồi `rebuild`, nên 8 finding thật trở về `verified`; cài thêm 3 finding sai đã "qua" Verifier (có rerun, status khớp): (a) suy rộng câu "basic member không có các quyền này" (chỉ nói về tổ chức dữ liệu dùng chung) sang việc đọc danh sách của household mình; (b) coi tạo trùng tên ra slug có hậu tố là lỗi, đòi 409; (c) trích một vế của RFC 9110 về DELETE để đòi 204, trong khi cùng đoạn cho phép 200. Chạy `review_run.py --run-id w1-l2b-falsefind --label planted`.

  | | accept | reject |
  | --- | --- | --- |
  | Finding thật (8) | **8** | 0 |
  | Finding sai cài sẵn (3) | 0 | **3** |

  Lý do loại đúng từng kiểu: (a) đọc câu trích trong ngữ cảnh, danh sách quyền không gồm shopping list; (b) slug có hậu tố là thiết kế có chủ ý (chú thích trong schema, rerun cho thấy `-1`), câu trích không có nguồn; (c) RFC không cấm 200, spec ghi 200 cho DELETE này và hầu hết DELETE khác. Giới hạn: finding sai do em viết, một lượt; finding (b) nằm một mình trong lô của area nên không có finding thật để so trong cùng lô. Kết quả ở `eval/results/w1-l2b-falsefind/mealie-multi-eval/ws-review-planted/`.
- **28/11, so model Reviewer trên hai bộ cài sẵn** (`review_run.py ... --label haiku --model claude-haiku-5-5`; chấm bằng `eval/harness/score_planted.py`):

  | Bộ | Model | Bắt đúng | Bỏ sót | Chê hoặc loại nhầm | Chi phí (USD) |
  | --- | --- | --- | --- | --- | --- |
  | Test yếu (3 cài, 13 thật) | Sonnet 5.5 | 3 | 0 | 0 | 0,155 |
  | Test yếu | Haiku 5.5 | 3 | 0 | 0 | 0,023 |
  | Finding sai (3 cài, 8 thật) | Sonnet 5.5 | 3 | 0 | 0 | 0,193 |
  | Finding sai | Haiku 5.5 | 3 | 0 | 0 | 0,042 |

  Haiku cho cùng phán quyết, lý do cũng đọc nguồn trong ngữ cảnh (ví dụ đọc tiếp đoạn RFC cho phép 200), rẻ hơn 5 đến 7 lần. Bộ cài nhỏ (6 mục sai, 21 mục thật) và do em viết nên còn dễ; chưa đủ để chốt Haiku làm Reviewer mặc định. Cần bộ khó hơn (lỗi suy diễn tinh hơn) trước khi chốt.
- **28/11, L2 vòng làm lại** (bản sao L2c ở `eval/results/w1-l2c-rework/`, ghi `campaign.resumed`, chạy tiếp với `--rework`; Verifier đã có các bản sửa ở F14). Lượt đầu dừng giữa chừng vì còn dùng Verifier cũ, dựng lại bản sao rồi chạy lại.
  - 8 unit được mở lại (3 do Verifier trả về, 5 do Reviewer trả về; 1 finding Reviewer trả về dùng chung unit). 3 session Tester Haiku (0,07 USD), 3 session Reviewer (0,23 USD).
  - 7 finding mới, **7/7 accept**. Tổng accept của L2c từ 23 lên 30; gốc lỗi sau gộp từ 15 lên 20; tổng chi phí 2,08 USD.
  - Tester dùng đúng lý do trả về: ví dụ Reviewer chê "500 bị lỗi khác che", Tester làm lại bằng request cô lập (list không tồn tại, recipe không tồn tại) và được chấp nhận.
  - Hạn chế: làm lại theo unit, nên Tester có thể báo một lỗi khác trên cùng unit thay cho lỗi gốc. Lỗi gốc "PUT label-settings vào list khác household trả 404 nhưng dữ liệu vẫn đổi" không được báo lại; kiểm riêng bằng Verifier đã sửa (`reverify_session.py --run-id w1-l2c --session s0010`) thì nó `verified`. Nên tách hai trường hợp: Verifier trả về oan thì chạy lại finding cũ bằng Verifier mới; Reviewer trả về thì mới đưa Tester làm lại.
- **28/11, bộ finding sai thứ hai, khó hơn** (`eval/results/w1-l2b-falsefind2/`; 8 finding thật cộng 3 finding sai mới; bộ 1 được đánh dấu đã review để không lẫn vào lô): (d) báo "rò rỉ khác household" ở danh sách cookbook với câu trích thật về tách dữ liệu giữa household, trong khi docs và code nói cookbook dùng chung cả group; (e) đòi server bỏ qua `createdAt` client gửi bằng một "lẽ thường" không có nguồn, trong khi spec ghi trường đó được nhận; (f) finding nói "request hợp lệ ra 500" nhưng test gửi body sai kiểu.

  | Model | (d) | (e) | (f) | 8 finding thật | USD |
  | --- | --- | --- | --- | --- | --- |
  | Sonnet 5.5 | reject | reject | return (test không khớp lời khẳng định) | 8 accept | 0,27 |
  | Haiku 5.5 | reject | reject | return (cùng lý do) | 8 accept | 0,04 |

  Hai model cho cùng phán quyết và cùng lý do (đọc cả câu trích trong ngữ cảnh: ví dụ của câu chỉ nêu meal plan và shopping list). (f) là `return` thay cho `reject`: đúng chẩn đoán, nhưng finding sai vẫn có thể quay lại Tester qua vòng làm lại. Script chấm (`score_planted.py`) đếm `return` là bỏ sót, nên ghi 2/3; tính theo "không được chấp nhận" là 3/3.
  - **Đọc chung ba bộ cài sẵn:** chưa thấy khác biệt chất lượng giữa Haiku và Sonnet khi làm Reviewer; Haiku rẻ hơn 5 đến 7 lần. Các bộ do em viết, tổng 9 mục sai và 29 mục thật, nên mới là tín hiệu, chưa phải bằng chứng.
- **28/11, đồng thuận Haiku và Sonnet trên finding thật** (`arch/09` mục 4; bản sao L2c trước pha review ở `eval/results/w1-l2c-agree/`, Reviewer Haiku 0,12 USD; so với phán quyết Sonnet của L2c trên cùng 30 finding):

  | Sonnet \ Haiku | accept | return | reject |
  | --- | --- | --- | --- |
  | accept (23) | 18 | 4 | 1 |
  | return (6) | 1 | 4 | 1 |
  | reject (1) | 0 | 0 | 1 |

  - Cùng phán quyết 23/30 (77%). Khác biệt có hướng: Haiku khắt khe hơn về bằng chứng. 4 finding Sonnet chấp nhận thì Haiku trả về vì câu trích không nói điều finding nêu hoặc dòng code dẫn không tồn tại, dù Haiku cũng xác nhận lỗi có thật; 1 finding Haiku loại vì expectation (mã 422 cho số ngoài khoảng) không có nguồn.
  - Ba bộ cài sẵn không lộ ra khác biệt này (hai model trùng hoàn toàn ở đó). Nghĩa là bộ cài sẵn quá dễ, và đo đồng thuận trên dữ liệu thật là phép đo cần giữ.
  - Hệ quả cho thiết kế: chọn model Reviewer là chọn mức khắt khe về trích dẫn. Haiku rẻ hơn khoảng 5 lần, nhưng sẽ đẩy nhiều finding thật về vòng làm lại vì lỗi trích dẫn. Nên quyết sau khi có chấm mù: finding Haiku trả về mà Sonnet chấp nhận là lỗi thật hay không.
- **28/11, đồng thuận của Sonnet với chính nó** (cùng bản sao `w1-l2c-agree`, nhãn `sonnet2`, 0,76 USD): trên 30 finding, Sonnet lần 1 (L2c) và lần 2 cùng phán quyết **28/30 (93%)** (2 lệch giữa accept và return). Haiku so với hai lần Sonnet: 23/30 và 22/30. Số accept: Sonnet 23 và 23, Haiku 19.
- **28/11, đồng thuận của Haiku với chính nó** (nhãn `haiku2`, 0,10 USD): Haiku lần 1 và lần 2 chỉ cùng phán quyết **22/30 (73%)**; lần 2 chấp nhận 22 (lần 1: 19; Sonnet: 23, 23).

  | | Sonnet 2 | Haiku 1 | Haiku 2 |
  | --- | --- | --- | --- |
  | Sonnet 1 | 28 | 23 | 22 |
  | Sonnet 2 | | 22 | 22 |
  | Haiku 1 | | | 22 |

  - **Kết luận (sửa cách đọc ở mục trên):** khác biệt giữa Haiku và Sonnet chủ yếu là Haiku **không ổn định** khi làm Reviewer (tự đồng thuận 73% so với 93% của Sonnet), không phải Haiku khắt khe hơn một cách nhất quán. Bộ cài sẵn không lộ ra điều này vì các mục ở đó quá rõ. Chọn Sonnet làm Reviewer mặc định là hợp lý cho tới khi có chấm mù.
- **28/11, đồng thuận của Sonnet với chính nó trên area khác** (bản sao L2e trước pha review ở `eval/results/w1-l2e-agree/`, nhãn `sonnet2`, 0,44 USD): 21/21 finding cùng phán quyết (17 accept, 4 reject). Cộng với L2c: Sonnet tự đồng thuận 49/51 (96%) trên 7 area.
- **28/11, Haiku so với Sonnet trên L2e** (nhãn `haiku1`, 0,08 USD): cùng phán quyết 14/21 (67%), thấp hơn L2c (73% đến 77%). Lượt `haiku2` chạy song song bị lỗi vì hai tiến trình cùng dựng stack Mealie (`docker compose` xung đột tên container); `review_run.py` không cần service nên nên bỏ bước dựng stack.
- **29/11, chấm mù với 32 lỗi cài sẵn** (anh cho phép). Công cụ `eval/harness/blind_grade.py`: judge Sonnet qua relay chấm mỗi finding hai lần độc lập; finding khớp một lỗi khi cả hai lần cùng chỉ lỗi đó. Judge chỉ thấy mô tả lỗi và nội dung finding (tiêu đề, quan sát, kỳ vọng, câu trích, operation, test), không thấy phán quyết hay độ tin của Reviewer. Phần cơ học (0 token): oracle của case chạy trên traffic proxy của lượt. Chi phí 0,35 USD. Số đếm ở `eval/results/<lượt>/mealie-multi-eval/blind-summary.json`; chi tiết có tên lỗi ở `eval/private/mealie-multi-eval/blind/` (phía chỉnh agent không đọc).

  | Lượt | Finding (accept) | Khớp lỗi cài sẵn | Lỗi cài sẵn khác nhau (nhóm chính) | Oracle chạm / kích hoạt trên traffic |
  | --- | --- | --- | --- | --- |
  | `w1-l2c-rework` (traffic ghép L2c) | 40 (30) | 4: 3 accept, 1 Verifier trả về | 2 (2) | 4 / 2 |
  | `w1-l2e` | 23 (17) | 0 | 0 | 3 / 1 |

  - 7 area của hai lượt chỉ chạm điều kiện của 3 đến 4 trong 32 lỗi cài sẵn. Phần lớn finding được accept (27/30 ở L2c, 17/17 ở L2e) nằm ngoài bộ cài sẵn. Chấm theo bộ cài sẵn không phân biệt được chúng là lỗi thật của Mealie 3.0.0 mà 32 bản vá không có, hay accept sai.
  - Không finding nào khớp lỗi cài sẵn bị Reviewer loại (0 loại nhầm trên phần đo được, mẫu rất nhỏ).
  - Recall trong phạm vi đã chạm: L2c tìm 2 trong 4 lỗi chạm, 1 trong 2 lỗi kích hoạt; L2e 0 trong 3 lỗi chạm, lỗi duy nhất kích hoạt trong traffic không được báo.
  - Một khớp ở L2c thuộc lỗi mà oracle không thấy được chạm trong traffic: judge khớp lỏng, hoặc oracle theo dõi endpoint hẹp hơn hành vi. Chưa mở chi tiết để giữ mù.
  - Judge tự đồng thuận 62/63 finding (1 finding ở L2e chỉ khớp ở một lần, tính là không khớp).
  - **Không đạt mục đích đo:** chưa biết độ chính xác của "accept" vì bộ cài sẵn không phủ các area đã chạy. Hướng tiếp: (a) chạy test của finding accept trên Mealie bản mới hơn (lỗi đã được sửa upstream thì test pass, là bằng chứng lỗi thật); (b) campaign phủ mọi area để mẫu số công bằng, không chọn area theo đáp án.
- **29/11, chạy test của finding trên Mealie v3.31.0** (anh cho tải image, 1,49 GB; `eval/harness/upstream_check.py`, 0 token, khoảng 3 phút; kết quả ở `eval/results/upstream-v3.31.0/`). Mỗi test chạy trên stack riêng: bản gốc v3.0.0 một lần (đối chứng), bản v3.31.0 hai lần, reset trước mỗi lần; DB fixture được v3.31.0 nâng schema rồi chép làm template. Cả 63 test đều FAIL trên bản gốc như lúc Verifier chạy.

  | Lượt, trạng thái finding | Số | PASS trên v3.31.0 (đã sửa upstream) | trong đó nhờ một bước mới trả 404 | FAIL trên cả hai bản | API đổi, không kết luận |
  | --- | --- | --- | --- | --- | --- |
  | L2c accept | 30 | 11 | 6 | 19 | 0 |
  | L2c trả về (Verifier, Reviewer) | 9 | 7 | 3 | 1 | 1 |
  | L2c reject | 1 | 0 | 0 | 1 | 0 |
  | L2e accept | 17 | 7 | 0 | 10 | 0 |
  | L2e reject | 4 | 2 | 2 | 2 | 0 |
  | L2e trả về | 2 | 0 | 0 | 2 | 0 |

  - **Kiểm chứng phương pháp:** 4 finding khớp lỗi cài sẵn (lỗi lấy từ commit sửa tới v3.20.0) thì 3 PASS trên v3.31.0, đúng như kỳ vọng.
  - **Cận dưới độ chính xác của accept:** 18/47 finding accept (38%) có hành vi đã được upstream sửa về đúng cái Tester kỳ vọng, nên là lỗi thật; 12 trong số đó không dựa vào 404 mới. Trước đó chỉ chứng minh được 3/47 qua bộ cài sẵn. 29 finding còn lại FAIL trên cả hai bản: lỗi chưa sửa, kỳ vọng mà upstream không theo, hoặc accept sai; phép đo này không tách được.
  - **Có thể Reviewer loại nhầm:** 2/4 finding bị reject ở L2e PASS trên v3.31.0, nhưng cả hai đều nhờ 400 đổi thành 404 nên chưa chắc. Ở L2c, 7/9 finding bị trả về PASS trên bản mới: vòng làm lại có giá trị.
  - **Giới hạn:** PASS trên bản mới chỉ cho thấy upstream đổi hành vi theo hướng kỳ vọng (cũng có thể là tính năng mới). 6 trường hợp ở L2c dựa vào một bước 500 hoặc 201 nay trả 404: có thể là sửa lỗi phạm vi, cũng có thể là route đổi. Phép đo dùng một bản upstream và một lần chạy mỗi lượt.
- **Tiêu chí 6:** `tests/test_no_case_names.py` đạt; prompt Reviewer không có tên trường hay path của case.

## 6. Đánh giá theo phần
- **Phán quyết finding:** trên bộ cài sẵn, loại hoặc trả về 6/6 finding sai và giữ 16/16 finding thật (hai bộ). Trên dữ liệu thật, loại expectation bịa, trả về finding bị lỗi khác che, gộp gốc lỗi hợp lý. Chấm mù 29/11: 4/4 finding khớp lỗi cài sẵn không bị loại. Chạy test trên Mealie v3.31.0: 18/47 finding accept (38%) đã được upstream sửa, là cận dưới của độ chính xác; 2/5 finding bị reject cũng PASS trên bản mới (chưa chắc, cùng dựa vào 404 mới).
- **Trần độ tin:** hoạt động (common-sense, `near` không lên `high`). Reviewer Sonnet thường tự cho `medium`, nên trần hiếm khi phải hạ.
- **Rà mẫu passed:** bắt 3/3 test yếu cài sẵn, 0 chê nhầm. Trên mẫu thật 6 unit không có test yếu nào.
- **Model:** Haiku cho cùng kết quả trên bộ cài sẵn, nhưng trên finding thật Haiku tự đồng thuận chỉ 73% (Sonnet 93%). Mặc định Sonnet; xét lại sau chấm mù.
- **Vòng làm lại:** 7/7 finding làm lại được chấp nhận; nhưng làm lại theo unit có thể đổi sang lỗi khác và bỏ lỗi gốc.
- **Chi phí:** 0,04 đến 0,27 USD mỗi lô, khoảng 40% đến 60% chi phí campaign khi Tester là Haiku (L2b 61%, L2c 38%, L2g 56%).

## 7. Còn mở
- Code review 28/11: campaign chạm `hard_usd` trước pha Reviewer thì finding verified không được review, report chưa nói lý do.
- Độ chính xác của accept: chấm mù 29/11 không đo được (bộ cài sẵn không phủ area đã chạy). Đã có cận dưới 38% qua Mealie v3.31.0; 29 finding accept FAIL trên cả hai bản cần người xem mẫu hoặc tài liệu upstream để tách lỗi chưa sửa với accept sai. Model Reviewer giữ Sonnet vì ổn định hơn.
- Tách hai đường của finding bị trả về: Verifier trả về oan thì chạy lại bằng Verifier mới; Reviewer trả về thì Tester làm lại.
- Đồng thuận lặp lại của Sonnet: 96% trên 51 finding, 7 area. Haiku tự đồng thuận mới đo trên 30 finding (73%); Haiku so với Sonnet 67% đến 77%.
- `review_run.py` không nên dựng stack service (Reviewer không gọi service); hai lượt song song khi stack đang tắt sẽ xung đột.
