# F17. Scanner: quét bằng Schemathesis, finding thẳng cho 5xx, triage unit cho phần cần phán đoán

Trạng thái: kiểm (bật bằng cấu hình, mặc định tắt) · Mốc: W2 · Kiến trúc liên quan: `docs/arch/03-organization.md` (Scanner), `docs/arch/06-workflow.md` mục 1, `docs/arch/09-quality.md` mục 3

## 1. Mục tiêu
- F35 hướng Tester vào lỗi logic và bỏ việc đi tìm 5xx bằng đầu vào sai. Số gốc lỗi giảm từ 15 xuống 11 (`f35-l2`), phần mất là loại tool quét theo spec bắt được. Cần người khác bắt phần đó, không tốn token.
- Kit đã có `kit st-scan` (Schemathesis với cấu hình an toàn) và `kit st-triage` (gom failure thành nhóm, ví dụ ngắn nhất), nhưng chỉ chạy khi agent tự gọi. Scanner chạy chúng bằng code, đều đặn, rồi nạp vào ledger.
- Hướng đã chốt (DECISIONS 30/11): hạn chế LLM; tín hiệu tự đủ làm bằng chứng thì thành finding không qua LLM.

## 2. Thiết kế
### 2.1. Khi nào chạy
- Full mode, một lần mỗi campaign, trước vòng Dispatcher, trên các area của campaign (`areas`). Ghi event `scan.completed` để chạy tiếp (`run` không `--new`) không quét lại.
- Lệch kiến trúc: `arch/06` cho Scanner chạy song song với Analyst. Bản đầu chạy tuần tự trước (mỗi area vài phút) cho đơn giản; song song để F21.
- Chạy trong tool container sẵn có của Verifier (cùng mạng, cùng proxy F31 nếu có target).

### 2.2. Quét (code, 0 token)
Mỗi area: `kit st-scan --ops <regex path của area> --name area-<id> --account <tài khoản đầu tiên> --methods <cấu hình> --minutes <cấu hình>`. Mặc định `GET,POST`, `--mode all` (cả đầu vào hợp lệ lẫn sai). `st-scan` đã lọc thao tác toàn hệ thống và PUT, PATCH, DELETE. Trên target thật, proxy giới hạn tốc độ và write scope.

Rồi `kit st-triage` một lần cho mọi area: nhóm theo (mã check, operation, thông báo chuẩn hóa), mỗi nhóm một ví dụ ngắn nhất.

### 2.3. Nạp vào ledger
Mỗi nhóm của `st-triage` (operation phải thuộc area của campaign):

| Nhóm (`kind` của st-triage) | Thành | LLM |
| --- | --- | --- |
| `5xx`, ví dụ có body JSON hợp lệ hoặc không có body | **Finding thẳng**: test đơn từ ví dụ (`expect: status < 500`), finding draft (`expect_from: rfc`, câu RFC 9110 15.6, `origin: scanner`). Verifier chạy lại hai lần như mọi finding. Unit (aspect K2 nếu là thao tác ghi, K1 nếu không) kết luận `defect` | Không |
| `input` (đầu vào sai được nhận, đầu vào đúng bị từ chối), `authz`, `doc` (status, content type, schema lệch spec), `other`, `contradicted`, và `5xx` có body bị cắt | **Triage unit** (`origin: scanner`, aspect: `input` K2, `authz` K3, còn lại K1), `basis.scanner` chứa nhóm và ví dụ; trạng thái `ready`, hạng 4 (F34: trên skeleton, dưới rule unit có nguồn) | Có (Tester) |

- Tối đa `max_triage_per_area` triage unit mỗi area (mặc định 6), theo thứ tự ưu tiên của `st-triage`; phần còn lại ghi vào `scan.completed` để báo cáo.
- Unit và finding của Scanner thuộc một task `scanner` của campaign (tạo rồi đánh dấu xong ngay, không giao cho session), để kết luận unit có task như mọi unit.
- **Reviewer bỏ qua finding `origin: scanner`**: bằng chứng là lần chạy lại của Verifier và RFC, không cần LLM duyệt.
- Report: dòng "Người báo" ghi "Scanner (Schemathesis)"; finding 5xx vào mục 4 như F33.

### 2.4. Tester với triage unit
Prompt Tester thêm: unit có `basis.scanner` là tín hiệu của tool quét. Tái hiện ví dụ, tìm nguồn kỳ vọng (spec có thể sai hoặc cũ), kết luận `defect` với finding, hoặc `passed` nếu hành vi đúng và spec sai (ghi lý do), hoặc `inconclusive`.

### 2.5. Cấu hình
```json
"scanner": {"enabled": true, "methods": "GET,POST", "minutes_per_area": 2, "max_triage_per_area": 6}
```
Mặc định tắt cho tới khi đo xong; `qadept_run.py --scanner` để bật trong eval.

## 3. Tiêu chí xong
1. L0: ingest từ một `triage.json` mẫu: nhóm 5xx thành test, finding draft `origin: scanner`, unit `defect`; nhóm `input` thành triage unit `ready` có `basis.scanner`; vượt trần thì dừng; chạy lại không tạo trùng.
2. L0: Reviewer không lấy finding `origin: scanner`; task `scanner` không được giao cho session.
3. Chạy thật trên Mealie (0 token, `--mode fake` cho session): quét 3 area như `f35-l2`, có finding Scanner được Verifier xác minh, có triage unit; ghi số request, thời gian.
4. So với `f35-l2`: số 5xx Scanner bắt được mà department chưa có, và số finding của `f35-l2` mà Scanner cũng bắt (độ trùng với tool).
5. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/scan/scanner.py` (mới): `run_scanner` (st-scan theo area, st-triage, ghi `scan.completed`), `ingest_triage` (finding thẳng, triage unit, trần theo area tính cả lượt trước).
- `src/qadept/scan/common.py` (mới): task `scanner`, `OpMatcher` (path thật thành operation), tài khoản theo header.
- `src/qadept/ledger/events.py`: event `scan.completed`, `traffic.reviewed`.
- `src/qadept/roles/reviewer.py`: `pending` bỏ finding `origin: scanner`.
- `src/qadept/report/reporter.py`: "Người báo" cho finding Scanner.
- `src/qadept/roles/prompts/tester.md`: cách xử lý unit có `basis.scanner` hoặc `basis.traffic`.
- `src/qadept/cli.py`: chạy Scanner trước Dispatcher khi `scanner.enabled`.
- `eval/harness/qadept_run.py`: `--scanner`, `--scan-minutes`, `--traffic-review`.
- `tests/test_f17_scanner.py` (mới, 4 test, chung với F18).

## 5. Kiểm thử
- **30/11, L0** (0 token): 112/112 đạt. `test_ingest_5xx_thanh_finding_con_lai_thanh_triage`: 2 nhóm 5xx thành test và finding draft `origin: scanner`, unit `defect`; nhóm 5xx có body bị cắt và nhóm `input` thành triage unit; nhóm ngoài area bị bỏ; trần 2 thì nhóm `authz` thứ ba bị ghi `over_cap`; task `scanner` đã `done`, không được giao; Reviewer không lấy finding Scanner; nạp lại không tạo trùng. `test_op_matcher`: path cố định thắng path có `{id}`, bỏ base path. **Tiêu chí 1, 2, 5 đạt.**
- **30/11, L1 trên Mealie** (`qadept_run.py --run-id f17-l1 --mode fake --scanner --traffic-review`, 3 area như `f35-l2`, session giả, 0 token, khoảng 7 phút quét): 3 lượt st-scan đều rc 0 (2 phút mỗi area, GET và POST); st-triage ra 18 nhóm; **4 finding thẳng, cả 4 Verifier xác minh** (`GET /api/households/cookbooks?perPage=-769`, `GET /api/recipes/0/comments`, `GET /api/comments?perPage=-146808...`, `POST .../lists/{id}/recipe/{id}` với id không có); 13 triage unit (K2 `input` 10, K1 `doc` 3); 1 nhóm quá trần. Kết quả `eval/results/f17-l1/`. **Tiêu chí 3 đạt.**
- **30/11, so với `f35-l2`** (0 token): 9 operation có finding accepted ở `f35-l2`; Scanner cũng thấy 5xx ở **1/9** (`GET /api/recipes/{slug}/comments`: Scanner dùng slug không có, `f35-l2` dùng recipe của household khác, có thể cùng gốc). 8/9 operation có lỗi do department tìm mà Schemathesis không bắt trong lượt quét này. Ngược lại, 3/4 finding của Scanner là lỗi `f35-l2` không có (tham số `perPage` âm, id không tồn tại). **Tiêu chí 4 đạt.**

- **30/11, kiểm trên Mealie v3.31.0** (`upstream_check.py --run f17-l1`, 0 token): 4 finding Scanner: **1 đã được upstream sửa** (`POST .../lists/{id}/recipe/{id}` với id không có: lỗi thật), 3 vẫn FAIL trên cả hai bản (`perPage` âm trả 500 ở hai endpoint, slug `0` ở comments). Ba finding này giữ nhãn nghi vấn (DECISIONS 30/11).

- **30/11, L2 `f17-l2`** (relay, 2,10 USD, 25 session; 3 area như `f35-l2`, Scanner và rà traffic bật): Scanner 16 nhóm, 3 finding thẳng (cả 3 Verifier xác minh), 13 triage unit; **Tester kết luận 12/13 triage unit là `passed`** (tín hiệu Scanner, chủ yếu "đầu vào sai vẫn được nhận", không phải lỗi theo nguồn), 1 thành lỗi. Rà traffic cuối campaign: 8 nhóm 5xx, cả 8 đã có finding hoặc unit, 0 unit mới. Tổng 28 finding đã xác minh: 4 logic, 24 finding 5xx (12 nhóm). Kiểm trên Mealie v3.31.0: **13/28 đã được sửa** (Tester: logic 2/4, 5xx 10/21; Scanner 1/3). So với `f35-l2` (cùng cấu hình, không Scanner): lỗi logic 4 so với 8, lỗi thật chứng minh được 13 so với 12. Lỗi cài sẵn kích hoạt 2 (2 chính), như `f35-l2`.

- **30/11, Scanner có lấy ngân sách Tester không** (0 token, so `f17-l2` với `f35-l2`, `f35-l2-rep`): không; mọi unit đều chạy, không chạm trần; chi phí Tester 0,54 so với 0,49 và 0,51 USD; rule unit của Analyst ra defect 20 so với 25 và 22 (trong dao động).

- **30/11, lượt lặp `f17-l2-rep`** (song song 3, 1,95 USD, 26 session): Scanner 17 nhóm, 4 finding thẳng, 13 triage unit; 21 finding đã xác minh (7 logic), **9 đã được upstream sửa**. Hai lượt có Scanner: lỗi logic 4 và 7, lỗi thật 13 và 9; hai lượt không Scanner (`f35-l2`, `f35-l2-rep`, chỉ tính accepted): lỗi logic 8 và 9, lỗi thật 12 và 12. Chưa thấy Scanner giúp tăng lỗi thật; khác biệt nằm trong dao động. Giữ Scanner mặc định tắt.

## 6. Đánh giá theo phần
- **Finding thẳng:** chạy được, bằng chứng là lần chạy lại của Verifier; chưa so với bản vá upstream.
- **Triage unit:** đã tạo đúng loại; chưa đo Tester thật xử lý chúng thế nào (session giả). Nhóm `input` (ST202, đầu vào sai được nhận) chiếm phần lớn, có thể nhiều báo nhầm vì spec Mealie lỏng: trần 6 mỗi area giữ chi phí.
- **Độ trùng với tool:** một lượt quét 2 phút mỗi area chỉ là cận dưới của việc Schemathesis bắt được.
- **Unit `defect` khi Verifier trả về:** unit đã đánh `defect` trước khi Verifier chạy lại; finding bị trả về thì unit vẫn `defect` (còn mở).

## 7. Còn mở
- `kit authz-matrix` và `kit lifecycle` trong Scanner (cần `values.json` có id thật; lifecycle sửa và xóa object).
- Chạy song song với Analyst (F21).
- Kết luận `passed` cho unit K1, K2 của operation đã quét sạch.
