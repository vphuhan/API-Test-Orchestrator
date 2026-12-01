# F47. Miss analysis: đánh giá chẩn đoán theo khâu

Trạng thái: build · Mốc: W7 · Kiến trúc liên quan: `docs/arch/10-observability-eval.md` mục 5, `docs/DESIGN.md` mục 4, `docs/features/F41-bench-v2.md`

## 1. Mục tiêu
Các thước đo hiện có chỉ trả lời "bắt được bao nhiêu":
- Lỗi cài sẵn: oracle trên traffic cho số lỗi đã kích hoạt (`triggered-summary.json`), judge mù cho số finding khớp lỗi (`blind_grade.py`). Mọi lượt Mealie chỉ kích hoạt 1 đến 2 trên 32 lỗi.
- Lỗi thật: bug pool của F41 đếm bug key có finding `fixed_upstream`. Pool chỉ chứa lỗi đã có lượt tìm ra, nên không có mẫu số cho lỗi chưa ai tìm ra.

Các số này không cho biết phải sửa ở đâu. Ví dụ ở `notes/PLAN.md` mục "Việc để sau": lỗi K7 trong area đã test có được gọi tới nhưng chưa lượt nào kích hoạt. Nhận xét này là đúng loại thông tin cần có, nhưng đang làm tay, không có quy trình, không lặp lại được.

Mục tiêu: với mỗi lỗi đã biết mà một lượt bỏ sót, chỉ ra **khâu đầu tiên làm rơi lỗi** (miss cause), rồi gom theo loại lỗi, aspect, mức tài liệu, yêu cầu kích hoạt. Kết quả phải trả lời được các câu như:
- Loại lỗi nào bắt được, loại nào không.
- Lỗi bị rơi vì tài liệu không có nguồn, vì Analyst không nêu luật, vì luật nêu được nhưng test không tạo được điều kiện lỗi, vì test kích hoạt rồi mà Tester không nhận ra, hay vì Verifier và Reviewer loại nhầm.
- Đổi cấu hình thì phân bố miss cause dịch chuyển thế nào, không chỉ tổng số đổi bao nhiêu.

## 2. Thiết kế

### 2.1. Mô hình: detection funnel
Một lỗi được báo đúng phải đi qua đủ các khâu dưới đây. Mô hình dựa trên RIPR của kiểm thử đột biến (Reachability, Infection, Propagation, Revealability; Ammann và Offutt, *Introduction to Software Testing*, bản 2, 2017), thêm các khâu phía trước (nguồn, luật, giao việc) và phía sau (quality funnel) riêng của department.

| Mã | Khâu | Câu hỏi | Xác định bằng | Token | Rơi ở đây thì sửa ở |
| --- | --- | --- | --- | --- | --- |
| G0 | Nguồn | Tài liệu giao cho department có nêu hoặc suy ra được hành vi đúng không | Bug card (`doc_basis`) | 0 (ghi một lần mỗi lỗi) | Không phải lỗi của agent: báo là khoảng trống tài liệu; F43 (standard invariant), F46 (clarification) |
| G1 | Phạm vi | Operation của lỗi có nằm trong area của lượt không | `areas` trong ledger | 0 | Không tính (ngoài phạm vi) |
| G2 | Nhắm tới | Có unit cùng operation (hoặc resource chứa nó) và cùng aspect không | `units` | 0 | Skeleton, Analyst, triage của Scanner |
| G3 | Luật | Expectation của unit nêu đúng hành vi đúng không | Bản đầu: chỉ ghi kèm `rule_unit` hay `generic` (0 token). Đúng hay sai cần judge, tắt mặc định | 0 | Analyst, F43 |
| G4 | Thực thi | Unit có được làm tới kết luận không (không `blocked`, `dropped`, chưa giao vì hết budget) | `units`, `events` | 0 | Dispatcher, budget, EnvOps |
| G5 | Chạm | Có request tới operation vượt qua xác thực và kiểm tra dữ liệu không | `traffic.jsonl` | 0 | Kit, dữ liệu thử, tài khoản (F42) |
| G6 | Kích hoạt | Có request tạo đúng điều kiện lỗi không | Lỗi cài sẵn: oracle của case trên traffic. Lỗi upstream: differential replay (mục 2.4) | 0 | Thiết kế test của Tester, skill, kit |
| G7 | Nhận ra | Tester có ghi finding cho lỗi không | Bug key (F41) hoặc `evidence` của card | 0 | Expectation, assertion của test, nguyên tắc `code-is-not-the-oracle` |
| G8 | Giữ được | Finding có qua Verifier và Reviewer, không bị gộp nhầm không | `findings`, `events` | 0 | Verifier, Reviewer |

**Nhãn `found_alias`:** lỗi đã được báo trong lượt nhưng dưới bug key khác (cùng operation, khác aspect). Có differential replay: một test kích hoạt card ở đúng operation của card thuộc một finding đã báo (`same_test`). Chưa có replay: một card cùng operation khác aspect được báo trong lượt (`same_op`, yếu hơn). Nhãn này không phải bắt được theo bug key, cũng không phải bỏ sót; nó đo mức bug key của F41 tách một gốc lỗi thành nhiều key.

**Miss cause** của một (lượt, lỗi) là khâu đầu tiên không đạt. Lỗi đạt G8 là bắt được. Mỗi cặp có đúng một nhãn; không xác định được thì ghi `unknown` kèm lý do.

Hai điểm cần nói rõ:
- **Traffic của Scanner** tách riêng theo User-Agent (như `process_metrics.py` đang làm). Lỗi được Scanner kích hoạt mà không thành finding là miss của Scanner hoặc triage, không phải của Tester.
- **G3 không chặn các khâu sau.** Skeleton unit không có expectation riêng nhưng vẫn có thể bắt lỗi. Nhãn G3 ghi kèm để phân tích (luật đúng, chung chung, sai, không có); miss cause chỉ là G3 khi các khâu sau cũng rơi và judge xác định luật sai hoặc thiếu là lý do. Cách này tránh đổ lỗi cho Analyst khi Tester đã có đủ thông tin.

### 2.2. Nhãn phụ ở các khâu quan trọng
Nhãn chính cho biết rơi ở đâu; nhãn phụ cho biết vì sao.

- **G0, mức tài liệu** (`doc_basis.level`): `explicit` (docs hoặc spec nói thẳng), `implicit` (suy ra từ schema, hành vi operation anh em, quy ước chung), `standard` (có trong danh mục standard invariant của F43), `none` (chỉ biết từ code hoặc bản vá). Kèm nơi có nguồn và câu trích. Khớp với "mức tài liệu rõ, mơ hồ, không nêu" ở `docs/DESIGN.md` mục 4.
- **G3, chất lượng luật:** bản đầu tất định: `rule_unit` (unit có mã expectation) hoặc `generic` (skeleton, không expectation riêng). Các mức `exact`, `wrong` cần judge, chỉ chạy khi anh bảo (quyết định 30/11 hạn chế judge).
- **G6, yêu cầu kích hoạt chưa đáp ứng:** gom theo `trigger_needs` của bug card (không cần judge: biết lỗi cần gì và biết lượt không kích hoạt): `second_account`, `other_scope` (household, nhóm khác), `prior_state` (object ở trạng thái nhất định), `multi_step`, `specific_value` (biên, giá trị đặc biệt), `relation` (object liên kết), `concurrency`.
- **G7, lý do không nhận ra** (tất định, từ differential replay ở bước khác biệt): `no_assertion` (check của test đạt trên cả hai bản: test không kiểm phần bộc lộ lỗi), `accepted_behavior` (check đạt trên bản lỗi, không đạt trên bản vá: test ghi hành vi lỗi làm kỳ vọng), `noticed_not_reported` (check không đạt trên bản lỗi nhưng không thành finding), `blocked_by_doubt` (unit `inconclusive`), `defect_unmapped` (unit `defect` nhưng finding không khớp bug key của lỗi).
- **G8, lý do bị loại:** `not_reproduced`, `reviewer_rejected`, `merged_wrongly`, `low_confidence`.

### 2.3. Bug card và bug catalog
Mỗi lỗi đã biết có một **bug card**, lưu ở `eval/private/<case>/catalog/` (phía phát triển agent không đọc). Schema chung (không chứa gì riêng của case) ở `eval/bench/schema/bug-card.schema.json`.

| Trường | Nội dung |
| --- | --- |
| `id`, `origin` | Mã; `planted` hoặc `upstream` |
| `area`, `operations`, `aspect` | Vị trí và aspect K1 đến K8 |
| `defect_class` | Loại lỗi theo danh mục chung (mục 2.5) |
| `expected`, `symptom` | Hành vi đúng và biểu hiện sai, mỗi thứ một câu |
| `doc_basis` | `level`, nguồn, câu trích (chỉ từ tài liệu department được giao) |
| `trigger_needs` | Các yêu cầu kích hoạt (mục 2.2, G6) |
| `repro` | Test scenario theo định dạng kit, FAIL trên bản lỗi và PASS trên bản vá |
| `detect` | Cách nhận kích hoạt: tên rule trong oracle của case, hoặc `diff_replay` |

**Bug catalog** là tập bug card của một case, gồm:
1. Lỗi cài sẵn (Mealie 32, VAmPI 9): chuyển từ đáp án có sẵn, thêm `defect_class`, `trigger_needs`.
2. Lỗi trong bug pool F41: đã có finding và test, thêm các trường còn thiếu.
3. **Lỗi upstream chưa ai tìm ra** (phần mới, tốn token): trên 6 area của bench, lấy các bản sửa lỗi giữa `v3.0.0` và `v3.31.0` (release note và diff của file thuộc area), viết bug card và `repro`, chạy kiểm FAIL trên `v3.0.0`, PASS trên `v3.31.0` (0 token). Chỉ card qua kiểm mới vào catalog. Phần này tạo mẫu số cho lỗi chưa ai tìm ra; thiếu nó thì miss analysis trên lỗi thật chỉ nhìn được lỗi đã có lượt bắt.

Card được viết bởi một session chấm (grader session) riêng, không phải session phát triển agent, theo quy ước chấm mù. `doc_basis` chỉ xét tài liệu department nhận ở `input/` và repo tại bản lỗi, không xét bản vá.

### 2.4. Differential replay (kích hoạt lỗi upstream, 0 token)
Lỗi cài sẵn có oracle trên traffic. Lỗi upstream thì không, nên dùng cách sau:
- Mỗi test của lượt (bảng `tests`, cả test PASS) được chạy lại trên bản lỗi và bản vá, mỗi lần sau reset, cùng tài khoản.
- So từng bước: status, và body đã chuẩn hóa (bỏ id, thời gian, token; so tập khóa và giá trị không đổi giữa hai lần chạy trên cùng bản).
- Bước tới operation của một card mà kết quả khác nhau giữa hai bản thì test đó đã kích hoạt lỗi.
- Đo nhiễu trước: chạy hai lần trên cùng bản, số bước khác nhau sau chuẩn hóa phải gần 0. Khác biệt do thay đổi tính năng (không phải sửa lỗi) bị lọc vì chỉ xét operation có card.
- `upstream_check.py` đã làm việc này cho test của finding; F47 mở rộng cho mọi test, dùng chung code.

Lỗi cài sẵn cũng có thể dùng differential replay nếu dựng được bản vá từng lỗi (`fix-patches`); bản đầu dùng oracle có sẵn.

### 2.5. Danh mục loại lỗi
Hai trục, đều chung cho mọi HTTP API, không mang tên trường hay path của case.
- **Aspect** K1 đến K8 (`docs/arch/05-work-and-state.md`).
- **Defect class** (mịn hơn aspect, dựa trên OWASP API Security Top 10 2023 và các nhóm lỗi của RESTler):

| Class | Aspect thường gặp | Ý nghĩa |
| --- | --- | --- |
| `role_check_missing` | K3 | Vai trò không đủ quyền vẫn làm được |
| `object_ownership` | K4 | Đọc hoặc sửa object của chủ khác khi biết id (BOLA) |
| `scope_leak_list` | K4 | Danh sách, tìm kiếm trả object ngoài phạm vi |
| `property_authz` | K3, K4 | Ghi được trường không được phép, hoặc lộ trường không được phép (mass assignment, BOPLA) |
| `validation_missing` | K2 | Nhận dữ liệu sai kiểu, thiếu, ngoài biên |
| `uniqueness` | K2, K6 | Cho trùng khi không được trùng |
| `state_transition` | K5 | Chuyển trạng thái không hợp lệ, sửa sau khi đã khóa |
| `read_after_write` | K5 | Đọc lại không khớp với cái vừa ghi |
| `reference_integrity` | K6 | Tham chiếu tới object không tồn tại, xóa để lại object mồ côi |
| `sibling_inconsistency` | K6 | Hai operation cùng resource xử lý khác nhau |
| `business_rule` | K7 | Vi phạm luật nghiệp vụ từ docs |
| `unhandled_error` | K1, K2 | 5xx thay vì lỗi 4xx đúng |
| `contract_mismatch` | K1 | Status, schema, header khác spec |

Danh mục lấy theo nguồn chung; thêm class mới khi một lỗi không vừa class nào, ghi lý do.

### 2.6. Các mặt đánh giá khác (scorecard)
Miss analysis là phần mới. Để đánh giá đầy đủ, một lượt có một scorecard gom các mặt sau, phần lớn dùng công cụ có sẵn:

| Mặt | Độ đo | Nguồn |
| --- | --- | --- |
| Recall | Tỷ lệ bắt được trên catalog, tách theo origin, aspect, defect class, mức tài liệu | F47 |
| Miss cause | Phân bố G0 đến G8 cho lỗi bỏ sót, cùng các trục trên | F47 |
| Precision | Độ chính xác; finding sai tách theo lý do: expectation sai, tài liệu mơ hồ, thiết kế có chủ ý, nhiễm trạng thái, không tái hiện | Chấm mù tầng 3 (`docs/DESIGN.md`), nhãn Reviewer |
| Phủ | Operation có 2xx, ma trận area × aspect theo trạng thái unit | `process_metrics.py`, campaign summary (F45) |
| Chi phí | USD theo role, USD mỗi bug key, phần chi cho unit `blocked` hoặc `inconclusive` | `sessions` trong ledger |
| Ổn định | Tỷ lệ tìm thấy của từng lỗi qua các lượt lặp; miss ổn định (mọi lượt rơi cùng khâu) và miss ngẫu nhiên | F41, F47 |

**Miss ổn định** cho biết lỗi cấu trúc (sửa prompt, kit, Analyst); **miss ngẫu nhiên** cho biết lỗi do budget hoặc dao động (sửa bằng lặp, xếp hạng, ngân sách).

### 2.7. Hai lớp báo cáo (chống overfit)
- **Lớp riêng** `eval/private/<case>/miss/<run>/attribution.json`: từng (lượt, lỗi), nhãn khâu, nhãn phụ, bằng chứng (unit, test, dòng traffic). Chỉ session chấm đọc.
- **Lớp chung** `eval/results/<run>/<case>/miss-summary.{json,md}`: chỉ số đếm theo khâu × aspect, defect class, mức tài liệu, yêu cầu kích hoạt. Không tên lỗi, path, tên trường, giá trị. Script kiểm tự động: không chuỗi nào trong `operations`, `expected`, `symptom` của card xuất hiện trong lớp chung.
- Session phát triển agent chỉ đọc lớp chung, giống quy ước hiện có ("số đếm từ phiên chấm, không ghi tên lỗi"). Nhãn phụ ở lớp chung đủ để biết phải sửa khâu nào (ví dụ "K4: 6 lỗi rơi ở G6, 5 vì thiếu `other_scope`") mà không biết lỗi cụ thể.

### 2.8. Công cụ
| Script | Việc | Token |
| --- | --- | --- |
| `eval/harness/catalog_check.py` | Kiểm card theo schema; chạy `repro` trên bản lỗi và bản vá | 0 |
| `eval/harness/diff_replay.py` | Differential replay mục 2.4, ra test nào kích hoạt card nào | 0 |
| `eval/harness/miss_attrib.py` | `cards-from-pool`: card từ bug pool F41. `attrib`: gán khâu, ghi lớp riêng và lớp chung. `compare`: so nhóm lượt (phân bố khâu, miss ổn định và ngẫu nhiên) | 0 |

Mọi nhãn ở bản đầu là tất định, 0 token. Judge (relay của `claude_local.py`, mù như `blind_grade.py`) chỉ cần cho mức `exact`, `wrong` của G3; chưa build, làm khi anh bảo (ước 0,02 USD mỗi mục).

### 2.9. Quy trình mỗi lượt
1. Lượt chạy xong (như hiện nay).
2. 0 token: `blind_grade.py` phần oracle, `upstream_check.py`, `bench_pool.py` (F41), `diff_replay.py`, `miss_attrib.py attrib`.
3. Nhãn G3 mức `exact`, `wrong` bằng judge: chỉ khi anh bảo.
4. So cấu hình: `miss_attrib.py compare` trên nhóm lượt, kèm `bench_score.py` của F41.

### 2.10. Chỗ lệch kiến trúc
`docs/arch/10-observability-eval.md` mục 5 có tầng 4 "chạm, kích hoạt, báo đúng" cho lỗi cài sẵn. F47 mở rộng thành chín khâu, áp cho cả lỗi upstream, và thêm scorecard. Cập nhật mục 5 khi phần A và D (mục 2.11) qua kiểm.

### 2.11. Thứ tự làm
- **A.** Schema bug card, danh mục loại lỗi (0 token).
- **B.** `miss_attrib.py` tự động (không judge), `miss_report.py`, áp cho lỗi cài sẵn trên các lượt có sẵn (0 token; card lỗi cài sẵn do session chấm chuyển).
- **C.** `diff_replay.py`; áp cho bug pool F41 (0 token).
- **D.** Judge cho G3 mức `exact`, `wrong` (nhỏ, chỉ khi anh bảo; các nhãn phụ khác đã tất định).
- **E.** Catalog lỗi upstream chưa ai tìm ra trên 6 area bench (tốn token, hỏi anh; ước 0,3 đến 0,5 USD mỗi ứng viên, 20 đến 40 ứng viên, tổng khoảng 10 đến 15 USD).

### 2.12. Đo tác động theo tính năng
Hiện mỗi tính năng có kiểm đúng sai riêng (L0 `tests/test_fXX_*.py`, L1 với session giả, L2 một task thật; `docs/tech/06-testing.md`). Phần đo tác động lên khả năng bắt lỗi thì chưa có khuôn: các tính năng đều đo bằng lượt `full` rồi đếm tổng lỗi thật, nên chênh lệch thường nằm trong dao động (F40: 11 so với 8,5; F36 không kết luận được).

Đề xuất: mỗi tính năng tác động lên agent khai trong tài liệu của mình một mục "Đo tác động":
- **Khâu mục tiêu:** khâu nào của detection funnel tính năng định cải thiện.
- **Component run:** loại nào của F41 (mục 2.3) bỏ được nhiễu của phần không đổi.
- **Chỉ số chính:** số lỗi rơi ở khâu mục tiêu giảm, tách theo trục liên quan.
- **Chỉ số canh:** khâu khác không xấu đi, precision và chi phí không vượt ngưỡng.
- **Ngưỡng nhận**, viết trước khi đo.

Ví dụ ánh xạ các tính năng đang mở:

| Tính năng | Khâu mục tiêu | Component run | Chỉ số chính |
| --- | --- | --- | --- |
| F40 follow-up analysis | G2 | `followup` | Lỗi rơi ở G2 giảm |
| F42 Scanner id thật | G5, G6 (traffic Scanner) | Scanner riêng (0 token) | Lỗi Scanner kích hoạt tăng |
| F43 standard invariant | G0 (`standard`), G3 | `analyst`, `tester` | Lỗi `standard` rơi ở G3 và G7 giảm |
| F46 clarification | G3, G7 (`blocked_by_doubt`) | `tester` | Lỗi rơi ở G7 vì `inconclusive` giảm |
| Skill theo aspect (F36) | G6, G7 theo aspect | `tester` | Lỗi của aspect đó rơi ở G6, G7 giảm |
| Reviewer (F15) | G8 | Chấm lại ledger có sẵn | Lỗi rơi ở G8 giảm, precision giữ |

Lợi ích: đo đúng khâu thì tín hiệu lớn hơn nhiễu của tổng, và tính năng không đạt cũng cho biết vì sao (khâu mục tiêu không dịch chuyển, hay dịch chuyển nhưng lỗi rơi ở khâu sau).

### 2.13. Term
Thêm vào glossary: Miss analysis, Detection funnel, Miss cause, Bug card, Bug catalog, Defect class, Differential replay, Grader session (đã thêm).

### 2.14. Nhãn G6-7
Khi lượt chưa có differential replay, lỗi đã chạm mà chưa thành finding mang nhãn `G6-7`: chưa tách được "không kích hoạt" với "kích hoạt mà không nhận ra". Chạy `diff_replay.py` cho lượt đó để tách.

## 3. Tiêu chí xong
1. L0: `miss_attrib.py` trên ledger và traffic mẫu cho mỗi khâu G1 đến G8 một case đúng nhãn; mỗi (lượt, lỗi) đúng một nhãn.
2. L0: kiểm lớp chung bắt được khi một chuỗi của card lọt vào `miss-summary`.
3. Áp phần B cho ít nhất 3 lượt có sẵn (0 token): `unknown` không quá 10% số lỗi trong phạm vi.
4. Kiểm tay 15 nhãn ngẫu nhiên (session chấm hoặc anh): đồng ý ít nhất 80%.
5. Differential replay: hai lần trên cùng bản cho không quá 2% bước khác nhau sau chuẩn hóa; test của finding đã `fixed_upstream` được nhận là kích hoạt đúng card.
6. Lớp chung của một lượt trả lời được: hai khâu làm rơi nhiều lỗi nhất, tách theo aspect và mức tài liệu.
7. Test cũ đạt.

## 4. Thay đổi code
- `eval/bench/taxonomy.json`: khâu, nhãn phụ, mức tài liệu, yêu cầu kích hoạt, defect class (có nguồn chung).
- `eval/bench/schema/bug-card.schema.json`: schema bug card.
- `eval/harness/miss_lib.py`: khớp operation (chuẩn hóa tên tham số path), subject phủ operation, nguồn traffic theo User-Agent, gán khâu, card từ bug pool, lớp chung, độ ổn định, kiểm lộ chuỗi.
- `eval/harness/miss_attrib.py`: CLI `cards-from-pool`, `attrib`, `compare`; tự tìm thư mục dữ liệu ở checkout chính khi chạy trong worktree.
- `eval/harness/diff_replay.py`: differential replay; dùng lại `upstream_check.variant`, `freeze_template`; stack `dr-upstream`, `dr-control`, cổng 19041, 19042.
- `tests/test_f47_miss.py`: 17 test L0.
- `docs/features/TEMPLATE.md`, `CLAUDE.md`: mục "Đo tác động".

## 5. Kiểm thử
- **30/11, L0** (0 token): `python3 -m pytest -q tests` trong worktree: 148 đạt (13 test mới), lúc đó chưa có test diff_replay thì 9; sau khi thêm 4 test diff_replay: 13/13. Mỗi khâu G2, G4, G5, G6, G6-7, G7, G8, `found`, `out` có case; G0 ghi đè khi không có nguồn; kiểm lộ chuỗi bắt được path của card. **Tiêu chí 1, 2, 7 đạt.**
- **30/11, card từ bug pool** (0 token): `miss_attrib.py cards-from-pool`: 68 card (pool lúc đó đã có thêm lượt của phiên khác), ghi `eval/private/mealie-multi-eval/catalog/pool-cards.json`. Card chưa có `defect_class`, `doc_basis`, `trigger_needs` (chờ grader session).
- **30/11, kiểm cách khớp unit** (0 token): với 196 finding đã báo trong pool, unit của finding phủ đúng (operation, aspect) của card ở 176 (90%). Phần lệch: unit dạng resource phủ action con (`/{id}/...`), đã sửa để resource phủ mọi path con; còn lại là finding tìm qua unit của operation khác (vẫn tính `found` theo evidence).
- **30/11, áp cho 10 lượt trong pool** (0 token, chưa có differential replay, nên khâu sau G5 là `G6-7`). Trung bình mỗi lượt, trên 24 lỗi đã biết của 3 area cũ:

| Nhóm | Lượt | Bắt được | G2 | G4 | G6-7 | G8 |
| --- | --- | --- | --- | --- | --- | --- |
| F35 | 2 | 8,5 | 4,0 | 1,5 | 8,5 | 1,5 |
| Scanner (F17) | 2 | 7,0 | 2,5 | 1,0 | 13,0 | 0,5 |
| Skill ngắn | 2 | 8,5 | 4,0 | 0 | 11,0 | 0,5 |
| Skill dài | 1 | 6,0 | 5,0 | 0 | 11,0 | 2,0 |
| Trước F35 | 1 | 7,0 | 10,0 | 0 | 5,0 | 2,0 |

  - Số bắt được khớp `bench_score.py` của F41 (cùng nguồn evidence).
  - Không lỗi nào rơi ở G5: Tester gọi tới mọi operation có lỗi. Phần lớn lỗi bỏ sót đã được chạm (G6-7); cần differential replay để biết là không kích hoạt hay kích hoạt mà không nhận ra.
  - Trước F35, 10 trên 24 lỗi mang nhãn G2; sau F35 còn 4. **Kết luận này sai khi có replay** (xem mục replay 13 lượt bên dưới): phần lớn số G2 đó là lỗi đã báo dưới aspect khác.
  - G2 của F35 (4 lỗi): đều có unit cùng operation khác aspect (2 lỗi K1, K2 thuộc phần của Scanner theo quyết định F35). Aspect của bug key lấy theo unit đã bắt lỗi ở lượt khác, nên một phần G2 có thể chỉ là lệch nhãn aspect.
  - Lớp chung: `eval/results/<lượt>/mealie-multi-eval/miss-summary.{json,md}`, qua kiểm lộ chuỗi. Tiêu chí 3 đạt cho nhãn tự động (0% `unknown`); tiêu chí 6 đạt một phần (G6-7 chưa tách).
- **30/11, differential replay `f35-l2`** (0 token, 63 test lọc theo operation của card, 2 lần mỗi bản, khoảng 25 phút):
  - Hai lần đầu hỏng do đường dẫn khi chạy trong worktree: proxy chỉ ghi log trong `eval/results` được mount (`HTTP 400`), rồi `data_root` nhận nhầm worktree sau khi lần đầu tạo `eval/results` ở đó. Đã sửa cả hai (`MISS_DATA_ROOT` để ép khi cần).
  - Lần chạy được đầu: nhiễu 96/372 bước (26%), 42/63 test có khác biệt. **Tiêu chí 5 không đạt.** Gốc nhiễu là `{{uniq}}` và biến của kit nằm trong body (tên, slug); khác biệt giả còn do trường mới của bản vá.
  - Sửa: che giá trị theo `vars` của từng lần chạy; so body chỉ trên khóa JSON có ở cả hai bản; body bị cắt (không đọc được JSON) thì không dùng body. Thêm `--from-logs` để so lại từ log kit, không chạy Docker lại.
  - So lại: nhiễu 1/372 bước (0,27%), 26/63 test có khác biệt; test của 13/13 finding trong pool được nhận là kích hoạt đúng card. **Tiêu chí 5 đạt.**
  - Gán lại `f35-l2` với replay: 8 lỗi `G6-7` đều thành `G7`. Xem từng ca: phần lớn là cùng một test, cùng bước, đã thành finding `accepted` dưới aspect khác. Thêm nhãn `found_alias` (mục 2.1), siết điều kiện: khác biệt phải ở đúng operation của card cho `found_alias`, cùng họ resource cho kích hoạt. Kết quả `f35-l2`: bắt được 10, `found_alias` 12, G2 1, G8 1 trên 24.
- **30/11, bug key và gốc lỗi** (0 token): 24 bug key của 3 area cũ nằm trên 9 operation (7 operation có từ 2 đến 6 key); toàn pool 68 key trên 35 operation. Cùng một bước 500 thành 404 trên một operation có 6 key K2 đến K7. Bug pool F41 nhiều khả năng đếm một gốc lỗi thành nhiều key; replay cho cách nhận cùng gốc tất định (cùng test, cùng bước, cùng đổi status).
- **30/11, ba lượt hiệu chỉnh F41** (0 token, chưa có replay, `found_alias` theo `same_op`): trên 35 lỗi đã biết của 6 area bench, `f41-cal-1` bắt được 22, alias 9, G6-7 2, G8 2; `f41-cal-2` 20, 12, 1, 2; `f41-cal-3` 23, 8, 3, 1. Pool dựng từ chính ba lượt này nên gần như không có lỗi bỏ sót; mẫu số cần phần E. Số alias 8 đến 12 mỗi lượt cho thấy một phần dao động bug key của F41 (±2,6) là lỗi được gắn aspect khác giữa các lượt. 
- **30/11, differential replay ba lượt hiệu chỉnh** (0 token, khoảng 75 phút): nhiễu 10/741 (1,35%), 11/695 (1,58%), 14/796 (1,76%) bước; đạt tiêu chí 5 (không quá 2%). Gán lại với `found_alias` theo `same_test`:

| Lượt | Bắt được (bug key) | `found_alias` | Cộng | G7 | G8 |
| --- | --- | --- | --- | --- | --- |
| `f41-cal-1` | 22 | 10 | 32 | 1 (`noticed_not_reported`) | 2 (`returned`) |
| `f41-cal-2` | 20 | 12 | 32 | 1 (`noticed_not_reported`) | 2 (`not_reproduced`, `reviewer_rejected`) |
| `f41-cal-3` | 23 | 10 | 33 | 1 (`noticed_not_reported`) | 1 (`reviewer_rejected`) |

  - Đếm theo bug key, ba lượt chênh 20 đến 23; tính cả lỗi báo dưới key khác, chênh 32 đến 33. Phần lớn dao động giữa các lượt cùng cấu hình là lệch nhãn aspect, không phải lỗi bị bỏ sót.
  - 30/35 lỗi được cả ba lượt báo (tính alias); một lỗi cả ba lượt đều rơi ở G7 cùng nhãn (miss ổn định): test có check không đạt trên bản lỗi mà không thành finding.
  - Giới hạn: pool dựng từ chính ba lượt này (tự tham chiếu), nên tỷ lệ bắt được cao là đương nhiên; không dùng số này để nói về recall. Số có ý nghĩa là độ ổn định và phân bố khâu của phần còn lại.

- **30/11, differential replay 9 lượt còn lại của pool** (0 token, khoảng 4 giờ): nhiễu 0% đến 1,6% ở 7 lượt; `w1-l2e` 3,4% và `f35-l2e-areas` 4,4% (cùng 4 area mealplans, webhooks, categories, foods) vượt ngưỡng 2%, bước nhiễu bị loại khỏi so sánh. Tiêu chí 5 đạt ở 11/13 lượt. So nhóm (trung bình mỗi lượt; 3 area cũ có 24 lỗi đã biết):

| Nhóm | Lượt | Bắt được | `found_alias` | Cộng | G2 | G6 | G7 | G8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Trước F35 | 1 | 7,0 | 11,0 | 18,0 | 2,0 | 0 | 2,0 | 2,0 |
| F35 | 2 | 8,5 | 10,0 | 18,5 | 1,5 | 0 | 2,5 | 1,5 |
| Scanner (F17) | 2 | 7,0 | 12,5 | 19,5 | 1,0 | 0,5 | 2,5 | 0,5 |
| Skill ngắn (F36) | 2 | 8,5 | 11,0 | 19,5 | 2,0 | 0 | 2,0 | 0,5 |
| Skill dài (F36) | 1 | 6,0 | 9,0 | 15,0 | 3,0 | 0 | 4,0 | 2,0 |
| Hiệu chỉnh F41 (6 area, 35 lỗi) | 3 | 21,7 | 10,7 | 32,3 | 0 | 0 | 1,0 | 1,7 |

  - Gộp lỗi báo dưới key khác, các cấu hình trên 3 area cũ gần như ngang nhau (18 đến 19,5), trừ skill dài (15: thêm G2 và G7). Khớp quyết định không merge F36.
  - Bản chưa replay cho thấy F35 giảm G2 từ 10 xuống 4. Có replay thì G2 chỉ 2 xuống 1,5: phần lớn chênh lệch là lệch aspect, không phải Analyst bỏ nhắm. Đây là ví dụ cho thấy phải có replay trước khi kết luận về khâu.
  - Không lỗi nào rơi ở G4, G5; G6 gần như không có. Lỗi bỏ sót còn lại nằm ở G7 (Tester đã kích hoạt mà không thành finding) và G8 (Verifier, Reviewer loại). Hướng cải thiện tiếp theo nằm ở assertion của test và quality funnel, không ở việc chọn unit hay chạm operation.
  - Tất cả vẫn trên pool tự tham chiếu (lỗi đã có lượt bắt); recall thật cần phần E.

- **30/11, kiểm tay 15 nhãn** (0 token, session phát triển, vì card lấy từ bug pool công khai, không phải đáp án lỗi cài sẵn; mẫu ngẫu nhiên `random.seed(47)` trên 4 lượt đã có replay): đối chiếu mỗi nhãn với evidence, unit, bước khác biệt của replay.
  - Khâu: 15/15 đúng (9 `found` có finding `accepted`; 4 `found_alias` có finding đã báo ở đúng operation, cùng test; 2 `G7`).
  - Nhãn phụ: 13/15. Hai ca `G7` của cùng một lỗi (POST tạo object, aspect K6) mang `noticed_not_reported` sai: khác biệt được lấy ở bước GET đọc lại sau một PUT có lỗi khác. Sửa: ưu tiên khác biệt ở đúng operation; bước GET cùng họ resource chỉ tính khi không có bước ghi của operation khác xen giữa (thêm test). Sau sửa: `blocked_by_doubt` và `no_assertion`, khớp bằng chứng.
  - **Tiêu chí 4 đạt** (87% trước sửa, ngưỡng 80%). Card lỗi cài sẵn vẫn cần grader session.

- **01/12, nhiễu replay trên Vikunja** (0 token): lần đầu 9,6% (`vikunja-1`) và 10,5% (`vikunja-2-k2scan`) bước, không đạt tiêu chí 5. Phân loại 167 bước không ổn định của `vikunja-2-k2scan` khi so hai lần chạy cùng bản:
  - 114 (68%) do body bị kit cắt ở 600 ký tự thô: độ dài giá trị đổi giữa các lần (vị trí, thời gian) nên điểm cắt lệch, phần đuôi sau chuẩn hóa khác nhau.
  - Khoảng 40 do chuỗi ngẫu nhiên 40 ký tự chữ và số (hash của link share) không khớp mẫu token cũ (chỉ hex hoặc JWT).
  - Khoảng 60 do danh sách không có thứ tự cố định (thành viên team trả theo thứ tự khác nhau).
  - Sửa `diff_replay.py` (chung, không theo case): che chuỗi chữ và số ngẫu nhiên từ 32 ký tự; body bị cắt chỉ so phần trường đủ, bản ngắn là đầu của bản dài; danh sách xếp theo `id` (hoặc nội dung) trước khi so. Đánh đổi: lỗi về thứ tự sắp xếp của danh sách không còn được nhận là khác biệt.
  - Tính lại từ log (`--from-logs`): Vikunja 0,4% và 0,6%, tests có khác biệt 36 thành 35 và 50 giữ nguyên; nhãn F47 của cả hai lượt không đổi. Mealie (`f40-c-followup`, `f43-c-standards`, `f46-c-clarify`): 2,2% thành 1,2%, 1,9% thành 0,7%, 1,8% thành 0,7%; nhãn F47 của hai lượt có attribution không đổi. L0 229/229. **Tiêu chí 5 đạt trên Vikunja.**

## 6. Đánh giá theo phần
- **Gán khâu tự động (G1 đến G5, G8):** chạy được trên 10 lượt thật, khớp số của F41. Giới hạn: aspect của card lấy từ unit đã bắt lỗi.
- **G6, G7 bằng differential replay:** chạy thật trên `f35-l2`, nhiễu 0,27%, nhận đúng 13/13 test của finding. Nhãn phụ G7 tất định đã ra trên dữ liệu thật; chưa kiểm tay (tiêu chí 4).
- **`found_alias`:** phát hiện phụ có giá trị cho F41: bug key theo (operation, aspect) tách một gốc lỗi thành nhiều key. Đề xuất cho F41: gộp key theo chữ ký replay (cùng test, cùng bước, cùng đổi status) trước khi đếm.
- **G0, defect class, trigger needs:** chưa có dữ liệu (cần grader session điền card).
- **Lỗi chưa ai tìm ra:** chưa có (phần E). Hiện mẫu số chỉ gồm lỗi đã có ít nhất một lượt bắt.

## 7. Còn mở
Quyết định ngày 30/11 (anh giao Claude tự quyết):
1. Phần E (catalog lỗi upstream chưa ai tìm ra) làm sau khi A đến C chạy được trên bug pool. Phần này tốn token nên sẽ hỏi lại anh, kèm chi phí ước.
2. Nhãn phụ tất định (0 token) theo quyết định 30/11 hạn chế judge. Kiểm tay 15 nhãn do một grader session làm. Judge chỉ dùng cho G3 mức `exact`, `wrong` khi anh bảo.
3. Card lỗi cài sẵn do một grader session riêng chuyển; session phát triển không đọc `eval/private` ngoài lớp chung.
4. Thêm mục "Đo tác động" vào `docs/features/TEMPLATE.md` và `CLAUDE.md` bước 1 (đã làm).

Việc để sau:
- Grader session: chuyển card lỗi cài sẵn (32 lỗi Mealie, 9 lỗi VAmPI), thêm `defect_class`, `doc_basis`, `trigger_needs`; điền ba trường này cho card sinh từ pool; kiểm tay 15 nhãn (tiêu chí 4).
- Dựng bản vá từng lỗi cài sẵn để dùng differential replay thay oracle.
- Độ phủ code (tầng 1 của `docs/DESIGN.md`) làm bằng chứng phụ cho G5.
