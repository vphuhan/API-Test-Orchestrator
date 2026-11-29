# Kiến trúc Mode 2: department API testing ảo

Bản tổng hợp các bước 0 đến 11 trong `docs/arch/`. Chi tiết và lý do nằm ở tài liệu của từng bước. Trạng thái: chờ duyệt cuối (27/11/2026).

## 1. Một câu
Mỗi service (một repo) có **một department API testing**. Department có các role như một phòng QA thật. Các vai trò làm việc với nhau qua một **ledger bền**, nên department chạy được qua nhiều session, nhiều ngày và nhiều bản phát hành. Con người ra yêu cầu, xem báo cáo và duyệt khi muốn. Department chỉ dừng chờ người ở việc có thể gây hại.

## 2. Thành phần

![Thành phần của một department](diagrams/components.svg)

| Vai trò | Làm bằng | Tài liệu |
| --- | --- | --- |
| Manager, Analyst, Tester, Reviewer | LLM, mỗi session một task có ngân sách | `03-organization.md` |
| Dispatcher, Scanner, Verifier, EnvOps, Reporter | Code tất định, 0 token | `03-organization.md` |

## 3. Năm quyết định chính
1. **Một department cho một repo.** Agent chỉ thấy repo của department mình cộng docs chung. Luồng xuyên service nằm ngoài bản đầu.
2. **Dispatcher là code ở ngoài, sinh session.** Không có subagent bên trong agent, không có session ôm cả campaign. Chỉ Dispatcher ghi vào ledger.
3. **Work unit là cặp (subject, aspect), có thể gắn expectation.**
   - Skeleton do code sinh từ spec để không sót operation.
   - Luật do Analyst tách từ docs để kiểm nghiệp vụ.
   - Mỗi unit có basis (spec, code, câu trích), dùng để biết khi nào kết luận cũ hết hiệu lực (`05-work-and-state.md`).
4. **Chia theo area, xếp queue theo rủi ro, chạy song song từ đầu** (`06-workflow.md`).
5. **Bốn autonomy level A đến D.** Mức là cấu hình có revision. Mức D chỉ dành cho việc có thể gây hại (`04-human-in-the-loop.md`).

## 4. Luồng

![Hai luồng campaign](diagrams/campaigns.svg)

**Campaign đầu trên một service:**
1. Preflight.
2. Dựng area và skeleton.
3. Manager lập kế hoạch.
4. Scanner, Analyst và Tester chạy song song.
5. Finding đi qua phễu: task gate, Verifier, gộp thô, Reviewer, người tùy chọn (`09-quality.md`).
6. Budget checkpoint 25%, 50%, 75%.
7. Campaign report và cập nhật regression suite.

**Campaign khi có bản phát hành mới** (`07-incremental.md`):
1. So baseline snapshot.
2. Chuyển unit bị ảnh hưởng sang stale.
3. Chạy lại toàn bộ regression suite (0 token) và retest finding cũ.
4. Analyst chỉ đọc diff. Tester chỉ làm unit stale mà test cũ không còn đủ.

## 5. Hợp đồng
- **Cấu hình dự án và `Backend`** cho bên nhận (`08-environment.md` mục 6):
  - `preflight`, `health`, `capabilities`;
  - `reset` (có thể là "không hỗ trợ");
  - `provision_zone`, `cleanup`;
  - `agent(role, prompt, budget)`.
- **Đầu ra của session LLM:** định dạng kit hiện có (`findings.jsonl`, `tests/`, `decisions.tsv`), cộng file kết quả task (mỗi unit một kết luận). Dispatcher nạp và kiểm trước khi ghi ledger.
- **Ledger:** các đối tượng ở `05-work-and-state.md` mục 3. Xuất JSON và Markdown.
- **Người và department:** inbox, queue duyệt, progress report và cuối campaign, diagnostic bundle (`04-human-in-the-loop.md` mục 3, `10-observability-eval.md` mục 4).

## 6. Đi tay ba kịch bản hệ thống đích (kiểm chứng trên giấy)
| Kịch bản | Department xử lý | Lỗ hổng tìm thấy, và cách vá |
| --- | --- | --- |
| "Test kỹ IAM" trên department service-a | Manager đặt phạm vi là các area IAM, độ sâu mức 1. Analyst đọc repo cùng `tài liệu IAM` và `tài liệu IAM` từ docs chung. K4 dùng Organization thử thứ hai của `stg` | (a) **Luật có thể nổ số lượng:** P tách 92 câu luật cho 3 API. Vá: Analyst xếp hạng luật theo rủi ro; Dispatcher chỉ sinh unit cho phần luật trong ngân sách area, phần còn lại ghi "chưa làm" trong báo cáo. (b) **Gán role cho người dùng thật** là thao tác trên định danh: phải nằm trong danh sách system operation, trừ khi người đó là tài khoản thử của department |
| Bản mới đổi 20 operation | Diff đánh dấu stale, hồi quy toàn bộ, Analyst đọc diff của 3 đến 4 area, tester chỉ làm phần thiếu | (c) **Service đã chạy bản mới nhưng repo còn bản cũ** (hoặc ngược lại) thì basis sai. Vá: preflight kiểm phiên bản service khớp revision của repo (R: TargetSnapshot và verifier); không khớp thì dừng campaign, mức D |
| Không reset được, người không trả lời queue | Data zone theo tiền tố và tổ chức thử; dọn theo object registry. Mục C làm theo mặc định; mục D bị chặn và hiện trong báo cáo | (d) **Human queue phình qua nhiều campaign.** Vá: mục quá 3 campaign gộp thành một dòng tóm tắt; mục D vẫn liệt kê đủ. Test hồi quy luôn tự dựng dữ liệu (đã có nguyên tắc `reproducible-evidence`) |

Cả bốn chỗ vá đã được ghi vào danh sách dựng (mục 7).

## 7. Thứ tự dựng mẫu thử

![Lộ trình dựng mẫu thử](diagrams/roadmap.svg)

| # | Việc | Ghi chú |
| --- | --- | --- |
| 1 | E0, E3a. Sửa bộ lọc `kit st-scan` để loại theo phân loại thao tác, không chỉ theo method. Viết phép đo tải của E3a thành bước preflight tự động | 0 token |
| 2 | Ledger (SQLite, sự kiện), nạp đầu ra kit hiện có | Code |
| 3 | Area và skeleton unit việc từ spec | Code |
| 4 | Dispatcher tối thiểu (một tester, tuần tự, lease), task, `kit done` theo task | Code |
| 5 | Vai trò Analyst: area map, expectation, task; xếp hạng luật (vá a) | Prompt; chạy thử nhỏ |
| 6 | Verifier và Reviewer theo lô (dùng lại mã hiện có), kiểm câu trích nguyên văn, rà traffic | Code và prompt |
| 7 | **E1** | Tốn token, hỏi anh |
| 8 | Proxy vào framework, phân loại thao tác (vá b), data zone, object registry, circuit breaker | Code |
| 9 | Song song N tester; **E2, E3b** | Tốn token, hỏi anh |
| 10 | Manager, inbox, human queue (vá d), báo cáo, diagnostic bundle | Prompt và code |
| 11 | Tăng dần: baseline snapshot, diff, kiểm phiên bản service khớp repo (vá c) | Code |
| 12 | Cách xác thực subscription, phép thử chặn đọc thông tin đăng nhập | Code |
| 13 | Đóng băng, rồi M1 đến M6 trên Mealie và Superset | Tốn token, hỏi anh từng phép đo |

## 8. Còn mở
- Entry point cho dev (bản nháp, `12-entry-points.md`): dev gọi tay qua intake ra test brief, hoặc CI gọi theo MR; kiểm trên target branch (thường `develop`), sau khi code xong. Chưa có code.
- Câu hỏi cho nhóm nền tảng hệ thống đích: có reset được không, giới hạn tốc độ thật, có ai dùng chung môi trường không.
- Tiêu chí đo M1 đến M6 (`10-observability-eval.md` mục 5): anh chốt trước khi đo.
- Các con số cần thí nghiệm: task size, model của tester, giá trị của knowledge, số tester song song (`11-experiments.md`). Số đo trên Mealie chỉ là mặc định khởi đầu. Trên dự án thật, department tự đo sức chịu tải ở preflight để đặt số worker của Scanner và giới hạn tốc độ của proxy (F02), và tự chỉnh task size theo chi phí thực tế (`11-experiments.md` mục 3).
- Phần chưa kiểm được trên Mealie và Superset: bất đồng bộ, đồng bộ offline, chống trùng theo header, quy mô 470 operation (`01-requirements.md` mục 5).
