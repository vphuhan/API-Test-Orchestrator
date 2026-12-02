# Nhiệm vụ Codex trong lúc Claude chờ reset (02/12/2026, tới khoảng 03:00)

Claude là người điều phối chính và sẽ đọc lại toàn bộ việc bạn làm. KHÔNG đọc `eval/private/` (script chấm được phép
tự đọc). KHÔNG chạy lượt agent thật (`qadept_run.py` mode claude) và không gọi judge. Không push, không merge vào
`develop`. Tiếng Việt trong docs, không em dash, term theo `docs/GLOSSARY.md`. Bảng kết quả gọi cấu hình bằng mô tả ngắn.

## Phần 1: chấm lượt đo chuẩn khi xong (checkout chính `/path/to/mode2-explore`)
Lượt `night-base-1` (case `mealie-multi-eval`) đang chạy, log `eval/results/night-base-1.log`. Chờ tới khi log có dòng
`campaign c01: done` (hoặc `paused`, `budget`; nếu `paused` vì lỗi API thì chạy lại đúng lệnh trong
`eval/results/night-base-1/mealie-multi-eval/qadept.json` không có `--new`, tức `python3 eval/harness/qadept_run.py
--case mealie-multi-eval --run-id night-base-1` kèm các cờ cũ, rồi chờ tiếp). Sau đó chạy 0 token, theo thứ tự:
1. `python3 eval/harness/upstream_check.py --case mealie-multi-eval --image ghcr.io/mealie-recipes/mealie:v3.31.0 --label v3.31.0 --run night-base-1`
2. `python3 eval/harness/diff_replay.py --case mealie-multi-eval --run night-base-1 --image ghcr.io/mealie-recipes/mealie:v3.31.0 --label v3.31.0`
3. `python3 eval/harness/miss_attrib.py attrib ...` cho lượt này (xem `--help` và cách dùng trong `docs/features/F47-miss-analysis.md`).
4. Phần oracle 0 token của `blind_grade.py` (không judge; xem `--help`, có thể là cờ chỉ chạy oracle).
5. `python3 eval/harness/scorecard.py --case mealie-multi-eval --run night-base-1 --config "Đo chuẩn: Analyst vòng hai, K2, Scanner id thật chạy nền" --diff "thêm Analyst vòng hai, K2, Scanner so với đối chứng" --baseline f41-cal-1,f41-cal-2,f41-cal-3 --commit ce89f6c`
Không chạy song song hai lệnh dùng stack Mealie. Ghi lỗi gặp phải. Sau đó viết `research_notes/night-base-1-analysis.md`:
số đo chính so với đối chứng, phân bố miss cause theo aspect và yêu cầu kích hoạt, chỉ số canh của Scanner chạy nền
(tỷ lệ finding không tái hiện, unit `inconclusive`, so với `f42-l2-scanner`), K2 đóng góp gì, và 2 đề xuất yêu cầu kiểu
người dùng cho vòng hai (chung, không theo lỗi đã biết). Chỉ số đếm, không tên lỗi.

## Phần 2: ý tưởng "unit theo quan hệ giữa object" (worktree `.claude/worktrees/relation`, branch `research/relation-units`)
Xếp hạng 1 trong `research_notes/improvement-analysis-0212.md`. Làm theo 4 bước của `CLAUDE.md`:
1. Viết `docs/features/F52-relation-units.md` theo `TEMPLATE.md` TRƯỚC khi code, có mục "Đo tác động" (khâu mục tiêu
   G2, chỉ số chính: upstream fixed bug và số lỗi rơi ở G2 trên Mealie bench; chỉ số canh: finding mỗi bug key, chi
   phí mỗi upstream fixed bug, tỷ lệ `inconclusive`; ngưỡng nhận theo `notes/NIGHT-PLAN-0212.md` mục 5).
2. Thiết kế: sinh unit 0 token từ trường tham chiếu trong spec (tận dụng `ref_fields` của F12 trong `src/qadept/planning/`),
   cho mỗi operation ghi có trường tham chiếu tới resource khác: (a) tham chiếu tới object không tồn tại, (b) tới object
   của chủ hoặc phạm vi khác, (c) tới object đã xóa; aspect K6 (và K4 cho trường hợp b), `origin` riêng, có trần số unit
   mỗi area cấu hình được, bật bằng cờ cấu hình (mặc định tắt) và cờ `qadept_run.py`. Expectation chung theo chuẩn,
   không theo case. Nạp skill tương ứng từ `research_notes/skills-draft/reference_integrity.md` và
   `object_ownership.md` (chép sang chỗ prompt hoặc kit đang nạp tài liệu cho Tester; nếu chưa có cơ chế nạp theo
   defect class thì thêm cơ chế tối thiểu, mô tả trong F52).
3. Code, test L0 (`python3 -m pytest -q tests` đạt), L1 0 token: lượt giả trên case `mealie-multi-eval-b` (stack thứ
   hai, F51) chạy TỪ worktree `.claude/worktrees/stack-b` hoặc theo hướng dẫn trong `docs/features/F51-mealie-stack-b.md`;
   kiểm số unit quan hệ sinh ra mỗi area và task giao cho Tester giả. Không dùng case `mealie-multi-eval` (đang chạy lượt thật).
4. Ghi kiểm thử vào F52, commit trên branch (message `F52: ...`, dòng cuối `Co-Authored-By: Codex <noreply@openai.com>`).

Kết thúc: in tóm tắt phần 1 (số đo chính, đường dẫn scorecard) và phần 2 (commit, kết quả L0, L1, việc còn lại).
