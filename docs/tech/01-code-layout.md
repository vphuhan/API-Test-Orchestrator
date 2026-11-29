# Tech 01. Cấu trúc code

## 1. Package mới `src/qadept/` (chạy trên host)

```
src/qadept/
  cli.py                  lệnh qadept (05-cli-config.md)
  config.py               đọc và kiểm file cấu hình dự án
  ledger/
    db.py                 mở SQLite (WAL), migration lược đồ
    events.py             kiểu event, ghi event, dựng lại các bảng trạng thái
    ingest.py             nạp output của session và của kit vào ledger, kiểm hợp lệ
  planning/
    areas.py              dựng area từ tag của spec và cấu trúc module
    units.py              sinh skeleton unit, mã ổn định
    basis.py              tính basis (hash spec, file code, câu trích)
  dispatch/
    dispatcher.py         vòng lặp (00-overview.md mục 2)
    queue.py              chọn task theo ưu tiên, gom work unit thành task
    lease.py              lease, attempt, nhận hoặc bỏ kết quả của attempt cũ
    budget.py             trần theo task, area, campaign; checkpoint
  roles/
    manager.py, analyst.py, tester.py, reviewer.py
                          dựng task cho role, nạp output đặc thù của role
    prompts/              prompt của từng role (markdown)
  scan/
    scanner.py            chạy kit trong tool container, nạp kết quả thành kết luận hoặc triage unit
    traffic_oracle.py     rà traffic tất định (arch/09 mục 3)
  verify/
    verifier.py           chạy lại test, kiểm tự chứa, kiểm câu trích nguyên văn
    isolation.py, minimize.py   chuyển từ src/pipeline (delta debugging)
  env/
    backend.py            interface Backend (03-contracts.md mục 5)
    docker_backend.py     Backend dựng bằng Docker (từ eval/harness/backend_docker.py và env.py)
    proxy/                proxy (từ eval/harness/proxy.py), thêm chặn system operation, rate limit, object registry
    zones.py              cấp và dọn data zone
    health.py             theo dõi sức khỏe, circuit breaker
  sessions/
    runner.py             chạy một session trong container (04-sessions-sandbox.md)
    auth.py               hai cách xác thực: relay, subscription (từ eval/harness/claude_local.py)
    scrub.py              lọc bí mật khỏi log
  report/
    reporter.py           progress report, campaign report
    coverage.py, cost.py  coverage ledger, cost ledger
    bundle.py             diagnostic bundle
  incremental/
    snapshot.py, diff.py  baseline snapshot và phân tích ảnh hưởng (arch/07)
  schemas/                JSON Schema cho task, task result, output của role
```

## 2. Code hiện có

| Hiện có | Số phận | Ghi chú |
| --- | --- | --- |
| `src/agent_kit/` | **Giữ**, vẫn chạy trong container | Là bộ công cụ cho role LLM và cho Scanner, Verifier. Thêm lệnh cho task (`kit task show`, `kit unit set`), sửa `kit done` để kiểm theo task |
| `src/agent_kit/router.md`, `playbooks/explore.md` | **Thay dần** | Mỗi role có prompt riêng ở `src/qadept/roles/prompts/`. Playbook B1 đến B8 tách thành phần của Analyst (B1 đến B4) và Tester (B5 đến B7) |
| `src/agent_kit/principles/`, `worker.md` | **Giữ** | Dùng chung cho mọi role LLM |
| `src/pipeline/pipeline.py` | **Bỏ sau W0** | Walking skeleton thay nó. Giữ tới khi W0 chạy được, để còn mốc so sánh |
| `src/pipeline/isolation.py`, `minimize.py` | **Chuyển** sang `qadept/verify/` | Giữ API, `eval/harness/isolate.py` sửa đường import |
| `src/pipeline/backend.py` | **Chuyển và mở rộng** thành `qadept/env/backend.py` | |
| `eval/harness/proxy.py`, `env.py`, `backend_docker.py`, `claude_local.py` | **Chuyển** phần dùng chung vào `qadept/env/` và `qadept/sessions/` | Phần chỉ dành cho eval (dựng case, fixture, đáp án) ở lại `eval/harness/` |
| `eval/harness/run.py`, `smoke.py`, chấm điểm | **Giữ** trong eval, gọi `qadept` | Eval là một bên dùng `qadept`, giống bên nhận |
| `docker/agent.Dockerfile` (chuyển từ `eval/harness/Dockerfile.agent` ngày 30/11) | **Sửa** thành image `qadept-agent` | Bỏ Codex. Thêm `/work/task` |

## 3. Quy tắc
- **Phụ thuộc một chiều:** `qadept` không import gì từ `eval/`. `eval/` gọi `qadept` như bên nhận gọi.
- **Không tên riêng của case** trong `src/` (CLAUDE.md, chống overfit). Thứ riêng của dự án nằm trong file cấu hình.
- **Role code không gọi model.** Chỉ `sessions/runner.py` chạy Claude Code.
- **Mỗi module có test** ở `tests/` cùng tên (`06-testing.md`).
