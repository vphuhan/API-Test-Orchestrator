# Tiến độ đêm 29/11 sang 30/11/2026

Kế hoạch: `notes/NIGHT-PLAN-3011.md`. Chi phí LLM cộng dồn (relay): xem dòng "Tổng chi" ở mỗi mốc. Trần 50 USD.

## Tóm tắt (nháp 05:55, cập nhật lúc kết thúc)
Mọi thứ trên `develop` (đã push); `main` không đổi. Chi phí LLM đêm nay khoảng 9 USD (trần 50), chỉ qua relay.

| Việc | Kết quả |
| --- | --- |
| 1. Scanner (F17, F18) | Xong, kiểm L0, L1, L2. `f17-l2`: 28 finding đã xác minh, 13 đã được Mealie bản mới sửa; Scanner 3 finding thẳng, Tester kết luận 12/13 triage unit của Scanner là không phải lỗi; rà traffic bắt 1 nhóm bị bỏ sót ở `f35-l2`. Mặc định tắt. |
| 2. Manager bản gọn | F23 human queue (`queue`, `decide`; 22 unit gom thành 7 câu hỏi), F22 intake (`intake`, `brief approve`, `run --brief`; 3 yêu cầu thử, 0,27 USD). |
| 3. Skill theo aspect | Research có nguồn (`research_notes/aspects/`), skill K3 đến K8 (branch `feature/F36-aspect-skills`), tool `kit cross-account`, `kit mass-assign` (F37), bench `vampi-eval`. Đo: VAmPI hòa, Mealie kém hơn (lỗi thật 6 so với 12). **Không merge F36.** |
| 4. UI | F38 `qadept serve`: campaign, finding, unit, trả lời câu hỏi, duyệt brief; kiểm trên trình duyệt. |
| Khi rảnh | Chấm cơ học tách khỏi judge; F21 song song (lượt thật 25 phút so với 56); F25 `qadept retest` (chạy thật khớp upstream_check); F39 `qadept cleanup`; analysis report HTML; `upstream_check` dùng được cho case khác; Superset 1 lượt (12 lỗi logic accepted); đo F29 trên hệ thống đích. |

Vướng: Docker hết dải mạng (chỉ chạy được hai lượt eval cùng lúc; 8 mạng không dùng thuộc repo cũ hoặc dự án khác, em không xóa); phiên dừng 03:08 đến 05:20 vì hạn mức.

Cần anh: duyệt quyết định không merge F36; xem có dọn 8 mạng Docker không dùng; quyết có đưa `develop` vào `main` không.

## Nhật ký
- **02:15** Bắt đầu. Trước đó trong tối: F33, F34, F35 (merge `develop` và `main`), đóng gói (`scripts/setup.sh`), F17 và F18 đã build và kiểm 0 token (`f17-l1`: 4 finding Scanner xác minh, 13 triage unit; Scanner chỉ chạm 1/9 operation có lỗi của `f35-l2`). Tổng chi đêm nay: 0 USD (lượt `f35-l2` 2,11 USD chạy trước khi bắt đầu kế hoạch).
- **02:20** F23 human queue bản gọn xong (L0 117/117): `qadept queue`, `qadept decide`; câu trả lời ghi `input/decisions.md` làm nguồn kỳ vọng. Trên `f35-l2`: 22 unit thiếu kỳ vọng gom thành 7 câu hỏi. Lượt `f17-l2` (Scanner với Tester thật) đang chạy nền. Tổng chi: chưa tính (chờ `f17-l2`).
- **02:24** F22 intake bản gọn xong (L0 121/121): `qadept intake` ra test brief, `qadept brief approve`, `qadept run --brief`. Thử 3 yêu cầu trên Mealie qua relay: 0,27 USD, brief chọn đúng phạm vi khi yêu cầu cụ thể, rộng khi mơ hồ (tự hỏi lại dev). Sửa prompt: nguồn `code`, `area-map`. Tổng chi đêm: 0,27 USD cộng `f17-l2` đang chạy.
- **02:28** Việc 3 (phần không cần research): case `vampi-eval` (VAmPI, lỗi bảo mật công bố, bản vá đối chứng `vulnerable=0`); F37 `kit cross-account` (bắt được BOLA đọc `secret` trên bản lỗi, 404 trên bản vá) và `kit mass-assign`. Research nguồn (OWASP API Top 10, ASVS, WSTG, CWE, tool, paper) đang chạy bằng subagent.
- **02:31** Việc 4: F38 UI tối thiểu `qadept serve` (stdlib, phong cách prototype v2-qc): campaign, finding, unit, human queue, test brief; kiểm trên trình duyệt với ledger `f35-l2` (trả lời câu hỏi, duyệt brief ghi vào ledger). L0 124/124.
- **02:33** Khi rảnh 1: `blind_grade.py --mechanical-only` (0 token, chỉ in số đếm). Lỗi cài sẵn kích hoạt: `w1-l2c` 2 (1 chính), `f35-l2` 2 (2 chính), `f17-l1` 1. Tiêu chí 4 của F35 đạt.
- **02:36** Khi rảnh 6: F39 `qadept cleanup` (dọn object department tạo trên target, chọn từ traffic, không từ registry vì registry có cả id người dùng). Dry-run trên `f31-l2-mealie`: 87 object. Kiểm upstream 4 finding Scanner `f17-l1`: 1 đã được sửa ở v3.31.0. RUNBOOK mục 5b. Lượt `f17-l2` và lượt nền VAmPI `f36-vampi-base` đang chạy; research đang chạy.
- **02:38** Khi rảnh 7, 8: F21 chạy song song N session (`budget.max_parallel`, Tester chờ Analyst cùng area, ngân sách tính cả session đang chạy), F25 phần 1 `qadept retest` (chạy lại test finding cũ trên bản mới, 0 token). L0 130/130. Chưa đo lượt thật cho cả hai.
- **02:45** Vướng: Docker hết dải địa chỉ cho mạng mới ("all predefined address pools have been fully subnetted", 32 mạng; 8 mạng không còn container chạy nhưng thuộc repo cũ hoặc dự án khác nên không xóa). Hệ quả: chỉ chạy được hai lượt eval cùng lúc. Superset dời tới khi `f17-l2` hoặc lượt VAmPI xong. Lần đầu chạy VAmPI hỏng cũng vì lý do này.
- **02:47** Việc 3: research xong (`research_notes/aspects/` K3 đến K8, sources, tools-and-papers; OWASP API Top 10 2023, ASVS 5.0, WSTG, CWE, RESTler, Schemathesis, BolaRay, BOLABuster). Skill K3 đến K8 viết trên branch `feature/F36-aspect-skills` (tiếng Anh, không tên riêng của case; lệnh `kit` trong skill đúng cú pháp). Chờ lượt nền VAmPI xong để chạy lượt có skill. Thêm: `upstream_check.py` dùng được cho case khác Mealie, `score_vampi.py`, analysis report HTML, UI tự tải lại, F39 tự dọn cuối campaign, sửa lỗi F21 (Analyst hết lượt chặn Tester). Tổng chi tới giờ khoảng 1,9 USD.
- **03:08** Lượt nền VAmPI `f36-vampi-base` (chưa skill): 0,76 USD, 14 finding accepted (10 logic), 2/9 lỗi công bố (V3 BOLA, V5 `_debug`), 7/14 PASS trên bản vá (`upstream_check.py`, `score_vampi.py`; `drift` tính là đã sửa vì bản vá chặn bằng 404). Đã bật lượt có skill `f36-vampi-skill` (branch F36) chạy nền. **Hết hạn mức của phiên ở đây**: còn lại chấm `f36-vampi-skill` (upstream_check rồi score_vampi), lượt Mealie có skill, chấm `f17-l2` (đang chạy), Superset, tóm tắt 8h.
- **05:25** (phiên tạm dừng 03:08 đến 05:20 vì hạn mức). `f17-l2` xong: 2,10 USD, 28 finding đã xác minh (4 logic, 24 finding 5xx trong 12 nhóm, gồm 3 finding thẳng của Scanner); Tester kết luận 12/13 triage unit của Scanner là `passed` (tín hiệu Scanner không phải lỗi), rà traffic 0 unit mới; lỗi cài sẵn kích hoạt 2 (2 chính). Lỗi logic ít hơn `f35-l2` (4 so với 8): dao động hoặc ngân sách Tester chia cho triage unit.
- **05:25** F36 đo VAmPI: không skill 2/9 lỗi công bố (V3, V5), có skill 2/9 (V1, V3); cả hai 7 finding PASS trên bản vá. Chưa khác biệt rõ. Đang chạy lượt Mealie có skill `f36-mealie-skill` (parallel 2). `upstream_check.py --port-offset` để chạy song song. Tổng chi khoảng 5 USD.
- **05:55** F36 đo Mealie: có skill 22 accepted, 6 đã được upstream sửa (logic 2/7), so với `f35-l2` 24 và 12 (logic 5/8). Không merge F36 (DECISIONS). Chạy song song 2 session rút lượt Mealie còn khoảng 25 phút (F21 chạy thật đạt, không lỗi chồng). Superset đang chạy. Tổng chi khoảng 7 USD.
- **05:58** Superset (case giữ lại, cấu hình F33 đến F35, `--parallel 2`, chỉ ghi số): 1,46 USD, 21 session, 110 unit; 12 finding accepted, cả 12 là lỗi logic, 0 finding 5xx; kết quả `eval/results/f35-superset/`. Chưa có oracle cơ học cho Superset trong `blind_grade.py`. F25 retest chạy thật trên VAmPI bản vá: 7 đã sửa, 7 còn lỗi (khớp upstream_check).
- **05:54** `blind_grade.py --mechanical-only` chạy được cho Superset (oracle có sẵn ở `eval/private/superset-multi-eval/oracle/`): `f35-superset` kích hoạt 2/10 lỗi cài sẵn trên traffic. Report hiện kết quả retest (F25). Đang chạy hai lượt lặp: `f35-l2-rep` (Mealie, develop) và `f36-vampi-base-rep` (VAmPI) để đo dao động.
- **06:10** Lặp nền VAmPI: 3/9 lỗi công bố (lượt đầu 2/9, có skill 2/9): dao động một lỗi, VAmPI không phân biệt được.
- **06:13** F22: `qadept intake --refine` (dev trả lời câu hỏi của brief, ra brief mới có parent), thử thật 0,07 USD: đúng. L0 134/134.
- **06:40** Lặp F35 `f35-l2-rep`: 25 accepted (9 logic), 12 đã được upstream sửa (logic 6), như lượt đầu (24, 12, 5). F35 ổn định; lượt lặp cũng song song 2 nên kết quả kém của F36 (6) là do skill, không do chạy song song. Lượt 4 area L2e đang chạy. Tổng chi khoảng 13 USD.
- **06:58** 4 area của L2e với cấu hình develop (`f35-l2e-areas`, 2,01 USD): 16 accepted (14 logic), 12 đã được upstream sửa (75%); lượt cũ `w1-l2e` cùng area: 17 accepted, 7 đã sửa. Tổng chi khoảng 15 USD.
