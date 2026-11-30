# qadept: department kiểm thử API bằng agent

qadept đọc spec OpenAPI, code và tài liệu của một service, rồi viết và chạy test API để tìm lỗi trước khi QA test end to end. Nó tập trung vào loại lỗi mà tool quét theo spec (Schemathesis và tương tự) thường bỏ sót: quyền theo vai trò và chủ sở hữu, cô lập dữ liệu giữa tổ chức, chuyển trạng thái, nhất quán giữa các operation, luật nghiệp vụ trong tài liệu.

Mỗi lỗi tìm được (finding) ra dưới dạng bug ticket có script `curl` tái hiện. **Người vẫn phải đọc lại từng finding trước khi gửi cho dev**: trên case thử Mealie, khoảng một nửa finding được chứng minh là lỗi thật (bản mới của dự án đã sửa), phần còn lại chưa rõ.

Hướng dẫn chi tiết cho người chạy: [`docs/RUNBOOK.md`](docs/RUNBOOK.md). Thuật ngữ: [`docs/GLOSSARY.md`](docs/GLOSSARY.md).

## 1. Cách hoạt động
qadept tổ chức như một phòng kiểm thử nhỏ. Mỗi role là một session LLM chạy trong một container Docker riêng; code Python điều phối và ghi mọi thứ vào một ledger (SQLite, chỉ ghi nối).

| Role | Việc | Model mặc định |
| --- | --- | --- |
| Analyst | Đọc spec, code, tài liệu của một area; ghi area map, kỳ vọng có trích dẫn nguyên văn, và giả thuyết lỗi (rule unit) | Sonnet |
| Tester | Nhận một nhóm unit, viết test, chạy qua proxy, kết luận `passed`, `defect` hoặc `inconclusive` | Haiku |
| Verifier | Code, không dùng LLM: chạy lại test của finding hai lần, kiểm câu trích có trong nguồn | |
| Reviewer | Duyệt finding theo lô: chấp nhận, loại, hoặc trả về kèm lý do | Sonnet |

Các khái niệm cần biết:
- **Area:** một nhóm 5 đến 15 operation liên quan, chia tự động theo tag và path của spec.
- **Aspect:** khía cạnh kiểm, K1 đến K8 (ví dụ K3 quyền theo vai trò, K4 cô lập dữ liệu). Mặc định chạy K3 đến K6 và luật nghiệp vụ K7; K1, K2 (hợp đồng, đầu vào sai) để cho tool quét.
- **Unit:** một việc kiểm cụ thể (area, aspect, giả thuyết). **Finding:** lỗi đã có test tái hiện.
- **Campaign:** một lượt chạy, có trần chi phí, dừng giữa chừng được và chạy tiếp được.

Hai chế độ:
- **Analyze mode:** chỉ Analyst, không gọi service. Ra analysis report để chọn area đáng kiểm.
- **Full mode:** đủ các role, gọi service qua proxy của qadept. Proxy giữ tài khoản test (agent không thấy token hay mật khẩu), chỉ cho ghi lên object do chính lượt chạy tạo, chặn thao tác toàn hệ thống và giới hạn tốc độ.

## 2. Cài đặt (một lần)
Cần Python 3.11 trở lên và Docker Desktop đang chạy. Không cần biết Docker.

```bash
./scripts/setup.sh
```

Lệnh này tạo môi trường Python ở `.venv`, cài lệnh `qadept`, và build image agent `bench-agent:3` (khoảng 1,7 GB, lần đầu 5 đến 10 phút). Chạy lại không sao.

Mỗi terminal mới:

```bash
source .venv/bin/activate
```

Đặt xác thực model, **một** trong ba bộ biến môi trường:

| Cách | Biến |
| --- | --- |
| Relay hoặc egress proxy | `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` |
| API key | `ANTHROPIC_API_KEY` |
| Subscription | `CLAUDE_CODE_OAUTH_TOKEN` (tạo bằng `claude setup-token`) |

Code và tài liệu Analyst đọc sẽ được gửi tới endpoint model. Kiểm chính sách dữ liệu của dự án trước.

## 3. Luồng chạy chuẩn trên một service
Ví dụ với `service-a` của hệ thống đích; service khác làm giống vậy với thư mục riêng trong `targets/`.

### Bước 1. Chuẩn bị nguồn đọc
- Spec: `targets/example/service-a/input/openapi.yaml` (có sẵn, bản 11/11/2026; nên thay bằng bản đang deploy).
- Repo code: clone về máy, khai trong `sources.repos` của file cấu hình.
- Tài liệu: wiki có sẵn ở `targets/example/docs/wiki/`. Confluence, Jira xuất ra thư mục rồi chuyển sang văn bản:

```bash
qadept prepare-docs <thư mục xuất> targets/example/docs/confluence
```

### Bước 2. Kiểm cấu hình (0 token)

```bash
qadept preflight --config targets/example/service-a/qadept.analyze.json
```

Preflight in từng mục `ok`, `warn`, `fail`, số area và ước chi phí, và cho biết đang chạy được ở mức nào (A: analyze; C: full mode qua proxy).

### Bước 3. Analyze mode (khoảng 0,3 USD mỗi area)

```bash
qadept run --config targets/example/service-a/qadept.analyze.json --new "Phân tích service-a"
```

Đọc `targets/example/service-a/ws/reports/c01-analysis.html` (hoặc `.md`). Mục "Xếp hạng area" gợi ý area có nhiều giả thuyết rủi ro cao. Chọn 2 đến 3 area.

### Bước 4. Full mode qua proxy
1. Chép `targets/example/accounts.example.json` ra ngoài repo (ví dụ `~/.qadept/app-stg/accounts.json`, `chmod 600`), điền tài khoản test: ít nhất hai vai trò, và hai tổ chức. Mật khẩu để dạng `{"env": "TÊN_BIẾN"}`.
2. Chép `targets/example/qadept.full.example.json` thành `targets/example/service-a/qadept.full.json`, điền `areas` (đã chọn ở bước 3), `target.upstream` (URL môi trường test), `sources.repos`. Giữ `"workspace": "ws"` để dùng lại kết quả analyze.
3. Chạy:

```bash
qadept preflight --config targets/example/service-a/qadept.full.json
qadept run --config targets/example/service-a/qadept.full.json --new "Kiểm roles, role-assignments trên stg"
```

Ba area mất khoảng 25 đến 55 phút, khoảng 2 USD.

### Bước 5. Đọc kết quả

```bash
qadept serve --config targets/example/service-a/qadept.full.json
```

Mở http://127.0.0.1:8780. Hoặc đọc thẳng `ws/reports/c02.html`, `c02.md`. Report gồm:
- Lỗi logic trước, rồi lỗi 5xx gom theo nhóm.
- Mỗi finding: bước tái hiện, response thấy được, nguồn của kỳ vọng, kết luận của Verifier và Reviewer, script `bash` tái hiện (dán được vào Jira).
- Câu hỏi chờ người: các unit không kết luận được vì tài liệu không nói hành vi đúng.

### Bước 6. Sau campaign

```bash
qadept queue --config <cfg>
qadept decide --config <cfg> Q001 "Viewer không được xóa role"
qadept cleanup --config <cfg>
qadept cleanup --config <cfg> --apply
```

- `queue` và `decide`: xem và trả lời câu hỏi chờ người. Câu trả lời thành nguồn kỳ vọng cho campaign sau. Trả lời được cả trong UI.
- `cleanup`: liệt kê object lượt chạy đã tạo trên môi trường test; thêm `--apply` để xóa.

## 4. Luồng cho dev: từ yêu cầu ra test brief
Dev không viết plan, chỉ nêu đã sửa gì. Intake (một session LLM, khoảng 0,1 USD) đọc spec, area map và diff, rồi viết test brief: phạm vi, luật cần kiểm (có nguồn), điều không kiểm, câu hỏi cho dev.

```bash
qadept intake --config <cfg full> "Sửa quyền xóa comment: chỉ người viết hoặc admin" --diff change.diff
qadept brief --config <cfg full> show B001
qadept intake --config <cfg full> --refine B001 "Manager không được xóa; admin chỉ trong group của mình"
qadept brief --config <cfg full> approve B002
qadept run --config <cfg full> --new "Kiểm MR sửa quyền comment" --brief B002
```

`--refine` nhận câu trả lời của dev và ra brief mới. Campaign chạy theo brief chỉ kiểm area trong brief và ưu tiên các luật trong đó. Duyệt brief làm được cả trong UI.

## 5. Các lệnh
| Lệnh | Việc | Tốn token |
| --- | --- | --- |
| `qadept preflight --config C` | Kiểm môi trường, cấu hình, mức chạy được | Không |
| `qadept run --config C --new "mục tiêu" [--brief B]` | Campaign mới | Có |
| `qadept run --config C` | Chạy tiếp campaign đang dở (sau Ctrl+C, hết hạn mức) | Có |
| `qadept status --config C` | Tiến độ | Không |
| `qadept report --config C [--campaign c02]` | Dựng lại report | Không |
| `qadept serve --config C [--port 8780]` | UI web, chỉ nghe `127.0.0.1` | Không |
| `qadept intake`, `qadept brief` | Test brief (mục 4) | Intake có |
| `qadept queue`, `qadept decide` | Câu hỏi chờ người | Không |
| `qadept retest --config C --label v1.2.3` | Chạy lại test của finding cũ trên bản mới; `fixed` là lỗi đã được sửa | Không |
| `qadept cleanup --config C [--apply]` | Dọn object đã tạo trên môi trường test | Không |
| `qadept prepare-docs IN OUT` | Chuyển tài liệu HTML thành văn bản | Không |

Tùy chọn trong file cấu hình:

| Khóa | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `budget.hard_usd` | | Trần chi phí campaign; chạm thì dừng |
| `budget.max_parallel` | 1 | Số session chạy cùng lúc; 2 rút thời gian khoảng một nửa |
| `traffic_review.enabled` | bật | Cuối campaign, lỗi 5xx trong traffic chưa ai báo thành unit cho Tester xem lại (0 token) |
| `scanner.enabled` | tắt | Chạy Schemathesis trước Tester. Trên case thử không tăng lỗi thật, nhiều báo nhầm |
| `target.cleanup` | tắt | Tự dọn object đã tạo khi campaign kết thúc |
| `target.guard.write_scope` | `own` | Chỉ ghi lên object do lượt chạy tạo |

## 6. Kết quả trên các case thử
Đo bằng cách chạy test của finding trên bản vá mới nhất của dự án: FAIL trên bản cũ và PASS trên bản mới thì là lỗi thật.

| Case | Phạm vi | Finding được chấp nhận | Lỗi thật | Chi phí |
| --- | --- | --- | --- | --- |
| Mealie v3.0.0, so với v3.31.0 | 3 area, hai lượt | 24 và 25 | 12 và 12 | khoảng 2,1 USD mỗi lượt |
| Mealie | 4 area khác | 16 | 12 | 2,01 USD |
| VAmPI (lỗi bảo mật công bố) | cả service | 13 đến 14 | 6 đến 7; 2 đến 3 trong 9 lỗi công bố | khoảng 0,75 USD |

Chi tiết: [`notes/REPORT-3011.md`](notes/REPORT-3011.md). Hai lượt cùng cấu hình chênh nhau khoảng 5 lỗi thật, nên kết quả một lượt chỉ là tín hiệu.

## 7. Giới hạn đã biết
- Chưa chạy trên hệ thống đích thật; analyze mode đã chạy trên Superset, full mode qua proxy đã chạy trên Mealie đóng vai môi trường không reset.
- Lỗi nằm giữa hai area chưa có ai phụ trách.
- Môi trường test phải gọi được từ trong container Docker (VPN của máy host có thể không áp vào container; preflight kiểm điểm này).
- Docker giới hạn khoảng 30 mạng trên một máy; mạng của lượt chạy cũ nên dọn (`docker network prune`).

## 8. Cấu trúc repo
| Thư mục | Nội dung |
| --- | --- |
| `src/qadept/` | Code chính: điều phối (`dispatch/`), ledger, các role (`roles/`, prompt ở `roles/prompts/`), Verifier, proxy, Scanner, report, UI, CLI |
| `src/agent_kit/` | Công cụ agent dùng trong container (`kit test`, `kit scenario`, `kit cross-account`, `kit st-scan`, ...) |
| `targets/example/` | Đầu vào cho hệ thống đích: spec, wiki, cấu hình analyze, mẫu cấu hình full mode và tài khoản |
| `docs/` | `RUNBOOK.md` (cách chạy), `GLOSSARY.md`, `arch/` (kiến trúc department), `tech/` (kiến trúc kỹ thuật), `features/` (mỗi tính năng một file: thiết kế, kiểm thử, đánh giá) |
| `notes/` | `PLAN.md` (tiến độ), `DECISIONS.md`, `HANDOFF.md`, báo cáo các lượt chạy |
| `eval/` | Case thử (Mealie, Superset, VAmPI), harness chạy và chấm, kết quả ở `eval/results/`. `eval/private/` là đáp án, agent không đọc |
| `tests/` | Test L0, không tốn token: `python3 -m pytest tests` |
| `scripts/setup.sh`, `docker/` | Cài đặt và image agent |
