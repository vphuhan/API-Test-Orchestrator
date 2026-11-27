# F07. Dispatcher tuần tự

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/arch/06-workflow.md` mục 3 đến 5, `docs/tech/00-overview.md` mục 2, `docs/tech/03-contracts.md` mục 5 và 6

## 1. Mục tiêu
W0 cần một vòng lặp chạy hết một campaign:
- gom work unit thành task;
- giao task cho session;
- thu kết quả và nạp vào ledger;
- xử lý session chết, hết lease hoặc nộp file sai;
- dừng đúng khi hết việc hoặc hết budget;
- chạy tiếp được sau khi bị dừng.

W0 chỉ cần mỗi lúc một session. Chạy song song để W3.

## 2. Thiết kế
**`env/backend.py`:** interface `Backend` tối thiểu cho W0.
- `run_session(spec) -> handle`.
- Handle có `poll() -> bool` (đã xong chưa), `kill()`, `result() -> SessionResult` (`exit_code`, `cost_usd`, `turns`, `limited_until`).
- `SessionSpec` gồm `session_id`, `role`, `task_dir`, `out_dir`, `budget`.
- Các phương thức khác của `tech/03` mục 5 thêm khi cần.

**`dispatch/queue.py`:**
- `make_tasks(ledger, campaign, task_units)` gom unit `ready` chưa nằm trong task đang mở thành task mới. Mỗi task tối đa `task_units` unit, cùng area, theo thứ tự `priority` rồi `subject`.
- `next_task(ledger, campaign, max_attempts)` chọn task `ready` hoặc `failed` còn lượt thử.

**`dispatch/dispatcher.py`:** `Dispatcher(ledger, backend, config, clock)` có `step()` và `run()`. Mỗi `step` làm theo thứ tự:
1. **Thu session đang chạy:**
   - Session xong thì ingest (F05).
   - Hợp lệ: ghi `session.ended`, rồi `task.completed`. Unit chưa có kết luận về lại `ready`.
   - Không hợp lệ: ghi `task.failed` kèm lỗi.
   - Kết quả của attempt cũ thì chỉ ghi `session.ended`.
2. **Hết lease:** `kill()`, ghi `task.lease_expired`.
3. **Hết lượt thử** (mặc định 3 attempt): mọi unit chưa kết luận của task thành `inconclusive` với mã `session_error`.
4. **Budget:**
   - Chi phí đã dùng là tổng `cost_usd` của session trong campaign.
   - Nếu chi phí đã dùng cộng budget của task tiếp theo vượt trần cứng thì không giao nữa. Campaign kết thúc với trạng thái `budget` khi không còn session chạy.
5. **Giao việc:** chưa có session chạy thì `make_tasks`, `next_task`, rồi lease:
   - `task.leased` (attempt mới, `lease_until` bằng bây giờ cộng số phút của task cộng phút dự phòng);
   - `unit.status in_progress`;
   - ghi `task.json` vào `workspace/sessions/<session>/task`;
   - `session.started`;
   - `run_session`.
6. **Kết thúc:** không còn unit `ready`, không task mở, không session chạy thì ghi `campaign.ended` (trạng thái `done`).

**Chạy tiếp sau khi dừng:**
- Khi khởi động, task `in_progress` không có handle trong bộ nhớ là của tiến trình trước. Dispatcher ghi `task.lease_expired` ngay (không chờ hết giờ), và attempt sau sẽ giao lại. Unit đã có kết luận không bị làm lại.
- `clock` truyền vào được để test không phải chờ thật.

**Thêm mã lý do `session_error`** vào `contracts.py` và kit (Dispatcher dùng khi hết lượt thử).

**Chưa có trong W0:** song song, ưu tiên theo rủi ro, chia lại task quá trần, tạm dừng khi hết hạn mức subscription (`limited_until`; F27), heartbeat trong lúc session chạy.

## 3. Tiêu chí xong (L0 với `FakeBackend`)
1. Đường thuận: mọi unit có kết luận, campaign `done`, số session đúng.
2. Session treo: hết lease thì `kill`, giao lại với attempt 2, kết quả đúng.
3. Output sai: `task.failed`, thử lại. Hết lượt thì unit thành `inconclusive` (`session_error`).
4. Kết luận một phần: unit còn lại về `ready` và được giao ở task mới.
5. Trần cứng: dừng giao việc, campaign `budget`, unit chưa làm giữ `ready`.
6. Chạy tiếp: Dispatcher mới trên cùng ledger chạy tiếp, không làm lại unit đã có kết luận.
7. Không tên riêng của case trong code.

## 4. Thay đổi code
- `src/qadept/env/backend.py`: `SessionSpec`, `SessionResult`, `SessionHandle`, `Backend` (chỉ `run_session`).
- `src/qadept/dispatch/queue.py`: `make_tasks`, `next_task`.
- `src/qadept/dispatch/dispatcher.py`: `DispatchConfig`, `Dispatcher` (`step`, `run`, `spent_usd`).
- `src/qadept/ledger/events.py`: `task.failed` có `exhausted: true` thì task chuyển `exhausted`. Trạng thái này đi qua event, nên `rebuild` giữ được.
- `src/qadept/contracts.py`, `src/agent_kit/lib/task.py`: thêm mã lý do `session_error`.
- `tests/test_dispatcher.py`: 7 test, có `FakeBackend` và `Clock` giả.

## 5. Kiểm thử
- **27/11, L0** (`python3 -m pytest -q tests`, 0 token, khoảng 2,5 giây): 36/36 đạt, trong đó 7 test của F07.

  | Tiêu chí | Test | Kết quả |
  | --- | --- | --- |
  | 1. Đường thuận | `test_duong_thuan`: 7 unit, task 4 unit, 2 session, campaign `done`, chi phí cộng đúng | đạt |
  | 2. Session treo | `test_session_treo_thi_giao_lai`: quá lease thì `kill`, attempt 2 xong | đạt |
  | 3. Output sai, hết lượt | `test_output_sai_het_luot_thi_inconclusive`: 3 session, unit `inconclusive (session_error)`, task `exhausted` | đạt |
  | 4. Kết luận một phần | `test_ket_luan_mot_phan_thi_giao_task_moi`: 6 unit còn lại vào task mới | đạt |
  | 5. Trần cứng | `test_tran_cung`: dừng sau 2 session (3,0 USD), campaign `budget`, 3 unit giữ `ready` | đạt |
  | 6. Chạy tiếp | `test_chay_tiep_sau_khi_dung`: Dispatcher mới thấy task đang dở, giao lại với attempt 2, chỉ làm 3 unit còn lại | đạt |
  | 7. Không tên case | `test_no_case_names.py` | đạt |

  Thêm: `test_rebuild_sau_campaign`. `rebuild` sau một campaign có đủ kết luận một phần, output sai và đường thuận cho cùng trạng thái.

## 6. Đánh giá theo phần
- **Vòng lặp:** chắc với một session. Mọi thay đổi trạng thái đi qua event, kể cả `exhausted`.
- **Lease:** dựa vào đồng hồ và `poll`, chưa có heartbeat. Session chạy lâu mà vẫn sống sẽ bị kill khi hết `minutes + 5`, đúng như thiết kế budget theo thời gian.
- **Budget:** tính theo `cost_usd` của session đã xong. Session đang chạy chưa được tính, nên có thể vượt trần cứng tối đa bằng budget của một task. Chấp nhận được với một session; khi chạy song song (W3) phải tính cả phần đã giữ chỗ.
- **Giới hạn đã biết:**
  - `_maybe_end` đếm unit `ready` trên toàn ledger, chưa lọc theo campaign. Đúng khi mỗi department có một campaign mở; cần sửa khi có nhiều campaign.
  - Chưa xử lý `limited_until` (hết hạn mức subscription).
  - Chưa có khóa ngăn hai `qadept run` cùng ghi một ledger (F11).
- **Chưa kiểm với session thật:** F06 (session runner trong container), F11 (trọn luồng).
