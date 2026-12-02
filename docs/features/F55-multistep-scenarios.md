# F55. Kịch bản nhiều bước cho lỗi chuyển trạng thái

Trạng thái: nhận (02/12) · Mốc: W5 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` (aspect K5), `docs/features/F47-miss-analysis.md` mục 2.2

## 1. Mục tiêu
Lỗi cần chuỗi nhiều bước (`trigger_needs: multi_step`) bắt được 0% trên các lượt 01/12, rơi ở G0 và G6 (`notes/REPORT-0112.md`). Unit K5 hiện là một unit cho mỗi resource, không nêu chuỗi trạng thái nào cần thử, và Tester thường dừng ở một hoặc hai request.

## 2. Thiết kế
- **Analyst viết giả thuyết dạng chuỗi:** thêm vào prompt Analyst (và Analyst vòng hai) một mục bắt buộc cho resource có trạng thái: liệt kê trạng thái và chuyển đổi được tài liệu nêu, rồi sinh rule unit K5 dạng `{precondition_steps, forbidden_action, expected}` với nguồn trích. Trần 3 unit mỗi resource.
- **Tester dùng mẫu kịch bản:** unit K5 có `basis.sequence` nạp skill `state_transition` (nháp Codex, đã rà) và một mẫu `kit scenario` gồm dựng tiền đề, xác nhận tiền đề bằng đọc lại, hành động bị cấm, đọc lại.
- Không đổi kit; chỉ prompt Analyst, prompt Tester (đoạn `<!--if:sequence-->`) và nạp skill như F52.
- Cờ `sequence_units` mặc định tắt.

## 3. Tiêu chí xong và đo tác động
- L0: Analyst ingest nhận rule unit dạng chuỗi; Tester nhận skill; prompt render đúng theo cờ.
- Khâu mục tiêu: G0 và G6 cho lỗi `multi_step`, `prior_state`. Đo bằng lượt full Mealie bench so với `night-base-1`; chỉ số chính: upstream fixed bug, số lỗi `multi_step` và `prior_state` rơi ở G6. Chỉ số canh: số turn và chi phí Tester không tăng quá 40%, tỷ lệ `inconclusive` không tăng quá 5 điểm.
- Ngưỡng nhận: upstream fixed bug tăng ít nhất 3, hoặc số lỗi `multi_step` bắt được tăng mà upstream fixed bug không giảm.

## 4. Thay đổi code
- `src/qadept/roles/analyst.py`: `sequence_of` kiểm `sequence` của unit K5 (1 đến 6 bước tiền đề, hành động bị cấm, kỳ vọng); ghi vào `basis.sequence`; mã unit theo chuỗi để nhiều chuỗi trên cùng operation không trùng; tối đa `SEQUENCE_MAX = 3` unit chuỗi mỗi operation, phần thừa thành unit thường.
- `src/qadept/roles/prompts/analyst.md`, `analyst_followup.md`: đoạn `<!--if:sequence-->` yêu cầu liệt kê trạng thái, chuyển đổi theo nguồn và viết `sequence`.
- `src/qadept/roles/tester.py`, `prompts/tester.md`: unit có `basis.sequence` nạp `skills/state_transition.md`; Tester chạy đủ bước tiền đề, đọc lại xác nhận trạng thái, gửi hành động bị cấm, đọc lại, kèm ca đối chứng, viết thành một `kit scenario`.
- `src/qadept/roles/skills/state_transition.md`: nháp của Codex, đã rà (đúng lệnh kit, có ca đối chứng, không tên riêng của case).
- `src/qadept/flags.py`: cờ `sequence` từ `sequence_units.enabled`; `eval/harness/qadept_run.py`: `--sequence-units`.

## 5. Kiểm thử
- **02/12, L0** (0 token): `tests/test_f55_sequence_units.py` 3/3 (kiểm cấu trúc `sequence`, chỉ K5; trần 3 mỗi operation; Tester nhận skill; prompt render theo cờ); `pytest tests` 252/252. **Tiêu chí L0 đạt.**
- **02/12, lượt full `night-sequence`** (stack Mealie chính, relay, cấu hình đo chuẩn cộng `--sequence-units`), so với `night-base-1` r01. Scorecard: `eval/results/night-sequence/mealie-multi-eval/scorecard.md`.

| Độ đo | Đo chuẩn | Lượt này | Ngưỡng |
| --- | --- | --- | --- |
| Upstream fixed bug | 44 | 51 | tăng ít nhất 3: đạt (+7) |
| Bug key | 30 | 39 | |
| Finding mỗi bug key | 1,47 | 1,31 | |
| Miss cause G6, G7 | 1, 10 | 1, 6 | |
| Lỗi `multi_step`: G0, G6 | (vòng một) | 1, 1 | |
| Turn của Tester | 1001 | 994 | tăng không quá 40 %: đạt |
| Chi phí Tester | 1,61 USD | 1,50 USD | |
| Unit `inconclusive` | 23,2 % | 19,4 % | tăng không quá 5 điểm: đạt |
| Chi phí, thời gian | 6,54 USD, 82 phút | 6,82 USD, 140 phút | |

Analyst sinh 20 unit chuỗi (10 defect, 8 passed). **Đạt ngưỡng nhận.** Giới hạn: một lượt, nhiễu khoảng ±2,6 bug key; thời gian dài hơn 58 phút (stack chính chạy cùng lúc với chấm và hai lượt khác trên máy).

## 7. Còn mở
- Ưu tiên sau F52 và F53 theo xếp hạng lợi ích trên chi phí (1,11).
