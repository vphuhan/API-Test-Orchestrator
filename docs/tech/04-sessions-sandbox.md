# Tech 04. Session và sandbox

## 1. Một session
- **Container:** mỗi session chạy trong một container riêng, tạo từ image `qadept-agent`. Image này là `bench-agent:3` hiện nay, bỏ Codex, thêm thư mục `/work/task`.
- **Mount:** như `03-contracts.md` mục 1.
- **Mạng:** chỉ tới proxy và endpoint model. Đây là mạng `edge` hiện có của harness. Không có Docker socket.
- **Lệnh**, theo `eval/harness/backend_docker.py` hiện có:

  ```
  timeout <phút*60> claude -p --output-format stream-json --verbose --model <model> --effort <effort>
    --permission-mode bypassPermissions --disallowedTools <danh sách> --max-budget-usd <usd>
    [--max-turns <n>] [--resume <session claude>]
  ```

  Prompt đưa vào qua stdin. Prompt gồm prompt của role, cộng một dòng trỏ tới `/work/task/task.json`.
- **Ghi lại:**
  - Toàn bộ stream ghi vào `out/agent-events.jsonl`.
  - Dòng `result` cuối cho chi phí (`total_cost_usd`), số lượt và mã của Claude Code. `runner.py` đọc chúng để điền `SessionResult`.
- **Kết thúc:** `runner.py` chạy `scrub` để lọc bí mật khỏi `out/`, rồi xóa container. Thư mục session giữ lại để gỡ lỗi.

## 2. Hai cách xác thực
| | Relay (API key) | Subscription |
| --- | --- | --- |
| Cấu hình | `auth.mode: relay`, URL và tên biến môi trường chứa key | `auth.mode: subscription`, tên biến môi trường chứa token |
| Cách lấy | Như `claude_local.docker_auth` hiện nay (`ANTHROPIC_BASE_URL`, key) | Chủ tài khoản chạy `claude setup-token`, đặt kết quả vào biến môi trường; container nhận `CLAUDE_CODE_OAUTH_TOKEN` |
| Budget theo session | `--max-budget-usd` và thời gian | Thời gian và `--max-turns`; không có USD |
| Hết hạn mức | Lỗi từ relay | Claude Code báo chạm giới hạn sử dụng. `runner.py` nhận ra từ stream, điền `limited_until` |

**Rủi ro chung của cả hai cách:**
- Bí mật nằm trong biến môi trường của container. Agent có Bash nên in được biến đó, và bất kỳ tool nào trong container cũng đọc được.
- Hiện nay `ANTHROPIC_API_KEY` cũng đang như vậy.
- Đã có: `scrub` lọc bí mật khỏi log, mạng chỉ ra proxy và model.
- Cách chặn triệt để là đưa việc gọi model qua một proxy riêng giữ bí mật, để container chỉ có token tạm. Việc này để sau W6 và cần anh duyệt, vì nó thêm một thành phần.
- F21 phải có phép thử ghi rõ mức lộ hiện tại.

## 3. Budget và thời gian
- **Mỗi session có `budget.usd` và `budget.minutes` lấy từ task:**
  - `timeout` cắt theo phút;
  - `--max-budget-usd` cắt theo tiền (với relay);
  - `--max-turns` là trần phụ (với subscription).
- **Dispatcher theo dõi trong lúc chạy:**
  - đọc dòng mới của `agent-events.jsonl` để biết session còn sống (heartbeat);
  - quá `lease_until` thì `kill()`.
- **Cộng dồn chi phí:** sau session, `cost_usd` (hoặc số phút với subscription) cộng vào cost ledger theo task, area, role và campaign (`02-ledger-schema.md`).

## 4. Resume và session mới
- **Trong cùng task:** khi `kit done --task` còn chặn, hoặc session bị cắt vì hạn mức subscription, Dispatcher giao lại cùng task với `--resume <session claude>` nếu container và session cũ còn dùng được. Không được thì tạo session mới. Session mới đọc ghi chú của attempt trước trong `task.json`.
- **Giữa các task:** không resume. Ngữ cảnh đến từ ledger qua `task.json` (`arch/05` mục 5).

## 5. Gắn request với session
- Proxy biết request đến từ container nào theo IP nguồn trong mạng `edge`.
- Khi tạo container, `runner.py` đăng ký cặp (IP, session) với proxy qua đường quản trị nội bộ (proxy hiện đã có đường quản trị `_admin` để đặt file log).
- Tool container cũng có IP riêng, nên traffic của Scanner và Verifier được tách khỏi traffic của Tester.
