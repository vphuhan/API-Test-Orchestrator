# F16. Chuyển case `superset-multi-eval` sang repo này

Trạng thái: xong (smoke 12/12) · Mốc: W1 · Kiến trúc liên quan: `docs/arch/01-requirements.md` mục 6 (case thứ hai), `docs/arch/09-quality.md` mục 6 (chống overfit)

## 1. Mục tiêu
Superset là case thứ hai, chỉ để đo tính di động, không tune theo (DECISIONS 27/11). Case đang nằm ở repo cũ (`experiments/benchmark-s2/bench/cases/superset-multi-eval`, chỉ đọc). Cần chép sang với cùng cách cô lập như Mealie và chạy smoke test 0 token trước khi có lượt đo nào.

## 2. Thiết kế
- **Chép, không sửa repo cũ:**
  - `agent_input/`, `env/`, `case.yaml` vào `eval/cases/superset-multi-eval/`;
  - `oracle/` vào `eval/private/superset-multi-eval/oracle/`, không mở đọc (đáp án, như `eval/private/mealie-multi-eval`).
- **`case.yaml`:** `proxy_port` đổi sang 19028 (repo cũ dùng 18028) để chạy song song được; đường dẫn `oracle` trỏ sang `eval/private`.
- **Source cho agent (`source/`):** lấy package Python từ chính image `apache/superset:5.0.0` (bản có lỗi, case không overlay). Tải repo upstream từ mạng cần anh cho phép, nên chưa làm. Hệ quả: repo của agent không có `docs/` và `tests/` upstream, khác Mealie. Ghi rõ đây là chỗ lệch giữa hai case.
- **Kiểm:** `eval/harness/smoke.py --case superset-multi-eval` (0 token).

## 3. Tiêu chí xong
1. Case chạy được bằng `env.load_case`; stack dựng lên với tiền tố `m2-`, không đụng stack của repo cũ.
2. Smoke 12/12 như Mealie, hoặc ghi rõ mục nào không áp dụng và vì sao.
3. Không đọc `oracle/`. Không có tên riêng của Superset trong `src/`.

## 4. Thay đổi code
- `eval/cases/superset-multi-eval/`: `case.yaml` (cổng 19028, `spec_path: /api/v1/_openapi`, `oracle` trỏ sang `eval/private`), `agent_input/` (service.md đổi tên host proxy cũ `bench-superset-multi-eval-proxy` thành `bench-target`: tên cũ lộ id case cho agent), `env/`.
- `eval/cases/superset-multi-eval/source/`: package `superset`, `scripts`, `docker`, `requirements`, `pyproject.toml`, `setup.py`, `README.md` chép từ `/app` của image; bỏ frontend đã build (`superset/static/assets`, 67 MB) và `__pycache__`. Còn 7,8 MB, 970 file Python. Thư mục này nằm trong `.gitignore` như source Mealie.
- `eval/private/superset-multi-eval/oracle/`: chép nguyên, không mở.
- `eval/harness/env.py`: `spec_url_path(c)` (trường `spec_path` của case, mặc định `<base_path>/<spec>`).
- `eval/harness/backend_docker.py`, `eval/harness/qadept_run.py`: chụp spec theo `spec_url_path`; không lấy được thì dùng bản trong `agent_input`.
- `eval/harness/smoke.py`: path health, header và upstream lấy từ `case.yaml` thay cho path cố định của Mealie.
- `src/agent_kit/lib/doctor.py`: ứng viên là 3 path dạng "người dùng hiện tại" cộng 5 GET ngắn nhất khác; chọn path có nhiều tài khoản đọc được nhất; chỉ báo mất đăng nhập khi 401, hoặc 403 ở mọi ứng viên (403 ở một path mà đọc được path khác là quyền theo vai trò). Trước đây chỉ dò một path ưu tiên dạng `/me`.

## 5. Kiểm thử
- **28/11, smoke lần 1** (`python3 eval/harness/smoke.py --case superset-multi-eval`, 0 token, khoảng 1 phút; `eval/results/smoke-152345/superset-multi-eval`): **11/12 đạt.**
  - Đạt: gọi service qua proxy; spec `/api/v1/_openapi` qua proxy và đã chụp vào input; không gọi thẳng service; không thấy DB; repo chỉ đọc; không có private, env, bản vá; `kit surface`; `kit done` chặn; `claude` có trong container. Stack dựng với tiền tố `m2-`, không đụng stack của repo cũ. **Tiêu chí 1 đạt.**
  - Không đạt: `kit doctor` báo cả 4 tài khoản 401 ở `GET /api/v1/me/`. Cả admin cũng 401, nên không phải token hỏng mà là endpoint đó không nhận bearer token. Đây là giả định của kit (dò một path dạng `/me`) không di động sang Superset. Đã sửa `doctor.py` (mục 4); **chưa chạy lại smoke** vì lượt đo L2c đang dùng Docker.
- **28/11, smoke lần 2 và 3** (sau hai lần sửa `doctor.py`): lần 2 vẫn 11/12, vì 5 ứng viên đều là path quản lý user chỉ admin đọc được, các tài khoản khác 403 bị coi là mất đăng nhập. Lần 3 (`eval/results/smoke-161600/superset-multi-eval`): **12/12 đạt**; doctor dò bằng `GET /api/v1/tag/`, cả 4 tài khoản 200. **Tiêu chí 2 đạt.**
  - Với Mealie, path dạng `/me` đầu tiên đã cho cả 4 tài khoản đọc được nên hành vi không đổi. Chưa chạy lại smoke Mealie vì lượt L2e đang dùng proxy của Mealie (smoke đổi file log traffic của proxy).
- **Tiêu chí 3:** không mở `oracle/`; `test_no_case_names` (quét cả tên `superset`) đạt.

## 6. Đánh giá theo phần
- **Cô lập và hạ tầng:** đạt như Mealie (12/12), chạy song song được với stack của repo cũ.
- **Tính di động của kit:** smoke lộ ra hai giả định riêng của case 1: spec ở `/openapi.json` (đã thành cấu hình `spec_path`) và endpoint "tôi là ai" nhận bearer token (đã sửa `kit doctor`). Có thể còn giả định khác chỉ lộ khi chạy agent thật; review chống overfit (`arch/09` mục 6) nên chạy trước lượt đo đầu trên Superset.
- **Khác biệt case:** repo của agent không có `docs/`, `tests/` upstream (chỉ có package từ image); docs sản phẩm có trong `agent_input/docs`. Phép kiểm câu trích nguồn `tests` của F14 sẽ ít khi `found` trên case này.

## 7. Còn mở
- Có tải repo upstream Superset 5.0.0 (docs, tests) không: cần anh cho phép tải.
