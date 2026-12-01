# Độ đo

Tài liệu này gom định nghĩa mọi độ đo đang dùng khi chấm lượt chạy và so cấu hình. Định nghĩa gốc vẫn nằm ở tài liệu tính năng ghi ở cột "Nguồn"; khi sửa định nghĩa thì sửa cả hai nơi. Term tiếng Anh theo `docs/GLOSSARY.md`.

**Hai độ đo chính** (anh chốt 01/12/2026):
- **Upstream fixed bug caught:** mỗi reported finding có test `fixed_upstream` (FAIL trên bản gốc, PASS trên bản upstream) tính là một bug bắt được. Không gộp theo bug key, không đòi gắn commit sửa lỗi. Finding trùng gốc chỉ được gộp khi Reviewer đã `merged`, nên độ đo nhạy với số finding trùng gốc; báo kèm tỷ lệ finding mỗi bug key khi so cấu hình.
- **Planted bug caught:** số lỗi cài sẵn được báo đúng trên tổng số lỗi cài sẵn của case, chấm bằng `blind_grade.py`.

Các độ đo còn lại, kể cả bug key, dùng để chẩn đoán và gộp nội bộ.

**Scorecard mỗi lượt** (anh chốt 02/12/2026): mỗi lượt chạy xong và chấm xong phải có `eval/results/<run-id>/<case>/scorecard.md` theo mẫu `docs/SCORECARD-TEMPLATE.md`, điền tự động phần 0 token bằng `python3 eval/harness/scorecard.py --case <case> --run <lượt> [--baseline <lượt,...>] [--config "..."] [--diff "..."] [--commit <sha>]`. Ô chưa đo để `…` và ghi lý do ở mục "Trạng thái chấm".

Phép đo kiến trúc (M1 đến M6) và tiêu chí đạt nằm ở `docs/arch/10-observability-eval.md` mục 5. Tiêu chí ở đó vẫn là đề xuất, chờ anh duyệt.

## 1. Đối tượng được đếm

| Term | Định nghĩa | Tính bằng | Nguồn |
| --- | --- | --- | --- |
| Finding | Một lỗi do department báo, là một dòng của bảng `findings`, ở bất kỳ trạng thái nào: `draft`, `verified`, `returned`, `accepted`, `rejected`, `merged` | ledger | `docs/tech/02-ledger-schema.md` |
| Reported finding | Finding ở trạng thái `accepted` hoặc `verified`, tức finding department báo cho người. Trong report gọi là "finding accepted" | `bench_lib.py` (`REPORTED`) | F41 |
| Lỗi cài sẵn (planted bug) | Lỗi được cài vào case có đáp án và oracle trên traffic (Mealie 32, VAmPI 9) | `eval/private/<case>/` | `docs/DESIGN.md` mục 3 |
| Lỗi upstream | Lỗi có thật trong bản gốc của service, được sửa ở bản upstream sau | bug card `origin: upstream` | F47 mục 2.3 |
| Bug key | Khóa nhận diện một gốc lỗi: (operation của bước hỏng, aspect). Bước hỏng là bước đầu tiên có status khác giữa bản gốc và bản vá. Các finding cùng key, ở cùng lượt hay khác lượt, được tính là một lỗi | `bench_lib.py` | F41 mục 2.1 |
| Gộp tay (`merges`) | Hai bug key được ghi là cùng gốc, kèm lý do, trong `pool.json` | `bench_pool.py` | F41 mục 2.1 |
| Bug pool | Tập bug key có ít nhất một finding `fixed_upstream`. Pool chỉ lớn thêm, không xóa mục trừ khi gộp | `bench_pool.py`, `eval/bench/<case>/pool.json` | F41 mục 2.1 |
| Core bug, tail bug | Trong một bộ lượt tham chiếu, bug key được ít nhất 75% lượt tìm ra là core bug, phần còn lại là tail bug | `bench_pool.py` | F41 mục 2.1 |
| Bug card | Mô tả một lỗi đã biết: vị trí, aspect, defect class, hành vi đúng, nguồn tài liệu, yêu cầu kích hoạt, test tái hiện (`repro`) | `eval/private/<case>/catalog/` | F47 mục 2.3 |
| Bug catalog | Tập bug card của một case, gồm lỗi cài sẵn, lỗi trong bug pool và lỗi upstream đã kiểm. Là mẫu số của recall | `catalog_check.py` | F47 mục 2.3 |

**Lưu ý về "lỗi thật":** bug key là cách gộp xấp xỉ. Một gốc lỗi có thể tách thành nhiều bug key (đo bằng `found_alias`, mục 3), và Reviewer cũng gộp finding theo gốc riêng (`merged`). Khi report ghi "gốc lỗi thật" thì cần nêu rõ đếm theo bug key hay theo grader session.

## 2. Xếp loại test khi chạy lại

### 2.1. Test của finding trên bản upstream (`upstream_check.py`)
Mỗi test của finding được chạy trên bản gốc (control) một lần và trên bản upstream hai lần, có reset trước mỗi lần chạy.

| Nhãn | Định nghĩa |
| --- | --- |
| `fixed_upstream` | FAIL trên control, PASS cả hai lần trên upstream: hành vi đã được sửa ở bản sau, là bằng chứng lỗi thật (test fail sang pass) |
| `still_fails` | FAIL trên cả hai bản: lỗi chưa sửa, finding sai, hoặc API đổi. Giữ nhãn nghi vấn, báo riêng, không cộng vào số bug key |
| `drift` | PASS trên upstream nhưng có bước trả 404 hoặc 405 trong khi control trả 2xx: route hoặc API đã đổi, không kết luận |
| `no_repro` | Không FAIL trên control: finding bị loại khỏi phép đo |
| `unstable` | Hai lần chạy trên upstream cho kết quả khác nhau |
| `error` | Lỗi hạ tầng khi chạy |

Kết quả: `eval/results/upstream-<nhãn>/<lượt>.json`.

### 2.2. Mọi test của lượt (`diff_replay.py`)
Mỗi test, kể cả test PASS, được chạy trên bản lỗi và bản vá, mỗi bản `--times` lần. So từng bước theo status, body đã chuẩn hóa (bỏ id, thời gian, token) và kết quả từng check.

| Term | Định nghĩa |
| --- | --- |
| Bước khác biệt | Bước cho kết quả khác nhau giữa hai bản và ổn định trong mỗi bản. Bước không ổn định trong một bản bị loại và đếm vào nhiễu |
| Test kích hoạt (khâu G6) | Test có bước gọi operation của một bug card và có bước khác biệt ổn định từ bước đó trở đi |

Test kích hoạt chưa chắc FAIL trên bản lỗi: test có thể không assert phần bộc lộ lỗi. Vì vậy test `fixed_upstream` là tập con của test kích hoạt (đã kích hoạt lỗi và còn nhận ra lỗi). Lý do test kích hoạt mà không thành finding được ghi ở nhãn phụ của G7 (mục 4).

Kết quả: `eval/results/diff-replay-<nhãn>/<lượt>.json`.

### 2.3. Chấm vi sai có cô lập (eval-v1)
Dùng cho lượt của pipeline một agent trước department. Mỗi mục (test hoặc kịch bản) được xếp một lớp:

| Lớp | Định nghĩa |
| --- | --- |
| `khac_biet` | FAIL trên bản lỗi, PASS trên bản vá |
| `fail_ca_hai`, `pass_ca_hai` | FAIL trên cả hai bản, PASS trên cả hai bản |
| `nguoc` | PASS trên bản lỗi, FAIL trên bản vá |
| `khong_on_dinh` | Hai lần chạy cùng bản cho chữ ký khác nhau |
| `khong_xac_dinh` | Delta debugging không tìm được tiền tố hoặc chạm trần |
| `loi_ha_tang` | `BLOCKED` hoặc `ERROR` ở một bản |

Luật đầy đủ (chữ ký, tiền tố, trần reset): `eval/docs/14-cham-vi-sai-co-lap.md`.

## 3. Độ đo kết quả

| Độ đo | Định nghĩa | Tính bằng | Nguồn |
| --- | --- | --- | --- |
| Upstream fixed bug caught | Số reported finding có test `fixed_upstream` trong lượt. Độ đo chính | `bench_score.py` (cột `upfix`, trường `upstream_fixed`) | quyết định 01/12/2026, F41 mục 5 |
| Planted bug caught | Số lỗi cài sẵn được báo đúng trên tổng số. Độ đo chính | `blind_grade.py` | `docs/DESIGN.md` mục 4 (tầng 4) |
| Số bug key đã báo | Số bug key khác nhau có reported finding và test `fixed_upstream` trong lượt. Chỉ dùng để chẩn đoán | `bench_score.py` | F41 |
| Recall core | Số core bug lượt tìm ra trên tổng số core bug | `bench_score.py` | F41 |
| Số tail bug | Số tail bug lượt tìm ra. Chênh lệch giữa cấu hình chủ yếu nằm ở đây | `bench_score.py` | F41 |
| Bug key mới | Bug key chưa có trong pool, phải qua `upstream_check.py` rồi `bench_pool.py` mới được cộng | `bench_score.py` | F41 |
| Nghi vấn (`suspect`) | Bug key chỉ có reported finding `still_fails`, không có finding `fixed_upstream` nào cùng key. Báo riêng, không cộng | `bench_score.py` | F41 |
| Recall theo catalog | Số bug card bắt được (đạt khâu G8) trên tổng số bug card trong phạm vi lượt. Tách theo origin, aspect, defect class, mức tài liệu | `miss_attrib.py attrib` | F47 mục 2.6 |
| `found_alias` | Lỗi đã được báo trong lượt nhưng dưới bug key khác. `same_test`: một test kích hoạt card thuộc finding đã báo. `same_op`: card cùng operation, khác aspect được báo (yếu hơn). Không tính là bắt được, cũng không tính là bỏ sót | `miss_attrib.py` | F47 mục 2.1 |
| Precision (độ chính xác) | Số lỗi thật trên số reported finding (lấy mẫu 30 nếu quá 30). Grader session xếp mỗi finding là lỗi thật, lệch tài liệu, thiết kế có chủ ý hoặc không tái hiện. Chưa có script riêng | grader session | `docs/DESIGN.md` mục 4 (tầng 3) |
| Lỗi cài sẵn: chạm, kích hoạt, báo đúng | Chạm và kích hoạt: oracle của case chạy trên traffic (0 token). Báo đúng: judge mù khớp finding với lỗi cài sẵn, mỗi finding chấm `--passes` lần, khớp khi mọi lần cùng chỉ một lỗi. Tách theo nhóm chính hoặc thách thức và mức tài liệu | `blind_grade.py` | `docs/DESIGN.md` mục 4 (tầng 4) |

## 4. Độ đo chẩn đoán

| Độ đo | Định nghĩa | Tính bằng | Nguồn |
| --- | --- | --- | --- |
| Miss cause | Với mỗi cặp (lượt, lỗi đã biết): khâu đầu tiên của detection funnel không đạt. G0 nguồn, G1 phạm vi, G2 nhắm tới, G3 luật, G4 thực thi, G5 chạm, G6 kích hoạt, G7 nhận ra, G8 giữ được. Lỗi đạt G8 là bắt được; không xác định được thì `unknown` kèm lý do | `miss_attrib.py attrib` | F47 mục 2.1 |
| Nhãn phụ | Lý do rơi ở một khâu: mức tài liệu (G0), `rule_unit` hay `generic` (G3), yêu cầu kích hoạt chưa đáp ứng (G6), lý do không nhận ra như `no_assertion`, `accepted_behavior` (G7), lý do bị loại như `reviewer_rejected` (G8) | `miss_attrib.py` | F47 mục 2.2 |
| Tỷ lệ tìm thấy (`found_rate`) | Với mỗi lỗi: số lượt tìm thấy trên số lượt có lỗi đó trong phạm vi | `miss_attrib.py compare` | F47 mục 2.6 |
| Miss ổn định, miss lẫn khâu | Miss ổn định: mọi lượt đều rơi lỗi đó ở cùng một khâu, cho thấy lỗi cấu trúc (sửa prompt, kit, Analyst). Miss lẫn khâu (ngẫu nhiên): các lượt rơi ở khâu khác nhau, cho thấy do budget hoặc dao động | `miss_attrib.py compare` | F47 mục 2.6 |

Báo cáo chia hai lớp: lớp riêng `eval/private/<case>/miss/<run>/` (chỉ grader session đọc) và lớp chung `eval/results/<run>/<case>/miss-summary.{json,md}` (chỉ số đếm).

## 5. Độ phủ

| Độ đo | Định nghĩa | Tính bằng | Nguồn |
| --- | --- | --- | --- |
| Operation có 2xx | Tỷ lệ operation trong spec có ít nhất một response 2xx trong traffic. Tách traffic của agent và của probe theo User-Agent | `process_metrics.py`, `qadept coverage` | `docs/DESIGN.md` mục 4 (tầng 1), F24 |
| Operation có kết luận | Tỷ lệ operation có ít nhất một unit đã kết luận | `qadept coverage` | F24 |
| Ma trận area × aspect | Số unit theo trạng thái (`passed`, `defect`, `inconclusive`, `blocked`, `dropped`, `stale`, chưa làm) cho từng ô area × aspect | `qadept coverage`, campaign summary | F24, F45 |
| Độ phủ code | Line và branch của các module xử lý API, đo bằng `coverage.py` nạp vào service. Chỉ dùng trong eval. Công cụ còn ở repo cũ, chưa phục hồi | chưa có | `docs/DESIGN.md` mục 4 |

Độ phủ dùng để chẩn đoán, không dùng làm tiêu chí đạt.

## 6. Chi phí và công người

| Độ đo | Định nghĩa | Tính bằng | Nguồn |
| --- | --- | --- | --- |
| Chi phí (API key) | USD do relay báo, cộng token. Tách theo role, area, session lỗi | `sessions.cost_usd`, `qadept progress` | F24 |
| Chi phí (subscription) | Số session, phút làm việc, số session song song. Không có USD | ledger | `docs/arch/10-observability-eval.md` mục 3 |
| Chi phí đơn vị | USD mỗi unit đã kết luận, USD mỗi finding accepted, USD mỗi bug key | F24, F47 | F24, F47 mục 2.6 |
| Phần chi lãng phí | USD của session lỗi, và của unit kết thúc `blocked` hoặc `inconclusive` | ledger | F24, F47 mục 2.6 |
| Công người | Số mục trong human queue (decision mức C và D) | ledger | `docs/arch/10-observability-eval.md` mục 5 |

## 7. Chất lượng Reviewer

| Độ đo | Định nghĩa | Tính bằng | Nguồn |
| --- | --- | --- | --- |
| Bắt test yếu | Trên ledger có unit cài sẵn test yếu (`planted.json`): unit cài sẵn được xếp `weak` là bắt đúng (tp), bỏ qua là sót (fn); unit không cài mà bị xếp `weak` là fp | `score_planted.py` | F15 mục 5 |
| Bắt finding sai | Trên ledger có finding sai cài sẵn: finding cài sẵn bị `reject` là bắt đúng; finding thật bị `reject` là loại nhầm | `score_planted.py` | F15 mục 5 |
| Lỗi thật bị bỏ (`missed_by_review`) | Bug key có finding `fixed_upstream` nhưng không ở trạng thái báo (`rejected`, `merged`, `returned`, `draft`), và không có reported finding nào khác cùng key trong lượt | `bench_score.py` | F41 |

## 8. So cấu hình

| Độ đo | Định nghĩa | Tính bằng | Nguồn |
| --- | --- | --- | --- |
| Hiệu trung bình | Trung bình số bug key của nhóm so với nhóm đầu, kèm khoảng (min, max) | `bench_score.py` | F41 |
| Khoảng tin 90% | Khoảng tin bootstrap của hiệu trung bình. Khoảng chứa 0 thì chưa kết luận | `bench_score.py` | F41 |
| Hiệu theo area (`paired_area_diff`) | Hiệu số bug key theo từng area, ghép cặp giữa hai nhóm | `bench_score.py` | F41 |

**Nhiễu đã đo** (F41, 3 lượt hiệu chỉnh trên 6 area Mealie): khoảng ±2,6 bug key ở mức tin 90%. Mỗi bên cần ít nhất 3 lượt; chênh lệch dưới khoảng 3 bug key giữa hai lượt đơn không đọc được.
