# Tech 00. Tổng quan kỹ thuật

Bộ `docs/tech/` mô tả cách hiện thực kiến trúc ở `docs/arch/`. Term theo `docs/GLOSSARY.md`. Tên package đề xuất là `qadept` (QA department), CLI cùng tên. Tên đổi được trước khi build W0.

| File | Nội dung |
| --- | --- |
| `00-overview.md` | Mô hình tiến trình, thành phần chạy ở đâu, luồng một campaign ở mức code |
| `01-code-layout.md` | Package, module, phần giữ và thay của code hiện có |
| `02-ledger-schema.md` | Bảng SQLite, event, dựng lại trạng thái |
| `03-contracts.md` | File task và task result, đầu ra của từng role, interface `Backend` |
| `04-sessions-sandbox.md` | Chạy session trong container, hai cách xác thực, budget |
| `05-cli-config.md` | Lệnh CLI, file cấu hình dự án, preflight |
| `06-testing.md` | Các tầng kiểm thử |
| `07-build-strategy.md` | Walking skeleton và các lần làm dày |

## 1. Nơi chạy

```mermaid
flowchart LR
  subgraph Host["Máy chạy (host)"]
    CLI[qadept CLI]
    D["qadept run: một tiến trình mỗi campaign<br/>Dispatcher + các role code"]
    L[(ledger.db)]
    W[(workspace: sessions/, scans/, reports/)]
  end
  subgraph Docker
    PX[Proxy container]
    T["Tool container<br/>kit, Schemathesis"]
    S1["Session container<br/>Claude Code + kit"]
    S2["Session container ..."]
    SVC[(Service đang test)]
  end
  M[(Model API: relay hoặc subscription)]
  CLI --> D
  D <--> L
  D <--> W
  D -->|docker run/exec| T & S1 & S2
  T & S1 & S2 --> PX --> SVC
  S1 & S2 --> M
```

- **Một tiến trình `qadept run` cho mỗi campaign** chạy trên host. Nó chứa Dispatcher và các role code: Scanner, Verifier, EnvOps, Reporter. Tiến trình này là nơi duy nhất ghi ledger (single writer).
- **Role LLM** (Manager, Analyst, Tester, Reviewer): mỗi session là một container riêng, chạy Claude Code headless. Session đọc task từ file, ghi kết quả ra thư mục của nó. Dispatcher nạp kết quả khi session kết thúc.
- **Tool container:** một container sống suốt campaign, có kit và Schemathesis. Scanner và Verifier chạy lệnh kit ở đây (giống `DockerBackend.sh` hiện nay). Nhờ vậy host không cần cài Schemathesis.
- **Proxy:** container riêng, là đường duy nhất tới service. Proxy ghi traffic, chặn system operation, giới hạn tốc độ và ghi object registry. Mỗi request được gắn với session theo IP container: Dispatcher đăng ký IP của container khi tạo nó.
- **Service** do bên nhận cung cấp. Trong eval, harness dựng service bằng Docker Compose như hiện nay.

## 2. Vòng lặp của Dispatcher
Dispatcher là một vòng lặp đồng bộ đơn giản, chạy vài luồng cho session song song. Không dùng hàng đợi ngoài hay server.

```
khởi động: nạp config, preflight, mở ledger, dựng lại trạng thái từ event
lặp cho tới khi campaign kết thúc:
  1. thu kết quả: session nào xong thì nạp output (ingest), kiểm hợp lệ, ghi event
  2. lease hết hạn: trả task về ready, tăng attempt
  3. sức khỏe service (EnvOps): circuit breaker mở thì không giao task cần service
  4. việc code tới hạn: lịch Scanner, lô Verifier, rà traffic, checkpoint budget
  5. còn chỗ song song và còn budget: chọn task ưu tiên cao nhất, tạo session
  6. kiểm điều kiện kết thúc campaign
  7. ngủ vài giây
```

- **Dừng và chạy lại:** máy tắt hoặc người tạm dừng thì `qadept run` lần sau dựng lại trạng thái từ ledger. Session còn sống của lần trước bị coi là mất lease (`03-contracts.md` mục 4).
- **Role LLM được gọi như việc:** Dispatcher không gọi model trực tiếp. Mọi lần dùng LLM đều là một task có role, budget và lease, kể cả Manager. Nhờ vậy chi phí và lỗi đi chung một đường.

## 3. Luồng một campaign ở mức code
1. `qadept run --new "<mục tiêu>"`: tạo campaign trong ledger, chụp baseline snapshot.
2. Preflight: config, model, service, tài khoản, `kit load-probe` (F02) để đặt số worker của Scanner và giới hạn tốc độ của proxy.
3. Code dựng area và skeleton unit từ spec và repo.
4. Task Manager đầu tiên tạo kế hoạch: thứ tự area và chia budget.
5. Vòng lặp mục 2: task Analyst cho từng area, task Tester cho các work unit đã ready, Scanner theo lịch, Verifier theo lô, task Reviewer theo lô.
6. Checkpoint budget: task Manager. Reporter dựng progress report.
7. Kết thúc: Reporter dựng campaign report và diagnostic bundle. Regression suite được cập nhật.

## 4. Lựa chọn và lý do
| Lựa chọn | Lý do | Đã cân nhắc |
| --- | --- | --- |
| Python 3.11, thư viện chuẩn là chính (`sqlite3`, `subprocess`, `threading`) | Kit, pipeline và harness hiện có đều là Python. Bên nhận dễ cài | Thêm framework hàng đợi (Celery, Redis): quá nặng cho một máy |
| SQLite một file cho mỗi department | Mang đi được, không cần server, sao lưu bằng chép file | Postgres: cần server; JSONL: khó truy vấn trạng thái |
| Mỗi session một container | Cô lập, ngân sách theo session, chết không kéo theo cái khác | Subagent trong Claude Code: không đo được budget riêng, không tiếp tục được (`arch/03` nguyên tắc 4) |
| Giao tiếp với session bằng file | Đơn giản, giữ định dạng kit, đọc lại được khi gỡ lỗi | Gọi API trực tiếp từ session về Dispatcher: phải mở thêm đường mạng ra khỏi sandbox |
