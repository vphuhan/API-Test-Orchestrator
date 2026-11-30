# Kế hoạch đêm 01/12/2026 (00:10 đến 07:00)

Anh giao lúc 00:10: làm hết được bao nhiêu thì làm. Ưu tiên một là đủ các tính năng đề ra ban đầu (`notes/PLAN.md`). Ưu tiên hai là cải tiến để bắt nhiều lỗi hơn, theo benchmark và phân tích sau mỗi lượt. Relay dùng thoải mái; hết token hoặc bị 429 thì chờ rồi chạy tiếp, không dừng sớm.

## 1. Quyền anh đã cho (ghi ở `notes/DECISIONS.md` ngày 01/12)
- Tính năng qua L0 và có số đo thì Claude tự merge vào `develop`. `main` chờ anh duyệt.
- Được mở grader session riêng, đọc `eval/private`: chuyển card lỗi cài sẵn, điền card của pool, chấm mù, làm catalog lỗi upstream (F47 phần E). Session phát triển vẫn không đọc `eval/private` ngoài lớp chung.
- Relay không giới hạn chi phí cho đêm nay, gồm cả F47 phần E và các thí nghiệm lớn (E1, E2, E3b, M1 đến M6).
- Vẫn giữ: không dùng subscription, không chạy Codex, không push lên `main`, không chạy chồng hai lượt trên cùng case, không tune theo tên riêng của case.

## 2. Cách làm cuốn chiếu
Ba làn chạy song song. Không làn nào ngồi chờ làn khác.

| Làn | Nơi chạy | Việc | Token |
| --- | --- | --- | --- |
| A. Lượt đo | Checkout chính (`mode2-explore/`), chạy nền | Lượt thật trên case, mỗi case một lượt một lúc | relay |
| B. Build | Worktree `develop` (`.claude/worktrees/dev`) | Thiết kế, code, L0, L1 với session giả trên case đang rảnh | 0 |
| C. Chấm | Grader session riêng | Card, chấm mù, catalog lỗi upstream | relay |

Quy tắc giữa các làn:
- Checkout chính là bản chạy lượt đo. Chỉ đổi code ở đó giữa hai lượt (tiến trình mới nạp code từ `src/`), bằng `git merge` từ `develop` khi không có lượt nào đang chạy.
- Làn B chạy L1 trên case không bị làn A giữ (khóa F44 theo case). Mealie bận thì dùng VAmPI hoặc Superset.
- Mỗi lượt của làn A bắt đầu xong thì quay về làn B ngay. Lượt xong thì chấm 0 token, ghi kết quả, chọn lượt kế.
- 429 hoặc hết token: lượt tạm dừng, chờ trong nền (vòng lặp kiểm relay mỗi 5 phút), rồi chạy tiếp cùng `--run-id` (campaign chạy tiếp).

## 3. Làn A: hàng đợi lượt đo
Thứ tự, mỗi mục chấm xong mới chạy mục kế trên cùng case:
1. F43 component `tester --standards` (đang chạy từ 23:50).
2. F46 component `--clarify` từ `f41-cal-1` cắt ở `followup`, tắt F40; chấm theo tiêu chí 6 của F46.
3. F45 run 2 `--request "Kiểm thêm các area này."` trên bản chép `f41-cal-1`.
4. F42 L2: lượt `full` 6 area bench có `--scanner`.
4b. Lặp đủ 3 lượt mỗi bên: F40 `followup` thêm 2 lượt, F43 `tester --standards` thêm 2 lượt (lần đầu mỗi bên +2,3 bug key so với hiệu chỉnh), cộng 2 lượt `tester` không cờ làm đối chứng cùng stage.
5. Chấm chung (0 token): `upstream_check.py` cho mọi lượt mới, `bench_pool.py`, `bench_score.py`, `diff_replay.py`, `miss_attrib.py`. Mỗi tính năng ghi đạt hay không theo tiêu chí; đạt thì merge vào `develop` và cân nhắc bật mặc định.
6. **Vòng cải tiến** (lặp tới sáng): đọc phân bố miss cause (F47), chọn khâu rơi nhiều nhất (hiện là G7: kích hoạt mà không thành finding, và G8), đề xuất một thay đổi chung (không theo tên riêng của case), đo bằng component run hợp với khâu đó, so với tham chiếu, nhận khi vượt dao động. Mỗi vòng một mục trong `docs/features/` (F48 trở đi).
7. Song song trên case khác: M5 (Superset, giữ lại, không tune) với cấu hình đã đóng băng; VAmPI kiểm nhanh mỗi thay đổi nhận.
8. Khi hàng đợi trống: E1 (task size 4 so với 8), rồi M1 (department so với agent tuần tự), M2 (so với Schemathesis chạy hết sức).

## 4. Làn B: tính năng còn thiếu, theo thứ tự
Mỗi tính năng đi đủ bốn bước của `CLAUDE.md` (thiết kế, build, kiểm và ghi kết quả, cập nhật tiến độ). Có số đo (L1 hoặc L2) thì merge vào `develop`.

| Thứ tự | Mã | Việc | Ghi chú |
| --- | --- | --- | --- |
| 0 | git | Gộp `feature/F40-analyst-followup`, `feature/F41-F46-bench`, `feature/F47-miss-analysis` vào `develop` trong worktree `dev` | Cả ba đã có số đo; checkout chính đổi khi làn A rảnh |
| 1 | F24 | Progress report, coverage ledger, cost ledger | Cần cho đo và cho người đọc |
| 2 | F13 | Basis của kết luận, xếp hạng luật | Phần còn thiếu của W1 |
| 3 | F20 | Data zone, dọn dẹp, health, circuit breaker | W3 |
| 4 | F19 | Proxy trong `qadept`: gộp phần F31 đã có, gắn session, object registry | W3 |
| 5 | F22 | Budget checkpoint 25, 50, 75%, escalation lên Manager | W4 |
| 6 | F23 | Inbox, autonomy level theo cấu hình | W4 |
| 7 | F25 | Baseline snapshot, diff, `stale`, regression suite | W5, cần cho M3, M4 |
| 8 | F26 | `qadept.yaml`, preflight đầy đủ, `qadept init` | W6 |
| 9 | F28 | Diagnostic bundle | W6 |
| 10 | F27 | Phép thử mức lộ bí mật (không dùng subscription thật) | W6 |
| 11 | F29 | Ranh giới area theo quan hệ resource, unit xuyên area | Đã có thiết kế |
| 12 | M3, M4 | Đo tăng dần (bản lỗi sang bản vá và ngược lại) | Sau F25 |

## 4b. Làm cuối, khi còn thời gian (anh bổ sung 00:55)
Chỉ làm sau khi xong các việc ở mục 3, 4 và các lượt đo. Thứ tự:
1. **UI hoàn chỉnh cho cả pipeline** (mở rộng F38, hiện chỉ có report): chatbot (intake F22, hỏi đáp về campaign), thiết lập môi trường (target, tài khoản, nguồn docs, preflight), chạy và theo dõi campaign (progress F24, human queue F23), xem finding và report. Tham khảo `API Test Orchestrator/prototype` và `qc-hub` (chỉ đọc). Dùng skill thiết kế UI có sẵn (`artifact-design` và các skill UI, UX khác nếu có) để rà bố cục và trải nghiệm. Mã tính năng F48 trở đi.
2. **Lượt đánh giá cuối trên một repo hoàn toàn mới:** sau khi mọi thứ khác xong, đóng băng code (tag git), chọn một service mã nguồn mở chưa dùng bao giờ (không phải Mealie, Superset, VAmPI), dựng case theo `docs/RUNBOOK.md`, chạy một campaign đầy đủ từ analyze tới report. Không sửa code, prompt hay cấu hình sau khi bắt đầu; chỉ ghi lại kết quả và sự cố trong `notes/REPORT-0112.md`.

## 5. Làn C: grader session
1. Chuyển 32 lỗi cài sẵn Mealie và 9 lỗi VAmPI thành bug card (`eval/private/<case>/catalog/`).
2. Điền `defect_class`, `doc_basis`, `trigger_needs` cho 68 card của pool.
3. F47 phần E: lỗi upstream chưa ai tìm ra trên 6 area bench, có `repro` qua kiểm FAIL trên v3.0.0, PASS trên v3.31.0.
4. Chấm mù mỗi lượt mới của làn A khi được nhờ (`blind_grade.py`).
Grader session chỉ trả về số đếm và lớp chung, không gửi tên lỗi về session phát triển.

## 6. Mốc và báo cáo
- Mỗi khoảng 1 giờ: thêm một dòng vào mục 7 (giờ, lượt xong, tính năng xong, chi phí relay đã dùng).
- 06:30: dừng nhận việc mới. Hoàn tất lượt đang chạy nếu kịp, nếu không thì ghi trạng thái để chạy tiếp.
- Trước 07:00: cập nhật `notes/HANDOFF.md`, `notes/PLAN.md`, viết `notes/REPORT-0112.md` (tính năng xong, số đo, cải tiến nhận và bỏ, việc còn lại, chi phí). Commit.

## 7. Nhật ký
- 00:10: lập kế hoạch. F40 `followup` xong (khoảng 2,8 USD, `accepted` 45 lên 58, chưa chấm). F43 `--standards` đang chạy.
- 00:15 (ghi nhầm 00:55 lúc đầu): `develop` nhận F40 đến F47 (L0 192/192); F24 xong (L0 196/196). F43 `--standards` xong; F46 `--clarify` đang chạy. Grader session `grader-f47` đã mở. Anh bổ sung mục 4b (UI, lượt đánh giá cuối trên repo mới).
- 00:37: F24, F25 phần 2 (basis F13), F20, F22 phần 2, F23 phần 2, F26, F28 xong và vào `develop` (L0 217/217). Lượt đo: F40 24 bug key, F43 24, F46 22 (17/17 câu lên người, không đạt) so với hiệu chỉnh 21,7. F45 run 2 đang chạy.
- 06:20: xong cả làn A (F40 lượt 2, F43 lượt 2, F40 cộng F43, F42 có Scanner), lượt cuối NetBox, M5, M2. SUT Mealie bị kill vì hết bộ nhớ lúc 03:06 (stack repo cũ chiếm bộ nhớ); bật lại, chạy lại phần hàng đợi bị hỏng. Hạn mức chặn khoảng 1,5 giờ (00:45 đến 02:20). Đang chấm 3 lượt cuối.
- 06:28: chấm xong 3 lượt cuối (F43 lặp 22, F40 cộng F43 25, F42 21 bug key). Cập nhật REPORT-0112, PLAN, HANDOFF, commit trên `develop`. Kết thúc kế hoạch đêm.
