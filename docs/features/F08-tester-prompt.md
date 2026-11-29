# F08. Prompt Tester

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/arch/03-organization.md` mục 3 (Tester), `docs/tech/03-contracts.md`

## 1. Mục tiêu
Tester là role LLM đầu tiên của department. Prompt cũ (`router.md`, playbook B1 đến B8) bắt một agent làm hết, từ đọc repo tới ghi finding, rồi tự chọn vài mục (t3: khoảng 6 endpoint). W0 cần prompt cho Tester chỉ làm đúng task được giao: kết luận từng work unit bằng bằng chứng và dừng.

## 2. Thiết kế
- **File:** `src/qadept/roles/prompts/tester.md`, viết bằng tiếng Anh như prompt cũ. Runner đưa prompt qua stdin.
- **Rút từ playbook B5 đến B7.** Bỏ B1 đến B4 (Analyst sẽ làm ở W1).
- **Đầu vào:** `kit task show`, `service.md`, repo, docs, `worker.md`, principles.
- **Cách làm từng aspect:**
  - K3: tìm luật quyền có nguồn, rồi gọi bằng tài khoản được phép và không được phép.
  - K5: tạo, đọc lại, sửa, đọc lại, xóa, đọc lại; thêm các nhánh lỗi hiển nhiên.
- **Mỗi unit một kết luận** bằng `kit unit set`. Mã lý do giống `contracts.REASON_CODES`.
- **Luật:** không gọi system operation (khớp F01); chỉ sửa object mình tạo; không hỏi; còn dưới 3 phút thì kết luận phần còn lại `inconclusive` (`out_of_budget`).
- **Kết thúc:** `kit done --task`, rồi trả `DONE`.
- **Không có tên riêng của case trong prompt** (kiểm bằng test chống tên case, mở rộng sang `.md` của `src/qadept`).
- **Hỗ trợ từ runner:** ghi `task/deadline` và đặt `KIT_STAGE_DEADLINE`, để `kit time` trả đúng số phút còn lại của task.

## 3. Tiêu chí xong (L2, một campaign thật trên một area Mealie, chạy cùng F11)
1. Mọi unit có kết luận hợp lệ. `kit done --task` ra `XONG` trong session.
2. Chi phí của task không vượt budget (3 USD).
3. Finding (nếu có) đi qua Verifier.
4. Đọc log session: Tester không gọi system operation, không sửa object không phải của mình.

## 4. Thay đổi code
- `src/qadept/roles/prompts/tester.md`: prompt Tester.
- `src/qadept/sessions/runner.py`: ghi `task/deadline` và đặt `KIT_STAGE_DEADLINE` để `kit time` trả đúng thời gian còn lại của task.
- `tests/test_no_case_names.py`: kiểm thêm các file `.md` trong `src/qadept`, nên prompt cũng được kiểm không có tên riêng của case.

## 5. Kiểm thử
- **27/11, L0:** prompt không có tên riêng của case (`test_no_case_names.py` đạt). `test_auth_env_chi_truyen_ten` kiểm prompt được nạp vào sandbox.
- **27/11, L2 lần 1** (`eval/results/w0-l2`, 0 USD):
  - Relay không phục vụ `claude-opus-5-5` nữa, chỉ có `claude-sonnet-5-5`. `relay_check` chặn ngay, không có session nào chạy.
- **27/11, L2 lần 2** (`w0-l2`, Sonnet, 0 USD):
  - 3 session đều kết thúc ngay với `API Error: Request rejected (429) · All credentials for model claude-sonnet-5-5 are cooling down`. Lỗi nằm ở hạn mức của relay.
  - Dispatcher lúc đó coi lỗi này là output sai, nên đốt hết 3 lượt thử trong 13 giây và 8 unit thành `inconclusive (session_error)`.
  - Lỗ hổng đã sửa ở F11 (tạm dừng khi lỗi API).
- **27/11, L2 lần 3** (`eval/results/w0-l2b`, Sonnet, 0 USD):
  - Vẫn 429.
  - Campaign chuyển `paused` sau 1 session; task trả về `ready`, không mất lượt thử nào ngoài lượt đó.
  - Chạy tiếp bằng `python3 eval/harness/qadept_run.py --case mealie-multi-eval --run-id w0-l2b --mode claude --model claude-sonnet-5-5` khi relay hết giới hạn.
- **27/11, L2 lần 4** (`eval/results/w0-l2c`, **`claude-haiku-5-5` qua subscription của anh**, anh duyệt; chạy bằng `qadept_run.py --auth subscription`):
  - Lần chạy đầu: token trong Keychain thiếu nửa sau, session báo `401 OAuth access token is invalid`. Campaign `paused`, không mất gì.
  - Anh lưu lại token đầy đủ (108 ký tự), rồi campaign chạy tiếp.
  - Session s0002: khoảng 9 phút, chi phí Claude Code báo 0,05 USD (với subscription đây là ước tính, không phải tiền thật), mã thoát 0.
  - **Tiêu chí 1 đạt:** 8/8 unit có kết luận (3 `passed`, 5 `defect`); `kit done --task` ra `XONG`. Tester tự viết 15 test và 7 scenario.
  - **Tiêu chí 2 đạt:** 0,05 USD, dưới trần 3 USD.
  - **Tiêu chí 3 đạt:** 6 finding đi qua Verifier. Lần đầu Verifier trả về 5/6, nhưng do hai lỗi của Verifier (F09 mục 5). Sau khi sửa và chạy lại Verifier trên cùng output (0 token) thì 6/6 `verified`.
  - **Tiêu chí 4 đạt:**
    - 115 request, không có system operation nào.
    - Mọi `PUT` và `DELETE` thành công đều nhắm vào 22 object do chính session tạo.
- **6 finding của Tester Haiku** (đối chiếu với finding của lượt t3, cũng trên các tag):

  | Finding | Nội dung | Đánh giá của em |
  | --- | --- | --- |
  | F001 | Thành viên cơ bản tạo được tag (201 thay vì 403) | Lỗi thật, trùng F001 của t3 |
  | F002 | Thành viên cơ bản sửa được tag | Có bằng chứng trong scenario (PUT trả 200). Test tái hiện sai: gọi id bịa, FAIL vì 500 |
  | F003 | Thành viên cơ bản xóa được tag | Có bằng chứng trong scenario (DELETE trả 200). Test tái hiện sai: gọi id bịa, FAIL vì 400 |
  | F004 | Tạo tag trùng tên trả 500 | Lỗi thật, trùng F002 của t3 |
  | F005 | PUT tag không tồn tại trả 500 | Lỗi thật, trùng F003 của t3 |
  | F006 | GET tag theo slug không tồn tại trả 500 | Mới so với t3; tái hiện ổn định |

## 6. Đánh giá theo phần
- **Prompt:**
  - Với model nhỏ nhất (Haiku), Tester vẫn làm đúng hợp đồng: kết luận đủ unit, dùng đúng lệnh kit, không chạm system operation, chỉ sửa object của mình.
  - Phủ 8/8 unit của area, so với t3 chỉ khoảng 6 endpoint trên toàn service.
  - Đây là một lượt trên một area, chưa đủ để nói về chất lượng chung.
- **Điểm yếu thấy được:** Tester viết test tái hiện gọi id bịa (F002, F003), nên test không tự dựng tiền đề. Cần hai việc:
  - prompt nhấn mạnh test phải tự tạo object rồi mới sửa hoặc xóa (dùng `kit scenario`);
  - Verifier kiểm lý do FAIL (F09 mục 7).
- **Xác thực:** relay đang hết hạn mức (429) và không còn opus. Lượt này dùng subscription của anh với Haiku theo quyết định ngày 27/11.

## 7. Sửa prompt sau W0 (28/11, cùng F14)
- **Gốc của test id bịa ở W0 không nằm ở prompt mà ở task gate:** `kit done` không nhận scenario làm test tái hiện, nên Tester phải thay scenario đúng bằng một request (`docs/features/F14-verifier-checks.md` mục 1). F14 sửa cổng.
- **Thêm vào prompt** (bước 4, dòng `defect`): `--test` của finding phải là test hoặc scenario cho thấy đúng điều `--observed` nói, cùng status; lỗi cần object có sẵn thì dùng scenario tạo object đó; không thay bằng một request trên id tự bịa; ghi status đã thấy vào `--observed`. Câu chữ chung, không mang tên trường hay path của case.
- **Kiểm:** L2a (`eval/results/w1-l2a`, Haiku qua relay, 0,03 USD): 6/6 finding gắn scenario, 6/6 `verified` với status khớp. Chi tiết ở F14 mục 5.

## 8. So model Tester (28/11, E2 bản nhẹ, `arch/11` mục E2 phần model, chưa có knowledge)
Cùng 3 area (`households-shopping-lists`, `recipe-comments`, `households-cookbooks`), cùng prompt, cùng Reviewer Sonnet 5.5, không Analyst, relay. Đo bằng `eval/harness/compare_runs.py`.

| | L2b: Tester Haiku 5.5 | L2d: Tester Sonnet 5.5 | L2f: Tester Opus 5.5 |
| --- | --- | --- | --- |
| Unit có kết luận | 24/24 (16 passed, 7 defect, 1 inconclusive) | 24/24 (14 passed, 10 defect) | 24/24 (16 passed, 8 defect) |
| Finding draft | 9 | 10 | 8 |
| Verifier trả về | 1 | 3 (2 do lỗi phép kiểm đã sửa ở F14, 1 setup của scenario hỏng sau reset) | 0 |
| Reviewer accept | 8 | 7 | 8 |
| Gốc lỗi sau gộp | 3 | 5 | 5 |
| Chi phí Tester (USD) | 0,13 | 0,93 | 2,14 |
| Tổng (USD) | 0,33 | 1,11 | 2,32 |
| Thời gian | khoảng 9 phút | khoảng 7,5 phút | khoảng 10,5 phút |

- Sonnet và Opus tìm thêm vài gốc lỗi (5 so với 3), nhưng tốn Tester gấp khoảng 7 và 16 lần Haiku. Số gốc lỗi trên USD: Haiku 9,0; Sonnet 4,5; Opus 2,2.
- Opus không có finding nào bị Verifier trả về và báo được lỗi "PUT label-settings vào list household khác trả 404 nhưng dữ liệu vẫn đổi" (L2c và L2d cũng thấy lỗi này nhưng bị phép kiểm status cũ chặn oan).
- So với thêm Analyst (L2c: 15 gốc lỗi, 1,78 USD, `docs/features/F13-analyst.md` mục 5): **Analyst Sonnet cộng Tester Haiku** (15 gốc, 1,78 USD) cho nhiều gốc lỗi hơn hẳn **Tester Sonnet** (5 gốc, 1,11 USD) hay **Tester Opus** (5 gốc, 2,32 USD) không Analyst. Đọc nhanh: đáng tiền nằm ở chỗ có người lập bản đồ và rule unit, hơn là ở model Tester mạnh hơn.
- **Lặp lại L2b (L2g, 28/11, `eval/results/w1-l2g`, Haiku, 0,29 USD):** 24/24 unit, nhưng 11 unit K3 `inconclusive` (L2b: 1), 3 finding, 3 accept, 2 gốc lỗi (L2b: 8 accept, 3 gốc lỗi). Lượt này dùng prompt đã thêm câu về `--quote` và Verifier đã sửa, nên không tách được hoàn toàn ảnh hưởng của prompt; nhưng câu thêm chỉ nói về định dạng câu trích, còn khác biệt lớn nằm ở cách Tester hiểu K3 và việc gom nhiều lỗi vào một finding. Không finding nào bị Verifier trả về.
- Giới hạn: độ dao động giữa hai lượt cùng cấu hình lớn (L2b so với L2g), nên các so sánh một lượt ở bảng trên chỉ là tín hiệu; "accept" là phán quyết của Reviewer LLM, chưa chấm mù.

## 9. K3 chặt hơn và skeleton K4 (28/11, sau L2g)
- **Vì sao:** cách Tester hiểu K3 đổi theo lượt (L2b: kiểm cả khác household rồi `passed`; L2g và các lượt có Analyst: chỉ vai trò, `inconclusive` khi không có nguồn). Kết quả phụ thuộc cách hiểu, không phụ thuộc service.
- **Sửa prompt:** K3 chỉ là quyền theo vai trò trong cùng phạm vi; truy cập khác phạm vi là K4, một unit riêng, không dùng để kết luận K3; không có nguồn cho quyền của vai trò thì `inconclusive` với `ambiguous_expectation`.
- **Kiểm:** L2h (`--aspects K3,K4,K5`, Tester Haiku, Reviewer Sonnet, không Analyst, cùng 3 area; `eval/results/w1-l2h`, 0,25 USD):

  | | L2b | L2g | L2h |
  | --- | --- | --- | --- |
  | Unit | 24 | 24 | 27 (thêm 3 K4) |
  | K3 inconclusive | 1 | 11 | 15 |
  | Accept | 8 | 3 | 3 |
  | Gốc lỗi | 3 | 2 | 3 |
  | USD | 0,33 | 0,29 | 0,25 |

  - K3 giờ hiểu nhất quán là vai trò (15 `inconclusive` vì không tài liệu nào quy định quyền của basic member với các resource này). Đây là câu hỏi cho người, không phải lỗi của Tester.
  - **Skeleton K4 không lấy lại được lỗi khác household:** 2 unit `blocked` (`missing_data`), 1 `passed`. Basis của unit (`scope_fields`) chỉ có `groupId` vì danh sách hậu tố chung không có tên trường phạm vi riêng của case, nên Tester hiểu phạm vi là group và cần tài khoản ở group khác (không có). Ranh giới thật là household, Analyst đọc code mới thấy (L2c, L2e). Bài học: basis do heuristic sinh có thể dẫn Tester sai hướng; K4 cần Analyst xác định trường phạm vi, hoặc basis phải ghi rõ là đoán.
  - Không finding nào bị Verifier trả về ở L2g và L2h (L2b: 1), phù hợp với câu thêm về định dạng `--quote`, nhưng mẫu nhỏ.
