# Tech 02. Lược đồ ledger

Một file `ledger.db` (SQLite, chế độ WAL) cho mỗi department. Bảng `events` là nguồn sự thật. Các bảng còn lại là trạng thái dựng từ event, xóa đi dựng lại được bằng `qadept ledger rebuild`. Chỉ tiến trình `qadept run` ghi. CLI khác chỉ đọc, hoặc ghi vào `inbox/` để `qadept run` nạp.

## 1. Event

```sql
CREATE TABLE events (
  seq        INTEGER PRIMARY KEY,        -- thứ tự toàn cục
  ts         TEXT NOT NULL,              -- UTC ISO 8601
  campaign   TEXT,                       -- có thể null với event cấp department
  kind       TEXT NOT NULL,              -- xem bảng dưới
  actor      TEXT NOT NULL,              -- role hoặc 'human:<tên>' hoặc 'system'
  ref        TEXT,                       -- id đối tượng chính (unit, task, finding...)
  attempt    INTEGER,                    -- với event từ một task: attempt đã sinh ra nó
  payload    TEXT NOT NULL               -- JSON
);
```

| Nhóm | Kind |
| --- | --- |
| Campaign | `campaign.created`, `campaign.planned`, `campaign.checkpoint`, `campaign.paused`, `campaign.resumed`, `campaign.ended` |
| Area và unit | `area.created`, `area.updated`, `unit.created`, `unit.status`, `unit.concluded`, `unit.stale`, `unit.dropped` |
| Expectation, knowledge | `expectation.added`, `expectation.revised`, `knowledge.added`, `knowledge.status` |
| Task và session | `task.created`, `task.leased`, `task.lease_expired`, `task.completed`, `task.failed`, `session.started`, `session.ended` |
| Finding | `finding.drafted`, `finding.verified`, `finding.returned`, `finding.reviewed`, `finding.merged`, `finding.human`, `finding.retest` |
| Test | `test.added`, `test.run`, `test.regression` |
| Người và quyết định | `inbox.received`, `decision.raised`, `decision.applied_default`, `decision.resolved` |
| Môi trường | `env.health`, `env.breaker`, `env.reset`, `zone.provisioned`, `zone.cleaned`, `object.created`, `object.deleted` |
| Bản mới | `snapshot.taken`, `change.detected` |

**Quy tắc:**
- Event không bao giờ bị sửa hay xóa.
- Muốn đính chính thì ghi một event mới, payload trỏ tới `seq` cũ.

## 2. Bảng trạng thái (dựng từ event)

| Bảng | Khóa | Cột chính |
| --- | --- | --- |
| `campaigns` | `id` | `goal`, `status`, `budget` (JSON: soft, hard, đã dùng), `autonomy_rev`, `snapshot_id`, `started`, `ended` |
| `areas` | `id` | `name`, `operations` (JSON), `map_path`, `risk`, `budget_share` |
| `units` | `id` (hash ổn định) | `area`, `subject_kind`, `subject`, `aspect`, `expectation`, `origin` (skeleton, rule, triage), `risk`, `priority`, `status`, `basis` (JSON), `conclusion` (JSON: status, evidence, reason_code, note), `last_seq` |
| `expectations` | `id` | `quote`, `source_path`, `source_line`, `source_hash`, `kind` (docs, rfc, tests, sibling, spec, common-sense, human), `status`, `revision` |
| `tasks` | `id` | `campaign`, `role`, `units` (JSON), `budget` (JSON), `status`, `attempt`, `lease_until`, `session`, `parent` (task bị chia nhỏ) |
| `sessions` | `id` | `task`, `role`, `model`, `auth_mode`, `container`, `workdir`, `started`, `ended`, `exit_code`, `cost_usd`, `turns`, `limited_until` |
| `tests` | `name` (`<task>/<tên>`) | `units` (JSON), `kind` (test, scenario), `spec_path`, `spec` (nội dung test, JSON), `regression`, `last_result`, `last_run` |
| `findings` | `id` (`<task>.a<attempt>.<id kit>`) | `units`, `tests`, `expectation`, `title`, `observed`, `status` (draft, verified, returned, accepted, rejected, merged), `classification`, `confidence`, `minimal_chain`, `human_status`, `retest`, `note`, `detail` (JSON: câu trích, loại nguồn, vị trí code, mong đợi) |
| `knowledge` | `id` | `kind` (setup, trait, suppress, quirk), `scope` (JSON), `text`, `source`, `basis`, `status` |
| `decisions` | `id` | `kind` (số dòng ở `arch/04` mục 2), `level`, `question`, `default`, `status` (open, defaulted, resolved), `resolution`, `actor` |
| `objects` | `id` | `kind`, `url`, `session`, `zone`, `created_seq`, `deleted` |

## 3. Mã ổn định
- **Unit:** `sha1(department | subject_kind | subject | aspect | expectation)`, lấy 12 ký tự đầu. Subject của operation viết dạng `METHOD /path` theo spec.
- **Expectation:** `sha1(source_path | câu trích đã chuẩn hóa khoảng trắng)`, lấy 12 ký tự đầu.
  - Câu trích không đổi thì mã giữ nguyên, kể cả khi dòng của nó dịch chuyển.
  - Câu trích đổi thì mã mới, và expectation cũ chuyển `revised`.
- **Area:** tên do code đặt từ tag hoặc module, thêm hậu tố khi trùng.

## 4. Đọc và ghi
- **Ghi:**
  - `ledger.events.append(kind, actor, ref, payload, attempt)` ghi event và cập nhật bảng trạng thái trong cùng một transaction.
  - Trạng thái luôn khớp event, kể cả khi tiến trình chết giữa chừng.
- **Đọc:** module khác đọc bảng trạng thái bằng SQL. Report và CLI chỉ đọc.
- **Dựng lại:** `rebuild` xóa bảng trạng thái rồi áp lại toàn bộ event theo `seq`. Có test kiểm rằng dựng lại cho cùng kết quả với ghi trực tiếp (`06-testing.md`).
- **Migration:** bảng `meta(schema_version)`. Đổi lược đồ thì tăng số phiên bản, kèm hàm nâng cấp. Bảng trạng thái luôn dựng lại được, nên migration chủ yếu áp lên payload của event.
