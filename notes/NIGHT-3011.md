# Tiến độ đêm 29/11 sang 30/11/2026

Kế hoạch: `notes/NIGHT-PLAN-3011.md`. Chi phí LLM cộng dồn (relay): xem dòng "Tổng chi" ở mỗi mốc. Trần 50 USD.

## Tóm tắt (08:25)
Mọi thứ trên `develop` (đã push); `main` không đổi. Chi phí LLM đêm nay khoảng 23 USD (trần 50), chỉ qua relay. Test L0 134/134.

| Việc | Kết quả |
| --- | --- |
| 1. Scanner (F17, F18) | Xong (mặc định tắt). `f17-l2`: 28 finding đã xác minh, 13 đã được Mealie bản mới sửa; Scanner 3 finding thẳng; Tester kết luận 12/13 triage unit của Scanner không phải lỗi; rà traffic bắt 1 nhóm 5xx bị bỏ sót ở `f35-l2`. Lượt lặp có Scanner: 7 lỗi logic, 9 lỗi thật; so với không Scanner (8, 9 logic; 12, 12 lỗi thật) chưa thấy Scanner giúp. Giữ mặc định tắt. |
| 2. Manager bản gọn | F23 human queue (`queue`, `decide`; 22 unit thiếu kỳ vọng gom thành 7 câu hỏi). F22 intake (`intake`, `--refine`, `brief approve`, `run --brief`; 4 lượt thử, 0,34 USD). |
| 3. Skill theo aspect | Research có nguồn (`research_notes/aspects/`). Skill K3 đến K8 (branch `feature/F36-aspect-skills`), tool F37 `kit cross-account`, `kit mass-assign`, bench `vampi-eval`. Đo (lỗi thật = test FAIL trên Mealie v3.0.0, PASS trên v3.31.0): không skill 12 và 12; skill dài 6; skill ngắn (chỉ oracle và báo nhầm) 15 và 10. VAmPI không phân biệt được (2/9, 3/9 không skill; 2/9 có skill). **Không merge** (branch `feature/F36-aspect-skills`, `research/F36-short-skills` giữ lại). Bài học: dao động giữa hai lượt (khoảng 5 lỗi thật) lớn hơn hiệu ứng của skill; cần bench phân biệt tốt hơn trước khi đo tiếp. |
| 4. UI | F38 `qadept serve`: campaign, finding, unit, trả lời câu hỏi, duyệt brief, tự tải lại khi campaign chạy; kiểm trên trình duyệt. |
| Bằng chứng cho cấu hình hiện tại (F33 đến F35) | Hai lượt cùng 3 area: 12 và 12 finding đã được upstream sửa; 4 area khác: 12/16 (lượt cũ 7/17); Superset 12 lỗi logic accepted, 2/10 lỗi cài sẵn kích hoạt. |
| Khi rảnh | Chấm cơ học tách khỏi judge (cả Superset); F21 song song (25 phút so với 56); F25 `qadept retest` (chạy thật khớp upstream_check); F39 `qadept cleanup`; analysis report HTML; `upstream_check` cho case khác Mealie; đo F29 trên hệ thống đích. |

Vướng: Docker hết dải mạng (chỉ hai lượt eval cùng lúc; 8 mạng không dùng thuộc repo cũ hoặc dự án khác, em không xóa); phiên dừng 03:08 đến 05:20 vì hạn mức.

Cần anh: duyệt quyết định không merge F36; có dọn 8 mạng Docker không dùng không; có đưa `develop` vào `main` không (đề xuất: có, cấu hình hiện tại ổn định và Scanner, UI, queue, intake mặc định không đổi hành vi cũ).

## Đối chiếu với `notes/NIGHT-PLAN-3011.md` (08:30)
| Mục trong kế hoạch | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Việc 1, F17: st-scan, st-triage theo area; 5xx qua Verifier thành finding thẳng, không qua Reviewer; tín hiệu dễ báo nhầm thành triage unit có trần | Xong | `src/qadept/scan/scanner.py`, `docs/features/F17-scanner.md` |
| Việc 1, F18: rà traffic, 5xx chưa thuộc finding thành triage unit, một lần mỗi campaign | Xong | `src/qadept/scan/traffic.py`, `docs/features/F18-traffic-review.md` |
| Việc 1, kiểm: L0; quét thật 0 token; L2 nhỏ; đo finding `f35-l2` mà Schemathesis không bắt | Xong | `tests/test_f17_scanner.py`; `f17-l1`; `f17-l2`, `f17-l2-rep`; Schemathesis chạm 1/9 operation có lỗi của `f35-l2` |
| Việc 2, human queue: gom theo resource, `qadept queue`, `qadept decide`, unit về ready với nguồn người | Xong | `src/qadept/human/queue.py`, `docs/features/F23-human-queue.md` |
| Việc 2, intake: yêu cầu thành test brief, người duyệt, campaign theo brief; term vào glossary; thử 2 đến 3 yêu cầu | Xong | `src/qadept/roles/intake.py`, `docs/features/F22-intake.md` (4 lượt thử) |
| Việc 3, research có nguồn ở `research_notes/aspects/` | Xong | 8 file |
| Việc 3, skill K3 đến K8 trong kit, không tên của case | Xong (trên branch đo) | `feature/F36-aspect-skills`, `research/F36-short-skills` |
| Việc 3, tool tất định hỗ trợ | Xong | `kit cross-account`, `kit mass-assign` (F37) |
| Việc 3, bench lỗi bảo mật công bố, Docker | Xong | `eval/cases/vampi-eval` |
| Việc 3, đo có và không skill trên Mealie và bench mới | Xong, kết quả: không tốt hơn, không merge | `docs/features/F36-aspect-skills.md` mục 5 |
| Việc 4, đọc prototype repo cũ (chỉ đọc), thiết kế, build bản tối thiểu, kiểm trên trình duyệt với `f35-l2` | Xong | `docs/features/F38-ui.md`, `src/qadept/ui/` |
| Khi rảnh 1 đến 10 | 1, 2, 3, 4, 6, 7, 8, 9, 10 xong; 5 (F29) đo, chưa build | Nhật ký dưới |
| Luật chạy: develop, push sau mỗi tính năng, ghi tiến độ, trần 50 USD, chỉ relay, không judge LLM | Đạt | 53 commit trên `origin/develop`; khoảng 23 USD |

Hết phạm vi kế hoạch đêm: merge `develop` vào `main` và duyệt quyết định không merge F36 là việc của anh (`CLAUDE.md`: `main` chỉ nhận merge khi anh duyệt).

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
- **07:22** Bản skill ngắn (`research/F36-short-skills`, chỉ oracle và báo nhầm): `f36-mealie-short` 28 accepted (14 logic), 15 đã được upstream sửa (logic 9), so với không skill 12, 12 và skill dài 6. Đang chạy lượt lặp `f36-mealie-short-rep`. Tổng chi khoảng 19 USD.
- **07:55** Lặp bản skill ngắn `f36-mealie-short-rep`: 20 accepted, 10 đã được upstream sửa (logic 3). Hai lượt bản ngắn 15 và 10, ngang không skill (12, 12). Kết luận F36: không merge. Thư mục làm việc về `develop`. Tổng chi khoảng 21 USD.
- **07:56** Kiểm 0 token: Scanner không lấy ngân sách Tester (`f17-l2` chạy hết unit, chi phí Tester như các lượt không Scanner); ít lỗi logic hơn nằm trong mức dao động. Kết thúc phần chạy; không còn lượt nào chạy nền, không còn stack `m2-` nào.
- **08:25** Lặp F17 `f17-l2-rep` (song song 3, 1,95 USD): 4 finding Scanner, 7 lỗi logic, 9 đã được upstream sửa. Scanner giữ mặc định tắt. Kết thúc đêm: tổng chi khoảng 23 USD; mọi thứ đã push lên `develop`; `main` không đổi; không còn tiến trình hay stack nào chạy.
