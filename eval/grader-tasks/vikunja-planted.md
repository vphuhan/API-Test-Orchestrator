# Nhiệm vụ grader: nâng case `vikunja-eval` thành holdout đầy đủ (02/12/2026)

Đọc trước: `CLAUDE.md`, `docs/METRICS.md`, `docs/features/F47-miss-analysis.md` (mục 2.3 bug card, mục 2.5 defect class),
`eval/cases/vikunja-eval/case.yaml`, `eval/cases/vikunja-eval/env/`, `eval/private/vikunja-eval/catalog/README.md`,
`eval/harness/blind_grade.py` (cách nạp oracle), `eval/private/mealie-multi-eval/oracle-ticket-rules/` (mẫu oracle đang
chạy được, chỉ để học giao diện), `eval/bench/schema/bug-card.schema.json`.

Mục đích: case này là holdout chống overfit cho các cải tiến của agent đêm nay. Session phát triển không được biết lỗi
nào được cài. Hạn chót: 04:00 cho phần A và B; ghi tóm tắt sau mỗi phần.

## A. Khoảng 25 lỗi cài sẵn trên Vikunja 0.22.1

1. **Chọn lỗi** theo danh mục defect class chung (F47 mục 2.5), trải đều aspect K1 đến K7 của `docs/arch/05-work-and-state.md`:
   K3 khoảng 5 (role_check_missing, property_authz), K4 khoảng 5 (object_ownership, scope_leak_list: project, team,
   link share, saved filter), K5 khoảng 4 (state_transition, read_after_write: task done, archive project, bucket),
   K6 khoảng 4 (reference_integrity, sibling_inconsistency, uniqueness), K2 khoảng 3 (validation_missing),
   K7 khoảng 2 (business_rule từ tài liệu trong `source/docs/`), K1 khoảng 2 (contract_mismatch, unhandled_error).
   - Mỗi lỗi là một thay đổi nhỏ, giống lỗi thật (bỏ một kiểm tra, sai điều kiện, quên lọc theo owner, sai thứ tự),
     không tạo endpoint mới, không làm service hỏng hoặc chậm.
   - Trải trên nhiều area (labels, project, sharing, task, team, saved filter, link share), ít nhất 5 area.
   - Không chạm vào code của các lỗi upstream đã có trong `eval/private/vikunja-eval/catalog/upstream-cards.json`.
   - Chọn độc lập với những gì agent hiện bắt được; không đọc kết quả lượt chạy (`eval/results/*`) để chọn.
   - Một phần lỗi phải có căn cứ trong tài liệu (`source/docs/`) hoặc spec, một phần chỉ có căn cứ chuẩn hoặc hành vi
     anh em, ghi `doc_basis.level` trung thực.
2. **Patch:** mỗi lỗi một file patch trong `eval/private/vikunja-eval/planted/patches/<id>.patch` (unified diff trên
   `eval/cases/vikunja-eval/source/`). Áp mọi patch vào `eval/cases/vikunja-eval/source/` (agent thấy code đã có lỗi,
   như Mealie). Không để lại `.orig`, `.rej`, comment hay tên biến lộ lỗi. Bản gốc chưa vá cất ở
   `eval/private/vikunja-eval/planted/source-clean/` (chỉ các file đã sửa).
3. **Image:** dựng image `m2-vikunja-planted:0.22.1` từ `source/` (Dockerfile có sẵn; nếu build Go quá lâu hoặc lỗi,
   dùng image `vikunja/api:0.22.1` làm base và chỉ build lại binary). Đổi `case.yaml` và `env/compose.yml` để bản chạy
   agent dùng image này (giữ biến `VIKUNJA_IMAGE` để `upstream_check` vẫn đổi sang 0.24.6). Fixture (`env/init.sh`,
   `env/fixture.py`) và reset phải chạy được trên image mới.
4. **Oracle:** `eval/private/vikunja-eval/oracle/oracle.py`, cùng giao diện với oracle Mealie: biến `BUGS`, mỗi phần tử
   có `id` và `classify(traffic) -> {"triggered": bool, ...}` đọc `traffic.jsonl` của proxy. `triggered` nghĩa là có
   request tạo đúng điều kiện lỗi và response cho thấy hành vi sai.
5. **Bug card** cho mỗi lỗi: `eval/private/vikunja-eval/catalog/planted-cards.json`, theo schema, `origin: planted`,
   `detect: <tên rule trong oracle>`, có `repro` (scenario theo định dạng kit) FAIL trên image cài lỗi, PASS trên
   `vikunja/api:0.22.1` gốc.
6. **Kiểm hai chiều (bắt buộc):** chạy `repro` của mọi card trên image cài lỗi (phải FAIL và oracle `triggered`) và trên
   image gốc 0.22.1 (phải PASS và oracle không `triggered`). Lỗi nào không qua thì sửa hoặc bỏ, ghi lý do. Chạy smoke
   của case (`python3 eval/harness/smoke.py --case vikunja-eval`) trên image mới.
7. Không sửa `eval/harness/`; ghi đường dẫn oracle vào tóm tắt để session phát triển thêm vào `blind_grade.ORACLE`.

## B. Evidence cho catalog upstream

Bổ sung `evidence` cho 21 card trong `eval/private/vikunja-eval/catalog/upstream-cards.json` (xem `catalog/README.md`
và cách `eval/harness/miss_attrib.py` dùng `evidence`) để khâu "bắt được" (G8) chấm đúng thay vì luôn 0. Chạy lại
`python3 eval/harness/miss_attrib.py` cho `vikunja-1` và `vikunja-2-k2scan` để kiểm card đọc được (không cần ghi
kết quả ra ngoài `eval/private`).

## C. Danh sách area chứa lỗi cài sẵn của Mealie

Đọc `eval/private/mealie-multi-eval/` để biết 32 lỗi cài sẵn nằm ở area nào (area theo `area_sizing` hoặc tag của spec,
xem cách các lượt cũ đặt tên area trong `eval/results/*/mealie-multi-eval/qadept.json`). Chọn 4 đến 6 area phủ nhiều
lỗi nhất. Ghi vào tóm tắt **chỉ tên area và số lỗi mỗi area**, không tên lỗi.

## Tóm tắt (ghi đè `eval/results/grader/vikunja-planted.md` sau mỗi phần)

Chỉ số đếm và trạng thái: số lỗi cài sẵn theo aspect và theo area (đếm), số qua kiểm hai chiều, số bỏ và lý do chung
(không nêu lỗi), image đã dựng hay chưa, smoke đạt hay không, đường dẫn oracle, số card upstream có evidence, danh sách
area Mealie ở phần C, thời gian và việc còn lại. Không tên lỗi, path, tên trường, giá trị.
