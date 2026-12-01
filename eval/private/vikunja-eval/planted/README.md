# vikunja-eval: lỗi cài sẵn (grader session, 02/12/2026)

Thư mục kín của grader. Session phát triển agent không đọc thư mục này. Case `vikunja-eval` từ 02/12 là holdout có lỗi cài sẵn:
agent chạy trên image `m2-vikunja-planted:0.22.1`, dựng từ `eval/cases/vikunja-eval/source/` đã áp mọi patch dưới đây.

## Tệp
| Tệp | Nội dung |
| --- | --- |
| `planted/tools/plant.py` | Danh sách lỗi (phép thay chuỗi trên bản gốc). `write` sinh `patches/<id>.patch`, cất bản gốc vào `source-clean/`, áp vào `source/`; `revert` trả bản gốc; `check` đảo thử từng patch |
| `planted/patches/P01.patch` đến `P25.patch` | Unified diff trên `eval/cases/vikunja-eval/source/` (áp bằng `patch -p1 -d source`) |
| `planted/source-clean/` | Bản gốc của 19 file đã sửa |
| `planted/build/Dockerfile` | Dựng image (build lại binary bằng golang:1.21-alpine, nền `vikunja/api:0.22.1`); bản trung tính cho case ở `env/Dockerfile.planted` |
| `planted/tools/build_cards.py` | Dựng card: `cards-draft.json` (mọi card), `--final` ghi `catalog/planted-cards.json` (chỉ card qua kiểm) |
| `planted/tools/planted_check.py` | Kiểm hai chiều (repro và oracle) trên stack `grader-vkpl-bug` (19055) và `grader-vkpl-ctl` (19056); `--cards upstream` chạy repro card upstream trên stack cài lỗi |
| `planted/tools/smoke_planted.py` | Chạy `eval/harness/smoke.py` trên stack riêng `grader-vkpl-smoke` (19057), image mặc định của compose |
| `planted/check/results.json` | Kết quả kiểm hai chiều từng card; traffic từng lần chạy ở `check/traffic/<stack>/` |
| `oracle/oracle.py` | Oracle trên traffic proxy, giao diện như Mealie (`BUGS`, `classify`) |
| `catalog/planted-cards.json` | Card qua kiểm, `origin: planted`, `detect` là id rule trong oracle |

## Cách chạy lại (0 token)
```bash
python3 eval/private/vikunja-eval/planted/tools/plant.py write
docker build -f eval/private/vikunja-eval/planted/build/Dockerfile -t m2-vikunja-planted:0.22.1 eval/cases/vikunja-eval/source
python3 eval/private/vikunja-eval/planted/tools/build_cards.py
python3 eval/private/vikunja-eval/planted/tools/planted_check.py up
python3 eval/private/vikunja-eval/planted/tools/planted_check.py run --times 2
python3 eval/private/vikunja-eval/planted/tools/build_cards.py --final
python3 eval/private/vikunja-eval/planted/tools/planted_check.py down
```

## Danh sách lỗi
| Id | Rule oracle | Area | Aspect | Defect class | doc_basis | Cơ chế (patch) |
| --- | --- | --- | --- | --- | --- | --- |
| P01 | vk-team-member-admin | team | K3 | role_check_missing | explicit | Kiểm admin của team bỏ điều kiện `admin = true` |
| P02 | vk-project-user-share-writer | sharing | K3 | role_check_missing | explicit | Chia sẻ cho người dùng kiểm quyền ghi thay vì admin |
| P03 | vk-linkshare-admin-writer | sharing | K3 | role_check_missing | implicit | Bỏ nhánh bắt buộc admin khi link share có quyền admin |
| P04 | vk-assignee-readonly | assignees | K3 | role_check_missing | explicit | Giao việc kiểm quyền đọc thay vì quyền sửa |
| P05 | vk-team-member-email | team | K3 | property_authz | implicit | Bỏ xóa email thành viên khi trả team |
| P06 | vk-team-read-nonmember | team | K4 | object_ownership | implicit | Đọc team chỉ kiểm team có thành viên, không kiểm người gọi |
| P07 | vk-linkshare-list-leak | sharing | K4 | scope_leak_list | implicit | Điều kiện danh sách link share đổi And thành Or (lọc project hoặc tìm kiếm rỗng) |
| P08 | vk-project-list-leak | project | K4 | scope_leak_list | explicit | Danh sách project: điều kiện team `tm2.user_id = người gọi` thành `tm2.user_id IS NOT NULL` |
| P09 | vk-filter-update-nonowner | filter | K4 | object_ownership | implicit | Quyền sửa saved filter chỉ kiểm tồn tại, không kiểm chủ |
| P10 | vk-label-update-noncreator | labels | K4 | object_ownership | explicit | Quyền sửa label dùng quyền thấy label thay vì người tạo |
| P11 | vk-archived-project-editable | project | K5 | state_transition | explicit | Ngoại lệ bỏ lưu trữ không còn kiểm request có bỏ lưu trữ |
| P12 | vk-repeating-task-done | task | K5 | state_transition | explicit | Task lặp lại (chế độ mặc định) không đặt lại chưa xong |
| P13 | vk-bucket-limit | project | K5 | state_transition | explicit | Kiểm limit bucket `>=` thành `>` |
| P14 | vk-label-description | labels | K5 | read_after_write | standard | Sửa label bỏ cột description khỏi danh sách cột cập nhật |
| P15 | vk-label-task-duplicate | labels | K6 | uniqueness | explicit | Bỏ kiểm label đã có trên task |
| P16 | vk-task-foreign-bucket | task | K6 | reference_integrity | explicit | Kiểm bucket cùng project chỉ chạy khi sửa task, không khi tạo |
| P17 | vk-identifier-duplicate | project | K6 | uniqueness | explicit | Kiểm identifier duy nhất chỉ khi tạo (`project.ID == 0`) |
| P18 | vk-team-share-update-right | sharing | K6 | sibling_inconsistency | explicit | Sửa chia sẻ cho team bỏ kiểm right hợp lệ (tạo vẫn kiểm) |
| P19 | vk-bucket-limit-negative | project | K2 | validation_missing | explicit | Bỏ validator `range(0|...)` của limit bucket |
| P20 | vk-filter-empty-title | filter | K2 | validation_missing | explicit | Bỏ `required` ở tiêu đề saved filter |
| P21 | vk-bucket-empty-title | project | K2 | validation_missing | explicit | Bỏ `required` ở tiêu đề bucket |
| P22 | vk-last-team-member | team | K7 | business_rule | explicit | Đếm thành viên trừ user_id chưa được gán (luôn 0), luật thành viên cuối không bao giờ chạy |
| P23 | vk-linkshare-password | sharing | K7 | business_rule | explicit | Loại link share lấy từ client (mặc định không mật khẩu) thay vì suy từ mật khẩu |
| P24 | vk-identifier-length | project | K1 | unhandled_error | explicit | Bỏ validator độ dài identifier; cột varchar(10) báo lỗi DB, trả 500 |
| P25 | vk-filter-notfound-status | filter | K1 | contract_mismatch | explicit | Lỗi saved filter không tồn tại trả 412 thay vì 404 |

- Area theo tag spec (cách đặt tên area của lượt): project 7, sharing 5, team 4, filter 3, labels 3, task 2, assignees 1. Area chạm
  thêm qua operation: bucket nằm dưới tag `project`.
- `doc_basis.level`: explicit 19, implicit 5, standard 1.
- Không lỗi nào chạm code của card upstream (bản sửa của 21 card: gán lại id khi tạo, độ dài mật khẩu, quyền danh sách tệp
  đính kèm, export, vòng quan hệ task, parent của project qua link share, label qua link share, phân trang project, quyền
  task của saved filter). P15, P18 sửa hàm Create, Update khác với các hàm có bản sửa id.

## Ghi chú
- **P21 bản đầu bị thay.** Bản đầu bỏ kiểm URL của target webhook: bản cài lỗi trả 500 thay vì nhận dữ liệu (validator vẫn
  báo lỗi ở chỗ khác, nguyên nhân chưa rõ), không đúng thiết kế, nên thay bằng tiêu đề bucket (cùng aspect, cùng class).
- **Route sửa label.** Spec ghi `PUT /labels/{id}` nhưng route thật là `POST /labels/{id}` (PUT trả 404 ở cả bản gốc).
  Card P10, P14 giữ operation theo spec, repro dùng POST; oracle nhận cả hai.
- **Response link share không có `project_id`.** Rule P07 lấy project của share từ dữ liệu mẫu và response tạo share.
- **Oracle dùng mô hình quyền khoan dung** (P02, P03, P04, P08): quyền cấp ở bất kỳ đâu trong traffic đều tính, kể cả cấp sau
  request vi phạm; thiếu thông tin thì không kích hoạt.
- **Lỗi đi kèm.** P05 và P06 cùng lộ ra khi người ngoài đọc team (rule P05 cũng kích hoạt trên repro P06). P08 cũng làm
  `GET /tasks/all` và quyền thấy label của người ngoài rộng ra (cùng gốc). P10 dùng quyền thấy label, vốn đã rộng ở bản gốc.
- **Differential replay lỗi upstream.** Bản chạy agent nay là image cài lỗi. Khi replay test của lượt để chấm lỗi upstream,
  bước gọi operation có lỗi cài sẵn sẽ khác giữa image cài lỗi và 0.24.6; nên đặt bản lỗi của replay là `vikunja/api:0.22.1`
  (VIKUNJA_IMAGE) hoặc loại các bước thuộc operation của card cài sẵn.
