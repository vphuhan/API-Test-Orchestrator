# Tech 03. Hợp đồng giữa các thành phần

Session và Dispatcher trao đổi qua file. Ingest kiểm hợp lệ bằng hàm Python ở `src/qadept/contracts.py` (không dùng JSON Schema để không thêm thư viện; kit trong container khai báo lại hằng số, có test kiểm hai bên khớp; F05). Ingest kiểm trước khi ghi ledger. File sai schema thì task `failed` với lý do rõ, không nạp một phần.

## 1. Thư mục của một session

| Đường dẫn trong container | Quyền | Nội dung |
| --- | --- | --- |
| `/work/repo` | đọc | Repo của department |
| `/work/docs` | đọc | Docs chung (ví dụ wiki), có thể rỗng |
| `/work/input` | đọc | `service.md`, `accounts.json` (chỉ tài khoản của data zone), `openapi.json`, `system-ops.txt` |
| `/work/task` | đọc | `task.json` và các file kèm theo (area map, knowledge, ghi chú attempt trước) |
| `/work/out` | ghi | Output: `task-result.json`, `findings.jsonl`, `tests/`, `scenarios/`, `decisions.tsv`, file riêng của role |
| `/kit` | đọc | `src/agent_kit` |

Trên host là `workspace/sessions/<session-id>/{task,out}`.

## 2. `task.json`

```json
{
  "task_id": "t-0042", "attempt": 1, "role": "tester", "campaign": "c-01",
  "budget": {"usd": 2.0, "minutes": 20},
  "area": {"id": "organizers", "map": "/work/task/area-map.md"},
  "units": [
    {"id": "3f9a1c0d2b7e", "subject": "POST /api/organizers/tags", "aspect": "K3",
     "expectation": {"id": "a1b2c3d4e5f6", "quote": "...", "source": "docs/x.md:11", "kind": "docs"},
     "notes": "ghi chú của attempt trước, nếu có"}
  ],
  "knowledge": [{"id": "k-7", "kind": "setup", "text": "..."}],
  "data_zone": {"prefix": "qa-t42-", "accounts": ["alice", "limited"]},
  "outputs": ["task-result.json", "findings.jsonl", "tests/"]
}
```

Analyst, Reviewer và Manager dùng cùng khung. Trường `units` được thay bằng phần riêng của role (mục 4).

## 3. `task-result.json` (Tester)

```json
{
  "task_id": "t-0042", "attempt": 1,
  "units": [
    {"id": "3f9a1c0d2b7e", "status": "defect", "tests": ["limited_cannot_create_tag"], "findings": ["F001"],
     "reason_code": null, "note": "..."},
    {"id": "77de01aa9c3b", "status": "blocked", "tests": [], "findings": [],
     "reason_code": "needs_system_operation", "note": "..."}
  ],
  "proposals": {
    "units": [{"subject": "PUT /api/organizers/tags/{id}", "aspect": "K5", "why": "..."}],
    "knowledge": [{"kind": "setup", "text": "...", "evidence": "req:123"}]
  }
}
```

- `status` thuộc tập `passed`, `defect`, `inconclusive`, `blocked`.
- `reason_code` bắt buộc với `inconclusive` và `blocked`. Danh sách mã: `env_error`, `ambiguous_expectation`, `missing_data`, `missing_permission`, `needs_system_operation`, `other_service`, `out_of_budget`.
- Tester ghi file này bằng lệnh kit (`kit unit set <id> <status> --test ... --reason ...`), không viết tay.
- `kit done --task` chặn khi còn unit chưa có kết luận.
- Lệnh `kit finding`, `kit test` giữ nguyên. Ingest đọc `findings.jsonl` và `tests/` như hiện nay.

## 4. Output của các role khác

| Role | File trong `/work/out` | Nội dung |
| --- | --- | --- |
| Analyst | `area-map.md` | Area map cho người và cho Tester đọc |
| | `expectations.jsonl` | Mỗi dòng: `quote`, `source` (`path:dòng`), `kind` |
| | `units.jsonl` | Rule unit đề xuất: `subject`, `aspect`, `expectation` (chỉ số dòng trong `expectations.jsonl`), `risk`, `hypothesis` |
| | `basis.json` | File code liên quan cho từng operation (để tính basis) |
| | `risk.json`, `system-ops.json` | Mức rủi ro đề xuất; system operation đề xuất |
| Reviewer | `review.json` | Như hiện nay (`id`, `verdict`, `reason`), thêm `classification`, `confidence`, `merge_with` |
| Manager | `plan.json` | Thứ tự area, chia budget, việc dừng có lý do, câu hỏi cho người |

Ingest coi output của role LLM là đề xuất. Code kiểm trước khi ghi ledger, ví dụ câu trích phải có nguyên văn trong file nguồn (arch/09 tầng 2).

## 5. Interface `Backend`
Mở rộng từ `src/pipeline/backend.py`. Bên nhận cài interface này, hoặc dùng `DockerBackend` có sẵn.

```python
class Backend(Protocol):
    def preflight(self) -> PreflightReport: ...
    def capabilities(self) -> Capabilities: ...      # reset, multi_org, system_ops
    def health(self) -> Health: ...                  # ok, latency_ms, detail
    def reset(self, warm: bool = True) -> bool | None: ...   # None: không hỗ trợ
    def provision_zone(self, name: str) -> Zone: ... # prefix, accounts, org
    def cleanup(self, zone: Zone) -> CleanupReport: ...
    def tool(self, cmd: str, timeout: int = 600) -> tuple[int, str]: ...   # chạy kit trong tool container
    def run_session(self, spec: SessionSpec) -> SessionHandle: ...         # 04-sessions-sandbox.md
```

`SessionHandle` có `poll()`, `kill()`, `result() -> SessionResult` (`exit_code`, `cost_usd`, `turns`, `limited_until`, `events_path`). Như vậy Dispatcher chạy được nhiều session song song mà không bị chặn.

## 6. Attempt và lease
- **Mỗi lần giao task tăng `attempt`.** `task.json` mang `attempt`. Ingest chỉ nhận `task-result.json` có `attempt` bằng attempt hiện tại của task.
- **Kết quả của attempt cũ** được giữ trong event (`task.completed` với `stale_attempt: true`), không cập nhật unit.
- **Lease hết hạn:** Dispatcher `kill()` container và ghi `task.lease_expired`. Object mà session đó đã tạo vẫn nằm trong object registry để dọn sau.
