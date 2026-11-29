# F13. Analyst tối thiểu: area map, expectation có kiểm, rule unit

Trạng thái: kiểm (L0, L1, L2 đạt; chưa chấm mù) · Mốc: W1 · Kiến trúc liên quan: `docs/arch/03-organization.md` (Analyst), `docs/arch/05-work-and-state.md` mục 1 và 2, `docs/arch/06-workflow.md` mục 2, `docs/tech/03-contracts.md` mục 4

## 1. Mục tiêu
Tester hiện nhận skeleton unit (K3, K5) và phải tự tìm expectation, tự đọc code trong cùng session. Kiến trúc tách việc đó cho Analyst: mỗi area một session đọc spec, repo, docs, viết area map và expectation có trích dẫn, sinh rule unit (K7) và giả thuyết. Câu hỏi của bản tối thiểu: Analyst có làm Tester tìm thêm lỗi thật (sau Verifier và Reviewer) với chi phí chấp nhận được không (một phần câu hỏi của E1).

## 2. Thiết kế

### 2.1. Task Analyst
- Mỗi area chưa có area map và chưa có task Analyst thì Dispatcher tạo một task `analyst`; `tasks.units` chứa id area.
- **Thứ tự:** task Analyst được giao trước task Tester (`queue.next_task` xếp theo role: analyst, tester, reviewer). Chạy tuần tự nên mọi area có map trước khi Tester bắt đầu. Xen kẽ theo area và song song để W3.
- `task.json`: id, tên area, danh sách operation, skeleton unit đã có (để không sinh trùng), `outputs`.

### 2.2. Output (`tech/03` mục 4, bản rút gọn)
- `area-map.md`: operation, code liên quan (`path:dòng`), điểm kiểm quyền, vòng đời, công thức dựng dữ liệu, giả thuyết.
- `expectations.jsonl`: mỗi dòng `{"quote", "source": "<gốc>/<path>:<dòng>", "kind": "docs|tests|spec"}`; gốc là `repo`, `input` hoặc `docs` (thư mục trong `/work`).
- `units.jsonl`: mỗi dòng `{"subject", "aspect", "expectation": <số dòng trong expectations.jsonl, từ 0>, "hypothesis", "risk": "high|medium|low"}`. `subject` là một operation của area (`METHOD /path`). `aspect` từ K2 đến K7; K7 bắt buộc có `expectation`.
- `basis.json`, `risk.json`, `system-ops.json` để sau.

### 2.3. Ingest (`roles/analyst.py`, `ingest_analyst`)
- `area-map.md` phải có và không rỗng.
- **Mỗi expectation được kiểm nguyên văn trong đúng file nó dẫn** (dùng `checks.normalize` và `checks.fragments` của F14). Không có nguyên văn thì bỏ, đếm vào `dropped_expectations`. Đây là tầng 2 áp cho Analyst (`tech/03` mục 4: "Ingest coi output của role LLM là đề xuất").
- Unit sai (subject ngoài area, aspect lạ, trỏ tới expectation bị bỏ hoặc không có) thì bỏ, đếm vào `dropped_units`. Tối đa 12 unit mỗi area để chặn chi phí (F34 đổi thành 40, cắt theo hạng).
- Không có lỗi cấu trúc thì ghi: `expectation.added`, `unit.created` (origin `analyst`, mã có mã expectation), `unit.status` ready, và event mới `area.mapped` (`map_path`). Lỗi cấu trúc (file thiếu, JSON hỏng) thì task `failed`, giao lại.

### 2.4. Tester dùng area map
`build_task` đọc `areas.map_path` và đưa nội dung (cắt ở 8000 ký tự) vào `task.json` mục `area.map`. Prompt Tester thêm một dòng: đọc area map trước, đó là đề xuất có thể sai.

### 2.5. Prompt (`roles/prompts/analyst.md`)
Rút từ playbook B2 đến B4 (`src/agent_kit/playbooks/explore.md`). Không gọi service. Quote nguyên văn, có `path:dòng`. Giả thuyết theo các mẫu chung của B4 (kiểm có ở operation này mà thiếu ở operation anh em, kiểm có khi tạo mà thiếu khi sửa...).

### 2.6. Lệch kiến trúc
- Analyst chưa gộp hay tách area, chưa ghi basis (dấu vân tay code). Để sau.
- Chưa có "cập nhật bản đồ" khi Tester báo sai.

## 3. Tiêu chí xong
1. L0: ingest bỏ expectation không có nguyên văn trong file dẫn, bỏ unit sai, giữ phần đúng; ghi `area.mapped`.
2. L0 với `FakeBackend`: Dispatcher giao Analyst trước Tester; task Tester có area map; rule unit của Analyst thành task Tester.
3. L1 với analyst giả trong container.
4. L2: một campaign có Analyst trên các area đã chạy ở L2b, so với L2b (không Analyst): unit, finding verified, finding accepted, chi phí.
5. Không có tên riêng của case trong code và prompt; test cũ vẫn đạt.

## 4. Thay đổi code
- `src/qadept/roles/analyst.py` (mới): `make_analyst_tasks`, `build_analyst_task`, `ingest_analyst` (kiểm nguyên văn trong đúng file dẫn, bỏ phần sai, chặn 12 unit).
- `src/qadept/roles/prompts/analyst.md` (mới).
- `src/qadept/sessions/fake_analyst.py` (mới): một expectation đúng, một bịa, hai unit K7.
- `src/qadept/ledger/events.py`: event `area.mapped` (ghi `areas.map_path`).
- `src/qadept/dispatch/queue.py`: `next_task` xếp analyst, tester, reviewer.
- `src/qadept/dispatch/dispatcher.py`: `DispatchConfig.analyst`, `analyst_budget`, `analyst_roots`, `department`; tạo task Analyst; dựng task và nạp theo role.
- `src/qadept/roles/tester.py`: `build_task` đưa area map vào `/work/task/area-map.md`; `write_task_dir` ghi file kèm (`_files`).
- `src/qadept/roles/prompts/tester.md`: đọc area map; thêm mô tả K2, K4, K6, K7 (từ ngữ chung, không mang từ riêng của case).
- `src/qadept/cli.py`: prompt `analyst`; cấu hình `analyst`, `budget.analyst`; `analyst_roots` từ sandbox.
- `eval/harness/qadept_run.py`: `--analyst`, `--analyst-model`, `--analyst-usd`.
- `eval/harness/compare_runs.py` (mới): so sánh lượt theo số đo quá trình, đọc ledger, 0 token.
- `tests/test_f13_analyst.py` (mới): 4 test.

## 5. Kiểm thử
- **28/11, L0** (`pytest`, 0 token): 71/71 đạt (4 test mới của F13).
  - `test_ingest_analyst_kiem_nguyen_van`: 4 expectation, giữ 2 (một ở `input/`, một ở `/work/repo/...`), bỏ 2 (câu bịa; đường dẫn thoát ra ngoài gốc). 6 unit, giữ 2, bỏ 4 (trỏ tới expectation bị bỏ, subject ngoài area, aspect lạ, K7 thiếu expectation). Unit K7 có `priority` 2 theo `risk: high`; area có `map_path`. **Tiêu chí 1 đạt.**
  - `test_ingest_analyst_loi_cau_truc`: thiếu `area-map.md` thì không ghi gì.
  - `test_dispatcher_analyst_truoc_tester_va_tester_co_map`: session đầu là analyst; mọi task Tester có `/work/task/area-map.md` và `task.json` không còn `_files`; unit K7 của Analyst được Tester kết luận. **Tiêu chí 2 đạt.**
- **28/11, L1** (script `analyst_l1.py` trong scratchpad của session, 0 token; ledger ở `eval/results/w1-l1-f13/`): analyst giả chạy trong container thật trên area `recipe-comments`, không đổi proxy của lượt đang chạy. Giữ expectation thật (`input/service.md:3`), bỏ câu bịa và unit trỏ tới nó; 1 unit K7 `ready`; sau đó Dispatcher giao task Tester. **Tiêu chí 3 đạt.**

- **28/11, L2** (`qadept_run.py --run-id w1-l2c --areas households-shopping-lists,recipe-comments,households-cookbooks --model claude-haiku-5-5 --analyst --analyst-model claude-sonnet-5-5 --review-model claude-sonnet-5-5`, relay). So với L2b: cùng 3 area, cùng Tester Haiku, cùng Reviewer Sonnet, cùng prompt, không Analyst. Đo bằng `eval/harness/compare_runs.py`.

  | | L2b (không Analyst) | L2c (có Analyst) |
  | --- | --- | --- |
  | Unit có kết luận | 24 (24 skeleton) | 59 (24 skeleton, 35 Analyst) |
  | Aspect có defect | K3, K5 | K2, K3, K4, K5, K6, K7 |
  | Finding draft | 9 | 33 |
  | Verifier trả về | 1 (lỗi chép câu trích) | 3 (2 lỗi định dạng, đã sửa ở F14; 1 status không khớp) |
  | Reviewer accept | 8 | 23 (17 từ unit của Analyst) |
  | Reviewer reject | 0 | 1 (expectation bịa) |
  | Reviewer trả về | 0 | 6 (lỗi bị lỗi khác che, thiếu nguồn) |
  | Gốc lỗi sau gộp của Reviewer | 3 | 15 |
  | Chi phí (USD) | 0,33 (Tester 0,13, Reviewer 0,20) | 1,78 (Analyst 0,80, Tester 0,31, Reviewer 0,68) |
  | Finding accept trên mỗi USD | 24,1 | 12,9 |

  - **Tiêu chí 4 đạt** (đã chạy và so). Analyst tăng số gốc lỗi được chấp nhận từ 3 lên 15 với chi phí gấp khoảng 5,4 lần.
  - Analyst ba area: 0,26, 0,33, 0,20 USD (kiến trúc ước 2 đến 4 USD mỗi area). 35 rule unit được giữ, 0 expectation bị bỏ vì không có nguyên văn, 1 unit bị bỏ vì trùng.
  - **Ngữ nghĩa unit đổi theo Analyst:** ở L2b, Tester dùng unit K3 để kiểm cả việc khác household (rồi `passed` theo test của repo). Ở L2c, Analyst sinh riêng unit K4 cho khác household, nên Tester hiểu K3 là quyền theo vai trò và đánh 6 unit `inconclusive` (`ambiguous_expectation`: không tài liệu nào quy định quyền của basic member với cookbook, comment). Cách hiểu của L2c đúng định nghĩa aspect hơn.
  - **Giới hạn của số đo:** "accept" và "gốc lỗi" là phán quyết của Reviewer LLM, không phải đáp án. Chưa ánh xạ sang 32 lỗi cài sẵn (cần session chấm mù, chưa chạy vì CLAUDE.md không cho tự chạy judge). Mỗi cấu hình một lượt.
- **28/11, L2e: cấu hình tốt nhất trên 4 area mới** (`qadept_run.py --run-id w1-l2e --areas organizer-categories,households-mealplans,recipes-foods,households-webhooks --model claude-haiku-5-5 --analyst --analyst-model claude-sonnet-5-5 --review-model claude-sonnet-5-5 --rework`; 43 phút; `eval/results/w1-l2e/`):
  - 78/78 unit có kết luận (31 skeleton, 47 Analyst; 1 blocked, 23 inconclusive, phần lớn K3 `ambiguous_expectation` như L2c).
  - 23 finding draft; Verifier trả về 2 (câu trích nguồn `spec` không nguyên văn); Reviewer **accept 17**, reject 4, gộp còn **9 gốc lỗi**. 8 accept từ unit skeleton, 9 từ unit Analyst. Vòng làm lại mở lại 1 unit.
  - Chi phí 1,81 USD (Analyst 0,93, Tester 0,42, Reviewer 0,46).
  - 4 finding bị loại đều có lý do hợp lý: status đã là 4xx và finding chỉ chê nội dung thông báo lỗi, hoặc hành vi được docstring mô tả là chủ ý.
  - Gần cùng hiệu quả với L2c-rework (20 gốc lỗi, 2,08 USD trên 3 area): cấu hình giữ được khi đổi area, dù số gốc lỗi trên USD thấp hơn (5,0 so với 9,6). Mỗi area có mật độ lỗi khác nhau, chưa so được nếu không có đáp án.

## 6. Đánh giá theo phần
- **Ingest có kiểm nguyên văn:** ở L2 thật, Analyst Sonnet không có expectation nào bị bỏ; cơ chế chủ yếu là hàng rào cho model yếu hơn hoặc khi docs dài.
- **Rule unit:** mở ra các aspect skeleton không có (K2, K4, K6, K7); 17 trên 23 finding được chấp nhận đến từ unit của Analyst.
- **Area map:** cụ thể và đúng cấu trúc code (handler, cách lọc phạm vi, đường lỗi chưa map sang 4xx). Đếm trong log (`agent-events.jsonl`) của L2c: **10/10 session Tester có đọc `area-map.md`** (1 đến 3 lần mỗi session), dù session chỉ có 11 đến 47 lệnh tool.
- **Điểm yếu thấy được:** một lỗi gốc (thêm recipe hợp lệ vào list luôn ra 500) che các phép thử khác cùng route, sinh nhiều finding gần trùng. Reviewer bắt được và trả về; cần đưa finding bị trả về lại cho Tester (việc còn mở của F09, F15).
- **Chi phí:** rẻ hơn nhiều so với ước tính kiến trúc; tỷ lệ finding trên USD thấp hơn vì có thêm Analyst và Reviewer review nhiều hơn, nhưng số gốc lỗi trên USD gần như ngang (L2b 9,0; L2c 8,4).

## 7. Còn mở
- Analyst có nên gọi service (GET) để kiểm area map không.
- Model cho Analyst.
