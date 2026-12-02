# F41. Bench v2: bug pool, area chưa vắt kiệt, component run

Trạng thái: build · Mốc: W7 · Kiến trúc liên quan: `docs/arch/10-observability-eval.md` mục 5, `docs/arch/11-experiments.md` mục 2

## 1. Mục tiêu
Bench hiện tại không phân biệt được hai cấu hình khi chênh lệch dưới khoảng 5 lỗi thật (`notes/REPORT-3011.md` mục 4.4). Phân tích 0 token ngày 30/11 trên 8 lượt Mealie cùng 3 area (`households-shopping-lists`, `recipe-comments`, `households-cookbooks`): `w1-l2c-rework`, `f35-l2`, `f35-l2-rep`, `f17-l2`, `f17-l2-rep`, `f36-mealie-skill`, `f36-mealie-short`, `f36-mealie-short-rep`.

- **Đếm trùng.** Số "lỗi thật" mỗi lượt (12, 13, 15...) đếm finding, không đếm gốc lỗi. Gộp theo (operation, aspect) của unit, 8 lượt chỉ có 30 lỗi khác nhau.
- **Area đã vắt kiệt.** 8 lỗi được 5 đến 8 trên 8 lượt tìm ra; lượt nào cũng có, nên không mang tín hiệu.
- **Dao động nằm ở đuôi.** 16 lỗi chỉ một lượt tìm ra. Chênh lệch giữa hai lượt cùng cấu hình phần lớn đến từ nhóm này.
- **Đo cả campaign thì nhiễu cộng dồn.** Analyst quyết định kiểm cái gì (`notes/REPORT-2811.md`), nên đổi prompt Tester cũng bị nhiễu của Analyst. Một lượt 3 area tốn khoảng 2 USD, nên khó chạy đủ lượt lặp.
- **Lỗi cài sẵn và VAmPI không cứu được.** Mọi lượt Mealie chỉ kích hoạt 1 đến 2 trong 32 lỗi cài sẵn. VAmPI chỉ có 9 lỗi, mọi cấu hình đều 2 đến 3.

Mục tiêu: một bench đo được chênh lệch khoảng 3 lỗi thật khác nhau với 3 lượt mỗi bên, rẻ hơn mỗi lượt, và không dựa vào lỗi cài sẵn.

## 2. Thiết kế
Bốn phần, làm theo thứ tự. Phần A đến C là 0 token; phần D cần anh duyệt chi phí.

### 2.1. A. Bug pool và cách chấm mới
- **Bug key.** Một lỗi thật được nhận diện bằng (operation của bước hỏng, aspect). Operation lấy từ bước đầu tiên trong test của finding có status khác lần chạy trên bản vá; không lấy được thì dùng `subject` của unit. Subject dạng path không có method (ví dụ một collection) được chuẩn hóa cùng quy tắc. Khi hai key là một gốc lỗi (cùng handler), ghi tay vào `merges` của pool, có lý do.
- **Bug pool** (`eval/bench/<case>/pool.json`): mọi bug key có ít nhất một finding `fixed_upstream` (`upstream_check.py`). Mỗi mục ghi area, aspect, lượt tìm thấy, finding và test làm bằng chứng, ngày thấy đầu. Pool chỉ lớn thêm; mục không bị xóa trừ khi gộp.
- **Core bug, tail bug.** Trong một bộ lượt tham chiếu, bug key được ít nhất 75% lượt tìm ra là core bug, còn lại là tail bug. Core bug cho biết bench đã vắt kiệt tới đâu; so sánh cấu hình dựa vào tổng số bug key và số tail bug.
- **Chấm một lượt** (`bench_score.py`, 0 token): số bug key khác nhau, recall core, số tail bug, số bug key mới (chưa có trong pool, phải qua `upstream_check.py` trước), tách theo area và theo nguồn unit (skeleton, Analyst vòng một, Analyst vòng hai của F40). Finding `still_fails` giữ nhãn nghi vấn, báo riêng, không cộng.
- **So cấu hình:** trung bình và khoảng của mỗi bên; khoảng tin 90% của chênh lệch bằng bootstrap trên các lượt, so cặp theo area. Báo cả khi không kết luận được.

Lý do chọn (operation, aspect) thay vì dùng `merge_with` của Reviewer: key tất định, so được giữa các lượt; `merge_with` chỉ gộp trong một lượt.

### 2.2. B. Chọn area cho bench v2
- **Nguồn:** khác biệt source giữa image sạch `mealie:v3.0.0` và `mealie:v3.31.0` (cả hai đã có trên máy). Không dùng source của case vì có 32 bản vá cài lỗi; không đọc `eval/private`. Session này từng lỡ đọc README lỗi cài sẵn (HANDOFF 29/11), nên chọn area theo dữ liệu công khai để tránh overfit.
- **Xếp hạng** (`bench_areas.py`, 0 token): mỗi area tính số dòng đổi trong file route và service mà operation của area đi qua, đếm riêng dòng chạm kiểm tra quyền hoặc phạm vi sở hữu bằng danh sách từ khóa chung (owner, permission, user, group, tenant, scope, authorize...). Danh sách không chứa tên trường hay path riêng của Mealie.
- **Chọn:** 6 area, mỗi area 5 đến 15 operation, ưu tiên hạng cao về dòng đổi liên quan quyền, loại 3 area đã vắt kiệt. Được dùng lại các area của `f35-l2e-areas` nếu xếp hạng cao (mới có 2 lượt, chưa vắt kiệt).
- **Chốt:** danh sách và bằng chứng xếp hạng ghi ở `eval/bench/mealie-multi-eval/bench.yaml`, anh duyệt trước khi chạy lượt có token. Sau khi chốt, danh sách không đổi theo kết quả lượt.
- Superset giữ vai trò case giữ lại (không tune). VAmPI chỉ dùng kiểm nhanh, không dùng để so cấu hình.

### 2.3. C. Component run
Đo từng phần thay vì cả campaign, để bỏ nhiễu của phần không đổi và để rẻ hơn.

| Loại | Dùng khi đổi | Cách chạy | Chấm |
| --- | --- | --- | --- |
| `analyst` | Prompt, model, ngân sách của Analyst | Analyze mode (F30) trên area của bench | Unit trúng: (subject, aspect) của rule unit khớp một bug key trong pool. 0 token |
| `tester` | Prompt, model, skill, kit của Tester | Chép ledger của một lượt tham chiếu sau bước Analyst (unit về `ready`, xóa task, finding, test), chạy Tester, Verifier, Reviewer | Như mục 2.1 |
| `followup` | F40 | Chép ledger của một lượt đã xong vòng một, bật `analyst_followup`, chạy phần còn lại | Bug key chỉ đến từ unit vòng hai, cộng tổng |
| `full` | Thay đổi xuyên role | `qadept_run.py` như hiện nay | Như mục 2.1 |

- Công cụ chung: `eval/harness/replay_run.py --from-run <lượt> --stage analyst|tester|followup --label <nhãn>`, theo cách `review_run.py` đang làm (chép ledger sang thư mục mới, lượt gốc không bị sửa). Ledger chép giữ nguyên mã unit, nên so được unit với unit giữa các lượt.
- Hạn chế của loại `analyst`: unit trúng chỉ cho biết Analyst hướng đúng chỗ, không chắc Tester tìm ra. Phần D đo tương quan giữa tỷ lệ trúng và số bug key ở lượt `full` trước khi dùng loại này để quyết định.

### 2.4. D. Hiệu chỉnh (tốn token, hỏi anh trước)
1. Ba lượt `full` cấu hình hiện tại (F35, song song 2) trên 6 area của bench v2. Ước 4 USD mỗi lượt (gấp đôi số area của `f35-l2`), tổng khoảng 12 USD. Chạy `upstream_check.py` (0 token), cập nhật pool, chia core và tail.
2. Ba lượt `analyst` trên cùng 6 area, khoảng 0,3 USD mỗi area, tổng khoảng 5,5 USD.
3. Ba lượt `tester` từ một lượt ở bước 1, ước 1 USD mỗi lượt (chi phí Tester cộng Reviewer).
- Tổng ước khoảng 20 USD. Có thể làm bước 1 trước (12 USD), xem kết quả rồi mới quyết bước 2 và 3.

### 2.5. Chỗ lệch kiến trúc
`docs/arch/10-observability-eval.md` mục 5 đo theo lỗi cài sẵn và chấm mù. Bench v2 thêm thước đo lỗi thật theo bản vá upstream và không thay chấm mù; khi chấm mù có area chứa nhiều lỗi cài sẵn thì dùng song song. Cập nhật mục 5 sau khi phần D có kết quả.

### 2.6. Term
Thêm vào glossary: Bench, Bug pool, Bug key, Core bug và tail bug, Component run.

## 3. Tiêu chí xong
1. L0: `bench_pool.py` và `bench_score.py` có test trên ledger mẫu: key tất định, gộp theo `merges`, finding `still_fails` không cộng, chia core và tail đúng ngưỡng.
2. Dựng pool từ 8 lượt hiện có (0 token): ra khoảng 30 bug key (lệch thì giải thích do đổi cách lấy operation), số core và tail ghi ở mục 5.
3. `bench_areas.py` ra danh sách 6 area có bằng chứng xếp hạng; anh duyệt `bench.yaml`.
4. `replay_run.py` qua L1 với session giả cho ba stage (0 token), lượt gốc không bị sửa.
5. Phần D bước 1: tỷ lệ core bug trên tổng bug key dưới 50% (bench chưa vắt kiệt), và nửa độ rộng khoảng tin 90% của trung bình 3 lượt không quá 2 bug key. Không đạt thì ghi lại và đổi số area hoặc số lượt, không tune agent.
6. Test cũ đạt.

## 4. Thay đổi code
- `eval/harness/bench_lib.py`: bug key (bước gây lỗi, khớp template operation), pool, chấm lượt, bootstrap, hiệu theo area.
- `eval/harness/bench_pool.py`: dựng hoặc cập nhật `eval/bench/<case>/pool.json`, giữ `merges` và `merge_reasons`.
- `eval/harness/bench_score.py`: chấm theo nhóm lượt, in bảng và hiệu so với nhóm đầu; cảnh báo khi dưới 3 lượt mỗi bên.
- `eval/harness/bench_areas.py`: xếp hạng area theo dòng đổi giữa hai bản phát hành (gắn file route theo `tags` của `APIRouter`, file import một mức), xếp theo `own_authz`.
- `eval/harness/replay_run.py`: chép ledger bằng backup API, giữ event theo stage `tester` hoặc `followup`, sửa `map_path`, `rebuild`; in lệnh `qadept_run.py` chạy tiếp.
- `eval/bench/mealie-multi-eval/`: `pool.json`, `areas-rank.json`, `bench.yaml` (nháp, chờ anh duyệt).
- `tests/test_f41_bench.py`: 5 test L0.
- Không sửa `src/` (lượt `f40-l2` của phiên khác đang chạy cùng checkout).
- 01/12, độ đo chính upstream fixed bug (quyết định 01/12, `docs/METRICS.md`): `bench_lib.score_run` thêm `upstream_fixed` (số reported finding `fixed_upstream`, không gộp theo bug key, `merges` không ảnh hưởng) và `upstream_fixed_per_area`; `bench_score.py` in cột `upfix`, trung bình, khoảng tin 90% của hiệu. Bug key giữ làm chỉ số chẩn đoán.

## 5. Kiểm thử
- 30/11, phân tích 0 token (script tạm, chưa vào repo): 8 lượt Mealie 3 area, gộp theo (subject của unit, aspect). 30 bug key; số lượt tìm thấy mỗi key: 16 key 1 lượt, 5 key 2 lượt, 1 key 3 lượt, 1 key 4 lượt, 1 key 5 lượt, 2 key 6 lượt, 2 key 7 lượt, 2 key 8 lượt. Đây là bằng chứng ở mục 1, chưa phải kiểm theo tiêu chí.
- 30/11, L0 (0 token): `python3 -m pytest -q tests`: 146 đạt (5 test mới). Tiêu chí 1 và 6 đạt.
- 30/11, dựng pool (0 token): `bench_pool.py` trên 10 lượt (8 lượt 3 area cũ, `w1-l2e`, `f35-l2e-areas`). 37 bug key, core 11, tail 26. Riêng 3 area cũ: 24 bug key (shopping lists 16, comments 5, cookbooks 3), core 4. Lệch so với 30 key của phân tích tạm vì operation nay lấy theo bước gây lỗi: các subject dạng resource (path không method) được quy về operation cụ thể. Tiêu chí 2 đạt.
- 30/11, chấm lại các nhóm cũ (`bench_score.py`, 0 token), bug key khác nhau đã báo: F35 10 và 7 (trung bình 8,5); Scanner 7 và 7; skill ngắn 10 và 7; skill dài 6; trước F35 (`w1-l2c-rework`) 7. Mọi lượt có 2 đến 4 trên 4 core bug; chênh lệch nằm ở tail. Số này thấp hơn số "lỗi thật" 12 ở `notes/REPORT-3011.md` vì đã gộp finding cùng key.
- 30/11, xếp hạng area (`bench_areas.py`, 0 token): source lấy bằng `docker cp` từ image chính thức v3.0.0 và v3.31.0 (không chạy container), 389 file khác nhau. Kết quả `eval/bench/mealie-multi-eval/areas-rank.json`. Lần đầu file dùng chung (schema, route admin) cộng đều cho nhiều area và route admin bị gắn theo prefix; đã sửa: chỉ đoán theo prefix khi file không có tag, xếp theo `own_authz`. Đối chiếu với 6 area đã có pool: tương quan yếu (mealplans `own_authz` 19 có 4 key, shopping lists 17 có 16 key, comments 4 có 5 key). Xếp hạng chỉ là gợi ý. Anh duyệt 6 area trong `bench.yaml` ngày 30/11: tiêu chí 3 đạt.
- 30/11, `replay_run.py` phần chuẩn bị (0 token) trên bản chép `f35-l2` trong scratchpad: stage `tester` giữ 288/921 event, 109 unit `ready`, 3 task Analyst, 0 finding; stage `followup` giữ 872/921 event, 27 finding, 89 test, unit đã kết luận, campaign `running`. Lần đầu stage `followup` cắt nhầm ở `campaign.ended` giữa lượt (lượt gốc dừng vì budget rồi chạy tiếp); đã sửa và thêm test. L1 chạy tiếp với session giả chưa làm: phải chờ `f40-l2` xong vì dùng chung stack `m2-mealie-multi-eval`. Tiêu chí 4 chưa đạt.

- **30/11, L1 replay chạy tiếp với session giả** (0 token, từ `f35-l2`, có khóa F44). Lần đầu stage `tester` lỗi `UNIQUE constraint failed: tasks.id`: mã task mới tính bằng `COUNT(*) + 1`, ledger cắt giữ 3 task Analyst `t0006` đến `t0008`, task mới thứ ba lấy `t0006`. Sửa: `last_task_seq` (số lớn nhất đang có) ở cả 5 chỗ sinh mã task (`dispatch/queue.py`, `roles/analyst.py`, `roles/followup.py`, `roles/reviewer.py`, `scan/common.py`), thêm test; L0 157/157. Lượt lỗi giữ ở `eval/results/f41-l1-tester-fail1/`.
  - `f41-l1-tester`: campaign `done`; 3 task Analyst giữ nguyên, 14 task Tester mới; 109 unit đều có kết luận (session giả: 9 `passed`, 100 `blocked`).
  - `f41-l1-followup`: campaign `done`; 3 task `analyst_followup`, 5 task Tester mới (21 tổng), 4 task Reviewer; unit 109 lên 139, finding giữ 27 của vòng một.
  - Ledger gốc `f35-l2` không đổi (sha1 trước và sau như nhau, 921 event).
  - Stage `analyst` chưa có trong `replay_run.py` (chỉ `tester`, `followup`). **Tiêu chí 4 đạt cho hai stage**; stage `analyst` làm khi cần (phần D bước 2).

- **30/11, hiệu chỉnh phần D bước 1** (anh duyệt khoảng 12 USD; thực tế 10,93 USD qua relay): ba lượt `full` `f41-cal-1` đến `f41-cal-3` trên 6 area của `bench.yaml`, cấu hình F35 (Tester Haiku, Analyst và Reviewer Sonnet, K3 đến K6, task 1 USD, song song 2), cờ F43 `standards` tắt (prompt trùng từng byte với trước F43), Scanner tắt, rà traffic bật. `f41-cal-1` tạm dừng một lần vì relay trả 429 cho Sonnet, chạy tiếp sau 15 phút.

  | Lượt | Chi phí | Thời gian | Finding accepted | Bug key (pool) | Core | Tail | Nghi vấn (`still_fails`) | Nguồn unit |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | `f41-cal-1` | 4,28 USD | 71 phút | 45 | 22 | 15/15 | 7 | 11 | Analyst 10, skeleton 12 |
  | `f41-cal-2` | 3,26 USD | 56 phút | 47 | 20 | 15/15 | 5 | 7 | Analyst 11, skeleton 9 |
  | `f41-cal-3` | 3,39 USD | 51 phút | 42 | 23 | 15/15 | 8 | 9 | Analyst 10, skeleton 13 |

  Chi phí theo role mỗi lượt: Analyst 1,56 đến 2,42 USD (lượt 1 có 8 session vì chạy lại sau 429), Reviewer 0,87 đến 1,05 USD, Tester 0,79 đến 0,87 USD. Lỗi cài sẵn kích hoạt (cơ học, 0 token): 1, 3, 2.
  `upstream_check.py` (0 token) trên 147 finding; `bench_pool.py`: pool 68 bug key (core 26, tail 42); riêng 6 area bench: 35 bug key, core 15 (`recipe-bulk-actions` 12/2, `households-shopping-list-items` 9/7, `households-recipe-actions` 4/1, `households-mealplans` 4/0, `households-event-notifications` 3/2, `organizer-tools` 3/3; số đầu là bug key, số sau là core). Theo cặp (operation, aspect) của finding accepted (trước upstream): 54 cặp, 26 cả ba lượt, tích lũy 37, 47, 54.
  - **Tiêu chí 5, tỷ lệ core dưới 50%:** 15/35 = 43%, **đạt** (bench chưa vắt kiệt).
  - **Tiêu chí 5, nửa độ rộng khoảng tin 90% của trung bình 3 lượt không quá 2 bug key:** trung bình 21,67 (20, 22, 23), độ lệch chuẩn 1,53, nửa độ rộng theo t với 2 bậc tự do 2,58, **không đạt** (vượt 0,58). Mọi lượt đều có đủ 15/15 core bug; chênh lệch nằm ở tail (5 đến 8). Theo mục 3 tiêu chí 5: ghi lại, không tune agent. Hệ quả cho so cấu hình: chênh lệch nhỏ hơn khoảng 3 bug key giữa hai bên mỗi bên một lượt không đọc được; cần 3 lượt mỗi bên, hoặc so theo tail và theo cặp area (`paired_area_diff`).
- **01/12, độ đo upstream fixed bug** (0 token). L0: `tests/test_f41_bench.py` thêm kiểm `upstream_fixed` (hai finding cùng key tính hai, finding không ở trạng thái báo không tính, `merges` không đổi); `pytest tests` 229/229 đạt. Tính lại mọi lượt đã có upstream_check: `eval/results/metrics-0112/bench6.json` (6 area bench, so với 3 lượt hiệu chỉnh), `eval/results/metrics-0112/upstream-fixed-all.txt` (mọi lượt, cả VAmPI và Vikunja).

  | Cấu hình | Upstream fixed bug (trung bình) | Hiệu, khoảng tin 90% | Bug key (cũ) | Finding mỗi bug key |
  | --- | --- | --- | --- | --- |
  | Đối chứng: cấu hình hiện tại (3 lượt) | 29,7 | | 21,7 | 1,37 |
  | Analyst vòng hai sau Tester (2 lượt) | 42,0 | +12,3 [10,7; 14,0] | 27,0 (+5,3) | 1,56 |
  | Kỳ vọng chung từ tài liệu chuẩn (2 lượt) | 25,5 | -4,2 [-7,3; -1,0] | 23,0 (+1,3) | 1,11 |
  | Analyst vòng hai cộng kỳ vọng chung | 34,0 | +4,3 | 25,0 (+3,3) | 1,36 |
  | Tester hỏi, Analyst trả lời | 29,0 | -0,7 | 22,0 (+0,3) | 1,32 |
  | Scanner dùng id thật | 31,0 | +1,3 | 21,0 (-0,7) | 1,48 |
  | Chạy tiếp lượt thứ hai trong cùng campaign (tích lũy 2 lượt) | 49,0 | +19,3 | 30,0 (+8,3) | 1,63 |

  - Thứ hạng giữ ở Analyst vòng hai và chạy tiếp lượt thứ hai, đổi ở kỳ vọng chung (bug key tăng nhẹ, upstream fixed bug giảm) và Scanner dùng id thật (ngược lại).
  - Độ đo mới nhạy với số finding trùng gốc mà Reviewer không gộp: tỷ lệ finding mỗi bug key từ 1,11 đến 1,63 giữa các nhóm. Một phần hiệu của Analyst vòng hai và chạy tiếp lượt thứ hai đến từ báo nhiều finding hơn cho cùng lỗi.
  - Chạy tiếp lượt thứ hai là ledger tích lũy hai lượt, không so trực tiếp được với lượt đơn.
  - Khoảng tin dưới 3 lượt mỗi bên chỉ là tín hiệu.

## 6. Đánh giá theo phần
- **Bug key, pool, chấm:** chạy được trên dữ liệu thật, có test. Quy tắc lấy bước gây lỗi là heuristic (GET sau bước ghi quy về bước ghi); chưa kiểm tay từng key.
- **Chọn area:** công cụ chạy được, nhưng tương quan với số lỗi thật trên 6 area đã biết yếu. Anh đã duyệt 6 area trong `bench.yaml`; tiêu chí 5 (core dưới 50%) sẽ cho biết chọn có đúng không.
- **Component run:** cắt ledger và chạy tiếp đạt L1 cho stage `tester` và `followup` (sau khi sửa mã task trùng); stage `analyst` chưa build.
- **Hiệu chỉnh (phần D bước 1):** xong. Bench chưa vắt kiệt (core 43%), mọi lượt bắt đủ core; nhiễu giữa lượt khoảng ±2,6 bug key ở mức tin 90% với 3 lượt, hơi trên ngưỡng 2. Bước 2 (`analyst`) và 3 (`tester`) chưa làm.

## 7. Còn mở
- Bug key theo (operation, aspect) có thể gộp hai lỗi khác nhau trên cùng operation, hoặc tách một gốc lỗi dùng chung handler. Xem lại sau khi dựng pool.
  - Bằng chứng từ F47 (30/11 tối, branch `feature/F47-miss-analysis`): 68 key của pool nằm trên 35 operation; một bước 500 thành 404 có 6 key K2 đến K7. Ở `f35-l2`, 12 key "chưa bắt" thực ra đã thành finding `accepted` dưới aspect khác, cùng test, cùng bước khác biệt giữa hai bản. Mỗi lượt hiệu chỉnh có 8 đến 12 key như vậy, nên một phần nhiễu ±2,6 có thể là lệch nhãn aspect. Đề xuất: gộp key theo chữ ký của `diff_replay.py` (cùng test, cùng bước, cùng đổi status) trước khi đếm. Replay ba lượt hiệu chỉnh: bắt được theo key 22, 20, 23; tính cả lỗi đã báo dưới key khác (cùng test, cùng bước) 32, 32, 33 trên 35.
- Lỗi đã có trên v3.0.0 nhưng chưa sửa ở v3.31.0 không vào pool. Bench chỉ đo cận dưới.
- Có cần bản vá đối chứng cho Superset (một bản phát hành sau) để có lỗi thật trên case giữ lại không.
- F40 (mục 2.5) nên đo bằng component run `followup` của bench v2 thay vì hai lượt `full` trên 3 area cũ.
