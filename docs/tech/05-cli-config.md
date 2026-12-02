# Tech 05. CLI và cấu hình dự án

## 1. File cấu hình `qadept.yaml` hoặc `qadept.json` (một department)

Cập nhật 01/12 (F26): một schema cho cả YAML và JSON, theo code từ W0 tới F48. `qadept init` tạo file mẫu có chú thích.

```yaml
department: service-a           # tên, dùng làm tiền tố id
mode: full                         # analyze (chỉ Analyst, không gọi service) hoặc full
workspace: ws
spec: input/openapi.yaml
areas: [<area>, <area>]            # chọn từ analysis report; bỏ trống là mọi area
area_sizing: true                  # tách, gộp area 5 đến 15 operation (F12, F29)
aspects: [K3, K4, K5, K6]
analyst: true
review: true
sources:                           # chỉ đọc, mount vào /work/repo/<tên>, /work/docs/<tên>
  repos: {service-a: ../repo}
  docs: {wiki: ../docs/wiki}
sandbox: {image: bench-agent:3, input_dir: input, kit_dir: <đường dẫn agent_kit>, spec_name: openapi.yaml,
          model: claude-haiku-5-5, effort: high}
role_models: {analyst: claude-sonnet-5-5, reviewer: claude-sonnet-5-5}
auth: {mode: env, vars: [ANTHROPIC_BASE_URL, ANTHROPIC_AUTH_TOKEN]}   # chỉ tên biến, không giá trị
target:                            # full mode trên môi trường thật qua proxy (F31)
  upstream: https://<gateway>
  accounts_file: ~/.qadept/<dept>/accounts.json   # ngoài repo; bí mật dạng {"env": "TÊN"}
  env: [TÊN_BIẾN_MẬT_KHẨU]
  guard: {write_scope: own, rate_per_sec: 3, max_concurrency: 2, session_rate_per_sec: 0}
health: {url: http://127.0.0.1:<cổng>/, interval_seconds: 15, max_open_minutes: 30}   # F20
budget: {task: {usd: 1, minutes: 20}, hard_usd: 15, soft_usd: 10, task_units: 8, max_parallel: 2,
         analyst: {usd: 2, minutes: 15}, review: {usd: 1, minutes: 10}}
autonomy: {question: C, budget: C, escalation: C, system_op: D}   # F23
# cờ thử nghiệm, mặc định tắt: analyst_followup (F40), standards (F43), clarify (F46), cross_area (F29), manager (F22)
```

- **Kiểm khi nạp:** `load_config` kiểm khóa bắt buộc (`department`, `workspace`, `spec`, `sandbox` và các khóa con theo mode), đường dẫn tính theo thư mục của file, `sources` hợp lệ, `target` hợp lệ. `preflight` kiểm phần còn lại.
- **Lệch so với bản thiết kế sớm:** bỏ `service`, `source`, `accounts` trong config và `models`; tài khoản nằm trong file riêng của proxy, model theo role ở `role_models`.
- **Eval:** `eval/harness/qadept_run.py` sinh `qadept.json` cho mỗi lượt từ `case.yaml`.
- **Unit theo quan hệ (F52):** `relation_units: {enabled: true, max_per_area: 4}`. Mặc định tắt. Harness nhận
  `--relation-units --relation-max-per-area 4`. Phạm vi aspect lấy từ `aspects`, ví dụ `--aspects K4,K6`.

## 2. Lệnh

| Lệnh | Việc |
| --- | --- |
| `qadept init` | Tạo `qadept.yaml` mẫu và thư mục workspace |
| `qadept preflight` | Kiểm config, model, service, tài khoản, quyền đọc repo và docs; chạy `kit load-probe`; in việc còn thiếu |
| `qadept run --new "<mục tiêu>"` | Tạo campaign mới rồi chạy |
| `qadept run` | Chạy tiếp campaign đang dở |
| `qadept status` | Trạng thái campaign: coverage theo area và aspect, budget đã dùng, session đang chạy, human queue |
| `qadept inbox "<yêu cầu>"` | Gửi yêu cầu cho department (event `inbox.added`); `qadept run --from-inbox` nạp |
| `qadept queue` | Liệt kê human queue |
| `qadept decide <id> <quyết định> [--note]` | Trả lời một mục trong human queue |
| `qadept finding <id> confirm\|reject [--note]` | Người xác nhận hoặc loại finding |
| `qadept report [--campaign]` | Dựng lại campaign report |
| `qadept bundle` | Đóng diagnostic bundle đã lọc bí mật (F28) |
| `qadept progress`, `qadept coverage` | Progress report, coverage và cost ledger (F24) |
| `qadept snapshot`, `qadept diff [--apply]` | Baseline snapshot, phân tích thay đổi, stale (F25) |
| `qadept serve` | UI cho cả pipeline (F48) |
| `qadept pause`, `qadept stop` | Tạm dừng giao việc mới; dừng hẳn sau khi các session xong |
| `qadept ledger rebuild` | Dựng lại bảng trạng thái từ event |

Mọi lệnh có `--json` để máy đọc được. Giao diện web sau này dùng cùng dữ liệu đó.

## 3. Preflight
Preflight kiểm theo thứ tự. Mục nào không đạt thì in cách sửa, và không cho `run`.
1. Config đúng schema. Đọc được mọi biến môi trường được tham chiếu.
2. Đọc được repo và docs. Ghi được workspace.
3. Docker và image `qadept-agent` có sẵn.
4. Gọi model được bằng một lời gọi rất nhỏ (với relay; dùng lại `relay_probe.py`).
5. Service trả lời. Spec tải được. Mỗi tài khoản đăng nhập được.
6. Phiên bản service khớp revision của repo nếu bên nhận cung cấp cách kiểm (vá c ở `arch/ARCHITECTURE.md` mục 6).
7. `kit load-probe` chạy, ra số worker và giới hạn tốc độ.
8. Mode `no-reset`: tạo và dọn được một data zone thử.
