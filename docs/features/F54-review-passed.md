# F54. Rà unit `passed` để bắt lỗi đã kích hoạt mà không được nhận ra

Trạng thái: không nhận (02/12) · Mốc: W5 · Kiến trúc liên quan: `docs/arch/09-quality.md` mục 3.3, `docs/features/F15-reviewer.md` mục 5

## 1. Mục tiêu
Khâu rơi nhiều nhất trên các lượt Mealie là G7: test đã kích hoạt lỗi nhưng Tester coi hành vi sai là đúng (`research_notes/improvement-analysis-0212.md`: G7 22 cặp trên 5 lượt; `night-base-1`: G7 10 trên 15 lỗi bỏ sót có nhãn). Reviewer đã có chế độ rà mẫu unit `passed` (F15, `review_passed_sample`) nhưng mặc định tắt và chưa đo trên bench v2.

## 2. Thiết kế
Không thêm code. Bật `review_passed_sample` (0,3 mỗi area) cho Reviewer; unit bị chê yếu về `ready` (`review_reopen_weak`), Tester làm lại. Reviewer nạp phần "Ca đối chứng" và "Không được coi là hành vi đúng khi" của skill theo defect class (`research_notes/skills-draft/`) qua prompt hiện có.

## 3. Tiêu chí xong và đo tác động
- Bước 1 (component run, rẻ, không cần stack): `eval/harness/review_run.py --passed-sample 0.3` trên bản chép ledger `night-base-1` sau vòng một. Đo số unit `passed` bị chê yếu và tỷ lệ trong đó có bước khác biệt ở differential replay (test đã chạm hành vi đổi giữa bản lỗi và bản vá).
- Bước 2 (lượt full, khi bước 1 cho thấy ít nhất 10% unit bị chê yếu có bước khác biệt): cấu hình đo chuẩn cộng `review_passed_sample`.
- Khâu mục tiêu: G7. Chỉ số chính: số lỗi rơi ở G7 và upstream fixed bug. Chỉ số canh: chi phí Reviewer không tăng quá 50%, finding mỗi bug key không tăng quá 0,2.
- Ngưỡng nhận: upstream fixed bug tăng ít nhất 3, hoặc G7 giảm ít nhất 3 mà upstream fixed bug không giảm.

## 4. Thay đổi code
- `src/qadept/cli.py`: đọc `review_passed_sample` từ cấu hình vào `DispatchConfig` (trước đây chỉ `review_run.py` đặt được).
- `eval/harness/qadept_run.py`: cờ `--review-passed-sample`.

## 5. Kiểm thử
- **02/12, bước 1, component run** (`review_run.py --label f54-sonnet --passed-sample 0.3` trên ledger `night-base-1` sau vòng hai, Sonnet 5.5 qua relay, 0,80 USD): Reviewer rà 94 unit `passed`, chê yếu 13 (14 %). Lý do chê chủ yếu: test gọi sai operation của unit (5), không có kiểm tra dương đi kèm kiểm tra âm (3), tiền đề rỗng nên hành động không có tác dụng (3), test không đúng aspect (2).
- Đối chiếu diff replay (`eval/results/diff-replay-v3.31.0/night-base-1.json`, vòng một): trong 13 unit bị chê, 3 có test được replay, 2 có bước khác biệt (15 %); trong 81 unit được cho là ổn, 39 có test được replay, 16 có bước khác biệt (20 %). **Đạt ngưỡng 10 % của bước 1**, nhưng tín hiệu "yếu" không tập trung vào unit đã chạm hành vi đổi giữa hai bản; Reviewer không nhận ra G7 qua test đã kích hoạt lỗi.
- L0 sau khi nối cờ: `pytest tests` 239/239.
- **Bước 2, lượt full** `night-review-passed` trên stack B (cấu hình đo chuẩn cộng `--review-passed-sample 0.3`), **không dùng được**: từ 08:34 mọi session Reviewer (Sonnet qua relay) lỗi `Credit balance is too low` ngay lượt gọi đầu (25 session, 7 task `exhausted`); Tester trước đó chạy bình thường. Ping relay lúc 09:04 (Haiku, Sonnet) vẫn 200, nên lỗi có thể chỉ ở một số key hoặc yêu cầu lớn của relay. Session chính dừng lượt lúc 09:05 (6,18 USD). Vì Reviewer chính là phần cần đo, phải chạy lại cả lượt khi relay ổn định.

## 6. Đánh giá theo phần
(điền khi kiểm)

## 7. Còn mở
- `research_notes/improvement-analysis-0212.md` ước lợi ích trên chi phí thấp nhất trong 5 ý (0,05); bước 1 dùng để kiểm ước lượng đó trước khi tốn một lượt full.

### Lượt full chạy lại 02/12 (`night-review-passed-2`, stack B, relay, không lỗi credit)
So với `night-base-1` r01. Scorecard: `eval/results/night-review-passed-2/mealie-multi-eval-b/scorecard.md`.

| Độ đo | Đo chuẩn | Lượt này |
| --- | --- | --- |
| Upstream fixed bug | 44 | 39 |
| Bug key | 30 | 30 |
| Finding mỗi bug key | 1,47 | 1,30 |
| Miss cause G6, G7 | 1, 10 | 4, 5 |
| Unit `inconclusive` | 23,2 % | 20,7 % |
| Chi phí Reviewer | 1,60 USD | 1,77 USD (+11 %) |
| Chi phí, thời gian | 6,54 USD, 82 phút | 6,51 USD, 105 phút |

**Không đạt ngưỡng nhận:** G7 giảm 5 nhưng upstream fixed bug giảm 5 (ngưỡng: tăng ít nhất 3, hoặc G7 giảm ít nhất 3 mà upstream fixed bug không giảm). Bug key giữ 30, finding mỗi bug key giảm (ít báo trùng hơn), nên phần giảm upstream fixed bug chủ yếu là bớt finding trùng; vẫn nằm trong tiêu chí bỏ. Lỗi chuyển từ G7 sang G6 (test làm lại sau khi bị chê yếu không còn chạm hành vi lỗi), khớp nhận xét ở bước 1 rằng tín hiệu "yếu" không nhắm đúng G7.
