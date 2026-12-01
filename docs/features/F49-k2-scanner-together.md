# F49. K2 giao lại cho agent, Scanner chạy cùng campaign

Trạng thái: kiểm (đạt ngưỡng trên Vikunja, chờ lặp trên Mealie) · Mốc: M5 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 2 (bảng aspect K1 đến K8)

## 1. Mục tiêu
Quyết định 30/11 giao K1, K2 cho Scanner để Tester tập trung lỗi logic (F35). Scanner lại mặc định tắt (F17, F42), nên cấu hình mặc định không ai kiểm K1, K2 có chủ đích; lỗi loại này chỉ bị bắt khi Tester tình cờ gặp 5xx và rà traffic (F18) nhặt lại.

Bằng chứng:
- F35: sau khi bỏ "đi tìm 5xx bằng đầu vào sai", gốc lỗi giảm 15 xuống 11; phần mất là 5xx do đầu vào sai, "khi chưa có Scanner, các lỗi đó không còn ai bắt".
- F47 trên `f41-cal-1` (Mealie, 6 area, K3 đến K6): lỗi K2 bắt 1/5, K1 0/2; theo yêu cầu kích hoạt, lỗi cần giá trị cụ thể bắt 49%.
- F42 L2 `f42-l2-scanner`: Scanner ra 6 finding 500 (đã xác minh) nhưng cả 6 vẫn FAIL trên Mealie v3.31.0 nên bench (bug key K3 đến K6, lỗi đã được upstream sửa) không tính. Kết luận "Scanner không thêm lỗi thật" dùng thước đo không chấm phần việc của Scanner.
- Lượt cuối `vikunja-1` (01/12, tag `vikunja-freeze`) chạy K3 đến K6, Scanner tắt: không đo được K1, K2.

## 2. Thiết kế
Trở lại cách chia của `arch/05` (lệch ở quyết định 30/11 là K2 hoàn toàn cho Scanner):
- **K1** (hợp đồng: status, schema, header): Scanner. Tester không đi tìm 5xx bằng đầu vào sai (giữ F35).
- **K2** (kiểm tra dữ liệu: bắt buộc, kiểu, biên, trùng): Scanner quét trước; Analyst sinh unit K2 có luật (docs, validator trong code, chuẩn) và Tester kiểm giá trị đã lưu (nhánh "K2: chỉ khi được giao" của prompt F35, có sẵn).
- **Scanner bật** cùng campaign (`scanner.enabled`, id thật của F42, pha stateful). Scanner chạy trước Tester theo từng area; chưa chạy song song theo nghĩa thời gian.

Không đổi code: chỉ cấu hình (`aspects` thêm K2, `--scanner`). Nếu đạt, đổi mặc định ở bước sau (cấu hình mẫu, `qadept init`, `qadept_run.py`).

Rủi ro: unit K2 chiếm chỗ trong trần 40 unit của Analyst (F34) và ngân sách Tester, có thể làm giảm unit K3 đến K6.

## 3. Tiêu chí xong
1. Lượt Vikunja cùng tag `vikunja-freeze`, cùng area, model, `--parallel 2`, `--hard-usd 15` với `vikunja-1`, chỉ khác `--aspects K2,K3,K4,K5,K6 --scanner`; chạy xong, campaign `done` hoặc `budget`.
2. Có unit K2 do Analyst sinh và có finding nguồn Scanner qua Verifier.
3. Grader chấm theo `vikunja-1` (catalog upstream của case, đọc bởi grader session, không bởi session này).

### Đo tác động
- Khâu mục tiêu: lỗi K1, K2 rơi vì không được giao (G2 theo F47) và G0 của K2 (không nguồn).
- Component run: không dùng; so nguyên lượt với `vikunja-1` (cùng code, cùng case). Một lượt mỗi bên nên chỉ là tín hiệu (nhiễu trên Mealie ±2,6 bug key).
- Chỉ số chính: số lỗi catalog K1, K2 bắt được (grader); số lỗi thật (FAIL trên 0.22.1, PASS trên 0.24.6) theo nguồn Scanner và Tester.
- Chỉ số canh: lỗi catalog K3 đến K6 bắt được; precision của finding accepted; số lỗi logic accepted; chi phí.
- Ngưỡng nhận (viết trước khi đo): tổng lỗi catalog bắt được tăng; K3 đến K6 không giảm quá 2; precision không giảm quá 10 điểm phần trăm; chi phí trong trần 15 USD. Đạt thì lặp trên bench Mealie trước khi đổi mặc định.

## 4. Thay đổi code
Không có (chỉ cấu hình lượt).

## 5. Kiểm thử
- **01/12, ghi chú chấm mù:** session đề xuất F49 lỡ mở `eval/private/vikunja-eval/catalog/` (README và card UP-01: area `labels`, aspect K2) khi kiểm catalog đã có chưa. Không đọc thêm. Cấu hình lượt không dùng gì từ catalog (chỉ thêm K2 vào `aspects`, bật Scanner, giữ nguyên area đã chọn trước ở `vikunja-1`).
- **01/12 13:18, khác biệt môi trường so với `vikunja-1`:** grader thêm `VIKUNJA_FILES_BASEPATH: /tmp/vikunja-files` vào `env/compose.yml` của case (cần cho bản 0.24.6 chạy user 1000). Bản 0.22.1 chạy root, thư mục `files` mặc định đã ghi được, nên với SUT của lượt hành vi lưu file coi như không đổi; traffic `vikunja-1` lúc 13:20 không có request tới attachment.
- **01/12, đối chứng `vikunja-1`** (phiên "last run"): xong 14:18, campaign `done`, 4,89 USD; 37 finding accepted, 15 rejected, 1 returned; 8 câu hỏi lên người.
- **01/12 14:18, L2 `vikunja-2-k2scan`** (relay): checkout ở `e1e5f69` (= `vikunja-freeze`); lệnh như `vikunja-1`, cùng câu mục tiêu, thêm `--aspects K2,K3,K4,K5,K6 --scanner`. Cấu hình lượt xác nhận: `aspects` K2 đến K6, `scanner.enabled` true, `real_ids` true. Log: scratchpad của session, `vikunja-2.log`.
- **01/12 16:12, `vikunja-2-k2scan` xong** (`eval/results/vikunja-2-k2scan/`): campaign `done`, 5,43 USD (Analyst 2,67, Tester 1,40, Reviewer 1,36), 1 giờ 53 phút (`vikunja-1`: 4,89 USD, 1 giờ 20 phút). Scanner: 64 nhóm, 11 finding thẳng (cả 11 `verified`, không qua Reviewer, như F42), 33 triage unit, 20 nhóm bỏ. 12 câu hỏi lên người (`vikunja-1`: 8). **Tiêu chí 1, 2 đạt.** Tiêu chí 3 chờ grader.

  | Số đếm trong ledger (chưa chấm) | `vikunja-1` | `vikunja-2-k2scan` |
  | --- | --- | --- |
  | Finding accepted (qua Reviewer) | 37 | 42 |
  | Finding Scanner `verified` | 0 | 11 |
  | Finding rejected | 15 | 8 |
  | Unit K1, K2 (defect) | 3 (3) | 50 (16) |
  | Unit K3 đến K7 (defect) | 292 (47) | 260 (46) |
  | Unit K3 `inconclusive` | 5 | 8 |

  Đọc sơ bộ: unit K3 đến K7 giảm 11% (chen chỗ như rủi ro ở mục 2) nhưng số defect K3 đến K7 gần như giữ (47 và 46). Đây chỉ là số đếm của department; lỗi thật và độ phủ theo catalog do grader chấm.
- **01/12 16:29, `upstream_check` của grader trên 0.24.6** (0 token; `eval/results/upstream-vk-0.24.6/<lượt>.json`, mỗi finding chạy lại 2 lần trên bản vá). Lỗi thật chắc chắn = finding PASS trên bản vá (đã FAIL trên 0.22.1 khi Verifier chạy). Chưa gộp theo gốc lỗi.

  | Finding | `vikunja-1` | `vikunja-2-k2scan` |
  | --- | --- | --- |
  | Accepted, PASS trên bản vá | 2 | 5 |
  | Scanner `verified`, PASS trên bản vá | 0 | 4 (trên 11) |
  | Returned, PASS trên bản vá | 1 | 0 |
  | Accepted, vẫn FAIL trên bản vá | 31 | 25 |
  | Accepted, BLOCKED trên bản vá | 4 | 12 |

  Tổng finding ứng với lỗi đã được upstream sửa: 3 lên 9. Còn chờ `diff_replay`, `miss_attrib` (độ phủ catalog theo aspect) và gộp gốc lỗi. BLOCKED tăng 4 lên 12: chưa rõ nguyên nhân (repro không chạy được trên 0.24.6, có thể do API đổi giữa hai bản); grader cần xem trước khi kết luận.
- **01/12 17:25, `miss_attrib` của grader** (0 token; lớp chung `eval/results/<lượt>/vikunja-eval/miss-summary.md`; catalog 15 lỗi upstream trong 7 area). Session này chỉ đọc lớp chung.

  | Aspect của lỗi catalog | `vikunja-1` bắt / có | `vikunja-2-k2scan` bắt / có | Rơi ở (lượt 2) |
  | --- | --- | --- | --- |
  | K1 | 0/1 | 1/1 | |
  | K2 | 4/8 | 3/8 | G2 5 (`same_op_other_aspect`) |
  | K3 | 0/2 | 0/2 | G6 2 |
  | K4 | 1/3 | 3/3 | |
  | K7 | 0/1 | 0/1 | G6 1 (lượt 1: G7) |
  | **Tổng** | **5/15** | **7/15** | |

  Theo ngưỡng mục 3: tổng lỗi catalog tăng (5 lên 7), đạt; K3 đến K6 không giảm (1 lên 3), đạt; chi phí 5,43 USD trong trần, đạt; precision chờ grader xếp loại finding.

- **01/12 17:40, báo cáo của grader (phiên "last run", lớp chung; chi tiết ở `notes/REPORT-0112.md` mục 10).** Sửa hai điểm ở trên:
  - Lỗi thật của `vikunja-1` là **2**, không phải 3: một finding accepted PASS trên bản vá là drift (API đổi), không phải bản sửa. Vậy lỗi thật **2 lên 9** (Tester 5, Scanner 4/11: `scan.c01.T001`, `T004`, `T007`, `T011`). 7 finding Scanner còn lại vẫn FAIL trên 0.24.6, chưa phân loại.
  - Theo gốc lỗi, catalog bắt **2 gốc lên 5 gốc** (15 card thuộc 8 gốc). K1, K2: 1 gốc lên 2 gốc (thêm gốc K1); 5 card K2 còn lại cùng một gốc, vẫn G2 `same_op_other_aspect` ở cả hai lượt. K3 đến K7 (6 gốc): 1 lên 3; lượt 1 rơi G6 2, G7 `accepted_behavior` 3; lượt 2 rơi G6 3, G7 0.
  - **Mọi lỗi catalog bắt được ở cả hai lượt đều từ finding của Tester**, kể cả gốc K1. 4 lỗi thật của Scanner nằm ngoài catalog (catalog không có card cho các operation đó), nên số catalog đánh giá thấp Scanner.
  - Precision của finding accepted **chưa đo**: ngoài số đã được upstream sửa, còn lại là vẫn FAIL (lượt 1 31/37, lượt 2 25/42), gồm cả lỗi thật chưa sửa lẫn finding sai; cần chấm mù (judge, tốn token, chưa duyệt). Unstable trên bản vá: lượt 1 4, lượt 2 12.
  - Nhiễu replay 9,6% và 10,5% số bước (tiêu chí F47 là 2%): một lượt mỗi bên chỉ là tín hiệu.

  Theo ngưỡng mục 3: tổng catalog tăng, đạt; K3 đến K6 không giảm, đạt; chi phí đạt; precision chưa đo. **Chưa nhận được.**

- **01/12 17:31, bổ sung của grader** (commit `6a6c242`, `notes/REPORT-0112.md` mục 10):
  - 11 finding Scanner gộp còn 5 gốc; 10 finding là lỗi thật: (a) task không tồn tại trả 500 thay vì 404 (2 finding, đã sửa ở 0.24.6); (b) `filter_by` đưa tên cột thẳng vào SQL (2 finding, PASS trên 0.24.6 do đổi API chứ không do bản vá); (c) byte NUL trong tham số tìm kiếm gây 500 (5 finding, vẫn lỗi ở 0.24.6); (d) danh sách assignee luôn 500 trên Postgres (1 finding, vẫn lỗi); (e) 1 chưa rõ. "Scanner 4 lỗi thật theo upstream" đọc lại là 1 gốc sửa thật cộng 1 gốc đổi API; tổng cộng Scanner tìm 4 gốc lỗi thật, 3 gốc không có trong catalog vì upstream chưa sửa.
  - Nhiễu replay đã sửa trong `diff_replay.py`: còn 0,4% và 0,6% số bước (trước 9,6% và 10,5%); nhãn F47 của cả hai lượt không đổi, số catalog ở trên giữ nguyên.

- **01/12, chấm mù precision** (phiên "last run", anh duyệt; commit `44ed418`, `notes/REPORT-0112.md` mục 10): 90 finding ẩn danh, judge chỉ đọc source 0.22.1, 0.24.6 và tài liệu được cấp, chấm một lần; kiểm tay 5 nhãn: 4 đúng, 1 có thể là thiết kế.

  | Nhóm | Lỗi thật | Lệch tài liệu | Sai |
  | --- | --- | --- | --- |
  | `vikunja-1`, Tester accepted (37) | 31 | 6 | 0 |
  | `vikunja-2-k2scan`, Tester accepted (42) | 39 | 2 | 1 (test không gửi body nên nhận 400) |
  | `vikunja-2-k2scan`, Scanner verified (11) | 11 (4 gốc) | 0 | 0 |

  Gốc lỗi khác nhau: 21 (`vikunja-1`) và 28 (`vikunja-2-k2scan`); 14 chung, 7 chỉ lượt 1, 14 chỉ lượt 2. Precision: 100% thành 98% nếu tính cả lệch tài liệu, 84% thành 93% nếu chỉ tính lỗi thật; không giảm quá 10 điểm. Phần lớn finding vẫn FAIL trên 0.24.6 là lỗi thật upstream chưa sửa.

  **Theo ngưỡng mục 3: đạt cả bốn** (tổng catalog tăng, K3 đến K6 không giảm, precision không giảm quá 10 điểm, chi phí trong trần). Một lượt mỗi bên.

## 6. Đánh giá theo phần
- **Scanner chạy cùng campaign:** có lợi rõ. 10/11 finding là lỗi thật, 4 gốc (1 đã sửa ở 0.24.6, 1 mất do đổi API, 2 vẫn lỗi ở 0.24.6), không gốc nào trùng catalog. Catalog dựng từ bản vá nên không thấy lỗi upstream chưa sửa; độ phủ catalog đánh giá thấp Scanner. Finding Scanner vẫn không qua Reviewer (F42); với 10/11 đúng, để thẳng như hiện nay chấp nhận được trên bằng chứng này.
- **K2 giao cho agent:** chưa có tác dụng. 30 unit K2 (3 defect), gốc K2 chính của catalog vẫn rơi G2 `same_op_other_aspect` ở cả hai lượt: operation có được kiểm nhưng dưới aspect khác, không unit K2 nào nhắm đúng. Hướng xem tiếp (không đọc catalog): Analyst sinh unit K2 từ nguồn nào, có phủ ràng buộc chuẩn (RFC, kiểu dữ liệu) không, hay chỉ luật trong docs.
- **K3 đến K7 không bị chen:** unit giảm 11% nhưng defect giữ và gốc lỗi catalog bắt được tăng 1 lên 3; G7 `accepted_behavior` mất ở lượt 2. Một lượt mỗi bên, catalog 8 gốc: chênh chưa quy được cho F49.
- **Kết luận tạm:** Scanner cùng campaign có lợi (lỗi thật thêm, chi phí thêm khoảng 11%); K2 cho agent chưa chứng minh được giá trị; precision đạt (chấm mù). Đạt ngưỡng trên Vikunja với một lượt mỗi bên; theo mục 3, lặp trên bench Mealie trước khi đổi mặc định, và phần K2 nên sửa theo chẩn đoán dưới đây trước lần lặp đó.

### Chẩn đoán K2 (01/12, 0 token, ledger `vikunja-2-k2scan`, prompt ở tag `vikunja-freeze`, lớp chung của miss analysis)
30 unit K2 theo nguồn: Analyst 5 (4 `blocked` vì route Unsplash không được đăng ký trên instance, 1 `passed` về độ dài title), Scanner triage 22 (21 `passed`: Tester xác nhận kỳ vọng của Scanner sai, ví dụ `per_page` âm bị 400 là đúng; 1 `defect`), rà traffic 2 (cả 2 `defect`, gồm 500 khi tạo object với body mang id của object đã có). Lỗi K2 bỏ sót trong lớp chung: `unhandled_error`, mức tài liệu `standard`, cần `specific_value` cộng `prior_state`, tức 5xx với request đúng dạng nhưng giá trị đụng trạng thái đã có.

Ba chỗ hở, đều do thiết kế chứ không do model:
1. **Analyst không có nguồn cho K2 loại này.** Unit cần expectation từ docs, tests hoặc spec; nguồn `standard` (F43, có S08 "5xx là lỗi server, bất kể input", aspect K1, K2) chỉ bật với cờ `standards`, mà cờ này tắt. Lỗi mức `standard` vì vậy không thành unit.
2. **Prompt Tester đẩy nhóm này ra ngoài.** K2 chỉ nói "giới hạn nghiệp vụ và trùng mà spec không nêu"; quy tắc F35 "không đi tìm 5xx bằng đầu vào sai" không phân biệt đầu vào sai dạng (việc của Scanner) với đầu vào đúng dạng đụng trạng thái (không ai làm).
3. **Scanner không sinh được giá trị đụng trạng thái**, và triage của nó tốn 22 unit K2 gần như toàn kỳ vọng sai.

Bằng chứng nhóm lỗi này tới được: 2 unit từ rà traffic ra defect cùng dạng.

Lưu ý chống overfit: Vikunja là case `final` (không tune). Sửa theo chẩn đoán này rồi đo lại trên Vikunja là tune theo case giữ lại; phải đo trên bench Mealie (K2 có 5 lỗi trong 6 area). Session này đã lỡ thấy một card K2 của Vikunja (mục 5); hướng sửa viết ở dạng chung (giá trị đúng dạng đụng trạng thái: id đã có, giá trị trùng, id đã xóa, id của phạm vi khác), cần review chống overfit trước khi nhận.

## 7. Còn mở
- Scanner chạy song song với Tester theo thời gian (hiện chạy trước).
- Thước đo riêng cho Scanner: số 5xx và lệch schema khác nhau đã xác minh, kể cả lỗi chưa được upstream sửa.
- Phân loại 6 finding 500 của Scanner ở `f42-l2-scanner` (lỗi thật chưa sửa hay do đầu vào).
