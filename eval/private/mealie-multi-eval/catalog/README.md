# Bug catalog mealie-multi-eval (F47, grader session 01/12/2026)

Thư mục kín: phía phát triển agent không đọc. Mỗi file là một mảng JSON card theo `eval/bench/schema/bug-card.schema.json`.

| File | Nội dung | Sinh bằng |
| --- | --- | --- |
| `planted-cards.json` | 32 lỗi cài sẵn; `detect` = id rule trong `oracle-ticket-rules/oracle.py`; `evidence` từ chấm mù (`blind/<run>/grades.json`), `status` lấy từ ledger của lượt | `tools/planted_cards.py` |
| `pool-cards.json` | 68 card bug pool F41, đã điền `defect_class`, `doc_basis`, `trigger_needs`, `expected`, `symptom` | `tools/fill_pool_cards.py` |
| `upstream-candidates.json` | Ứng viên lỗi upstream chưa ai tìm ra (6 area bench), kèm `repro.spec` | `tools/upstream_candidates.py` |
| `upstream-check.json` | Kết quả kiểm `repro`: 2 lần trên v3.0.0 (phải FAIL), 2 lần trên v3.31.0 (phải PASS) | `tools/upstream_repro_check.py run` |
| `upstream-cards.json` | Chỉ card qua kiểm, bỏ card trùng (operation, aspect) với pool và card loại tay | `tools/upstream_repro_check.py write` |
| `upstream-skipped.json` | Nhóm commit sửa lỗi bị loại trước khi viết repro, kèm lý do | `tools/upstream_candidates.py` |

Thứ tự dựng lại: `planted_cards.py` (cũng ghi `miss/<run>/triggered.json`), `fill_pool_cards.py` (chạy trên
`pool-cards.json` do `miss_attrib.py cards-from-pool` sinh), `upstream_candidates.py`, `upstream_repro_check.py up`,
`run --times 2`, `write`, `down`.

## Quy ước

- **`doc_basis`** chỉ xét tài liệu department nhận: `input/service.md`, `input/openapi.json`, docs trong repo của case
  (`source/docs/docs`, v3.0.0). Không xét bản vá, không xét BRD/ticket của case `mealie-us` (nhãn ở `eval-v1-labels.md` dùng
  BRD nên mức tài liệu ở đó không dùng lại). `standard` trỏ vào mã trong `src/agent_kit/standards/invariants.md` khi docs
  không nói gì nhưng một invariant chung áp dụng.
- **Defect class ngoài `taxonomy.json`** (không sửa được taxonomy từ session chấm): `permission_overdeny` (K3, vai trò đủ
  quyền bị từ chối; không có class cho chiều ngược của `role_check_missing`). Đề xuất thêm vào taxonomy.
- **`same_as`** (trường thêm ở pool): card pool cùng gốc với một lỗi cài sẵn (9 card). Khi gộp catalog để tính mẫu số,
  đếm gốc một lần.
- **`upstream`** (trường thêm ở card upstream): commit và tiêu đề bản sửa; **`manual_reject`**: ứng viên qua kiểm cơ học
  nhưng hành vi mới không phải bản sửa có chủ đích cho điều kiện của repro.
- Ứng viên upstream trùng gốc với lỗi cài sẵn hoặc trùng (operation, hành vi sai) với card pool bị loại ngay từ đầu
  (`upstream-skipped.json`), không chỉ loại theo (operation, aspect).
- Chấm mù 26 lượt chưa có `grades.json`: `tools/judge_planted.py` (prompt và cách bỏ phiếu của `blind_grade.py`, relay,
  Sonnet, 2 lần), lọc trước theo họ resource của operation lỗi cài sẵn; 3,54 USD. Chỉ ghi vào `blind/<run>/grades.json`.
