# Scorecard: `night-base-1`

## 1. Lượt chạy

| Mục | Giá trị |
| --- | --- |
| Run id | `night-base-1` |
| Case, area | mealie-multi-eval; 6 area: recipe-bulk-actions, households-recipe-actions, households-mealplans, households-shopping-list-items, households-event-notifications, organizer-tools |
| Cấu hình (mô tả ngắn) | Đo chuẩn: Analyst vòng hai, K2, Scanner id thật chạy nền |
| Khác đối chứng ở đâu | thêm Analyst vòng hai, K2, Scanner so với đối chứng |
| Branch, commit | ce89f6c |
| Model theo role | mặc định claude-haiku-5-5, analyst claude-sonnet-5-5, reviewer claude-sonnet-5-5 |
| Số session song song | 2 |
| Ngày chạy | 2026-12-01 |
| Trạng thái campaign | c01 done; ledger tích lũy 2 run, số đo là tổng các run (thời gian gồm cả lúc nghỉ giữa run) |

## 2. Kết quả chính

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Upstream fixed bug caught | 73 (bản upstream `v3.31.0`) | Số reported finding có test FAIL trên bản gốc và PASS trên bản upstream (`fixed_upstream`). Mỗi finding tính một bug, không gộp | `upstream_check.py`, `bench_score.py` (cột `upfix`) |
| Planted bug caught | … / … | Số lỗi cài sẵn được báo đúng trên tổng số lỗi cài sẵn của case. Chỉ case có lỗi cài sẵn; case khác ghi `N/A` | `blind_grade.py` (judge) |
| Planted bug kích hoạt | 9 / 32 | Số lỗi cài sẵn có request tạo đúng điều kiện lỗi, theo oracle trên traffic | `blind_grade.py` (phần 0 token) |

## 3. Chất lượng báo

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Total finding | 164 | Mọi finding trong ledger, ở mọi trạng thái | ledger `findings` |
| Reported finding | 129 | Finding `accepted` hoặc `verified`, tức finding báo cho người | ledger `findings` |
| Nghi vấn (`still_fails`) | 48 finding (33 bug key) | Reported finding có test FAIL trên cả bản gốc và bản upstream: lỗi chưa sửa, finding sai, hoặc API đổi. Không cộng vào kết quả chính | `upstream_check.py` |
| Lỗi thật bị bỏ | 2 | Finding `fixed_upstream` nhưng không ở trạng thái báo (`rejected`, `merged`, `returned`, `draft`) và không có reported finding khác cùng bug key | `bench_score.py` (`missed_by_review`) |
| Bug key | 50 | Số gốc lỗi khác nhau theo (operation của bước hỏng, aspect) có reported finding `fixed_upstream` | `bench_score.py` |
| Finding mỗi bug key | 1,46 | Upstream fixed bug chia cho bug key: mức báo trùng một lỗi | tính từ hai dòng trên |
| Precision | … | Số lỗi thật trên số reported finding, do grader session xếp loại (lỗi thật, lệch tài liệu, thiết kế, không tái hiện) | grader session (judge) |

## 4. Chẩn đoán

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Recall theo catalog | 0 / 92 | Số bug card bắt được (đạt khâu G8) trên tổng bug card trong phạm vi lượt | `miss_attrib.py attrib` |
| `found_alias` | 72 | Lỗi đã được báo nhưng dưới bug key khác; không tính bắt được, không tính bỏ sót | `miss_attrib.py` |
| Miss cause | G0 5, G1 0, G2 0, G3 0, G4 0, G5 0, G6 8, G7 7, G8 0 | Khâu đầu tiên làm rơi mỗi lỗi bỏ sót: G0 nguồn, G1 phạm vi, G2 nhắm tới, G3 luật, G4 thực thi, G5 chạm, G6 kích hoạt, G7 nhận ra, G8 giữ được | `miss_attrib.py`, `diff_replay.py` |
| Nhiễu replay | 2,0 % (54 / 2684 bước) | Tỷ lệ bước khác nhau giữa hai lần chạy trên cùng một bản; cao thì nhãn G6, G7 kém tin cậy | `diff_replay.py` |

## 5. Độ phủ

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Operation có 2xx | 40 / 41 | Số operation trong phạm vi có ít nhất một response 2xx từ agent | `process_metrics.py`, `qadept coverage` |
| Operation có kết luận | 40 / 41 | Số operation có ít nhất một unit đã kết luận | `qadept coverage` |
| Unit theo trạng thái | passed 211, defect 115, inconclusive 89, blocked 11, dropped 0, chưa làm 0 | Trạng thái cuối của mọi unit trong phạm vi | `qadept coverage` |

## 6. Chi phí và vận hành

| Độ đo | Giá trị | Định nghĩa | Nguồn |
| --- | --- | --- | --- |
| Chi phí | 14,57 USD (analyst 4,51, analyst_followup 2,69, reviewer 3,96, tester 3,41) | Tổng USD do relay báo, theo role. Subscription: ghi số session và phút thay cho USD | ledger `sessions` |
| USD mỗi upstream fixed bug | 0,20 | Chi phí chia cho upstream fixed bug caught | tính |
| Thời gian | 344 phút (đứng chờ 0 phút) | Từ event đầu tới event cuối của campaign; đứng chờ là lúc campaign tạm dừng vì lỗi model | ledger `events` |
| Session | analyst 15, analyst_followup 9, reviewer 33, tester 102 | Số session theo role | ledger `sessions` |
| Human queue | 20 | Số decision mở chờ người | ledger `decisions` |
| Finding không tái hiện | 5,6 % (9 / 162) | Tỷ lệ draft finding bị Verifier trả về vì chạy lại không FAIL | ledger `events` |
| Unit `inconclusive` | 20,9 % (89 / 426) | Tỷ lệ unit kết luận `inconclusive` | ledger `units` |

## 7. Trạng thái chấm

| Bước | Đã chạy | Ghi chú |
| --- | --- | --- |
| `upstream_check.py` | có | nhãn `v3.31.0` |
| `bench_score.py` | có | tính lại trong scorecard từ upstream_check |
| `diff_replay.py`, `miss_attrib.py` | có |  |
| `process_metrics.py`, `qadept coverage` | có | coverage tính trong scorecard |
| `blind_grade.py` phần oracle (0 token) | có |  |
| Judge: planted bug báo đúng | chưa | cần anh duyệt chi phí |
| Grader session: precision | chưa | cần anh duyệt chi phí |

## 8. So với đối chứng

Chỉ điền khi lượt thuộc một phép so cấu hình. Dưới 3 lượt mỗi bên thì khoảng tin chỉ là tín hiệu.

| Độ đo | Đối chứng (… lượt) | Lượt này hoặc nhóm này (… lượt) | Hiệu | Khoảng tin 90% |
| --- | --- | --- | --- | --- |
| Upstream fixed bug caught | 29,7 (3 lượt) | 73,0 | +43,3 | [42,7; 44,0] |
| Planted bug caught | … | … | … | … |
| Finding mỗi bug key | 1,37 | 1,46 | +0,09 |  |
| Chi phí | 3,64 USD (3 lượt) | 14,57 USD | +10,93 |  |
| Thời gian | 54 phút (3 lượt) | 344 phút | +290 |  |

## 9. Nhận xét
Điều đáng chú ý, giới hạn của lần đo, việc cần làm tiếp. Viết ngắn.

## Ghi chú theo vòng (điền tay 02/12)
- Ledger gồm 2 run: r01 (đo chuẩn, 6 area) và r02 (yêu cầu vòng hai, intake mở rộng lên 9 area).
- Upstream fixed bug: r01 44; tích lũy 73, trong đó 6 area bench 56 và 3 area mới 17 (recipe-crud 12, households-shopping-lists 4, households-cookbooks 1).
- Chi phí r02 8,03 USD; 0,28 USD mỗi upstream fixed bug của phần thêm. Scorecard sau r01: `scorecard-r01.md`.
