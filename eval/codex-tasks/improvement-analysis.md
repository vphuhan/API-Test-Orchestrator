# Nhiệm vụ Codex: phân tích các lượt Mealie cũ để xếp hạng ý tưởng cải tiến, 02/12/2026

Chỉ GHI `research_notes/improvement-analysis-0212.md` (và script tạm trong `research_notes/improvement-analysis/`).
Không sửa file khác, không commit. KHÔNG đọc `eval/private/` (đáp án). Được đọc trong `eval/results/`: các file
`miss-summary.json`, `miss-summary.md`, `scorecard.*`, `blind-summary.json`, `triggered-summary.json`, `qadept.json`,
ledger `ws/ledger.db` (bảng units, tasks, findings, sessions, events), `upstream-*/<lượt>.json`,
`diff-replay-*/<lượt>.json`. Không đọc `agent-events.jsonl` nguyên văn quá 50 dòng mỗi file. Tiếng Việt, không em dash.

Đọc trước: `CLAUDE.md`, `docs/METRICS.md`, `docs/features/F47-miss-analysis.md`, `docs/features/F41-bench-v2.md`,
`notes/REPORT-0112.md`, `notes/NIGHT-PLAN-0212.md` mục 5 (5 ý tưởng đã duyệt).

Phân tích trên các lượt Mealie 6 area (`f41-cal-1..3`, `f40-c-followup*`, `f43-c-standards*`, `combo-f40-f43-1`,
`f46-c-clarify`, `f42-l2-scanner`, `f45-l2-run2`), chỉ dùng số đếm:
1. Phân bố miss cause G0 đến G8 theo aspect, defect class, yêu cầu kích hoạt (`trigger_needs`), mức tài liệu; khâu nào
   rơi nhiều nhất, ổn định qua lượt hay ngẫu nhiên.
2. Unit: tỷ lệ `inconclusive`, `blocked` theo aspect và `reason_code`; số turn và chi phí Tester theo aspect.
3. Finding: tỷ lệ báo trùng (finding mỗi bug key), tỷ lệ bị Verifier hoặc Reviewer trả về theo lý do.
4. Với mỗi ý tưởng trong 5 ý (tự chạy vòng hai, kịch bản nhiều bước, unit theo quan hệ, rà unit passed, giá trị
   biên): số lỗi đã biết có thể được cứu (ước theo khâu và nhãn phụ), chi phí ước, rủi ro, chỉ số chính và chỉ số canh
   đề xuất, ngưỡng nhận. Xếp hạng theo lợi ích trên chi phí.
5. Ý tưởng mới nếu số liệu chỉ ra khâu chưa ý nào nhắm tới.
Không nêu tên lỗi, path hay tên trường riêng của Mealie trong file kết quả (chỉ số đếm và lớp chung).
Kết thúc: in đường dẫn file và bảng xếp hạng ngắn.
