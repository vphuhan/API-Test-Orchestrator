# F11. `qadept run` trọn luồng

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/tech/07-build-strategy.md` mục 2, `docs/tech/05-cli-config.md`

## 1. Mục tiêu
Gom các phần của W0 thành một lệnh: `qadept run` chạy hết một campaign từ cấu hình. Dừng giữa chừng rồi chạy lại thì chạy tiếp. Đây là tiêu chí xong của W0 (`tech/07` mục 2).

## 2. Thiết kế
- **Cấu hình W0** (`qadept.json`, tập con của `qadept.yaml` ở `tech/05`):
  - `department`, `workspace`, `spec`, `areas`, `aspects`;
  - `sandbox`: image, mạng, URL, thư mục input, kit, repo, docs, mode, model, effort;
  - `auth`: `mode` (`env` hoặc `none`), `vars` là tên biến môi trường cần truyền;
  - `environment.reset_cmd`;
  - `budget`: task, trần cứng, số unit mỗi task.

  Đường dẫn tương đối tính từ file cấu hình. JSON thay YAML cho W0 để không cần thư viện. YAML để W6 (F26).
- **`qadept/cli.py`:**
  - `run [--new "<mục tiêu>"]`:
    1. Khóa workspace (`run.lock` chứa pid; tiến trình khác còn sống thì từ chối).
    2. Mở ledger. Tạo campaign mới, hoặc lấy campaign đang `running`.
    3. `plan_skeleton` (chạy lại không sinh event thừa).
    4. Bật tool container.
    5. Chạy Dispatcher có Verifier.
    6. Ghi report vào `workspace/reports/<campaign>.md`.
    7. Tắt tool container. Kill session còn chạy khi bị ngắt (`Ctrl-C`, `SIGTERM`).
  - `status`: in số unit theo trạng thái và chi phí.
  - `report`: dựng lại report.
- **`qadept/env/docker_tool.py`:** `ToolContainer` chạy `sleep infinity` từ cùng image và mạng với session, mount `input` (đọc), `kit` (đọc), `out` (ghi). Có `sh(cmd)` (`docker exec`), `reset()` (chạy `reset_cmd` trên host; không có thì trả `None`), `out_dir`.
- **`SandboxConfig.extra_env`:** biến thêm cho container. Dùng cho fake tester (`QA_FAKE_DELAY`) để kiểm dừng giữa chừng.
- **Phía eval:**
  - `eval/harness/qadept_run.py` chuẩn bị `input/` (`service.md`, `accounts.json`, spec chụp qua proxy), bật ghi traffic, lấy biến relay, viết `qadept.json`, rồi gọi `qadept.cli.main`.
  - `eval/harness/reset_case.py` là `reset_cmd` của case.

## 3. Tiêu chí xong
1. L0: cấu hình thiếu trường bị báo lỗi rõ; khóa từ chối lần chạy thứ hai khi tiến trình đầu còn sống, và nhận khóa của tiến trình đã chết.
2. L1 (fake tester, qua CLI): một lệnh chạy hết campaign trên 2 area; report được ghi.
3. L1: `kill -9` tiến trình khi task thứ hai đang chạy, rồi `qadept run` lại thì chạy tiếp. Unit đã có kết luận không bị làm lại. Campaign `done`.
4. L2 (Tester thật, cùng F08): một campaign trên `organizer-tags`, chi phí dưới 5 USD.
5. Đường chạy chính không dùng `src/pipeline/pipeline.py`.

## 4. Thay đổi code
- `src/qadept/cli.py`: `run`, `status`, `report`, `load_config`, `acquire_lock`, `release_lock`, `sandbox_from`. Ngắt bằng `Ctrl-C` hoặc `SIGTERM` thì kill session đang chạy. Lệnh trả 3 khi campaign `paused`.
- `src/qadept/__main__.py`: `python3 -m qadept`.
- `src/qadept/env/docker_tool.py`: `ToolContainer`.
- `src/qadept/sessions/runner.py`: `extra_env`, `kill_session`, `api_error` (nhận ra lỗi API model từ stream).
- `src/qadept/sessions/fake_tester.py`: `QA_FAKE_DELAY`.
- `src/qadept/env/backend.py`: `SessionResult.error`.
- `src/qadept/ledger/events.py`: kind `campaign.paused`, `campaign.resumed`.
- `src/qadept/dispatch/dispatcher.py`:
  - Chạy tiếp sau khi dừng: kill container của session mồ côi và ghi `session.ended` cho nó.
  - **Lỗi API model** (lộ ra ở L2): trả task về `ready`, trả unit về `ready`, ghi `campaign.paused`, dừng vòng lặp. Không coi là lỗi của Tester.
- `eval/harness/qadept_run.py`: chuẩn bị `input/`, traffic, relay, `qadept.json`, gọi CLI.
- `eval/harness/reset_case.py`: `reset_cmd` của case.
- `eval/harness/w0_resume_l1.py`: L1 dừng rồi chạy tiếp.
- `tests/test_cli.py`: 4 test. `tests/test_dispatcher.py`: thêm `test_loi_api_thi_tam_dung_khong_dot_luot_thu`. `tests/test_w0_parts.py`: thêm `test_nhan_ra_loi_api_tu_stream`.

## 5. Kiểm thử
- **27/11, L0** (`pytest`, 0 token): 48/48 đạt.
  - Cấu hình thiếu trường báo rõ; đường dẫn tương đối tính đúng.
  - Khóa từ chối khi tiến trình giữ khóa còn sống, nhận khóa của tiến trình đã chết.
  - Auth chỉ truyền tên biến.
  - Lỗi API thì campaign `paused`, unit về `ready`, chạy tiếp sau `campaign.resumed` thì xong.
  - **Tiêu chí 1 đạt.**
- **27/11, L1 dừng rồi chạy tiếp** (`python3 eval/harness/w0_resume_l1.py --case mealie-multi-eval`, 0 token, `eval/results/w0-l1-cli-170101`):
  - 2 area, 16 unit, 2 task. Fake tester chậm 2 giây mỗi unit.
  - `kill -9` tiến trình `qadept run` khi t0001 đã `done` và t0002 đang `in_progress`.
  - Chạy lại không có `--new`: t0002 được giao lại với attempt 2 (session s0003); t0001 không bị làm lại; không unit nào có hai kết luận; campaign `done` (12 `blocked`, 4 `passed`).
  - **Tiêu chí 2 và 3 đạt.**
- **27/11, L2:**
  - Ba lần đầu chặn vì relay (429, rồi không còn model) và vì token subscription thiếu. Cả ba lần campaign đều `paused` đúng cách, không mất lượt thử và không tốn tiền.
  - Lần cuối (`eval/results/w0-l2c`, Haiku qua subscription) chạy tiếp campaign đang `paused` bằng `qadept run` không có `--new`. Campaign `done`: 8/8 unit có kết luận, 6 finding, 0,05 USD (ước tính).
  - **Tiêu chí 4 đạt** (chi tiết ở F08 mục 5).
- **Tiêu chí 5:** đường chạy chính (`qadept run`) không import `src/pipeline/pipeline.py`. Đạt.

## 6. Đánh giá theo phần
- **CLI và khóa:** đủ cho W0. Cấu hình là JSON; YAML và preflight đầy đủ để W6 (F26).
- **Chạy tiếp:** chắc ở L1. Session mồ côi bị kill bằng tên container khi chạy lại.
- **Lỗi API model:**
  - Tạm dừng chứ không đốt lượt thử.
  - Lượt bị cắt vẫn tính một attempt (dùng `task.lease_expired`). Nếu relay lỗi ba lần qua ba lần chạy lại thì task hết lượt. Cần phân biệt "lượt không chạy được" với "lượt đã chạy" ở W4 (F22) hoặc F27.
  - Chưa tự chờ rồi thử lại: người phải chạy lại `qadept run`.
- **W0 đạt đủ 4 tiêu chí ở `tech/07` mục 2.** Lỗ hổng còn lại nằm ở Verifier (F09 mục 7) và ở prompt Tester (F08 mục 6), chuyển sang W1.
