# vikunja-eval: catalog lỗi upstream (grader session, 01/12/2026)

Thư mục kín của grader (đường dẫn dưới đây tính từ `eval/private/vikunja-eval/`). Session phát triển agent không đọc thư mục này (quy ước chấm mù, F47 mục 2.3).

## Nguồn lỗi
- Bản lỗi: image `vikunja/api:0.22.1`, source `eval/cases/vikunja-eval/source/`.
- Bản vá: image `vikunja/vikunja:0.24.6`, source `eval/cases/vikunja-eval/source-upstream/` (CHANGELOG từ 0.23.0 tới 0.24.6).
- Cách tìm: lọc mục Bug Fixes của CHANGELOG (bỏ frontend, CI, deps), đọc diff `pkg/models`, `pkg/user`, `pkg/routes`, rồi thăm dò
  từng ứng viên trên hai stack grader. Chỉ giữ bản sửa lỗi REST quan sát được qua spec; bỏ thay đổi tính năng và drift
  (project view, bucket theo view, cú pháp filter mới).
- `doc_basis` chỉ xét tài liệu của bản lỗi: spec `agent_input/openapi.json`, `agent_input/service.md`, `source/docs`.

## Tệp
| Tệp | Nội dung |
| --- | --- |
| `catalog/upstream-candidates.json` | 21 ứng viên có repro (UP-01 đến UP-21) và 16 ứng viên bị loại (SK-xx, có `skip_reason`) |
| `catalog/upstream-check.json` | Kết quả kiểm từng repro: 2 lần trên bản lỗi, 2 lần trên bản vá, status từng bước |
| `catalog/upstream-cards.json` | 21 card qua kiểm (FAIL 2/2 trên 0.22.1, PASS 2/2 trên 0.24.6) |
| `tools/build_candidates.py` | Dựng `upstream-candidates.json` (card, repro, ứng viên bị loại) |
| `tools/upstream_repro_check.py` | Dựng stack grader, chạy repro, ghi kết quả và `upstream-cards.json` |
| `tools/compose.grader-up.yml` | Compose của case cho stack bản vá, thêm tmpfs cho thư mục files |

## Cách kiểm (0 token)
```bash
python3 eval/private/vikunja-eval/tools/build_candidates.py
python3 eval/private/vikunja-eval/tools/upstream_repro_check.py up
python3 eval/private/vikunja-eval/tools/upstream_repro_check.py run --times 2
python3 eval/private/vikunja-eval/tools/upstream_repro_check.py write
python3 eval/private/vikunja-eval/tools/upstream_repro_check.py down
```
- Stack `grader-vikunja-ctl` (bản lỗi, cổng 19051) và `grader-vikunja-up` (bản vá, cổng 19052), tách khỏi `m2-vikunja-eval`.
- Bản vá nạp fixture qua API của chính nó (`env/init.sh`), sau đó `env/freeze.sh` chép DB làm template. Id của dữ liệu mẫu
  trùng giữa hai bản (Home 5, Home / Garden 8, link share đầu tiên do repro tạo có id 2).
- `init.sh` ghi đè `env/.fixture-out.json` của case; công cụ giữ nội dung cũ và trả lại sau khi dựng.
- Kiểm ngày 01/12/2026: 21/21 ứng viên đạt (FAIL 2/2 trên bản lỗi, PASS 2/2 trên bản vá).

## Kết quả
| Area | Card | Card không thuộc gốc chung |
| --- | --- | --- |
| task | 4 | 3 |
| labels | 3 | 2 |
| project | 3 | 2 |
| sharing | 3 | 0 |
| team | 2 | 0 |
| auth | 2 | 1 |
| filter | 1 | 0 |
| webhooks | 1 | 0 |
| subscriptions | 1 | 0 |
| user | 1 | 1 |
| Tổng | 21 | 9 |

- Defect class: unhandled_error 13, object_ownership 3, permission_overdeny 2, business_rule 1, property_authz 1,
  contract_mismatch 1. Aspect: K2 13, K4 4, K3 2, K7 1, K1 1.
- `doc_basis.level`: standard 12, implicit 6, explicit 3.

**Gốc chung.** 12 card (trường `root: create-accepts-client-id`) cùng một bản sửa ở 0.24.3: tạo object khi body có `id`
của object đã có thì bản lỗi trả 500. Mỗi card là một operation riêng, kích hoạt độc lập, nên vẫn tính là lỗi riêng
trong miss analysis; khi báo tỷ lệ theo gốc lỗi thì gộp 12 card này thành một.

## Area chọn cho lượt đánh giá
Chọn 6 area nhiều card qua kiểm nhất: `task`, `labels`, `project`, `sharing`, `team`, `auth`, chứa 17/21 card
(9 card thuộc gốc chung). `team` và `auth` bằng nhau (2 card); `auth` có 2 gốc khác nhau. Không chọn migration,
testing, service. Nếu cần giảm còn 5 area thì bỏ `team` (cả 2 card thuộc gốc chung): còn 15 card.

## Evidence (02/12/2026)
- `catalog/upstream-evidence.json`: finding đã khớp card, áp bằng `tools/apply_upstream_evidence.py` (ghi cả cards và
  candidates). Nguồn: gốc lỗi trong chấm mù `blind/precision-0112` (81 finding real_bug của hai lượt) và rà 28 finding bị
  loại hoặc trả lại của cùng hai lượt (không finding nào khớp card).
- 4/21 card có evidence: UP-01, UP-06, UP-14 (cả hai lượt), UP-21 (`vikunja-2-k2scan`). 17 card còn lại `evidence: []`.
- Kiểm đọc được: `tools/miss_sandbox.py` chép ledger, traffic, diff replay vào `miss-sandbox/` và chạy `miss_attrib.py`
  với `MISS_DATA_ROOT` ở đó (không ghi vào `eval/results`). Trong phạm vi 15 card mỗi lượt; bắt được 3 (`vikunja-1`) và 4
  (`vikunja-2-k2scan`), trước đây 0.

## Lỗi cài sẵn (02/12/2026)
Từ 02/12 bản chạy agent là image `m2-vikunja-planted:0.22.1` có 25 lỗi cài sẵn; xem `planted/README.md`, card ở
`catalog/planted-cards.json`, oracle ở `oracle/oracle.py`. `miss_attrib.load_cards` đọc mọi `*-cards.json`: khi chấm lượt
cũ (image gốc) dùng `tools/miss_sandbox.py` (mặc định chỉ card upstream).

## Lưu ý cho người chấm
- **Link share trong repro.** Kit chưa cho đặt header lấy từ response, nên repro UP-17, UP-18, UP-19 dùng JWT link share ký
  sẵn bằng khóa JWT cố định của case, claim giống token `POST /shares/{hash}/auth` trả về cho share id 2 (repro tạo share đó
  ở bước đầu). Cả hai bản đọc quyền link share từ claim, không tra lại hash. Department muốn kích hoạt nhóm này phải tự lấy
  token link share; giới hạn header động của kit có thể làm hỏng khâu G6 (kích hoạt) cho nhóm này.
- **Thư mục files ở bản vá.** Image 0.24.6 chạy uid 1000 và không ghi được `/app/vikunja/files` nếu compose không có volume:
  export và tải tệp đính kèm trả 500 ở bản vá. Stack grader dùng `tools/compose.grader-up.yml` (tmpfs). Differential replay
  bằng `env/compose.yml` của case sẽ thấy 500 ở bản vá cho các operation dùng file (UP-14, UP-15 và mọi traffic upload),
  nên cần cùng chỉnh sửa trước khi replay.
- **Hành vi bản vá không phải đáp án.** Ở bản vá, `GET /tasks/{id}` trả subscription project của người khác và
  `POST /user/export/download` trả 500 khi người gọi chưa có export. Repro chỉ kiểm phần đã sửa; không dùng bản vá làm
  oracle cho các hành vi này.
- Card UP-15 cần event nền xử lý export (chờ tối đa 40 giây); card UP-14 tải lên một tệp txt mẫu của kit.
