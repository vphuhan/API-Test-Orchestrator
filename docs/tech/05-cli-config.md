# Tech 05. CLI và cấu hình dự án

## 1. File cấu hình `qadept.yaml` (một department)

```yaml
department: target-access            # tên, dùng làm tiền tố id
service:
  base_url: https://access.stg.example/api
  spec_url: /v3/api-docs           # hoặc spec_file
source:
  repo: ./repos/service-a       # repo của department, chỉ đọc
  docs: [./target-wiki]              # docs chung, có thể rỗng
accounts:                          # bí mật lấy từ biến môi trường, không ghi thẳng
  - {name: admin, role: admin, headers: {Authorization: "env:QA_ADMIN_AUTH"}}
  - {name: staff, role: staff, headers: {Authorization: "env:QA_STAFF_AUTH"}}
environment:
  backend: docker                  # docker (dựng sẵn) hoặc external (chỉ gọi service có sẵn)
  mode: no-reset                   # reset | no-reset
  reset_cmd: null                  # lệnh reset khi mode: reset
  multi_org: {enabled: true, test_orgs: ["org-test-2"]}
  system_ops: ["POST /iam/v1/.*/import", "^POST .*/restore"]   # thêm vào gợi ý của kit (F01)
  rate_limit_rps: auto             # auto: theo kit load-probe (F02)
auth:
  mode: relay                      # relay | subscription
  env: {key: QA_MODEL_KEY, base_url: QA_MODEL_BASE_URL}       # hoặc {token: QA_OAUTH_TOKEN}
models: {manager: claude-opus-5-5, analyst: claude-opus-5-5, tester: claude-opus-5-5, reviewer: claude-opus-5-5}
budget:
  campaign: {soft_usd: 200, hard_usd: 300}
  task: {usd: 2, minutes: 20}
  analyst_area: {usd: 5}
  max_parallel_sessions: 3
autonomy:                          # ghi đè mặc định của arch/04 mục 2 theo số dòng
  "18": D
```

- **Kiểm khi nạp:** `config.py` kiểm schema. Bí mật dạng `env:TÊN` được đọc lúc chạy và không bao giờ ghi vào ledger hay log.
- **Eval:** sinh `qadept.yaml` cho mỗi case từ `case.yaml`. Đây là phần việc của eval, không phải của `qadept`.

## 2. Lệnh

| Lệnh | Việc |
| --- | --- |
| `qadept init` | Tạo `qadept.yaml` mẫu và thư mục workspace |
| `qadept preflight` | Kiểm config, model, service, tài khoản, quyền đọc repo và docs; chạy `kit load-probe`; in việc còn thiếu |
| `qadept run --new "<mục tiêu>"` | Tạo campaign mới rồi chạy |
| `qadept run` | Chạy tiếp campaign đang dở |
| `qadept status` | Trạng thái campaign: coverage theo area và aspect, budget đã dùng, session đang chạy, human queue |
| `qadept inbox add "<yêu cầu>"` | Gửi yêu cầu cho department (ghi vào `inbox/`, `qadept run` nạp) |
| `qadept queue` | Liệt kê human queue |
| `qadept decide <id> <quyết định> [--note]` | Trả lời một mục trong human queue |
| `qadept finding <id> confirm\|reject [--note]` | Người xác nhận hoặc loại finding |
| `qadept report [--campaign]` | Dựng lại campaign report |
| `qadept bundle` | Đóng diagnostic bundle để gửi về |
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
