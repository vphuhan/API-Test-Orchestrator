# F22 (phần đầu). Intake: từ yêu cầu của dev ra test brief, người duyệt rồi campaign chạy theo brief

Trạng thái: kiểm (intake, duyệt, chạy theo brief; chưa chạy campaign theo brief với LLM) · Mốc: W4 · Kiến trúc liên quan: `docs/arch/12-entry-points.md` (bản nháp, mục 4, 5), `docs/arch/04-human-in-the-loop.md` dòng 1 (lập kế hoạch)

## 1. Mục tiêu
- Hiện người dùng chọn `areas` bằng tay sau analyze mode. Dev không muốn viết plan; dev nêu ý đồ ("vừa sửa quyền xóa comment"), tool phải tự xác định phạm vi và luật cần kiểm (DECISIONS 29/11, `arch/12` mục 2).
- Bản gọn: một câu yêu cầu (cộng diff hoặc ticket nếu có) thành test brief; người duyệt; `qadept run --brief` chạy campaign theo brief. Chưa có trò chuyện nhiều lượt và chưa có CI.

## 2. Thiết kế
### 2.1. Session intake (LLM)
`qadept intake --config <cfg> "<yêu cầu>" [--diff <file>] [--ticket <file>]`:
- Code dựng task: yêu cầu, danh sách area của spec (id, tên, operation; cùng cách chia như `plan_skeleton`, có `area_sizing`), area map của lượt analyze nếu có, file diff và ticket (cắt 30.000 ký tự).
- Session role `intake` (model của Analyst), chỉ đọc: spec, repo, docs như Analyst; không gọi service. Prompt `src/qadept/roles/prompts/intake.md`.
- Output `brief.json` theo `arch/12` mục 5: `intent`, `scope` (`areas`, `operations`), `rules` (mỗi luật có `text` và `source`: trích dẫn `docs/...:dòng`, `ticket`, `diff` hoặc `request`), `accounts`, `out_of_scope`, `questions` (điều chưa rõ cần dev trả lời), `budget_usd` gợi ý.
- Code kiểm: area và operation phải có trong spec (sai thì bỏ và ghi lại); ít nhất một area. Ghi event `brief.drafted` (mã `B001`...), chi phí session.

### 2.2. Duyệt
- `qadept brief --config <cfg>`: liệt kê brief. `qadept brief --config <cfg> show B001`: in đủ. `qadept brief --config <cfg> approve B001 [--by tên]`: event `brief.approved`.
- Duyệt là bước người (mức C với dev gọi tay, `arch/12` mục 4). Chưa duyệt thì `run --brief` từ chối.

### 2.3. Chạy theo brief
`qadept run --config <cfg> --new "<mục tiêu>" --brief B001`:
- Campaign ghi mã brief. `areas` của campaign lấy từ brief (thay `areas` trong cấu hình).
- Task Analyst và Tester có trường `brief` (`intent`, `rules`, `out_of_scope`). Prompt: luật trong brief là việc ưu tiên; Analyst sinh rule unit cho mỗi luật có nguồn; phần `out_of_scope` không kiểm.
- Report ghi brief ở đầu.

### 2.4. Term
Intake, test brief đã có trong glossary (mục Điểm vào).

## 3. Tiêu chí xong
1. L0: ingest `brief.json` mẫu: area lạ và operation lạ bị bỏ, brief không có area hợp lệ thì lỗi; `brief.approved`; `run --brief` chưa duyệt bị từ chối; task Tester và Analyst có `brief`.
2. Thử intake trên Mealie với 3 yêu cầu mẫu (relay, ước 0,3 đến 0,6 USD): brief chọn đúng area, luật có nguồn, câu hỏi hợp lý. Ghi brief vào kết quả.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/roles/intake.py` (mới): `build_intake_task`, `validate_brief`, `record_brief`, `briefs`, `approve`, `campaign_brief`, `task_brief`, `run_intake`.
- `src/qadept/roles/prompts/intake.md` (mới); `analyst.md`, `tester.md`: trường `brief` trong task.
- `src/qadept/roles/tester.py`, `analyst.py`: task có `brief` khi campaign chạy theo brief; `write_task_dir` tạo thư mục con cho file kèm.
- `src/qadept/ledger/events.py`: `brief.drafted`, `brief.approved`.
- `src/qadept/cli.py`: `qadept intake`, `qadept brief [show|approve]`, `qadept run --brief`; campaign ghi mã brief, `areas` lấy từ brief.
- `eval/harness/f22_intake.py` (mới): thử intake trên lượt đã có area map, qua relay.
- `tests/test_f22_intake.py` (mới, 4 test).

## 5. Kiểm thử
- **30/11, L0** (0 token): 121/121 đạt. File kèm và area map vào task; area và operation lạ bị bỏ (operation hợp lệ kéo theo area của nó); brief không có area hợp lệ thì lỗi; duyệt hai lần bị từ chối; task Tester và Analyst có `brief`; `run --brief` với brief chưa duyệt bị từ chối. **Tiêu chí 1, 3 đạt.**
- **30/11, intake trên Mealie** (`f22_intake.py --from-run f35-l2 --run-id f22-intake`, relay, Sonnet, **0,27 USD** cho 3 yêu cầu, mỗi session 1 đến 2 phút; brief ở `eval/results/f22-intake/mealie-multi-eval/ws/ledger.db`):
  - B001 "sửa phân quyền comment: chỉ người viết hoặc admin được sửa, xóa" (0,11 USD): đúng 1 area `recipe-comments`, 6 operation; 9 luật (không phải người viết thì 403 và dữ liệu không đổi, người viết được sửa, admin được sửa, id không có trả 404 không 500, phạm vi group, không làm hỏng đọc và tạo); 5 mục không kiểm; 4 câu hỏi cho dev đúng chỗ mơ hồ (household manager có được không, admin khác group).
  - B002 "thêm tính năng cookbook lọc theo tag, category" (0,09 USD): 5 area (cookbooks, recipe-crud, explore-cookbooks, organizer-tags, organizer-categories), hơi rộng; 11 luật; câu hỏi đầu tiên là xin diff vì yêu cầu mơ hồ.
  - B003 "fix bug thêm recipe vào list của household khác" (0,07 USD): 2 area; luật gồm không ghi gì khi bị từ chối, list không có, operation anh em (remove-recipe, label-settings) và hồi quy cho chủ list.
  - **Tiêu chí 2 đạt.** Điểm yếu: nhiều luật ghi `source: diff` dù không có diff (agent lấy từ code và area map); cần prompt phân biệt "code" với "diff".

- **30/11, refine** (`qadept intake --refine B001 "<trả lời của dev>"`, relay, 0,07 USD): B004 từ B001 với 4 câu trả lời (household manager không được sửa, admin chỉ trong group của mình, id không có trả 404, PUT chỉ đổi text): luật cập nhật đúng, 0 câu hỏi còn lại, thêm một mục không kiểm; nguồn luật đọc từ code giờ ghi `area-map` (sửa prompt trước đó có tác dụng). L0 thêm `test_refine_dua_brief_truoc_va_tra_loi_vao_task`.

## 6. Đánh giá theo phần
- **Chọn phạm vi:** tốt khi yêu cầu cụ thể (B001, B003); rộng khi yêu cầu mơ hồ (B002), nhưng agent tự hỏi lại.
- **Luật:** đúng hướng lỗi tool quét bỏ sót (quyền, chủ sở hữu, không ghi khi bị từ chối). Nguồn chưa chuẩn (`diff` khi không có diff). Luật dựa trên area map có thể mang giả thuyết của Analyst vào brief; đây là ý muốn (kiểm cả operation anh em) nhưng cần ghi nguồn là `area-map`.
- **Chạy theo brief:** chỉ kiểm ở L0; chưa chạy campaign thật theo brief.

## 7. Còn mở
- Trò chuyện nhiều lượt với dev: có bản một lượt trả lời (`--refine`, 30/11); chưa có hỏi đáp liên tục.
- Brief tự suy từ MR trong CI.
- Chi phí intake chưa tính vào ngân sách campaign.
- Nguồn luật: thêm `code` và `area-map`, không ghi `diff` khi không có diff.
