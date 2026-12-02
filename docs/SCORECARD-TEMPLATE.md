# Scorecard: `<run-id>`

<!--
Mẫu scorecard của một lượt chạy. Mỗi lượt, sau khi chạy và chấm xong, phải có một file theo mẫu này ở
`eval/results/<run-id>/<case>/scorecard.md`. Phần 0 token điền bằng `python3 eval/harness/scorecard.py --case <case> --run <lượt>` (thêm `--baseline`,
`--config`, `--diff`, `--commit`, `--note`); chạy lại sau mỗi bước chấm. Ô chưa đo giữ `…`, lý do ở mục 7.
Định nghĩa đầy đủ: `docs/METRICS.md`. Gọi cấu hình bằng mô tả ngắn, không dùng mã tính năng.
Scorecard chỉ chứa số đếm: không ghi tên lỗi, path, tên trường hay giá trị riêng của case.
-->

## 1. Lượt chạy

| Mục | Giá trị |
| --- | --- |
| Run id | … |
| Case, area | … |
| Cấu hình (mô tả ngắn) | … |
| Khác đối chứng ở đâu | … |
| Branch, commit | … |
| Model theo role | … |
| Số session song song | … |
| Ngày chạy | … |
| Trạng thái campaign | … (`done`, `paused`, `budget`) |

## 2. Kết quả chính

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Upstream fixed bug caught | … | Số reported finding có test FAIL trên bản gốc và PASS trên bản upstream (`fixed_upstream`). Mỗi finding tính một bug, không gộp | `upstream_check.py`, `bench_score.py` (cột `upfix`) |
| Planted bug caught | … / … | Số lỗi cài sẵn được báo đúng trên tổng số lỗi cài sẵn của case. Chỉ case có lỗi cài sẵn; case khác ghi `N/A` | `blind_grade.py` (judge) |
| Planted bug kích hoạt | … / … | Số lỗi cài sẵn có request tạo đúng điều kiện lỗi, theo oracle trên traffic | `blind_grade.py` (phần 0 token) |

## 3. Chất lượng báo

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Total finding | … | Mọi finding trong ledger, ở mọi trạng thái | ledger `findings` |
| Reported finding | … | Finding `accepted` hoặc `verified`, tức finding báo cho người | ledger `findings` |
| Nghi vấn (`still_fails`) | … | Reported finding có test FAIL trên cả bản gốc và bản upstream: lỗi chưa sửa, finding sai, hoặc API đổi. Không cộng vào kết quả chính | `upstream_check.py` |
| Lỗi thật bị bỏ | … | Finding `fixed_upstream` nhưng không ở trạng thái báo (`rejected`, `merged`, `returned`, `draft`) và không có reported finding khác cùng bug key | `bench_score.py` (`missed_by_review`) |
| Bug key | … | Số gốc lỗi khác nhau theo (operation của bước hỏng, aspect) có reported finding `fixed_upstream` | `bench_score.py` |
| Finding mỗi bug key | … | Upstream fixed bug chia cho bug key: mức báo trùng một lỗi | tính từ hai dòng trên |
| Precision | … | Số lỗi thật trên số reported finding, do grader session xếp loại (lỗi thật, lệch tài liệu, thiết kế, không tái hiện) | grader session (judge) |

## 4. Chẩn đoán

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Recall theo catalog | … / … | Số bug card bắt được (đạt khâu G8) trên tổng bug card trong phạm vi lượt | `miss_attrib.py attrib` |
| `found_alias` | … | Lỗi đã được báo nhưng dưới bug key khác; không tính bắt được, không tính bỏ sót | `miss_attrib.py` |
| Miss cause | G0 …, G1 …, G2 …, G3 …, G4 …, G5 …, G6 …, G7 …, G8 … | Khâu đầu tiên làm rơi mỗi lỗi bỏ sót: G0 nguồn, G1 phạm vi, G2 nhắm tới, G3 luật, G4 thực thi, G5 chạm, G6 kích hoạt, G7 nhận ra, G8 giữ được | `miss_attrib.py`, `diff_replay.py` |
| Nhiễu replay | … % | Tỷ lệ bước khác nhau giữa hai lần chạy trên cùng một bản; cao thì nhãn G6, G7 kém tin cậy | `diff_replay.py` |

## 5. Độ phủ

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Operation có 2xx | … / … | Số operation trong phạm vi có ít nhất một response 2xx từ agent | `process_metrics.py`, `qadept coverage` |
| Operation có kết luận | … / … | Số operation có ít nhất một unit đã kết luận | `qadept coverage` |
| Unit theo trạng thái | passed …, defect …, inconclusive …, blocked …, dropped …, chưa làm … | Trạng thái cuối của mọi unit trong phạm vi | `qadept coverage` |

## 6. Chi phí và vận hành

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Chi phí | … USD (Analyst …, Tester …, Reviewer …, khác …) | Tổng USD do relay báo, theo role. Subscription: ghi số session và phút thay cho USD | ledger `sessions` |
| USD mỗi upstream fixed bug | … | Chi phí chia cho upstream fixed bug caught | tính |
| Thời gian | … phút (đứng chờ … phút) | Từ event đầu tới event cuối của campaign; đứng chờ là lúc campaign tạm dừng vì lỗi model | ledger `events` |
| Session | … | Số session theo role | ledger `sessions` |
| Human queue | … | Số decision mở chờ người | ledger `decisions` |
| Finding không tái hiện | … % | Tỷ lệ draft finding bị Verifier trả về vì chạy lại không FAIL | ledger `events` |
| Unit `inconclusive` | … % | Tỷ lệ unit kết luận `inconclusive` | ledger `units` |

## 7. Trạng thái chấm

| Bước | Đã chạy | Ghi chú |
| --- | --- | --- |
| `upstream_check.py` | có / chưa | |
| `bench_score.py` | có / chưa | |
| `diff_replay.py`, `miss_attrib.py` | có / chưa | |
| `process_metrics.py`, `qadept coverage` | có / chưa | |
| `blind_grade.py` phần oracle (0 token) | có / chưa / N/A | |
| Judge: planted bug báo đúng | có / chưa / N/A | cần anh duyệt chi phí |
| Grader session: precision | có / chưa | cần anh duyệt chi phí |

## 8. So với đối chứng

Chỉ điền khi lượt thuộc một phép so cấu hình. Dưới 3 lượt mỗi bên thì khoảng tin chỉ là tín hiệu.

| Độ đo | Đối chứng (… lượt) | Lượt này hoặc nhóm này (… lượt) | Hiệu | Khoảng tin 90% |
| --- | --- | --- | --- | --- |
| Upstream fixed bug caught | … | … | … | … |
| Planted bug caught | … | … | … | … |
| Finding mỗi bug key | … | … | … | |
| Chi phí | … | … | … | |
| Thời gian | … | … | … | |

## 9. Nhận xét
Điều đáng chú ý, giới hạn của lần đo, việc cần làm tiếp. Viết ngắn.
