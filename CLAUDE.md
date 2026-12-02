# Quy ước làm việc trong mode2-explore

## Giao tiếp
- Trao đổi tiếng Việt, xưng anh (người dùng) và em (Claude). Giải thích thuật ngữ khi dùng lần đầu. Có nhiều câu hỏi thì gom thành một nhóm.
- Tài liệu dự án viết giọng trang trọng. Không dùng em dash.
- **Term tiếng Anh.**
  - Code (tên module, class, hàm, biến, bảng, trường, lệnh CLI) dùng tiếng Anh.
  - Docs viết nội dung bằng tiếng Việt nhưng dùng term tiếng Anh theo `docs/GLOSSARY.md`, ví dụ: Manager, Dispatcher, ledger, work unit, campaign, finding.
  - Term mới thì thêm vào glossary trước khi dùng.

## Vừa build vừa viết docs
Mọi tính năng đi theo bốn bước. Không bước nào chỉ nằm trong hội thoại.

1. **Thiết kế trước.**
   - Tạo `docs/features/<mã>-<tên>.md` theo `docs/features/TEMPLATE.md`, điền phần mục tiêu, thiết kế, tiêu chí xong và cách kiểm.
   - Tính năng đổi hành vi của agent thì điền mục "Đo tác động": khâu mục tiêu trong detection funnel, component run, chỉ số chính, chỉ số canh, ngưỡng nhận (F47).
   - Thiết kế lệch kiến trúc (`docs/arch/`) thì sửa kiến trúc trước, hoặc ghi rõ chỗ lệch và lý do.
2. **Build.**
   - Code theo thiết kế. Khi phải đổi thiết kế, sửa tài liệu tính năng cùng lúc với code, không để dồn về sau.
3. **Kiểm và ghi kết quả.**
   - Ghi mọi lần kiểm vào mục "Kiểm thử" của tài liệu tính năng: đã chạy gì (lệnh, case, chi phí), kết quả (số đo, đường dẫn tới `eval/results/...`), đạt hay không theo tiêu chí xong.
   - Ghi cả lần kiểm không đạt.
   - Đánh giá theo từng phần của tính năng, không chỉ một câu kết luận chung.
4. **Cập nhật tiến độ.**
   - Đổi trạng thái tính năng trong `notes/PLAN.md`.
   - Ghi quyết định đã chốt vào `notes/DECISIONS.md`.
   - Cập nhật `notes/HANDOFF.md` khi kết thúc một session làm việc.

## Bản đồ tài liệu
| File | Nội dung |
| --- | --- |
| `docs/GLOSSARY.md` | Term tiếng Anh dùng chung cho code và docs |
| `docs/METRICS.md` | Định nghĩa mọi độ đo khi chấm lượt và so cấu hình, kèm script tính và nguồn gốc |
| `docs/SCORECARD-TEMPLATE.md` | Mẫu scorecard mỗi lượt chạy, có định nghĩa kèm theo |
| `notes/PLAN.md` | Kế hoạch chung và tiến độ: mốc, tính năng, trạng thái, tiêu chí xong. Đọc trước khi chọn việc |
| `docs/arch/` | Kiến trúc department API testing ảo (`ARCHITECTURE.md` là bản tổng hợp) |
| `docs/tech/` | Kiến trúc kỹ thuật: tiến trình, cấu trúc code, ledger, hợp đồng, session, CLI, kiểm thử, chiến lược build |
| `docs/features/` | Mỗi tính năng một file: thiết kế, thay đổi code, kiểm thử, đánh giá |
| `notes/DECISIONS.md` | Quyết định đã chốt, có ngày |
| `notes/HANDOFF.md` | Trạng thái hiện tại cho session sau |
| `docs/DESIGN.md`, `notes/REVIEW.md` | Thiết kế benchmark ban đầu và các việc còn mở |

## Quy tắc chạy
- **Tiết kiệm token.** Chỉ chạy lượt nhỏ. Lượt hoặc thí nghiệm tốn token phải hỏi anh trước, nêu chi phí ước. Việc 0 token (smoke test, quét, đo tải) thì tự chạy được.
- **Không tự chạy** Codex, judge hay `codex exec` khi anh chưa bảo.
- **Xác thực model** mặc định qua relay của `eval/harness/claude_local.py`. Chỉ dùng subscription của anh khi anh cho phép cho từng lượt (`qadept_run.py --auth subscription`; token lấy từ Keychain `claude-subscription-token`, không đưa vào hội thoại).
- **Log chi tiết agent** khi chạy benchmark. Kết quả nằm ở `eval/results/<run-id>/`.
- **Scorecard mỗi lượt:** chạy và chấm xong thì điền `eval/results/<run-id>/<case>/scorecard.md` theo `docs/SCORECARD-TEMPLATE.md` (phần 0 token điền bằng `eval/harness/scorecard.py`), ô chưa đo để `…`.
- **Session chấm mù** không đọc kết quả lượt hay số đo.
- **Không overfit Mealie:** kit, prompt và vai trò không mang tên trường, path hay giá trị riêng của case. Superset là case giữ lại, không tune theo nó.
- **Repo cũ** `API Test Orchestrator` chỉ đọc.
- **Commit hoặc push** chỉ khi anh bảo.

## Git
- **`main`**: bản bàn giao, luôn chạy được (test L0 đạt, RUNBOOK đúng). Chỉ nhận merge từ `develop` khi anh duyệt, không commit thẳng.
- **`develop`**: nhánh phát triển chung. Việc mới làm thẳng ở đây, mỗi tính năng một hoặc vài commit, message mở đầu bằng mã tính năng (ví dụ `F33: ...`).
- **Chỉ tách branch** từ `develop` khi việc có thể phải bỏ hoặc cần đo trước khi nhận (`research/<tên>`, `feature/<mã>-<tên>`), hoặc khi nhiều session chạy song song. Merge lại `develop` khi anh duyệt kết quả.
- Sửa gấp cho bản bàn giao: branch `fix/` tách từ `main`, merge vào cả `main` và `develop`.
