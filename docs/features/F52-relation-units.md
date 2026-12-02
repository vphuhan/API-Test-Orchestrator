# F52. Unit theo quan hệ giữa object

Trạng thái: không nhận (02/12) · Mốc: W4 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1, `docs/tech/03-contracts.md` mục 2

## 1. Mục tiêu

Bổ sung work unit cho các quan hệ mà Analyst và skeleton unit F12 có thể bỏ qua. Trong 5 bảng Mealie tổng hợp ở `research_notes/improvement-analysis-0212.md` ngày 02/12, nhóm có yêu cầu kích hoạt `relation` có 22/40 cặp card × lượt được báo đúng theo key hoặc alias và 8/40 rơi ở G2. Giả thuyết là chỉ rõ trường tham chiếu và biến thể kiểm sẽ giúp Tester nhắm tới đúng quan hệ.

## 2. Thiết kế

- Dùng `ref_fields` của F12 trên trường cấp đầu của request body của operation ghi. Đối chiếu tên trường đã bỏ hậu tố `Id` hoặc `Ids` với tên collection chuẩn hóa từ đường dẫn đọc object trong toàn bộ spec, kể cả area khác. Ghép tên đoạn path liên tiếp khi resource có tên nhiều từ. Nếu nhiều đích cùng tên, ưu tiên collection có POST rồi đường dẫn ngắn hơn. Bỏ qua khi không có đích, hai đích tốt nhất cùng hạng hoặc đích trùng collection của operation ghi. Tên trường là tín hiệu lập kế hoạch. Tester xác nhận quan hệ thực và luật từ nguồn dự án.
- Mỗi bộ operation, trường và resource đích có ba biến thể. K6 kiểm tham chiếu tới object chưa tồn tại, object ngoài phạm vi và object đã xóa. Biến thể ngoài phạm vi có thêm unit K4 vì aspect trên ledger là một giá trị. Khi hai unit cùng biến thể vào một task, Tester có thể dùng chung phép thử.
- Unit giữ subject là operation gốc, có `origin: relation`, mã ổn định theo cả trường, đích và biến thể, và `basis.relation` chứa bằng chứng từ spec, giả thuyết và nguồn chuẩn. Planner đưa unit mới sang `ready` như F12. Sắp xếp ổn định và áp trần cho cả hai aspect theo area. Chạy tiếp với cùng cấu hình không tạo bản trùng.
- Cấu hình `relation_units.enabled` mặc định tắt. `relation_units.max_per_area` mặc định 4 và phải là số nguyên dương. Harness có `--relation-units` và `--relation-max-per-area`. Áp dụng aspect đang bật. Khi đo cả hai aspect, dùng cấu hình có K4 và K6.
- Kỳ vọng chung: quan hệ đòi hỏi đích hợp lệ không được lưu tham chiếu treo. Tham chiếu sang object ngoài phạm vi phải tuân luật truy cập trên object đích (OWASP API1:2023, S09). Sau khi xóa, quan hệ đòi hỏi đích còn hiệu lực không được sử dụng lại đích (RESTler UseAfterFree, S13). RFC 9110 phân biệt lỗi ứng dụng với 5xx và cho phép biểu diễn xung đột bằng 409. Nguồn dự án quyết định quy tắc cụ thể, gồm ngoại lệ chia sẻ, xử lý sau xóa và mã phản hồi. Nếu chưa xác định được luật áp dụng, Tester ghi `inconclusive`.
- Nạp hai skill theo defect class từ `research_notes/skills-draft/` vào thư mục tài liệu của role Tester. `build_task` chọn theo metadata của từng unit và chỉ chép các skill cần vào `/work/task/`, dùng cơ chế file kèm đã có của area map. Biến thể ngoài phạm vi dùng cả `reference_integrity` và `object_ownership`. Cơ chế này chỉ phục vụ unit quan hệ trong F52, chưa mở rộng bộ phân loại toàn bộ work unit.
- `docs/arch/05-work-and-state.md` hiện mô tả ba nguồn sinh unit. F52 bổ sung biến thể của nguồn sinh bằng code, đánh dấu bằng `origin` riêng để đo chi phí và kết luận. Các trạng thái, Dispatcher và hợp đồng ledger giữ nguyên.

## 3. Tiêu chí xong

1. Planner mặc định không tạo unit quan hệ. Bật cờ tạo đúng biến thể, aspect, metadata và trần ổn định theo area, dùng được cả đích ở area khác. Lập lại kế hoạch không nhân đôi unit.
2. Tester nhận unit và đúng skill theo defect class. Task khác không nhận các file skill này.
3. L0 `python3 -m pytest -q tests` đạt. L1 `--mode fake` trên `mealie-multi-eval-b` đạt `campaign c01: done`, 0 token, chứng minh số unit quan hệ theo area và các unit thực sự giao cho Tester giả.
4. Ghi kết quả vào F52, cập nhật tiến độ và commit trên `research/relation-units`.

### Đo tác động

- Khâu mục tiêu G2 (nhắm tới). So Mealie bench với cấu hình đo chuẩn cùng area, ngân sách nền, K2, Scanner và Analyst vòng hai. Dùng component run Tester với đầu vào Analyst cố định để cô lập phần sinh unit và skill. Khi có lượt full, dùng chung phạm vi và cách chấm để kiểm tác động khi ghép với toàn bộ luồng.
- Chỉ số chính là số upstream fixed bug và số lỗi rơi G2, tách theo aspect, defect class và nhãn yêu cầu kích hoạt `relation`. Kiểm số card tương ứng kích hoạt ở G6 và giữ được ở G8.
- Chỉ số canh là finding mỗi bug key, USD mỗi upstream fixed bug, tỷ lệ unit `inconclusive` (toàn lượt và riêng `origin=relation`), tỷ lệ `blocked` của unit quan hệ và kết quả holdout Vikunja.
- Ngưỡng theo `notes/NIGHT-PLAN-0212.md` mục 5: tăng ít nhất 3 upstream fixed bug, hoặc giảm ít nhất 1 G2 có nhãn `relation`, ít nhất 1 card mục tiêu kích hoạt ổn định ở G6 và tổng upstream fixed bug không giảm. Finding mỗi bug key tăng tối đa 0,20, USD mỗi upstream fixed bug tăng tối đa 30%, holdout Vikunja không tụt. Theo dõi tỷ lệ `inconclusive` trên cùng mẫu số unit đã kết luận và ghi thêm tỷ lệ của unit quan hệ để chẩn đoán. Một lượt mỗi bên là tín hiệu do nhiễu lịch sử khoảng ±2,6 bug key. L1 chỉ kiểm hợp đồng, chưa dùng để quyết định nhận.

## 4. Thay đổi code

- `src/qadept/planning/relations.py` lập chỉ mục đích và sinh các biến thể work unit.
- `src/qadept/planning/__init__.py` áp trần theo ledger và ghi cặp event tạo unit, chuyển `ready` trong cùng transaction.
- `src/qadept/cli.py` đọc cờ và trần khi lập kế hoạch từ cấu hình.
- `eval/harness/qadept_run.py` đưa hai cờ F52 vào `qadept.json` của lượt.
- `src/qadept/roles/tester.py` chuẩn bị file skill theo defect class của từng task.
- `src/qadept/roles/prompts/tester.md` đọc file skill của unit quan hệ khi F52 bật.
- `src/qadept/flags.py` điều khiển phần prompt F52.
- `src/qadept/roles/skills/reference_integrity.md` hướng dẫn kiểm tham chiếu, phân biệt id chưa từng thấy với id đã xóa.
- `src/qadept/roles/skills/object_ownership.md` hướng dẫn kiểm giới hạn chủ sở hữu và phạm vi.
- `tests/test_f52_relation_units.py` kiểm bật tắt, giới hạn, lập lại kế hoạch, chọn đích qua area và file skill.
- `docs/tech/05-cli-config.md` ghi cờ cấu hình và ví dụ CLI.

## 5. Kiểm thử

Các lần kiểm ngày 02/12/2026 dùng 0 token, 0 USD.

| Kiểm | Kết quả | Đánh giá |
| --- | --- | --- |
| `python3 -m pytest -q tests/test_f52_relation_units.py` | 6/6 đạt, kiểm unit từ spec và file kèm của Tester | Đạt tiêu chí 1 và 2 ở L0 |
| `python3 -m pytest -q tests` | 245/245 đạt, 7,11 giây ở lượt cuối | Đạt tiêu chí 3 phần L0 |
| L1 từ `.claude/worktrees/stack-b` với code F52 từ worktree `relation` | Hai lượt `f52-l1-fake` và `f52-l1-fake-final` đều `campaign c01: done`. Lượt cuối tạo 25 unit, gồm 16 unit quan hệ, và 5 session Tester giả | Đạt tiêu chí 3 phần L1 |
| Đối chiếu ledger với `task.json` và file kèm trong thư mục session | Cả 16 unit quan hệ xuất hiện đúng một lần trong 4 task Tester, đủ skill theo từng biến thể. Task còn lại không nhận file skill F52 | Đạt tiêu chí 1, 2 và 3 ở L1 |
| `git diff --check` | Không có lỗi khoảng trắng | Đạt rà soát trước commit |

Khâu chuẩn bị ban đầu sai một cấp trong đường dẫn tương đối khi chép skill. Đã sửa đường dẫn sang checkout chính và chạy kiểm lại với đủ hai file.

Lệnh tái lập lượt cuối từ `.claude/worktrees/stack-b`. Giá trị `CASES` và `RESULTS` giữ chung với stack đang chạy, còn code planner, Tester và kit lấy từ worktree `relation`.

```sh
python3 -u - --case mealie-multi-eval-b --run-id f52-l1-fake-final \
  --areas households-event-notifications,households-recipe-actions,households-shopping-list-items,households-mealplans,recipe-bulk-actions,organizer-tools \
  --aspects K4,K6 --new "F52 L1" --mode fake --relation-units --relation-max-per-area 4 \
  --parallel 2 --no-traffic-review <<'PY'
import sys
from pathlib import Path
stack = Path.cwd()
relation = stack.parent / "relation"
sys.path.insert(0, str(relation / "eval" / "harness"))
import qadept_run as runner
runner.HERE = stack / "eval" / "harness"
runner.env.CASES = stack / "eval" / "cases"
runner.env.RESULTS = stack / "eval" / "results"
raise SystemExit(runner.main())
PY
```

Để chạy lại, chọn ID lượt mới. Bằng chứng của lượt cuối ở `.claude/worktrees/stack-b/eval/results/f52-l1-fake-final/mealie-multi-eval-b/ws/`, gồm `ledger.db`, `reports/c01.md` và các thư mục session.

| Area | Unit quan hệ | Đã giao Tester giả |
| --- | ---: | ---: |
| `households-event-notifications` | 4 | 4 |
| `households-mealplans` | 4 | 4 |
| `households-recipe-actions` | 4 | 4 |
| `households-shopping-list-items` | 4 | 4 |
| `organizer-tools` | 0 | 0 |
| `recipe-bulk-actions` | 0 | 0 |
| **Tổng** | **16** | **16** |

Mỗi biến thể K6 có 4 unit. Biến thể ngoài phạm vi có thêm 4 unit K4. Tester giả đánh dấu 16/16 `blocked` vì chỉ thực thi GET không có tham số path. Kết quả xác nhận unit đã tới đúng role và được role kết luận.

### Lượt full 02/12 (`night-relation`, stack B, relay)
Cấu hình đo chuẩn cộng `--relation-units --relation-max-per-area 8`; so với `night-base-1` run r01 cùng 6 area. Scorecard: `eval/results/night-relation/mealie-multi-eval-b/scorecard.md`.

| Độ đo | Đo chuẩn | Lượt này |
| --- | --- | --- |
| Upstream fixed bug | 44 | 42 |
| Bug key | 30 | 28 |
| Finding mỗi bug key | 1,47 | 1,50 |
| Planted bug kích hoạt | 5 / 32 | 4 / 32 |
| Miss cause G0, G6, G7 | 4, 1, 10 | 4, 1, 8 |
| Unit `inconclusive` | 23,2 % | 17,8 % |
| Operation có 2xx | 39 / 41 | 41 / 41 |
| Finding không tái hiện | 3,3 % | 0 % |
| Chi phí, thời gian | 6,54 USD, 82 phút | 6,20 USD, 91 phút |

**Không đạt ngưỡng nhận** (upstream fixed bug cần tăng ít nhất 3; giảm 2, trong mức nhiễu khoảng ±2,6 giữa hai lượt cùng cấu hình). Chỉ số canh đều đạt và tốt hơn đo chuẩn: tỷ lệ `inconclusive` giảm 5,4 điểm, độ phủ operation đủ 41/41, không có finding không tái hiện.

## 6. Đánh giá theo phần

- **Planner:** đạt về tạo unit, trần và tính ổn định trên spec mẫu và Mealie. Suy luận theo tên có thể bỏ qua quan hệ có tên khác nhau, trường lồng hoặc đích mơ hồ.
- **Tester:** đạt về metadata, task và file kèm. Cần lượt đo thật để biết hai skill có giúp dựng được fixture, kiểm đúng luật và giữ được finding.
- **Tác động:** L1 đo luồng giao việc. Độ bắt lỗi, tỷ lệ `inconclusive` và chi phí thuộc lượt đo tiếp theo.

## 7. Còn mở

Chạy component run và lượt đo tác động trên bench khi được duyệt ngân sách. Chạy holdout Vikunja trước khi nhận thay đổi.
