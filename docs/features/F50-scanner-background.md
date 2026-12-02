# F50. Scanner chạy nền, song song với các session

Trạng thái: build · Mốc: W3 · Kiến trúc liên quan: `docs/features/F17-scanner.md`, `docs/features/F21-parallel.md`, `docs/tech/00-overview.md` mục 2

## 1. Mục tiêu
Rút thời gian của một lượt có bật Scanner mà không đổi hành vi của agent.

Bằng chứng (0 token, đọc ledger và `agent-events.jsonl`; lượt Mealie 6 area, bật Scanner, 2 session song song, `eval/results/f42-l2-scanner`):

| Khâu | Thời gian |
| --- | --- |
| Scanner, chạy trước mọi session | 23 phút (30% của 78 phút) |
| Analyst | 5 phút |
| Tester, 37 session | 46 phút |
| Verifier | 1 phút |
| Reviewer, 8 session | 5 phút |

- Scanner chạy tuần tự từng area (2 phút quét, 2 phút stateful, nhân 6 area) trước khi Dispatcher giao task đầu tiên. Trong 23 phút đó không có session nào chạy.
- Phí dựng session (container, khởi động CLI) là 2 đến 3 giây mỗi session, khoảng 2% thời gian. Khoảng 95% thời gian của Tester là chờ model (khoảng 7 giây mỗi turn). Phần này không cần sửa.

## 2. Thiết kế
- **Chạy nền.** Khi `scanner.background` bật (mặc định bật), `qadept run` chạy phần gọi service của Scanner (`kit surface`, `kit st-scan` từng area, `kit st-triage`) trong một thread nền, rồi vào vòng Dispatcher ngay. Analyst và Tester chạy song song với Scanner.
- **Chỉ thread chính ghi ledger.** Thread nền chỉ gọi tool container và đọc `triage.json`. Danh sách operation theo area và tài khoản được tính ở thread chính trước khi chạy nền. Khi thread nền xong, Dispatcher gọi `ingest_triage` và ghi `scan.completed` trong vòng `step()` kế tiếp (hook `background`). Triage unit và finding 5xx của Scanner vào ledger lúc đó; `queue.make_tasks` gom chúng thành task Tester như unit khác.
- **Verifier chờ Scanner.** Verifier reset môi trường trước mỗi lần chạy lại test. Reset giữa lúc Scanner đang quét làm hỏng id lấy từ `kit surface`; request ghi của Scanner xen giữa reset và test làm sai kết quả chạy lại. Vì vậy Verifier chỉ chạy khi không có session nào chạy và Scanner nền đã xong.
- **Không kết thúc khi Scanner còn chạy.** `_maybe_end` trả False khi Scanner nền chưa xong hoặc chưa nạp.
- **Lỗi của thread nền** được ghi vào `scan.completed` (trường `error`) và log; campaign chạy tiếp như khi Scanner không tìm thấy gì.
- **Tạm dừng giữa chừng.** Tiến trình dừng trước khi Scanner xong thì chưa có `scan.completed`; lần `qadept run` sau quét lại (như hành vi cũ).
- `scanner.background: false` giữ hành vi cũ (quét xong mới vào vòng Dispatcher).

**Rủi ro đã cân nhắc:**
- Tester chạy cùng lúc với request ghi của Scanner (POST). Trước đây dữ liệu Scanner tạo có sẵn trước khi Tester bắt đầu; nay xuất hiện trong lúc Tester chạy. Test của Tester thường tạo object riêng và kiểm theo id, nên ảnh hưởng dự kiến nhỏ; chỉ số canh ở mục 3 đo việc này.
- Triage unit đến muộn hơn (sau khoảng 20 phút thay vì ngay đầu). Chúng vẫn được giao trước khi campaign kết thúc vì `_maybe_end` chờ.

**Không làm:** tăng số session song song của Tester (đổi hành vi, đo riêng); quét nhiều area cùng lúc trong Scanner (chạy nền đã giấu được thời gian quét sau pha Tester).

## 3. Tiêu chí xong
1. L0: với backend giả và Scanner giả chạy nền, Dispatcher giao task trong khi Scanner còn chạy; unit của Scanner được nạp ở thread chính; Verifier không chạy khi Scanner còn chạy; campaign không kết thúc trước khi Scanner nạp xong; lỗi trong thread nền không dừng campaign.
2. L0: `background: false` giữ đúng thứ tự cũ.
3. L1 (0 token, `--mode fake`, Mealie 6 area, bật Scanner): campaign `done`; session đầu tiên bắt đầu trong vòng 2 phút sau khi campaign bắt đầu (trước đây 23 phút); `scan.completed` có số nhóm, finding thẳng và triage unit cùng bậc với lượt chạy trước đó (cùng cấu hình Scanner).
4. Test cũ đạt.

### Đo tác động
Tính năng không đổi prompt, kit hay vai trò; chỉ đổi thời điểm. Không có khâu mục tiêu trong detection funnel.
- **Chỉ số chính:** thời gian một lượt Mealie 6 area có Scanner giảm ít nhất 15 phút so với 78 phút của `f42-l2-scanner`.
- **Chỉ số canh:** tỷ lệ finding bị Verifier trả về vì không tái hiện (`not_reproduced`) và tỷ lệ unit `inconclusive` không cao hơn lượt `f42-l2-scanner` quá 5 điểm phần trăm. Đo trên lượt thật đầu tiên dùng tính năng (lượt thêm K2, bật Scanner), không chạy lượt riêng.

## 4. Thay đổi code
- `src/qadept/scan/scanner.py`: tách `run_scanner` thành `prepare_scan` (đọc ledger, thread chính), `execute_scan` (chỉ gọi tool container, bắt lỗi thành trường `error`) và `finish_scan` (nạp, ghi `scan.completed`); thêm `BackgroundScan` (`start`, `tick`, `busy`, `pending`). `run_scanner` giữ hành vi cũ bằng ba bước đó.
- `src/qadept/dispatch/dispatcher.py`: `DispatchConfig.background`; `step()` gọi `background.tick()`, Verifier không chạy khi `background.busy`; `_maybe_end` chờ khi `background.pending`.
- `src/qadept/cli.py`: `scanner.background` (mặc định bật) dựng `BackgroundScan` thay cho gọi `run_scanner` trước Dispatcher.
- `eval/harness/qadept_run.py`: cờ `--scan-foreground` giữ hành vi cũ.
- `tests/test_f50_scanner_background.py` (mới, 4 test).

## 5. Kiểm thử
- **02/12, L0** (0 token): `tests/test_f50_scanner_background.py` 4/4 (giao task khi Scanner còn quét, Verifier chờ, campaign chờ nạp, lỗi thread nền không dừng campaign, đã quét thì không quét lại, `background: false` giữ thứ tự cũ); `pytest tests` 233/233. **Tiêu chí 1, 2, 4 đạt.**
- **02/12, L1** (0 token, `qadept_run.py --run-id f50-l1-fake --mode fake --fake-delay 20 --scanner --parallel 2`, Mealie 6 area của bench, aspect K3 đến K6, không Analyst): campaign `done` sau 33 phút. Session đầu tiên bắt đầu ở phút 0 (lượt `f42-l2-scanner` chạy Scanner trước: phút 23). Scanner chạy nền xong và nạp ở phút 22,6: 39 nhóm, 6 finding thẳng, 31 triage unit, 2 bỏ, không lỗi (`f42-l2-scanner`: 35, 6, 28, 1). Verifier chạy lần đầu ở phút 22,6, đúng sau khi Scanner xong. Tester giả xong trước Scanner nên campaign chờ Scanner nạp rồi giao tiếp task cho triage unit, đúng thiết kế. Scorecard: `eval/results/f50-l1-fake/mealie-multi-eval/scorecard.md`. **Tiêu chí 3 đạt.**

## 6. Đánh giá theo phần
- **Chạy nền và nạp ở thread chính:** chắc (L0, L1). Kết quả Scanner cùng bậc với lượt chạy trước.
- **Verifier chờ Scanner:** chắc (L0, L1).
- **Thời gian tiết kiệm trên lượt thật:** chưa đo. Ước 15 đến 20 phút, vì pha Tester thật (khoảng 46 phút) dài hơn Scanner (23 phút).
- **Ảnh hưởng tới Tester khi Scanner ghi dữ liệu cùng lúc:** chưa đo; chỉ số canh đo ở lượt thật đầu tiên.

## 7. Còn mở
- Môi trường riêng cho Scanner (stack SUT thứ hai): loại hẳn việc Scanner ghi dữ liệu trong lúc Tester chạy và Verifier không phải chờ; finding 5xx dùng id do Scanner tự tạo sẽ không tái hiện trên môi trường chính. Anh chốt 02/12: chưa làm, chỉ làm khi chỉ số canh xấu đi.
- Chỉ số canh chỉ đo được trên lượt thật, và lượt đó đổi cả cấu hình aspect: nếu chỉ số canh xấu đi thì cần một lượt `background: false` cùng cấu hình để tách nguyên nhân.
