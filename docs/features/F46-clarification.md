# F46. Clarification: Tester hỏi, Analyst trả lời có nguồn, phần còn lại lên người

Trạng thái: kiểm (L0, L1 đạt trên bản chép, chưa về repo; chưa L2) · Mốc: W4 · Kiến trúc liên quan: `docs/arch/03-organization.md` mục 1 (nguyên tắc 2) và mục 5 (escalation), `docs/arch/04-human-in-the-loop.md` mục 2 (câu hỏi nghiệp vụ mức C), `docs/features/F23-human-queue.md`

## 1. Mục tiêu
- Các role không trao đổi với nhau. Tester gặp expectation mơ hồ thì kết luận `inconclusive` với `ambiguous_expectation`, rồi unit nằm chờ người (F23). Không role nào thử trả lời trước. Ở một phòng ban thật, tester hỏi BA hoặc người phân tích trước, chỉ câu BA không trả lời được mới lên PO.
- Bằng chứng (0 token, đếm trên ledger):
  - `f35-l2`: 22/109 unit `ambiguous_expectation` (F23 mục 1).
  - `f41-cal-1` (bench v2, 6 area): 39/192 unit `ambiguous_expectation` (K3 33, K5 2, K7 2, K4 1, K6 1), thành **17 decision** chờ người. Mẫu ghi chú của Tester: không nguồn nào nói thành viên thường hay household manager được dùng thao tác của area.
  - K3 (quyền theo vai trò) là loại lỗi mà department nhắm tới (DECISIONS 30/11), nhưng chiếm phần lớn số unit bỏ dở.
- Repo có nguồn Analyst vòng một chưa đọc tới: test tích hợp về quyền trong household, docs. Analyst vòng một đọc cả area với trần unit, không đọc theo một câu hỏi cụ thể. Chưa biết bao nhiêu câu hỏi trả lời được có nguồn; đây là điều cần đo.
- Mục tiêu: một vòng hỏi đáp giữa Tester và Analyst qua ledger, trước human queue. Câu trả lời phải có nguồn trích được, nên không trái nguyên tắc `code-is-not-the-oracle`. Người chỉ nhận câu hỏi Analyst đã tìm mà không trả lời được, viết gọn hơn mẫu của F23.

## 2. Thiết kế

### 2.1. Nguyên tắc
- Giữ `arch/03` nguyên tắc 2: các role không chat, chỉ ghi vào ledger. Một câu hỏi là một bản ghi có cấu trúc, như ticket nội bộ; câu trả lời cũng vậy. Session nào chết thì câu hỏi vẫn còn.
- Không thêm role. Analyst là role nắm yêu cầu của area (area map, expectation), nên là role trả lời. Manager chưa có; khi có, Manager nhận phần escalation thay cho đường đi thẳng lên human queue.
- Câu trả lời chỉ hợp lệ khi có nguồn ngoài code của chính operation đang kiểm. Đọc handler rồi kết luận "handler chỉ cho admin, vậy luật là chỉ admin" là vòng tròn: unit sẽ luôn `passed`.
- Mỗi unit được hỏi tối đa một lần trong một run. Unit đã có câu trả lời mà Tester vẫn thấy mơ hồ thì lên người, không hỏi lại.

### 2.2. Tester ghi câu hỏi
- `kit unit set <unit> inconclusive --reason ambiguous_expectation --note "..." --ask "<câu hỏi>"`. `--ask` tùy chọn. Kèm `--searched <đường dẫn>` (lặp được): những file Tester đã đọc mà không thấy luật.
- Hợp đồng task (`tech/03`): unit trong `task-result.json` có thêm `question` (`ask`, `searched`). Không có `--ask` thì code dựng câu hỏi theo mẫu của F23 từ ghi chú.
- Prompt Tester (đoạn `<!--if:clarify-->`): câu hỏi nói rõ thao tác, role hoặc tài khoản, và điều cần biết ("member thường của household có được xóa event notifier của household mình không"), không hỏi chung chung.

### 2.3. Code mở clarification (0 token)
- Khi ingest kết luận `ambiguous_expectation` và cờ `clarify` bật: event `clarification.raised` (mã `CL001`...), gắn unit. Unit giữ `inconclusive`; bảng `clarification_units` nối câu hỏi với unit.
- Gom như F23: cùng area, cùng resource, cùng aspect thì một clarification nhiều unit, nối các câu hỏi của Tester.
- F23 (`raise_decisions`) bỏ qua unit đang có clarification mở.

### 2.4. Analyst trả lời theo lô (LLM)
- **Khi nào:** Dispatcher tạo task role `analyst_clarify` cho một area khi area có clarification mở và (a) không còn task Tester của area đang chạy hoặc sẵn sàng (cùng điều kiện với follow-up của F40), hoặc (b) số clarification mở của area đạt `clarify.batch_min` (mặc định 6), để không chờ hết area.
- **Task:** area map, expectation đã có của area, danh sách clarification (câu hỏi, unit, ghi chú, `searched` của Tester), cộng `brief` nếu campaign chạy theo brief (F22). Model và budget theo Analyst (`role_models`). Session chỉ đọc: spec, repo, docs; không gọi service.
- **Output** `answers.jsonl`, mỗi dòng một clarification:
  - `answered`: luật kèm câu trích nguyên văn và `source` (`<root>/<path>:<line>`), `kind` thuộc `docs`, `tests`, `spec`, `standard` (F43). Áp dụng cho từng unit hay cả nhóm.
  - `lead`: không có câu trích, nhưng operation anh em cùng resource có kiểm tra quyền (dẫn `file:line` của cả hai). Đây là giả thuyết, không phải luật.
  - `unanswered`: kèm nơi đã tìm và câu hỏi viết lại cho người (một câu, nêu các lựa chọn nếu có).
- **Code kiểm** (như expectation của Analyst, F13): câu trích phải có nguyên văn trong đúng file; `source` không được là code ứng dụng. Trong `repo/`, chỉ nhận file tài liệu (`.md`, `.rst`, `.txt`...) cho `kind: docs`, file test theo quy ước chung (thư mục `test`, `tests`, `*_tests`, `__tests__`, `spec`, `e2e`; file `test_*`, `*_test.*`, `*.test.*`, `*.spec.*`) cho `kind: tests`, file JSON hoặc YAML cho `kind: spec`; `input/`, `docs/` và `kit/standards/sources/` nhận như F13. Sai thì hạ thành `unanswered` và ghi lý do. Quy tắc này chặt hơn bản thiết kế đầu (chỉ chặn handler của chính operation): xác định handler cần area map hoặc `kit surface` và dễ lọt, còn mọi code ứng dụng đều chỉ cho biết hệ thống làm gì.

### 2.5. Sau khi trả lời (0 token)
- `answered`: event `expectation.added` cho câu trích, `clarification.answered`; các unit về `ready` (event `unit.status`), task Tester sau có trường `clarification` (câu hỏi, luật, nguồn). Finding sinh từ unit này đi qua Verifier và Reviewer như thường; trần độ tin theo `kind` của câu trích (F15 mục 2.3).
- `lead`: code kiểm file dẫn có thật và có `rule`; unit về `ready`, task Tester có `clarification` với `status: lead`. Prompt Tester coi đây là hướng thử: finding phải có expectation riêng từ một nguồn (anh chốt 30/11), nên không cần nguồn `sibling` hay trần độ tin mới. Không có expectation thì Tester kết luận `inconclusive` với `ambiguous_expectation`, và unit lên người ở cuối campaign (mỗi unit chỉ hỏi Analyst một lần mỗi run).
- Analyst chỉ trả lời một phần unit (`units` là tập con): phần còn lại lên người với câu hỏi gốc.
- `unanswered`, hoặc unit đã có câu trả lời mà Tester vẫn kết luận `ambiguous_expectation`: event `clarification.escalated`, code gọi F23 tạo decision với câu hỏi Analyst viết lại (thay mẫu của F23), kèm nơi đã tìm. Người trả lời bằng `qadept decide` như cũ.

### 2.6. Hiển thị
- Campaign report Markdown: mục 9 "Hỏi đáp nội bộ" (chỉ có khi campaign có clarification, report cũ không đổi) gồm số clarification, đã trả lời (theo `kind`), `lead`, lên người; bảng câu hỏi và câu trả lời có nguồn.
- Decision tạo từ clarification ghi `clarification: CL...` trong payload; `qadept queue` hiện như decision thường.
- Report HTML và UI (F38): để sau (report HTML hiện cũng chưa có mục câu hỏi chờ người của F23).

### 2.7. Các lựa chọn đã cân nhắc
| Lựa chọn | Không chọn vì |
| --- | --- |
| Cho Tester và Analyst chat trực tiếp trong một session (subagent hoặc session lồng) | Trái `arch/03` nguyên tắc 2 và 4: không đo, không chặn budget từng bên, không chạy tiếp khi session chết, hai LLM dễ đồng thuận mà không có nguồn |
| Tester tự tìm kỹ hơn (sửa prompt) | Tester đã được dặn tìm trong docs, tests, operation anh em (`tester.md` mục K3); mỗi task 8 unit, budget hẹp. Analyst đọc theo câu hỏi, theo lô, ít trùng việc hơn |
| Gộp vào follow-up của F40 | F40 chưa được nhận (đo lại trên bench). Tách riêng để đo được từng cái; khi cả hai bật, có thể gộp vào một session sau khi đo |
| Role mới (BA, Clarifier) | Analyst đã có ngữ cảnh và prompt đọc nguồn; thêm role là thêm prompt cần giữ |
| Nhận câu trả lời đọc từ frontend của repo (UI ẩn nút với role thường) | Là code, có thể đã sai cùng backend. Để câu hỏi cho anh (mục 7) |

### 2.8. Chỗ lệch kiến trúc
- `arch/03` mục 5 chỉ có đường Tester ghi lý do, Dispatcher gọi Manager. F46 thêm bước Analyst trả lời trước human queue, và cho Dispatcher đi thẳng lên human queue khi chưa có Manager. Đã sửa `arch/03` mục 5 cùng lúc với tài liệu này.
- `arch/04` dòng câu hỏi nghiệp vụ (mức C) không đổi; chỉ là ít câu tới người hơn.

### 2.9. Cấu hình và cờ
- `clarify: true` (mặc định tắt). `clarify.batch_min` (6). Prompt Tester và Analyst có đoạn `<!--if:clarify-->`; tắt cờ thì prompt trùng từng byte với trước F46.

### 2.10. Term
Clarification (thêm vào `docs/GLOSSARY.md`).

## 3. Tiêu chí xong
1. L0: `--ask`, `--searched` vào task-result và qua schema; ingest tạo `clarification.raised`, gom cùng (area, resource, aspect); F23 bỏ qua unit đang có clarification mở.
2. L0: Dispatcher tạo task `analyst_clarify` đúng điều kiện (area hết Tester, hoặc đủ `batch_min`), một task mỗi area mỗi vòng, tối đa một lần hỏi mỗi unit mỗi run.
3. L0: `answers.jsonl`: câu trích sai nguyên văn, `kind` lạ, nguồn là handler của chính operation đều hạ thành `unanswered`; `answered` thêm expectation, unit về `ready`, task Tester có `clarification`; `unanswered` và hỏi lần hai tạo decision F23 với câu hỏi viết lại.
4. L0: cờ tắt thì prompt trùng từng byte với trước F46; test cũ đạt.
5. L1 (session giả, 0 token): một area, Tester giả hỏi, Analyst giả trả lời một `answered`, một `lead`, một `unanswered`; campaign chạy hết, report có mục hỏi đáp, có đúng một decision.
6. L2 trên bench F41 (tốn token, hỏi anh): component run từ bản chép ledger của lượt hiệu chỉnh, cắt ở stage `followup` (Tester đã xong), bật `clarify`, tắt F40. Đề xuất ngưỡng, anh chốt trước khi chạy:
   - ít nhất 30% clarification được `answered` với câu trích đã kiểm;
   - số decision tới người giảm ít nhất 30% so với cùng ledger không bật cờ;
   - số bug key đã chứng minh (`upstream_check.py`) không giảm, và chi phí thêm không quá 3 USD mỗi lượt;
   - anh đọc mẫu 10 câu trả lời `answered`, không quá 1 câu dẫn nguồn không nói điều được hỏi.

## 4. Thay đổi code
Build trên bản chép repo trong scratchpad, dựng trên bản chép F45 (cùng file với F45: `cli.py`, `tester.py`, `tester.md`, `events.py`, `qadept_run.py`), vì `f41-cal-3` đang chạy và tiến trình mới nạp code từ `src/`. Patch so với bản chép F45: `F46-on-F45.patch` trong scratchpad của phiên (`notes/HANDOFF.md` ghi đường dẫn). Chép về repo sau F45.
- `src/agent_kit/lib/task.py`, `src/agent_kit/bin/kit`: `kit unit set --ask`, `--searched`; `--ask` chỉ nhận với `inconclusive` và `ambiguous_expectation`; `kit task show` in câu trả lời.
- `src/qadept/contracts.py`: trường `question` (`ask`, `searched`) của unit, chỉ với `ambiguous_expectation`.
- `src/qadept/ledger/ingest.py`, `events.py`: `question` vào kết luận của unit; event `clarification.raised`, `clarification.answered`, `clarification.escalated`.
- `src/qadept/ledger/db.py`: bảng `clarifications`, `clarification_units` (dựng lại từ event).
- `src/qadept/roles/clarify.py` (mới): `raise_clarifications`, `make_clarify_tasks`, `build_clarify_task`, `source_problem`, `ingest_clarify`, `close_open`, `answers_for`, `summary`.
- `src/qadept/roles/prompts/analyst_clarify.md` (mới); `tester.md`: ba đoạn `<!--if:clarify-->` (đọc `clarification`, `--ask` và `--searched`, `--ask` không chờ ai).
- `src/qadept/roles/tester.py`: task Tester có `clarification`.
- `src/qadept/human/queue.py`: `raise_decision` (câu hỏi viết sẵn); F23 bỏ qua unit có clarification mở.
- `src/qadept/dispatch/dispatcher.py`: cờ `clarify`, `clarify_batch_min`; mở clarification, tạo, giao, nạp task `analyst_clarify` (model của Analyst, xếp cùng hạng Analyst).
- `src/qadept/flags.py`, `src/qadept/cli.py`: cờ `clarify`, `clarify_batch_min` trong cấu hình; `close_open` trước F23 khi campaign không tạm dừng.
- `src/qadept/report/reporter.py`: mục 9 "Hỏi đáp nội bộ".
- `src/qadept/sessions/fake_analyst_clarify.py` (mới); `fake_tester.py`: `QA_FAKE_ASK` cho L1.
- `eval/harness/qadept_run.py`: `--clarify`, `--fake-ask`.
- `tests/test_f46_clarify.py` (mới, 10 test).

## 5. Kiểm thử
- **30/11, số liệu nền** (0 token, đếm trên ledger): `f35-l2` 22/109 unit `ambiguous_expectation`; `f41-cal-1` 39/192 (K3 33), 17 decision. Repo Mealie có test tích hợp về quyền trong household (`tests/integration_tests/user_household_tests/`), chưa đọc nội dung để không đưa chi tiết của case vào thiết kế. Đây là bằng chứng cho mục 1, chưa phải kiểm theo tiêu chí.
- **30/11, L0 trên bản chép** (0 token): `python3 -m pytest -q tests` 174/174 đạt (164 của bản chép F45 cộng 10 test mới):
  - `kit unit set --ask` ghi `question`, từ chối `--ask` với lý do khác; hợp đồng từ chối `question` sai; gom 6 unit K3 thành 3 clarification theo resource, không hỏi lại, F23 bỏ qua unit đang chờ (tiêu chí 1);
  - task chỉ tạo khi area hết việc Tester hoặc đủ `batch_min`, không tạo lại; unit đã được trả lời mà vẫn mơ hồ không hỏi lại mà lên F23 (tiêu chí 2);
  - nguồn là code ứng dụng và câu trích sai nguyên văn đều hạ thành `unanswered`; `answered` thêm expectation, unit về `ready`, task Tester có `clarification`; `lead` có file dẫn; `unanswered` và dòng thiếu tạo decision với câu hỏi viết lại và nơi đã tìm (tiêu chí 3);
  - cờ tắt: prompt Tester trùng từng byte với bản chép F45 ở bốn tổ hợp cờ `standards`, `runs`; report không có mục 9 khi không có clarification; rebuild ledger giữ nguyên bảng mới (tiêu chí 4);
  - Dispatcher trọn luồng với backend giả: Tester hỏi, một session Analyst (model của Analyst) trả lời, Tester chạy lại, mọi unit `passed`, campaign `done`.
  **Tiêu chí 1 đến 4 đạt** trên bản chép.
- **30/11, L1** (0 token, session giả trong container, case VAmPI vì Mealie đang bị `f41-cal-3` giữ khóa; area `users`, `books`, aspect K3, K5):
  - `f46-l1` (`eval/results/f46-l1/`): 6 unit K3 hỏi qua `kit unit set --ask` trong container, 3 clarification, 2 task `analyst_clarify` (một mỗi area), câu trích từ `input/service.md` qua kiểm nguyên văn thật; 6 unit quay lại Tester và kết luận; mục 9 của report đúng. Lần này Analyst giả chọn theo thứ tự trong task nên không có ca `unanswered`.
  - `f46-l1b` (`eval/results/f46-l1b/`): Analyst giả chọn theo mã: CL001 `answered` (2 unit), CL002 `lead` (1 unit), CL003 `unanswered` (3 unit) thành đúng một decision Q001 với câu hỏi viết lại và "Analyst đã tìm"; campaign `done`, 13 giây. **Tiêu chí 5 đạt.**

- **30/11 tối, chép về repo và kiểm lại** (0 token, session F47 làm tiếp theo yêu cầu của anh): `patch -p1` từ `F46-on-F45.patch` lên repo (đã có F45), 20 file, không hunk lỗi; bản sao patch ở `eval/results/F46-on-F45.patch`. L0 trên repo `python3 -m pytest -q tests`: 175/175. L1 trên Mealie (khóa đã nhả): `qadept_run.py --case mealie-multi-eval --run-id f46-l1-mealie --new ... --mode fake --clarify --fake-ask --aspects K3,K5 --areas households-mealplans,organizer-tools`: 2 task `analyst_clarify`, 5 clarification cho 13 unit (CL001 `answered`, CL002 `lead`, CL003 `escalated` thành 1 decision `open`), mục 9 của report đúng, campaign `done`. Unit `blocked` là hành vi của Tester giả. **Code F46 đã ở repo; tiêu chí 5 đạt cả trên Mealie.**

- **01/12, L2 component run `f46-c-clarify`** (relay; ledger chép từ `f41-cal-1` cắt ở `followup`, bật `clarify`, tắt F40; 0,57 USD cho 6 session `analyst_clarify`, tổng thêm khoảng 0,6 USD):
  - 17 clarification (gần như toàn K3, câu hỏi về quyền của thành viên thường so với người quản lý household), **17/17 `escalated`, 0 `answered`, 0 `lead`**. Analyst đã tìm trong `input/service.md`, spec, docs và test tích hợp của repo (danh sách `searched` 5 đến 8 file mỗi câu) rồi trả `unanswered`.
  - Decision tới người 17, bằng lượt nền `f41-cal-1` (17). Không unit nào quay lại Tester nên finding và bug key không đổi.
  - Theo tiêu chí 6: tỷ lệ `answered` 0% (ngưỡng 30%) **không đạt**; giảm decision 0% (ngưỡng 30%) **không đạt**; bug key không giảm, chi phí thêm 0,6 USD (ngưỡng 3 USD) đạt; mẫu 10 câu cho anh đọc: không có câu `answered` nào.
  - Đọc kết quả: tài liệu giao cho department trên các area này không nêu luật quyền theo vai trò; đây là khâu G0 (không có nguồn) của F47, không phải Tester hỏi sai. Câu hỏi được viết lại cho người rõ hơn decision cũ (có danh sách nơi đã tìm). Không chỉnh prompt theo Mealie. Giữ cờ `clarify` mặc định tắt; giá trị chính là gom câu hỏi cho người, cần đo trên case có docs nghiệp vụ (hệ thống đích có wiki).

## 6. Đánh giá theo phần
- **Ghi câu hỏi (kit, hợp đồng):** chạy được trong container thật. Chưa biết Tester LLM có viết câu hỏi cụ thể như prompt dặn không; cần L2.
- **Gom và giao:** đúng ở L0, L1. Gom theo resource có thể gộp câu hỏi khác nhau về cùng resource (như F23); Analyst trả lời được từng phần qua `units`.
- **Kiểm câu trả lời:** chặn code ứng dụng theo đường dẫn và đuôi file, không theo nội dung. File test nằm ngoài quy ước tên (ví dụ test trong thư mục `checks/`) sẽ bị chặn oan; file code đặt trong thư mục `spec/` của một số project Ruby sẽ lọt nếu là `kind: tests`. Chưa gặp trên case nào, ghi để theo dõi ở L2.
- **Hiệu quả thật (tỷ lệ trả lời được, câu trả lời đúng, lỗi thật thêm, chi phí):** chưa đo; là tiêu chí 6 (L2), tốn token.

## 7. Còn mở
- **Anh đã chốt 30/11 (theo đề xuất):** ngưỡng ở tiêu chí 6 giữ nguyên; frontend của repo chưa nhận làm nguồn ở bản đầu; `lead` cho Tester chạy, finding phải có expectation riêng.
- Chiều hỏi khác, để sau khi có số đo: Analyst nhờ Tester thử một điều trên service (knowledge có cấu trúc, F45 mục 7); Reviewer hỏi Tester thêm bằng chứng (hiện là `reopen_returned`); Tester chia sẻ công thức dựng dữ liệu cho Tester khác.
- Gộp với follow-up F40 vào một session khi cả hai cờ bật.
- Manager nhận escalation thay cho đường thẳng lên human queue (F22 phần còn lại).
