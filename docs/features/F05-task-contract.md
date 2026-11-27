# F05. Hợp đồng task: `task.json`, `task-result.json`, ingest

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/tech/03-contracts.md`, `docs/arch/05-work-and-state.md` mục 4 và 5

## 1. Mục tiêu
Tester (LLM) và Dispatcher (code) trao đổi qua file. Phải có:
- định dạng task giao cho Tester;
- cách Tester ghi kết luận cho từng work unit;
- cổng chặn khi còn unit chưa kết luận;
- bước nạp kết quả vào ledger, kiểm hợp lệ trước khi ghi.

Thiếu phần này thì không có trọn luồng (`tech/07` mục 2).

## 2. Thiết kế
**Phía container (kit, `src/agent_kit/lib/task.py`):**
- `kit task show`: in task đang làm (unit, aspect, subject, expectation, ghi chú attempt trước).
- `kit unit set <unit> <status> [--test ...] [--finding ...] [--reason <mã>] [--note ...]`:
  - Ghi hoặc thay kết luận của một unit trong `/work/out/task-result.json`.
  - Kiểm: unit thuộc task; `status` thuộc `passed`, `defect`, `inconclusive`, `blocked`.
  - `passed` cần ít nhất một test. `defect` cần ít nhất một finding và một test.
  - `inconclusive` và `blocked` cần `--reason` thuộc danh sách mã ở `tech/03` mục 3.
  - Test phải có file trong `tests/` hoặc `scenarios/`, finding phải có trong `findings.jsonl`.
- `kit done --task`: chặn khi còn unit chưa có kết luận. Giữ các kiểm finding hiện có (có test, đã xác minh, chạy lại được). Kiểm `decisions.tsv` chỉ khi file có. Không kiểm `todo.md` của playbook.

**Phía host (`src/qadept/`):**
- **`contracts.py`:** hằng số dùng chung (trạng thái, mã lý do) và `validate_task_result(result, task, out_dir)`. Hàm trả về danh sách lỗi, rỗng là hợp lệ.
- **`roles/tester.py`:** `build_task(ledger, task_id, ...)` dựng `task.json` từ ledger. Gồm unit kèm expectation (nếu có) và ghi chú của các attempt trước (kết luận `inconclusive`, `blocked` cũ). `write_task_dir(path, task)` ghi ra thư mục session.
- **`ledger/ingest.py`:** `ingest_tester(ledger, task_id, attempt, out_dir)`. Kiểm toàn bộ trước, rồi mới ghi event:
  - `test.added` cho mỗi test được unit hoặc finding nhắc tới. Payload kèm nội dung file test, để Verifier chạy lại được mà không cần thư mục session.
  - `test.run` với kết quả gần nhất.
  - `finding.drafted` cho mỗi finding.
  - `unit.concluded` cho mỗi unit có kết luận.
  - File sai thì không ghi gì, trả lỗi để Dispatcher ghi `task.failed`.
- **Đặt tên trong ledger** để không trùng giữa các task:
  - test là `<task>/<tên>`;
  - finding là `<task>.a<attempt>.<id của kit>` (kit đánh số F001 lại từ đầu mỗi session).
- **Ledger thêm cột:** `tests.spec` (nội dung test) và `findings.detail` (JSON: kỳ vọng, loại nguồn, câu trích, vị trí code, mong đợi). Lược đồ vẫn là phiên bản 1, vì chưa có ledger thật nào.

**Lệch `tech/03` và lý do:** kiểm hợp lệ bằng hàm Python thay cho JSON Schema. Lý do: không thêm thư viện `jsonschema`, và kit trong container không import được `qadept`. Mã lý do và trạng thái vì vậy khai báo ở cả kit và `qadept`, có test kiểm hai bên khớp nhau. Sửa `tech/03` cho khớp.

**Chưa có trong W0:** `proposals` (unit và knowledge đề xuất), test dạng scenario trong ingest, data zone thật trong `task.json` (chỉ để trống).

## 3. Tiêu chí xong
1. `kit unit set` từ chối unit lạ, trạng thái lạ, thiếu test, thiếu finding hoặc thiếu lý do (L0, gọi trực tiếp hàm của kit).
2. `kit done --task` chặn khi còn unit chưa kết luận và cho qua khi đủ (L0).
3. `ingest_tester` nạp đúng test, finding, kết luận vào ledger. Từ chối file sai và không ghi event nào (L0).
4. Kết quả của attempt cũ không đổi unit (dựa vào F03).
5. Nạp được output thật của lượt t3 sau khi chuyển sang định dạng task (L0, fixture rút gọn).
6. Mã lý do và trạng thái khớp giữa kit và `qadept`.
7. Không có tên riêng của case trong code.

## 4. Thay đổi code
- `src/agent_kit/lib/task.py`: `kit task show`, `kit unit set`, `check_task` cho `kit done --task`.
- `src/agent_kit/bin/kit`: đăng ký `task`, `unit`, cờ `done --task`.
- `src/agent_kit/lib/done.py`: chế độ `--task`.
- `src/qadept/contracts.py`: `STATUSES`, `REASON_CODES`, `validate_task_result`, `read_json`, `test_file`.
- `src/qadept/roles/tester.py`: `build_task` (kèm ghi chú attempt trước), `write_task_dir`.
- `src/qadept/ledger/ingest.py`: `ingest_tester`. Kiểm trước, ghi trong một transaction, từ chối attempt cũ.
- `src/qadept/ledger/events.py`: thêm `Ledger.transaction()` để gộp nhiều event vào một transaction; projection `test.added` và `finding.drafted` lưu `spec` và `detail`.
- `src/qadept/ledger/db.py`: thêm cột `tests.spec`, `findings.detail`.
- `docs/tech/02-ledger-schema.md`, `docs/tech/03-contracts.md`: cập nhật theo các thay đổi trên.
- `tests/test_contracts.py`: 7 test. `tests/fixtures/t3/`: test và finding thật của lượt t3 (không chứa token).

## 5. Kiểm thử
- **27/11, L0** (`python3 -m pytest -q tests`, 0 token, khoảng 2 giây): 29/29 đạt, trong đó 7 test của F05. Test gọi CLI `kit` thật trong subprocess, với `KIT_OUT` và `KIT_TASK` trỏ vào thư mục tạm.

  | Tiêu chí | Test | Kết quả |
  | --- | --- | --- |
  | 1. `kit unit set` từ chối sai | `test_kit_unit_set_tu_choi_sai`: 7 trường hợp (unit lạ, passed thiếu test, defect thiếu finding, thiếu lý do, lý do lạ, test không có file, finding không có) | đạt |
  | 2. `kit done --task` | `test_kit_done_task_chan_roi_cho_qua`: chặn khi chưa có kết luận nào, chặn khi còn 1 unit, ra `XONG` khi đủ | đạt |
  | 3. Ingest đúng, sai thì không ghi | `test_ingest_nap_output_that_cua_t3`, `test_ingest_file_sai_thi_khong_ghi_gi` | đạt |
  | 4. Attempt cũ | `test_ingest_attempt_cu_khong_nap` (không ghi event nào), cùng các test của F03 | đạt |
  | 5. Output thật của t3 | 3 finding (F001 đến F003), 4 test, 5 kết luận nạp đúng; unit chưa kết luận giữ `ready` | đạt |
  | 6. Hằng số khớp | `test_hang_so_khop_giua_kit_va_qadept` | đạt |
  | 7. Không tên case | `test_no_case_names.py` | đạt |

  Thêm: `test_build_task_mang_ghi_chu_attempt_truoc`. Attempt 2 nhận ghi chú "inconclusive (ambiguous_expectation)" của attempt 1.

## 6. Đánh giá theo phần
- **Kit trong container:** lệnh chạy đúng khi gọi trực tiếp trên host. Chưa chạy trong container `bench-agent`, việc đó làm ở F06.
- **Ingest:**
  - Chắc với output dạng test.
  - Test dạng scenario mới được nhận tên, chưa kiểm nội dung.
  - Finding có test chỉ được nhắc trong `findings.jsonl` (không có file) thì không có `test.added`. Verifier (F09) phải trả finding đó về.
- **Đặt tên:** tiền tố theo task và attempt tránh trùng. Cùng một lỗi tìm ở hai task sẽ thành hai finding; gộp là việc của Reviewer (F15).
- **Chưa có:** `proposals` (Tester đề xuất unit và knowledge), data zone thật trong `task.json`.
