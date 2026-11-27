# F06. Session runner trong container và fake tester

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/tech/04-sessions-sandbox.md`, `docs/tech/03-contracts.md` mục 1

## 1. Mục tiêu
Dispatcher (F07) đã chạy được với backend giả. W0 cần chạy session thật trong container, đúng các mount của `tech/03` mục 1, với Claude Code (relay), để Tester dùng kit gọi service qua proxy. Đồng thời cần một **fake tester** chạy trong cùng container, không gọi model, để kiểm trọn luồng ở L1 mà không tốn token.

## 2. Thiết kế
- **`qadept/sessions/runner.py`:**
  - `SandboxConfig`: image, mạng, base URL, thư mục input, repo, docs, kit, tham số và biến môi trường xác thực, bí mật cần lọc, model, effort, `mode` (`claude` hoặc `fake`), prompt của role.
  - `DockerSessionBackend(sandbox).run_session(spec)` chạy `docker run --rm --name qa-<session>` ở nền và trả handle.
  - **Mount:** `/work/task` (đọc), `/work/out` (ghi), `/work/input` (đọc), `/work/repo` (đọc), `/work/docs` (đọc, nếu có), `/kit` (đọc), `/fake` (đọc, chỉ ở mode `fake`).
  - **Lệnh của mode `claude`:** `timeout <phút> claude -p --output-format stream-json --verbose --model ... --effort ... --permission-mode bypassPermissions --disallowedTools WebFetch WebSearch --max-budget-usd <usd>`. Prompt đưa qua stdin.
  - **Lệnh của mode `fake`:** `timeout <phút> python3 /fake/fake_tester.py`.
  - Stdout ghi vào `out/agent-events.jsonl`.
  - **Handle:** `poll` theo tiến trình `docker run`; `kill` gọi `docker kill`. `result` đọc dòng `result` cuối của stream để lấy `total_cost_usd` và `num_turns`, rồi lọc bí mật khỏi `out/`.
- **`qadept/sessions/fake_tester.py`** (chạy trong container, chỉ dùng kit). Với mỗi unit của task:
  - Operation `GET` không có tham số path: `kit test add` với kỳ vọng `status < 500`. PASS thì `kit unit set passed`. FAIL thì `kit finding add` (nguồn RFC 9110 về 5xx), xác minh, rồi `kit unit set defect`.
  - Unit khác: `kit unit set blocked --reason missing_data`.
  - Cuối cùng chạy `kit done --task`, và in một dòng `{"type": "result", ...}` giống stream của Claude Code.
- **Phía eval (`eval/harness/qadept_case.py`):** dựng `SandboxConfig` cho một case. Gồm dựng stack, chuẩn bị `input/` (`service.md`, `accounts.json`, spec chụp qua proxy) và gán mạng edge. Đây là việc của eval, không nằm trong `qadept`.

## 3. Tiêu chí xong
1. L0: lệnh `docker run` dựng ra có đủ mount và biến, mount đúng quyền đọc và ghi, không có giá trị bí mật trong lệnh (chỉ tên biến).
2. L0: `result` đọc đúng chi phí và số lượt từ stream mẫu, và lọc bí mật.
3. L1: fake tester chạy trong container trên Mealie, mọi unit có kết luận, ingest nạp được (đo cùng F09, F10 ở lượt trọn luồng).
4. Không có tên riêng của case trong `src/qadept`.

## 4. Thay đổi code
- `src/qadept/sessions/runner.py`: `SandboxConfig`, `build_command`, `read_result`, `scrub`, `DockerSessionBackend`, `DockerSessionHandle`.
- `src/qadept/sessions/fake_tester.py`: fake tester chạy trong container, chỉ dùng kit.
- `eval/harness/w0_l1.py`: lượt L1 trọn luồng (phần A) và Verifier trên finding của t3 (phần B). Thiết kế ban đầu ghi tên `qadept_case.py`, nhưng phần chuẩn bị `input/` dùng lại `DockerBackend` có sẵn của harness, nên không cần file riêng.
- `tests/test_w0_parts.py`: 2 test của F06.

## 5. Kiểm thử
- **27/11, L0** (`pytest`, 0 token): 2/2 đạt.
  - `test_lenh_docker_du_mount_va_khong_lo_bi_mat`: đủ 5 mount với đúng quyền đọc và ghi; bí mật chỉ có tên biến (`-e ANTHROPIC_AUTH_TOKEN`), không có giá trị; có `--max-budget-usd` và `timeout 1200`; mode `fake` mount `/fake` và chạy `fake_tester.py`. **Tiêu chí 1 đạt.**
  - `test_doc_ket_qua_va_loc_bi_mat`: đọc đúng 1,25 USD và 17 lượt; bí mật trong stream bị thay bằng `<redacted>`. **Tiêu chí 2 đạt.**
- **27/11, L1** (`python3 eval/harness/w0_l1.py --case mealie-multi-eval`, 0 token, khoảng 30 giây gồm dựng stack; `eval/results/w0-l1-165625`), phần A:
  - Area `organizer-tags` và `organizer-categories`: 16 unit (14 K3, 2 K5).
  - 2 session chạy trong container `bench-agent:3`, mỗi session một task 8 unit.
  - Fake tester gọi kit qua proxy: 4 unit `passed` (GET không tham số), 12 unit `blocked` (`missing_data`).
  - `kit done --task` trong container ra `XONG`. Ingest nạp đủ. Campaign `done`. Proxy ghi traffic của session.
  - **Tiêu chí 3 đạt.** Tiêu chí 4: `test_no_case_names.py` đạt.

## 6. Đánh giá theo phần
- **Runner:** chạy đúng trong container với mode `fake`. **Mode `claude` chưa chạy thật** (cần token, làm ở F08 và F11). Phần dựng lệnh `claude -p` đã kiểm ở L0 và giống lệnh của harness cũ đã chạy được ở t1 đến t3.
- **Fake tester:** đủ để kiểm đường ống, không phải để tìm lỗi. Ở L1 nó không tạo finding nào, vì mọi GET không tham số của hai area đều trả 2xx. Đường finding được kiểm ở phần B của F09.
- **Lọc bí mật:** chạy sau khi session xong. Agent vẫn đọc được bí mật trong lúc chạy (rủi ro đã ghi ở `tech/04` mục 2).
- **Chưa có:** heartbeat, gắn request với session trong proxy (W3), mount docs chung (chưa có case nào có docs riêng).
