# F14. Verifier kiểm lý do FAIL, câu trích và vị trí code

Trạng thái: xong · Mốc: W1 · Kiến trúc liên quan: `docs/arch/09-quality.md` mục 1 (tầng 1 và 2)

## 1. Mục tiêu
Lượt L2 của W0 (`eval/results/w0-l2c`, Tester Haiku trên `organizer-tags`) cho 6/6 finding `verified`, nhưng hai finding (F002, F003) được xác minh vì sai lý do:
- Finding nói "basic member PUT và DELETE tag được, trả 200". Test gắn với finding lại gọi `PUT` và `DELETE` trên một UUID bịa, kỳ vọng 403. Chạy lại nó FAIL với 500 và 400 (id không tồn tại), không phải 200.
- Verifier chỉ xem kết quả FAIL hay PASS nên đánh `verified`.

Đọc log của session (`ws/sessions/s0002/out/agent-events.jsonl`, dòng 128 đến 193) thấy gốc của lỗi nằm ở task gate, không ở prompt:
- Tester đã viết đúng scenario tự dựng object (`scenarios/t0001-k3-put-limited.json`: alice tạo tag, limited sửa, kỳ vọng 403). Scenario FAIL với 200, đúng lỗi.
- `kit done` (`lib/done.py`, `check_findings`) chỉ chấp nhận test tái hiện nằm ở `tests/<tên>.json`. Finding gắn `scenario:<tên>` bị báo "chưa có test tái hiện chạy lại được (--test <tên kit test>)".
- Để qua cổng, Tester thay test của finding bằng test một request với id bịa (`t0001-k3-put-limited-repro`), ghi chú rằng bằng chứng thật là scenario. F004 (tạo trùng) không viết được bằng một request nên bị kẹt tới hết lượt.
- `check_replayable` cũng không bỏ tiền tố `scenario:` nên bỏ qua kiểm tự chứa của finding gắn scenario.

Nghĩa là cổng đang ép Tester làm test yếu hơn, và Verifier không có cách nhận ra test đo sai điều finding nói.

## 2. Thiết kế

### 2.1. Task gate nhận scenario (`src/agent_kit/lib/done.py`)
- Tham chiếu test của finding có thể là `<tên>`, `test:<tên>` hoặc `scenario:<tên>`. Hàm `_test_file(ref)` trả (loại, đường dẫn) nếu file có ở `tests/` hoặc `scenarios/`.
- `check_findings` và `check_replayable` dùng chung hàm đó. Thông báo lỗi nói rõ chấp nhận cả `kit scenario`.

### 2.2. Verifier: các phép kiểm sau khi chạy lại (`src/qadept/verify/checks.py`)
Mỗi finding `draft` qua bốn phép kiểm. Kết quả ghi vào payload của `finding.verified` hoặc `finding.returned` (trường `checks`), để Reviewer và báo cáo đọc được.

| Phép kiểm | Cách làm | Không đạt thì |
| --- | --- | --- |
| `rerun` | Như F09: hai lần sau reset, cả hai FAIL | `returned` |
| `status` | Lấy failure signature của lần chạy lại: status của bước FAIL đầu tiên (scenario) hoặc của response (test), chỉ khi assertion bị FAIL là assertion về status (sửa 28/11, mục 5). So với các status mà finding nêu trong `observed`. `observed` không nêu status nào thì là `unchecked` | Status chạy lại không nằm trong các status đã nêu: `returned`, lý do "FAIL vì lý do khác" |
| `quote` | Câu trích (`detail.quote`) phải có nguyên văn (`found`) hoặc gần nguyên văn (`near`, mục 5 lần L2b) trong nguồn theo `expect_from`: `docs` tìm trong input (service.md), docs chung và file tài liệu của repo; `tests` tìm trong repo; `spec` tìm trong spec. So sau khi chuẩn hóa: chữ thường, gộp khoảng trắng, bỏ ký tự đánh dấu Markdown, thống nhất dấu nháy. Câu có `...` thì từng đoạn dài từ 12 ký tự phải có trong cùng một file. `rfc` và `common-sense` là `unchecked` | Không thấy: `returned`, lý do "câu trích không có trong nguồn" |
| `code` | `detail.code` dạng `đường_dẫn:dòng` phải trỏ tới file có trong repo và dòng nằm trong file | Không có: ghi `missing` nhưng không trả về (vị trí code chỉ để định hướng; `code-is-not-the-oracle`) |

Thứ tự: `quote` và `code` không cần service nên chạy trước; câu trích sai thì trả về luôn, không tốn hai lần chạy lại.

**Vì sao so với `observed` mà không so với lần chạy cuối của Tester:** ở W0, lần chạy cuối của test `-repro` cũng là 500, nên so với nó vẫn khớp. Điều cần kiểm là test có tái hiện đúng điều finding khẳng định không. `observed` là chữ tự do, nên phép kiểm chỉ dùng các số dạng `1xx` đến `5xx` trong đó; khi không có số nào thì không kết luận.

**Lựa chọn đã cân nhắc:** thêm trường có cấu trúc `observed_status` vào hợp đồng finding. Chính xác hơn, nhưng đổi hợp đồng (`tech/03`) và prompt. Để sau khi có số đo xem cách đọc `observed` hụt bao nhiêu.

**Nguồn cho phép kiểm `quote`:** Verifier chạy trên host, đọc thẳng `input_dir`, `docs_dir` và `repo_dir` của cấu hình sandbox. Chỉ đọc file văn bản dưới 2 MB; repo được lập chỉ mục một lần cho mỗi Verifier.

### 2.3. Không lệch kiến trúc
Đúng tầng 2 ở `arch/09` mục 1 (tự chứa, câu trích, vị trí code). Phần "câu trích ở đúng revision" chưa làm vì chưa có baseline snapshot (W5).

## 3. Tiêu chí xong
1. L0: `kit done` chấp nhận finding gắn scenario có file, và vẫn báo finding gắn test không có file.
2. L0: Verifier trả về finding có status chạy lại khác status đã nêu; giữ `verified` khi khớp; `unchecked` khi `observed` không có status.
3. L0: câu trích có trong nguồn (kể cả khác khoảng trắng, Markdown, có `...`) thì `found`; câu bịa thì `returned`; `rfc` và `common-sense` thì `unchecked`.
4. L1 trên output thật của `w0-l2c/s0002` (`eval/harness/reverify_session.py`, 0 token): F002 và F003 bị trả về vì FAIL với lý do khác; F001, F005, F006 giữ `verified`.
5. Không có tên riêng của case trong code (kiểm bằng grep).
6. 50 test L0 cũ vẫn đạt.

## 4. Thay đổi code
- `src/agent_kit/lib/done.py`: `_test_file(ref)` nhận `<tên>`, `test:<tên>`, `scenario:<tên>`; `check_findings` và `check_replayable` dùng chung, nên finding gắn scenario qua được cổng và vẫn được kiểm tự chứa.
- `src/agent_kit/bin/kit`: trợ giúp của `--test` nói rõ nhận cả `kit scenario`.
- `src/agent_kit/lib/findings.py`: ví dụ `--code` đổi sang đường dẫn chung (trước đó mang tên package của case).
- `src/qadept/verify/checks.py` (mới): `failure_status`, `observed_statuses`, `check_status`, `QuoteIndex`, `code_ref`.
- `src/qadept/verify/verifier.py`: thêm tham số `sources`, `repo_dir`; thứ tự kiểm `quote`, `code`, `rerun`, `status`; `test.run` ghi thêm `status`; event `finding.verified` và `finding.returned` có trường `checks`; cột `note` của finding là tóm tắt từng phép kiểm.
- `src/qadept/cli.py`: `qadept run` dựng `QuoteIndex` từ `input_dir`, `docs_dir`, `repo_dir` và spec.
- `eval/harness/reverify_session.py`: dùng `QuoteIndex`; thêm `--ledger-suffix` để không ghi đè ledger của lần kiểm trước.
- `tests/test_f14_checks.py` (mới): 10 test (6 ban đầu, 4 thêm sau các lượt L2 ngày 28/11).
- `eval/harness/reverify_session.py`: chép unit không phải skeleton (của Analyst) từ ledger gốc, để chạy lại được session của lượt có Analyst.

## 5. Kiểm thử
- **28/11, L0** (`pytest`, 0 token): 56/56 đạt (50 cũ, 6 mới).
  - `test_kit_done_nhan_scenario_lam_test_tai_hien`: finding gắn `scenario:<tên>` và `<tên>` của scenario qua cổng; finding gắn tên không có file vẫn bị chặn. **Tiêu chí 1 đạt.**
  - `test_failure_status_va_observed`, `test_verifier_tra_ve_khi_fail_vi_ly_do_khac`: status khớp thì `verified`, khác thì `returned` với "FAIL vì lý do khác", `observed` không có status thì `unchecked` và vẫn `verified`. Số trong tên test hay UUID không bị đọc nhầm thành status. **Tiêu chí 2 đạt.**
  - `test_quote_index`, `test_verifier_tra_ve_cau_trich_bia_khong_chay_lai`: câu trích khác khoảng trắng, Markdown, dấu nháy, có `...` vẫn `found`; câu bịa `returned` và không tốn lần chạy lại nào; `rfc`, `common-sense` là `unchecked`. **Tiêu chí 3 đạt.**
  - `test_code_ref`: dòng ngoài file, file không có, đường dẫn ra ngoài repo đều `missing`.
- **28/11, L1** (`python3 eval/harness/reverify_session.py --case mealie-multi-eval --run-id w0-l2c --session s0002 --ledger-suffix=-f14`, 0 token, khoảng 10 giây chạy lại). Ledger ở `eval/results/w0-l2c/mealie-multi-eval/ws-reverify-s0002-f14/`.

  | Finding | Test chạy lại | Kết quả | Ghi chú |
  | --- | --- | --- | --- |
  | F001 | `t0001-k3-post-limited-repro` | verified | quote found (service.md), status 201 khớp |
  | F002 | `t0001-k3-put-limited-repro` | **returned** | finding nêu 200, chạy lại 500, 500 |
  | F003 | `t0001-k3-delete-limited-repro` | **returned** | finding nêu 200, chạy lại 400, 400 |
  | F004 | `t0001-k5-duplicate` (scenario) | verified | quote common-sense, status 500 khớp |
  | F005 | `t0001-k5-put-deleted-repro` | verified | quote rfc, status 500 khớp |
  | F006 | `t0001-k3-get-slug-missing-limited` | verified | quote rfc, status 500 khớp |

  **Tiêu chí 4 đạt:** đúng hai finding sai lý do bị trả về, bốn finding còn lại giữ nguyên. Mọi `code` đều `ok`.
- **28/11, L2a** (`python3 eval/harness/qadept_run.py --case mealie-multi-eval --run-id w1-l2a --areas organizer-tags --model claude-haiku-5-5 --new ...`, relay, cùng area và model với `w0-l2c`). Kết quả ở `eval/results/w1-l2a/mealie-multi-eval/`.
  - Chi phí 0,03 USD, 1 session, 19 turn, khoảng 2,5 phút (W0: 2 session, session đầu thoát lỗi).
  - 8/8 unit có kết luận (4 passed, 4 defect). 6 finding, **6/6 `verified`, mọi phép kiểm `ok`** (`quote` found với 3 finding nguồn docs, unchecked với 3 finding nguồn rfc hoặc common-sense).
  - Cả 6 finding gắn scenario. Finding về quyền (sửa, xóa tag) là scenario tự dựng: alice tạo tag, limited sửa hoặc xóa, alice dọn. Không còn test một request trên id bịa.
  - Điểm yếu mới thấy: hai scenario của finding lỗi 5xx gom nhiều đường lỗi vào một scenario (9 bước), nên test không tối thiểu. Đây là việc của minimal chain (delta debugging), chưa nối.
- **28/11, L2b quan sát** (`eval/results/w1-l2b`, task `t0003`): một finding bị trả về vì câu trích "each user belongs to one household of the group", trong khi service.md viết "... of that group". Tester chép lệch đúng một từ; finding không được chạy lại. Phép kiểm nguyên văn quá chặt với lỗi chép nhỏ.
  - **Đổi thiết kế:** thêm kết quả `near`. Khi không có nguyên văn, tìm cửa sổ cùng độ dài quanh các điểm neo (3 từ đầu, giữa, cuối của câu trích), so bằng `difflib` trên từ (chỉ chữ và số). Tỷ lệ từ 0,85 thì `near`: không trả về, ghi `ratio` và `excerpt` (đoạn trong nguồn) để Reviewer đọc nguồn thật; trần độ tin của finding `near` là `medium` (F15).
  - L0: `test_quote_gan_giong_la_near` (lệch một từ thì `near` với `excerpt` đúng; câu khác hẳn vẫn `not_found`; trần `medium`). 71/71 đạt.
  - Đo trên repo thật: câu lệch một từ ra `near` (0,889) trong 2,7 giây; câu đúng ra `found` ngay; câu bịa ra `not_found` trong 0,7 giây.
- **28/11, L2c quan sát** (`eval/results/w1-l2c`): 2 trên 8 finding bị trả về vì lỗi định dạng, không phải vì finding sai:
  - Test của `t0002.a1.F003` là scenario (có `steps`) nhưng nằm trong `tests/` nên ledger ghi `kind = test`; Verifier gọi `kit test run` và ra `ERROR` cả hai lần. **Sửa:** Verifier suy loại theo nội dung spec (có `steps` là scenario).
  - Câu trích của `t0004.a1.F003` chứa cả đường dẫn và tên hàm (`tests tests/.../test_recipe_comments.py test_delete_comment: '...'`). **Sửa:** `strip_location` bỏ tiền tố đường dẫn và nhãn trước khi so.
  - L0: `test_bo_tien_to_vi_tri_va_scenario_trong_tests`; 74/74 đạt. Prompt Tester đã thêm câu về định dạng `--quote` (chỉ văn bản nguồn, không kèm tên file, dòng hay tên test) sau khi các lượt so sánh hôm nay chạy xong; chưa có lượt L2 nào dùng prompt mới.
- **28/11, L2d quan sát** (`eval/results/w1-l2d`, Tester Sonnet): finding đầu bị trả về vì câu trích mở đầu bằng tên hàm test (`test_cookbook_validate_query_filter_string: (...)`), không có đường dẫn nên `strip_location` chưa bắt. **Sửa:** bỏ thêm nhãn định danh đứng đầu (có `_` hoặc `.`, theo sau là `:`), và thử cả câu gốc lẫn câu đã bỏ tiền tố. L0 `test_bo_nhan_ham_dau_cau_trich`; câu thật ra `found`. 76/76 đạt.
  - Tổng hợp tới giờ: 4 finding bị trả về oan vì định dạng câu trích (chép lệch một từ, tiền tố đường dẫn, tiền tố tên hàm) hoặc vì loại test ghi sai, trên khoảng 50 finding của các lượt hôm nay. Phép kiểm vẫn đáng giữ (bắt được trường hợp status không khớp thật ở L2c), nhưng prompt Tester cần nói rõ định dạng `--quote`.
- **28/11, lỗi của chính phép kiểm status** (thấy ở L2c và L2d): finding "PUT label-settings vào list của household khác trả 404 nhưng dữ liệu vẫn bị ghi" bị trả về hai lần với "FAIL vì lý do khác: nêu 404, chạy lại 200". Bước FAIL là bước đọc lại (status 200 đúng, assertion về body sai), nên so 200 với 404 là sai. Đây là lỗi cô lập dữ liệu nghiêm trọng mà Verifier đã chặn oan. **Sửa:** `failure_status` chỉ trả status khi assertion bị FAIL là assertion về status; FAIL ở body thì `None`, phép kiểm thành `unchecked`. L0 `test_fail_o_body_thi_khong_so_status`; 77/77 đạt. Sửa thiết kế mục 2.2: failure signature là status của bước FAIL **vì assertion về status**.
- **Tiêu chí 5 đạt:** `tests/test_no_case_names.py` đạt; đã bỏ tên package của case khỏi trợ giúp `--code` của kit.
- **Tiêu chí 6 đạt:** 50 test cũ đạt.

## 6. Đánh giá theo phần
- **Task gate nhận scenario:** sửa đúng gốc của lỗi W0. L2a với Tester thật (Haiku) xác nhận: mọi finding gắn scenario, không còn test `-repro` với id bịa. Một lượt, một area, chưa đủ để nói chắc với area khác.
- **Kiểm status:** bắt được đúng hai trường hợp đã biết. Giới hạn:
  - dựa vào số trong chữ tự do của `observed`. Finding không nêu status (ví dụ chỉ "đổi tên được") thì không kiểm được;
  - `observed` nêu cả status kỳ vọng ("500 thay vì 409") thì một lần chạy lại FAIL với 409 vẫn bị coi là khớp. Hiếm vì FAIL nghĩa là status khác kỳ vọng.
- **Kiểm câu trích:** chạy đúng trên L0 và trên một câu thật (F001). Chưa có câu trích bịa thật để đo; nguồn `rfc` chưa kiểm được vì không có văn bản RFC trong sandbox. Có thể thêm bản RFC 9110 vào nguồn sau.
- **Kiểm vị trí code:** 6/6 `ok` trên dữ liệu thật. Chỉ ghi nhận, không trả về.

## 7. Còn mở
- Trường `observed_status` có cấu trúc trong hợp đồng finding.
- Đưa finding bị trả về lại cho Tester (W1, cùng Reviewer).
