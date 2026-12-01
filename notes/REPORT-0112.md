# Báo cáo đêm 01/12/2026

Kế hoạch: `notes/NIGHT-PLAN-0112.md`. Mọi tính năng mới vào `develop` sau khi qua L0 và có số đo; `main` chưa đổi.

## 1. Tóm tắt
- **Tính năng ban đầu còn thiếu đã làm:** F24, F25 phần 2 (basis của F13), F20, F22 phần 2, F23 phần 2, F26, F28, F27, F19, F29 phần 1 và 2 (Analyst xuyên area), Manager ở checkpoint của F22; UI cả pipeline F48. F29 phần 2 và Manager mới qua L0, L1, chưa L2 (viết sau khi đóng băng, mặc định tắt). Chưa làm: phần LLM rà cách chia area của F29.
- **Đánh giá chẩn đoán (F47) chạy được trên dữ liệu thật**, có catalog 117 lỗi đã biết cho Mealie (32 cài sẵn, 60 trong bug pool, 25 lỗi upstream chưa lượt nào tìm ra do grader session dựng và kiểm).
- **Đo cải tiến trên bench v2** (6 area Mealie, so với 3 lượt hiệu chỉnh, trung bình 21,7 bug key): F45 (thêm run vào campaign) +8 bug key với chi phí bằng một lượt, đạt; F40 (Analyst vòng hai) +5,3 trên 2 lượt, khoảng tin 90% không chứa 0, đạt, đề xuất bật mặc định; F43 (standard invariant) +1,3 trên 2 lượt, khoảng tin chứa 0, chưa kết luận; F40 cộng F43 không cộng dồn (25 so với 27 của F40 một mình); F42 (Scanner id thật) không thêm lỗi thật (21); F46 (hỏi đáp) không đạt, giữ tắt; M5 Superset độ chính xác 12/12; M2 VAmPI department hơn Scanner một mình.
- **Lượt đánh giá cuối trên repo mới (NetBox 4.2.1), code đóng băng tag `final-freeze`:** 3,39 USD, 57 phút; 3/3 finding báo cho người là đúng; Reviewer loại đúng 4 finding sai; 3 lỗi thật nữa mất ở Verifier vì reset của case làm rớt kết nối DB (case đã sửa, không chạy lại).

## 2. Tính năng

| Mã | Việc | Kiểm | Tài liệu |
| --- | --- | --- | --- |
| F24 | Coverage ledger, cost ledger, progress report, `qadept progress`, `qadept coverage` | L0, ledger thật | `docs/features/F24-progress-coverage-cost.md` |
| F25 phần 2, F13 | Baseline snapshot, diff, stale theo basis của unit | L0, source thật v3.0.0 so với v3.31.0 | `docs/features/F25-incremental.md` |
| F20 | Circuit breaker nối Dispatcher | L0, L1 VAmPI | `docs/features/F20-env-health.md` |
| F22 phần 2 | Budget checkpoint 25, 50, 75%, soft cap mức C | L0 | `docs/features/F22-budget-checkpoint.md` |
| F23 phần 2 | Inbox, autonomy level A đến D theo cấu hình | L0 | `docs/features/F23-inbox-autonomy.md` |
| F26 | `qadept.yaml`, `qadept init`, preflight thêm | L0, thử tay | `docs/features/F26-config-init.md` |
| F28 | Diagnostic bundle lọc bí mật | L0, lượt thật | `docs/features/F28-bundle.md` |
| F27 | Phép thử mức lộ bí mật | Docker thật | `docs/features/F27-secret-exposure.md` |
| F19 | Proxy gắn session theo IP, giới hạn theo session | L0, Docker thật | `docs/features/F19-proxy-sessions.md` |
| F29 phần 1 | Gộp area theo đồ thị quan hệ | L0, 5 spec thật | `docs/features/F29-cross-area.md` |
| F29 phần 2 | Analyst xuyên area (`analyst_cross`) | L0, L1 VAmPI | `docs/features/F29-cross-area.md` |
| F22 Manager | Manager ở mốc 50%, 75%: xếp ưu tiên area | L0 | `docs/features/F22-budget-checkpoint.md` |
| F47 | Miss analysis, differential replay, catalog | L0, 20 lượt thật, kiểm tay 15 nhãn | `docs/features/F47-miss-analysis.md` |
| F48 | UI cả pipeline | L0, trình duyệt, trợ lý qua intake thật | `docs/features/F48-ui-pipeline.md` |

## 3. Lượt đo
Bench v2: 6 area Mealie, đối chứng là 3 lượt hiệu chỉnh `f41-cal-1..3` (bug key 22, 20, 23; trung bình 21,7). Component run chép ledger `f41-cal-1` rồi chạy lại phần cần đo (F41 mục 2.3). Bug key đếm bằng `bench_score.py` sau `upstream_check.py` (lỗi thật: FAIL trên v3.0.0, PASS trên v3.31.0). USD là phần chi mới của lượt (bỏ phần chép từ lượt gốc).

| Lượt | Đo gì | USD mới | Finding accepted | Bug key | So với đối chứng |
| --- | --- | --- | --- | --- | --- |
| `f40-c-followup` | F40 vòng hai | 3,15 | 58 | 24 | +2,3 |
| `f40-c-followup-2` | F40 lặp | 3,73 | 72 | 30 | F40 trung bình 27,0: +5,3, khoảng tin 90% [1,7; 9,0] |
| `f43-c-standards` | F43 standard invariant | 1,48 | 36 | 24 | +2,3 |
| `f43-c-standards-2` | F43 lặp | 1,71 | 37 | 22 | F43 trung bình 23,0: +1,3, khoảng tin 90% [-0,3; 3,0], chưa kết luận |
| `combo-f40-f43-1` | F40 cộng F43 | 3,56 | 58 | 25 | +3,3; thấp hơn F40 một mình (27,0): không cộng dồn |
| `f46-c-clarify` | F46 hỏi đáp | 1,64 | 45 | 22 | +0,3 (Tester không chạy lại); 17/17 câu lên người, không đạt |
| `f45-l2-run2` | F45 run 2 | 3,89 | 69 | 30 tích lũy | hợp 2 lượt độc lập 26 đến 27, đạt |
| `f42-l2-scanner` | F42 Scanner id thật, lượt full | 3,78 | 50 | 21 | -0,7: Scanner không thêm lỗi thật trên bench (K3 đến K6) |

Ngoài bench:

| Lượt | Đo gì | USD | Kết quả |
| --- | --- | --- | --- |
| `m5-superset` | M5 di động (Superset, case giữ lại) | 1,45 | độ chính xác 12/12, 4 gốc lỗi thật; ngang lượt cũ (2/10 lỗi đã biết kích hoạt) |
| `m2-vampi-scanner` | M2 so với công cụ (Scanner một mình) | 0 | Scanner kích hoạt 3/9 lỗi công bố, báo đúng 0; department kích hoạt 5 đến 6, báo đúng 2 đến 3 |
| `final-netbox` | Lượt cuối, repo mới | 3,39 | mục 5 |

## 4. Đánh giá chẩn đoán: department bỏ sót lỗi ở đâu
Catalog Mealie: 117 lỗi đã biết sau khi bỏ trùng (32 cài sẵn, 60 trong bug pool, 25 lỗi upstream chưa lượt nào tìm ra, mỗi lỗi có repro FAIL trên v3.0.0, PASS trên v3.31.0). Trên 6 area bench có 65 lỗi. Gán khâu bằng `miss_attrib.py` với differential replay (nhiễu dưới 2% ở 18/20 lượt), kiểm tay 15 nhãn: khâu đúng 15/15, nhãn phụ 13/15 (đã sửa).

**Ba lượt hiệu chỉnh, trung bình mỗi lượt trên 65 lỗi:** bắt được 22,7 theo bug key, cộng 26,3 lỗi đã báo dưới key khác (`found_alias`); lỗi bỏ sót: G0 (tài liệu không có nguồn) 4, G6 (chưa kích hoạt) 4, G7 (kích hoạt mà không thành finding) 3,7, G2 (Analyst không nhắm tới) 2,7, G8 (Verifier, Reviewer loại) 1,7. Không lỗi nào rơi ở G4 (unit không được làm) hay G5 (không gọi tới operation).

**Theo yêu cầu kích hoạt** (gộp 3 lượt, đếm theo lượt × lỗi):

| Lỗi cần | Bắt được | Rơi chủ yếu ở |
| --- | --- | --- |
| tài khoản thứ hai | 85% | G6, G7, G8 |
| phạm vi khác (household, tenant) | 92% | G7, G8 |
| trạng thái trước | 72% | G6, G8 |
| quan hệ giữa object | 54% | G2 |
| giá trị cụ thể (biên, định dạng) | 49% | G0, G2 |
| chuỗi nhiều bước | 0% | G0, G6 |

**Đọc kết quả:**
- Department mạnh ở phân quyền và phạm vi dữ liệu (K3, K4). Đây là phần tool quét bỏ sót, đúng hướng đã chốt 30/11.
- Yếu ở kiểm dữ liệu (giá trị cụ thể) vì cấu hình bench chỉ K3 đến K6 (K1, K2 để Scanner). Bật Scanner (F42 L2) không thêm bug key (21 so với 21,7): lỗi giá trị cụ thể trong catalog cần hiểu nghiệp vụ, không phải fuzzing; hướng tiếp là thêm K2 có luật (Analyst) chứ không phải thêm quét.
- Yếu ở quan hệ giữa object và chuỗi nhiều bước: đã build bước Analyst xuyên area (F29 phần 2), chưa đo L2.
- Phần lớn dao động giữa các lượt cùng cấu hình là lệch nhãn aspect của bug key (`found_alias`), không phải lỗi bị bỏ sót: tính cả lỗi báo dưới key khác, ba lượt hiệu chỉnh ổn định 32 đến 33 trên 35 lỗi của pool cũ. Đề xuất cho F41: gộp key theo chữ ký replay.
- G7 ở lượt F43 cao hơn (8) vì 4 lỗi K3 được kích hoạt nhưng Tester kết luận `inconclusive` do tài liệu không nêu luật quyền theo vai trò; đúng hành vi (chuyển lên human queue), không phải lỗi của Tester. Muốn bắt nhóm này cần người trả lời hoặc case có tài liệu nghiệp vụ.

## 5. Lượt đánh giá cuối: NetBox
**Thiết lập:** NetBox 4.2.1, image chính thức có sẵn trên máy, chưa dùng trong dự án này. Case mới `eval/cases/netbox-eval` (dựng 02:25 đến 02:38): Postgres, Redis, fixture hai tenant (North, South) với quyền theo object, bốn tài khoản (admin, alice biên tập North, bob biên tập South, viewer chỉ đọc), reset bằng DB template. Spec 1.124 operation, 12 tag, `area_sizing` tách thành 121 area; chọn 6 area quanh quyền theo tenant (site, rack, device, prefix, VLAN, tenant). Code đóng băng ở tag `final-freeze`; cấu hình mặc định lúc đóng băng (F40, F43, F46, Scanner tắt; rà traffic bật).

**Kết quả** (`eval/results/final-netbox/`): 3,39 USD, 57 phút, 53 session. 260 unit (239 passed, 11 defect, 10 inconclusive), 7 câu hỏi lên người. 12 finding; grader session đối chiếu với docs và source của NetBox:

| Trạng thái trong department | Số | Grader xếp loại |
| --- | --- | --- |
| accepted (báo cho người) | 3 | 3 đúng: 2 lỗi thật (500 thay vì 400), 1 lệch tài liệu rõ |
| returned (Verifier) | 4 | 3 lỗi thật hoặc lệch rõ, 1 thiết kế |
| rejected (Reviewer) | 4 | 4 thiết kế có chủ ý (Reviewer loại đúng) |
| review_returned | 1 | không rõ, nhiều khả năng thiết kế |

- **Độ chính xác của finding báo cho người: 3/3.** Reviewer loại đúng cả 4 finding sai (ràng buộc quyền của NetBox áp lên chính object, không lên object liên kết).
- **Mất 3 lỗi thật ở Verifier vì case, không vì pipeline:** sau mỗi lần reset, request đầu tới NetBox lỗi `OperationalError: the connection is closed` (NetBox giữ kết nối DB cũ khi DB được tạo lại), nên lần chạy lại thứ nhất `BLOCKED`, lần thứ hai `FAIL` đúng. Reset của case cần khởi động lại app hoặc đặt `DB_CONN_MAX_AGE=0`. Theo yêu cầu, không sửa và chạy lại sau lượt cuối. Nếu tính cả 3 lỗi này, department tìm được 6 lỗi thật hoặc lệch tài liệu trên 6 area của một phần mềm trưởng thành, 3,39 USD.
- **Đọc thêm:** lỗi tìm được thuộc K2, K6, K7 (ràng buộc dữ liệu, 500 ở ràng buộc DB, luật tên duy nhất trong group); 10 unit `inconclusive` và 7 câu hỏi lên người chủ yếu là luật quyền mà docs không nêu, giống Mealie.

## 6. Quyết định Claude chọn, chờ anh duyệt
- Dùng tiêu chí đề xuất ở `docs/arch/10-observability-eval.md` mục 5 cho M1 đến M6.
- F46 giữ tắt sau L2 không đạt (17/17 câu lên người vì tài liệu không nêu luật quyền).
- Rút làn đo từ 6 lượt lặp xuống 2 (F40 lượt 2, F43 lượt 2) để có giờ cho lượt đánh giá cuối; đối chứng là 3 lượt hiệu chỉnh (gồm cả dao động của Analyst nên chặt hơn đối chứng cùng stage).
- Repo mới cho lượt cuối là NetBox 4.2.1 (image có sẵn, không tải gì); chọn 6 area quanh quyền theo tenant; code đóng băng ở tag `final-freeze` trước khi chạy. Sau tag có UI (F48, không đụng pipeline), F29 phần 2 và Manager của F22 (code pipeline, mặc định tắt); lượt NetBox và các lượt Mealie từ 02:21 đều chạy trên checkout ở `final-freeze`, không gồm hai phần này.
- Lượt M5 Superset chạy với tag `m5-freeze` (develop lúc 00:45).

## 7. Việc còn lại
- **Chờ anh duyệt:** bật F40 mặc định (+65% chi phí); tiêu chí M1 đến M6; merge `develop` vào `main`.
- **Chưa đo:** L2 của F29 phần 2 (`cross_area`) và Manager (F22); E1 (task size), E2, E3b; M1 (so với agent tuần tự), M3, M4 (tăng dần, cần F25 phần 2 cộng một cặp bản), M6 (nhiều campaign).
- **Chưa làm:** phần LLM rà cách chia area (F29 mục 2.0); trợ lý chat tự do về campaign (F48); gộp bug key theo chữ ký replay (đề xuất cho F41).
- **Môi trường:** stack của repo cũ chiếm khoảng 3,5 GB trong Docker VM 7,7 GB, làm SUT Mealie bị kill một lần; nên dừng chúng trước lượt đo dài.
- **Dọn:** `.claude/worktrees/dev/eval/results/diff-replay-v3.31.0` là bản chép (đã chép sang checkout chính), có thể xóa; `src/qadept/dispatch/dispatcher.py.orig` ở checkout chính từ 30/11, chưa xóa.

## 8. Chi phí
Relay đêm nay khoảng 31,5 USD: lượt đo trên Mealie 22,9 (8 lượt), M5 Superset 1,45, NetBox 3,39, grader chấm mù 3,77. M2 VAmPI và mọi bước chấm khác (upstream check, replay, miss analysis) 0 token. Grader session chạy bằng tài khoản Claude của ứng dụng, không qua relay.

## 9. Sau 07:00
Hạn mức bị chặn từ khoảng 06:32 tới 12:28 nên kế hoạch dừng ở mốc 06:31. Sau khi mở lại: kiểm trợ lý của UI qua intake thật (test brief B001 đúng dạng). Buổi chiều chạy bộ lỗi mới Vikunja (mục 10).

## 10. Bộ lỗi mới theo bản vá: Vikunja (01/12 chiều)
**Thiết lập:** Vikunja chưa dùng trong dự án. Lượt chạy trên bản 0.22.1; lỗi thật là lỗi FAIL trên 0.22.1 và PASS trên 0.24.6 (image chính thức). Case `eval/cases/vikunja-eval`: Postgres, fixture qua API (bốn tài khoản, team, project chia sẻ đọc và ghi, link share), reset bằng DB template, `upstream_check.freeze_script` cho bản mới. Grader session dựng catalog 21 lỗi upstream từ changelog và source giữa hai bản (`eval/private/vikunja-eval/catalog/`; 12 card chung một gốc). Code đóng băng ở tag `vikunja-freeze`. Hai lượt trên cùng 7 area, chỉ khác cấu hình aspect và Scanner (F49):

| | `vikunja-1` | `vikunja-2-k2scan` |
| --- | --- | --- |
| Cấu hình | K3 đến K6, Scanner tắt (mặc định) | K2 đến K6, Scanner bật |
| Chi phí, thời gian | 4,89 USD, 1 giờ 20 phút | 5,43 USD, 1 giờ 53 phút |
| Finding accepted (Reviewer) / Scanner verified | 37 / 0 | 42 / 11 |
| Lỗi catalog K1, K2 bắt được (9 card, 2 gốc) | 4 card, 1 gốc | 4 card, 2 gốc |
| Lỗi catalog K3 đến K7 bắt được (6 card, 6 gốc) | 1 | 3 |
| Lỗi thật theo upstream check, finding (gốc): Tester / Scanner | 2 (2) / không chạy | 5 (3) / 4 (2) |
| Gốc lỗi thật khác nhau, gộp hai nguồn | 2 | 4 (1 trong đó PASS do đổi API) |
| Precision chấm mù: Tester accepted (lỗi thật / lệch tài liệu / sai) | 31 / 6 / 0 trên 37 | 39 / 2 / 1 trên 42 |
| Precision chấm mù: Scanner verified | không chạy | 11 / 0 / 0 trên 11 |
| Gốc lỗi khác nhau theo chấm mù (mọi nguồn) | 21 | 28 |

Cách chấm (0 token): `upstream_check.py` và `diff_replay.py` với nhãn `vk-0.24.6`, `miss_attrib.py` với catalog của grader. Lỗi catalog "bắt được" là `found_alias` (test của một finding đã báo kích hoạt lỗi theo replay); card Vikunja chưa có `evidence` nên `found` luôn 0.

**Đọc kết quả:**
- **Cấu hình mặc định bỏ K1, K2.** `vikunja-1` chỉ bắt được gốc K2 lớn nhất (12 card chung gốc) nhờ unit K2 lẻ và 5xx Tester tình cờ gặp. Thêm K2 và Scanner (F49) bắt thêm gốc K1 và tăng lỗi thật từ 2 lên 9.
- **K3 đến K7 tăng 1 lên 3, không giảm như lo ngại** dù unit K3 đến K7 ít hơn 11%. Ba lỗi `vikunja-1` rơi ở G7 (test đã kích hoạt nhưng Tester coi là hành vi đúng) thì `vikunja-2` không còn; G6 (chưa tới điều kiện kích hoạt, cần nhiều bước hoặc tài khoản thứ hai) là 2 và 3.
- **Scanner: 11 finding, 4 gốc, cả 11 là lỗi thật** (chấm mù khớp) (gộp bằng cách gọi lại trên 0.22.1, đọc log SUT và route của 0.24.6, 0 token):
  - Task không tồn tại trả 500 thay vì 404 (2 finding): đã sửa ở 0.24.6. Hai finding `accepted` của Tester về assignee của task đã xóa có vẻ cùng gốc này.
  - `filter_by` lấy tên cột từ request đưa thẳng vào SQL, cột sai hoặc rỗng thành lỗi Postgres 500 (2 finding): 0.24 viết lại bộ lọc (`filter` thay `filter_by`, route bucket chuyển sang view), nên PASS trên 0.24.6 là do đổi API, không phải bản vá riêng.
  - Chuỗi tìm kiếm `s` có byte NUL thành lỗi mã hóa của Postgres, 500 (6 finding, 6 operation): vẫn lỗi ở 0.24.6.
  - Danh sách assignee của task luôn 500 trên Postgres (`expected 25 destination arguments`) (1 finding): vẫn lỗi ở 0.24.6.
  - Upstream check (4/11 PASS trên 0.24.6) và chấm mù (11/11 lỗi thật) đo hai việc khác nhau: lỗi đã được upstream sửa, và lỗi thật trên 0.22.1. Không mâu thuẫn.
  - Catalog của grader không có card cho các gốc này (catalog dựng từ changelog), nên số catalog đánh giá thấp Scanner. Mọi lỗi catalog bắt được ở cả hai lượt đều từ finding của Tester.
- **Precision cao, và lỗi thật nhiều hơn hẳn số upstream đã sửa.** Chấm mù xếp 89/90 finding là lỗi thật hoặc lệch tài liệu; finding sai duy nhất là test gửi request không có body nên nhận 400 vì validator. Phần lớn finding `still_fails` của upstream check là lỗi thật mà 0.24.6 chưa sửa (ví dụ ghi dở khi handler không mở transaction, kiểm quyền đọc label có điều kiện OR vô hiệu, đếm phân trang dùng LIKE trong khi truy vấn dùng ILIKE, bulk update không lưu `done_at`). Vì vậy recall theo catalog (lỗi upstream đã sửa) chỉ đo một phần nhỏ: hai lượt tìm 21 và 28 gốc lỗi khác nhau, 14 gốc chung, 7 chỉ `vikunja-1`, 14 chỉ `vikunja-2`.
- **Theo ngưỡng của F49:** tổng lỗi catalog tăng (5 card, 2 gốc lên 7 card, 5 gốc), K3 đến K6 không giảm, precision không giảm (lỗi thật hoặc lệch tài liệu 37/37 thành 41/42; chỉ tính lỗi thật 84% thành 93%), chi phí trong trần 15 USD: đạt cả bốn. Một lượt mỗi bên nên chỉ là tín hiệu; cần lặp trên bench Mealie trước khi đổi mặc định.

**Giới hạn của lần chấm:**
- Chấm mù (anh duyệt 01/12 tối): một agent Sonnet nhận 90 finding (37 + 42 accepted, 11 Scanner verified) đã ẩn danh và xáo trộn, không có lượt, trạng thái, phán quyết hay số đo; chỉ đọc source 0.22.1, source 0.24.6 và tài liệu được cấp cho department; chấm một lần mỗi finding (khoảng 196 nghìn token, tài khoản của ứng dụng, không qua relay). Session phát triển kiểm tay 5 nhãn `real_bug` ngẫu nhiên trên source: 4 đúng, 1 (không xóa được mô tả project) có thể là thiết kế, như chính agent đã ghi. Chưa có lần chấm thứ hai để đo độ ổn định; gốc lỗi do agent gộp; với Scanner khớp phân tích ở trên (4 gốc). Mỗi cấu hình mới có một lượt.
- Nhiễu replay lần đầu 9,6% và 10,5% (tiêu chí F47 2%). Nguồn: body bị kit cắt ở 600 ký tự lệch điểm cắt (68%), hash ngẫu nhiên của link share, danh sách không có thứ tự cố định. Đã sửa `diff_replay.py` (chung, ghi ở F47 mục 5) và tính lại từ log: 0,4% và 0,6%; nhãn F47 ở bảng trên không đổi.
- `unstable` trong upstream check (4 và 12 finding accepted) chưa xét lại; upstream check so kết quả check của test, không so body, nên không chịu nhiễu trên.
- Gốc của lỗi thật do Tester tìm (đọc finding, 0 token): `id` do client gửi khi tạo object gây 500 (label, team; gốc K2 lớn của catalog), assignee của task đã xóa hoặc không tồn tại trả 500 thay vì 404 (trùng gốc với Scanner), saved filter cho người không đọc được filter vẫn xem task qua filter (K4). `vikunja-1` có hai gốc đầu.
