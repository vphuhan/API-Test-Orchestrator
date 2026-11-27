# F03. Ledger

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 3 và 4, `docs/tech/02-ledger-schema.md`

## 1. Mục tiêu
Department cần một nơi lưu bền mọi việc: work unit, task, session, finding, test. Có nó thì phòng chạy được qua nhiều session, dừng rồi chạy tiếp được, và không sửa kết luận cũ (`arch/05`). Hiện chưa có. Pipeline cũ chỉ ghi file rời trong `/work/out`.

## 2. Thiết kế
- **Package:** `src/qadept/ledger/`. Chỉ dùng thư viện chuẩn (`sqlite3`, `json`, `hashlib`), chạy được trên Python 3.11 trở lên.
- **`db.py`:** mở file SQLite ở chế độ WAL, tạo lược đồ theo `tech/02` mục 1 và 2, giữ `meta(schema_version)`.
- **`events.py`:**
  - **`Ledger.append(kind, actor, payload, ref, attempt, campaign)`:** ghi một event và cập nhật bảng trạng thái trong cùng một transaction. Trả `seq`.
  - **`Ledger.rebuild()`:** xóa bảng trạng thái rồi áp lại toàn bộ event theo `seq`.
  - **Mỗi kind có một hàm projection.** Kind không có trong danh sách thì bị từ chối (`ValueError`), để không có event nào bị ghi mà không được hiểu.
  - **W0 chỉ cài các kind cần cho W0:**
    - `campaign.created`, `campaign.ended`;
    - `area.created`;
    - `unit.created`, `unit.status`, `unit.concluded`;
    - `expectation.added`;
    - `task.created`, `task.leased`, `task.lease_expired`, `task.completed`, `task.failed`;
    - `session.started`, `session.ended`;
    - `test.added`, `test.run`;
    - `finding.drafted`, `finding.verified`, `finding.returned`.

    Kind khác được thêm khi lần làm dày cần tới.
- **Quy tắc attempt** (`tech/03` mục 6):
  - `task.leased` tăng `attempt` của task.
  - `unit.concluded` và `task.completed` mang `attempt`. Nếu `attempt` khác attempt hiện tại của task, event vẫn được ghi nhưng projection bỏ qua, và task không đổi.
  - Ghi lại event cũ là cố ý, để gỡ lỗi về sau.
- **Mã ổn định** (`ids.py`): `unit_id(department, subject_kind, subject, aspect, expectation)` và `expectation_id(source_path, quote)`. Cả hai là sha1, lấy 12 ký tự đầu; câu trích được chuẩn hóa khoảng trắng.
- **Đọc:** module khác đọc bằng SQL qua `Ledger.query(sql, args)`, trả list dict. Không có ORM.

**Đã cân nhắc:**
- **Bảng trạng thái cập nhật trực tiếp, không event:** đơn giản hơn nhưng mất lịch sử và không dựng lại được. Bỏ.
- **Event dạng JSONL thay SQLite:** dễ đọc nhưng mỗi lần đọc trạng thái phải dựng lại. Bỏ.

## 3. Tiêu chí xong
1. Lược đồ tạo được trên file mới. Mở lại file cũ không mất dữ liệu.
2. Mỗi kind của W0 cập nhật đúng bảng trạng thái (L0).
3. `rebuild()` cho bảng trạng thái giống hệt lúc ghi trực tiếp, sau một chuỗi event có đủ các kind (L0).
4. `unit.concluded` và `task.completed` của attempt cũ không đổi unit và task (L0).
5. Kind lạ bị từ chối. Payload thiếu trường bắt buộc bị từ chối, không ghi event.
6. Mã ổn định cho cùng đầu vào qua hai lần gọi; câu trích chỉ khác khoảng trắng cho cùng mã.
7. Không có tên riêng của case trong code.

## 4. Thay đổi code
- `src/qadept/__init__.py`, `src/qadept/ledger/__init__.py`: package mới.
- `src/qadept/ledger/db.py`: mở SQLite (WAL), tạo bảng `events`, `meta` và 11 bảng trạng thái, kiểm `schema_version`.
- `src/qadept/ledger/events.py`: `Ledger` (`append`, `rebuild`, `query`, `one`, `dump_state`), bảng `KINDS` (trường bắt buộc, cần attempt hay không, hàm projection) cho 19 kind của W0.
- `src/qadept/ledger/ids.py`: `unit_id`, `expectation_id`, `normalize_quote`.
- `tests/conftest.py`: thêm `src/` vào đường import.
- `tests/test_ledger.py`: 10 test. `tests/test_no_case_names.py`: test chống tên riêng của case.

## 5. Kiểm thử
- **27/11, L0** (`python3 -m pytest -q tests`, Python 3.14 trên host, 0 token, dưới 1 giây): 17/17 đạt. Trong đó có 10 test của ledger và 1 test chống tên case; 6 test cũ vẫn đạt.

  | Tiêu chí | Test | Kết quả |
  | --- | --- | --- |
  | 1. Tạo và mở lại | `test_schema_mo_lai_khong_mat_du_lieu` | đạt |
  | 2. Mỗi kind cập nhật đúng | `test_moi_kind_cap_nhat_dung_trang_thai`, chuỗi `seed` có đủ 19 kind | đạt |
  | 3. `rebuild` cho cùng kết quả | `test_rebuild_cho_cung_ket_qua` (so `dump_state` trước và sau) | đạt |
  | 4. Attempt cũ không đổi trạng thái | `test_attempt_cu_khong_doi_unit`, `test_task_completed_cua_attempt_cu_bi_bo_qua` | đạt |
  | 5. Từ chối event sai, rollback cả event | `test_tu_choi_event_khong_hop_le` (3 trường hợp), `test_vi_pham_quy_tac_thi_rollback_ca_event` | đạt |
  | 6. Mã ổn định | `test_ma_on_dinh` | đạt |
  | 7. Không tên riêng của case | `test_no_case_names.py` | đạt |

## 6. Đánh giá theo phần
- **Lược đồ:** đủ bảng theo `tech/02`. Các bảng `knowledge`, `decisions`, `objects` mới chỉ được tạo, chưa có kind nào ghi vào. Kind cho chúng sẽ thêm ở W3 và W4.
- **Event và projection:** chắc cho 19 kind của W0, có kiểm thứ tự attempt. Chưa đo hiệu năng với nhiều event. Ở quy mô một department (vài chục nghìn event) SQLite đủ, nhưng chưa có số đo.
- **Rebuild:** đúng trên chuỗi mẫu. `rebuild` chạy lại cả những event từng bị bỏ qua vì attempt cũ, và cho cùng kết quả vì projection không phụ thuộc thời gian thực.
- **Giới hạn đã biết:**
  - Chỉ có một tiến trình ghi; chưa có khóa ngăn người chạy hai `qadept run` cùng lúc trên một ledger. Thêm ở F11.
  - Test chống tên case mới biết `mealie` và `target`. Superset sẽ tự được thêm khi case chuyển sang (F16).

## 7. Còn mở
- Migration khi đổi lược đồ: W0 chỉ có phiên bản 1.
