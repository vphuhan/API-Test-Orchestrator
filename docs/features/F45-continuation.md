# F45. Nhiều lượt chạy trong một campaign, mỗi lượt theo yêu cầu của người dùng và nắm được những gì đã làm

Trạng thái: build · Mốc: W4 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 3 (knowledge), `docs/arch/06-workflow.md` (campaign tiếp tục từ ledger), `docs/arch/10-observability-eval.md` mục 2 (coverage ledger), `docs/arch/12-entry-points.md` (intake, test brief)

## 1. Mục tiêu
- Campaign kéo dài qua nhiều session, có thể nhiều ngày (GLOSSARY). Người dùng muốn chạy nhiều lượt trong một campaign, mỗi lượt theo một yêu cầu tùy ý: kiểm thêm, tập trung vào một chỗ, xem lại một kết luận, thử cách khác, mở sang phần mới. Ở lượt nào, Analyst, Tester, Reviewer cũng nắm được campaign đã làm gì để rút kinh nghiệm, không làm lại từ đầu.
- Hiện không làm được:
  - Campaign `done` thì không thêm lượt được; `qadept run` không có `--new` chỉ chạy tiếp campaign đang dở (ví dụ sau lỗi 429) và không nhận yêu cầu mới.
  - Role chỉ thấy rất ít về phần đã làm: Analyst có `existing_units` (danh sách unit, không có kết quả); Tester, Reviewer không thấy gì ngoài task của mình.
- Bằng chứng giá trị: các lượt độc lập trên 3 area cũ của Mealie cộng lại có 24 bug key, mỗi lượt chỉ 7 đến 10, chỉ 4 bug key lượt nào cũng thấy (F41 mục 5). Lượt sau biết lượt trước đã làm gì thì có thể nhắm phần còn lại có chủ đích.
- Khác F40: F40 là vòng hai tự động của Analyst trong một lượt, không có người. F45 là lượt mới do người dùng yêu cầu; F40 có thể chạy bên trong mỗi lượt.

## 2. Thiết kế
### 2.1. Lượt chạy (run)
- **Run:** một lần gọi `qadept run` trong một campaign. Campaign gồm một hoặc nhiều run. Run đầu `r01` là phần từ `campaign.created`; mỗi run sau có event `run.started` (mã `r02`..., yêu cầu, brief). Task, unit, finding thuộc run nào xác định theo seq của event tạo chúng so với seq của `run.started`, nên bảng trạng thái không thêm cột. Unit của Analyst ghi `basis.run`.
- Lệnh: `qadept run --config <cfg> --request "<yêu cầu>"` trên campaign đã có (đang dở hoặc `done`): mở run mới; campaign `done` về `running` (event `campaign.reopened`). Không có `--request` thì như cũ (chạy tiếp run đang dở). `--new` vẫn tạo campaign mới.
- Yêu cầu là lời tự do, không có kiểu cố định. Ví dụ: "kiểm thêm phần quyền ở mealplans", "xem lại các unit inconclusive vì thiếu dữ liệu", "lỗi F012 có ở các operation khác không", "chỉ chạy lại các finding đã báo", "mở sang area organizer-tools".

### 2.2. Diễn giải yêu cầu (intake cho run)
- Session `intake` (F22) nhận yêu cầu và campaign summary (2.3), ra **run brief**: `intent`, `scope` (area, operation), `focus` (việc cụ thể, mỗi việc có lý do và căn cứ trong summary), `reopen` (unit hoặc finding cần làm lại, kèm lý do), `out_of_scope`, `questions`.
- Không có luật cố định theo loại yêu cầu. Code chỉ kiểm brief hợp lệ (area, operation có trong spec; unit, finding trong `reopen` có trong ledger).
- Duyệt: như F22 (`qadept brief approve`). Cấu hình cho phép tự duyệt run brief khi người dùng chạy tay (mức tự chủ theo `arch/04`).
- Code thực hiện brief: unit trong `reopen` về `ready` (event `unit.reopened` có lý do); finding trong `reopen` được `retest` (F25, 0 token) hoặc thành unit cho Tester; area trong `scope` chưa có Analyst trong run này thì có task Analyst mới.

### 2.3. Campaign summary (code, 0 token)
`qadept summary --config <cfg>` đọc ledger của campaign (mọi run), in bản cho người và ghi `summary.json`. Theo area:
- **Ma trận aspect × trạng thái unit** (`passed`, `defect`, `inconclusive`, `blocked`, chưa làm), như coverage ledger ở `arch/10` mục 2.
- **Finding:** tiêu đề, operation, aspect, trạng thái (verified, accepted, returned, rejected, và lý do), run.
- **Hypothesis đã thử:** unit của Analyst có `basis.hypothesis`, kèm kết luận và note của Tester (cắt ngắn).
- **Unit dở:** `inconclusive`, `blocked`, kèm reason code và note.
- **Operation chưa đụng:** không có unit đã kết luận; không có 2xx trong traffic (nếu có traffic).
- **Các run:** yêu cầu, brief, chi phí.
Người dùng đọc bản này để quyết yêu cầu cho run sau; intake và các role dùng `summary.json`.

### 2.4. Lịch sử cho từng role
Mỗi role chỉ nhận phần khớp phạm vi việc của mình (`arch/05` mục 3: không đọc toàn bộ), cắt theo trần ký tự, ở trường `history` của task, kèm `run_brief` của run hiện tại.

| Role | Nhận | Để làm gì |
| --- | --- | --- |
| Intake | Campaign summary, các run trước | Diễn giải yêu cầu thành run brief có căn cứ |
| Analyst | Theo area: finding, hypothesis đã thử và kết quả, unit dở và lý do, operation chưa đụng, area map của run trước | Làm theo `focus` của brief; không lặp hướng đã `passed` y nguyên |
| Tester | Theo operation của task: finding đã có, test và scenario đã chạy được (cách dựng dữ liệu), note và reason của unit dở | Dùng lại cách dựng dữ liệu, tránh ngõ cụt, không báo lại lỗi đã có |
| Reviewer | Theo finding trong lô: finding đã có cùng operation, finding `returned` hoặc `rejected` kèm lý do, lý do người loại (`arch/04` mục 3) | Gộp với lỗi đã báo, chấm nhất quán giữa các run, không duyệt lại điều người đã loại |

- **Analyst:** area map của run trước là đầu vào; run mới viết bản cập nhật (`<area>.r02.md`), không ghi đè.
- **Mã unit của Analyst:** unit không có expectation hiện có mã theo (operation, aspect), nên hypothesis mới trùng mã unit cũ và bị bỏ (F40 mục 7: mất 4 đến 8 unit mỗi lượt). Từ run thứ hai, unit không có expectation mà trùng mã thì lấy mã theo hypothesis (`h:` cộng hash) thay vì bị bỏ. Run đầu giữ cách cũ, để lượt một run không đổi so với bench.
- **Prompt:** phần F45 trong prompt Analyst, Tester, Reviewer, intake nằm trong marker `<!--if:runs-->` (cơ chế cờ của F43); cờ `runs` bật khi campaign có từ run thứ hai. Lượt một run có prompt trùng từng byte với trước F45.
- **Unit đã kết luận:** không chạy lại, trừ khi run brief đưa vào `reopen`.
- **Tester:** test cũ đưa vào task dạng tên và spec (lệnh `kit test`, `kit scenario`), chạy lại được bằng kit.
- **Reviewer:** finding trùng finding đã có thì `merge_with` trỏ tới mã cũ, không tính là mới; Reporter ghi "đã có từ run trước".
- **Report:** campaign report gom mọi run; mỗi run có phần riêng (yêu cầu, việc đã làm, finding mới).

### 2.5. Cách đo (bench F41)
- **Đường nền:** các lượt `full` độc lập của hiệu chỉnh F41 (`f41-cal-1` đến `f41-cal-3`). Số bug key tích lũy sau 1, 2, 3 lượt (union theo thứ tự).
- **Có F45:** chép ledger `f41-cal-1`, chạy run 2 và run 3 trong cùng campaign với yêu cầu viết sẵn, chung chung, không nhắc tên lỗi hay path. Mỗi lần đo dùng một yêu cầu, ví dụ: (a) "Kiểm thêm các area này." (b) "Đào sâu quanh các lỗi đã tìm." (c) "Làm lại các unit chưa kết luận được."
- **Chỉ số:** bug key tích lũy sau run 2 và 3 so với union của 2 và 3 lượt độc lập; số bug key mới mỗi run; chi phí mỗi bug key mới; theo area như F41.
- Chi phí ước: mỗi run khoảng như một lượt `full` (khoảng 4 USD trên 6 area), ít hơn nếu brief hẹp. Hỏi anh trước mỗi lượt.

### 2.6. Lệch kiến trúc
- `arch/03` để Analyst gộp knowledge vào area map ở lần chạy sau. F45 giữ area map theo run (không ghi đè) và đưa lịch sử vào task. Knowledge có cấu trúc làm sau.
- `arch/12` có intake ở đầu campaign; F45 dùng intake ở đầu mỗi run.

## 3. Tiêu chí xong
1. L0: `run --request` trên campaign `done`: event `campaign.reopened`, `run.started` `r02`; task, unit, finding mới ghi run; không có `--request` thì hành vi cũ.
2. L0: `qadept summary` trên ledger mẫu có hai run: ma trận đúng, finding theo trạng thái, hypothesis có kết luận, unit dở có reason, operation chưa đụng.
3. L0: run brief có `reopen` đưa đúng unit về `ready` với `unit.reopened`; không có thì unit đã kết luận giữ nguyên.
4. L0: mã unit của Analyst khác nhau cho hai hypothesis khác nhau trên cùng (operation, aspect); skeleton unit giữ mã cũ.
5. L1 (0 token, session giả): run 2 trên ledger chép từ `f41-cal-1`: task Analyst, Tester, Reviewer đều có `history` đúng phạm vi (Tester chỉ operation của task, Reviewer chỉ operation của lô), campaign `done`, ledger gốc không đổi.
6. L2 (tốn token, hỏi trước): ít nhất yêu cầu (a) trên bench: bug key tích lũy sau run 2 lớn hơn union của 2 lượt độc lập, với khoảng tin như F41. Không đạt thì ghi lại, không tune theo Mealie.
7. Test cũ đạt.

## 4. Thay đổi code
Build trên bản chép repo trong scratchpad trong khi hiệu chỉnh F41 chạy (tiến trình mới của hiệu chỉnh nạp code từ `src/`); chép về repo khi hiệu chỉnh xong.
- `src/qadept/runs.py` (mới): `runs`, `current`, `multi`, `start_run` (mở lại campaign đã xong).
- `src/qadept/ledger/events.py`: event `campaign.reopened`, `run.started`, `unit.requeued`.
- `src/qadept/report/summary.py` (mới): `campaign_summary`, `format_summary`, `analyst_history`, `tester_history`, `reviewer_history` (lọc theo seq của run, cắt theo trần ký tự).
- `src/qadept/roles/analyst.py`: từ run thứ hai mỗi area trong phạm vi có một task Analyst mỗi run; task có `run`, `run_brief`, `history`, area map trước ở `history/area-map.prev.md`; area map lưu `<area>.<run>.md`; mã unit theo hypothesis khi trùng.
- `src/qadept/roles/tester.py`, `src/qadept/roles/reviewer.py`: `run`, `run_brief`, `history` theo phạm vi.
- `src/qadept/roles/intake.py`: `build_intake_task(history=)`, `validate_brief(known=)` thêm `focus`, `reopen`, `kind: run`; `run_brief`.
- `src/qadept/cli.py`: `qadept summary`; `intake --run`; `run --request` (intake rồi chạy, tự duyệt khi `run_brief_auto_approve`); `run --brief` không có `--new` mở run mới; `_requeue`; chạy tiếp run đang dở giữ phạm vi của run brief.
- `src/qadept/flags.py`: cờ `runs`.
- Prompt `analyst.md`, `tester.md`, `reviewer.md`, `intake.md`: đoạn `<!--if:runs-->`.
- `src/qadept/sessions/fake_intake.py` (mới): intake giả cho L1.
- `eval/harness/qadept_run.py`: `--request`; `eval/harness/replay_run.py`: stage `run` (chép nguyên ledger).
- `src/qadept/dispatch/dispatcher.py`: `spent_usd` từ run thứ hai chỉ tính session của run hiện tại (trần `hard_usd` theo run; thấy ở L1 đầu).
- `tests/test_f45_runs.py` (mới, 7 test).
- Đã chép từ bản build về repo sau hiệu chỉnh F41 (`git apply`), code trong repo trùng bản build trước khi sửa `spent_usd`.

## 5. Kiểm thử
- **30/11, L0 trên bản chép** (0 token): 164/164 đạt (6 test mới: mở run trên campaign đã xong và dựng lại projection; summary chỉ tính trước run, finding kèm lý do trả về, hypothesis, unit dở; requeue theo finding; một task Analyst mỗi run, lịch sử và area map trước trong task, mã unit theo hypothesis, area map theo run; Tester và Reviewer nhận lịch sử đúng phạm vi, không có ở run đầu; run brief giữ `reopen` có thật). Prompt với cờ `runs` tắt trùng từng byte với trước F45 (4 file). Tiêu chí 1 đến 4, 7 đạt trên bản chép; chưa chép về repo.
- Thử trên ledger thật (bản chép `f35-l2`, 0 token): `campaign_summary` ra ma trận, 5 finding và 9 unit dở cho `households-cookbooks`; lịch sử Analyst của `recipe-comments` vượt trần 12.000 ký tự và được cắt (`truncated`).

- **30/11, L1 lần đầu `f45-l1`** (0 token, `replay_run.py --stage run` từ `f41-cal-1`, `qadept_run.py --mode fake --request "Kiểm thêm các area này."`): intake giả ra run brief B001, tự duyệt, run `r02` mở lại campaign, 1 unit requeued, 6 task Analyst; campaign kết thúc ngay `budget` vì trần `hard_usd` (5 USD) tính cả 4,28 USD của run 1. **Không đạt.** Sửa: trần theo run; thêm test; L0 165/165.
- **30/11, L1 `f45-l1b`** (0 token, như trên, sau khi sửa): campaign `done`. Run 2: 6 task Analyst (mỗi area một), 7 task Tester, 6 unit mới, 1 unit requeued, area map lưu `<area>.r02.md`. Mọi task.json của run 2 có `run: r02`, `run_brief`, `history`: Analyst 7.572 đến 11.908 ký tự, Tester 3.516 đến 8.860 ký tự; Tester chỉ thấy finding trên operation của task. Ledger gốc `f41-cal-1` không đổi (sha1 như trước). Run 2 không có finding mới (session giả) nên chưa có task Reviewer: lịch sử của Reviewer mới kiểm ở L0. **Tiêu chí 5 đạt** (trừ phần Reviewer).

- **01/12, L2 run 2 trên bench** (relay; bản chép nguyên ledger `f41-cal-1`, `qadept_run.py --request "Kiểm thêm các area này."`, intake tự duyệt run brief; run 2 tốn 3,89 USD, tổng campaign 8,17). `upstream_check.py` rồi `bench_score.py` trên 6 area: bug key tích lũy sau run 2 là **30** (run 1 là 22, thêm 8; nguồn Analyst 18, skeleton 12). Hợp của 2 lượt độc lập: 26, 27, 26; hợp của cả 3 lượt hiệu chỉnh: 29. **Tiêu chí 6 đạt:** thêm một run vào campaign có lịch sử ra nhiều bug key hơn chạy lại từ đầu một lượt độc lập, với chi phí gần bằng (3,89 so với 3,3 đến 4,3 USD mỗi lượt hiệu chỉnh). Một lượt, chưa lặp.

## 6. Đánh giá theo phần
- **Run, run brief, requeue:** chạy được trên ledger thật; trần chi phí đã tính theo run.
- **Lịch sử theo role:** Analyst, Tester có lịch sử đúng phạm vi trên dữ liệu thật; Reviewer mới kiểm ở L0. Lịch sử Analyst chạm trần 12.000 ký tự ở area nhiều finding (danh sách bị cắt), cần xem Analyst thật có dùng được không.
- **Hiệu quả:** chưa đo (L2, tốn token).

## 7. Còn mở
- Gợi ý hướng đi cho người dùng (next-step option) từ summary: để sau, khi có số đo cho biết hướng nào hay ra lỗi.
- Knowledge có cấu trúc từ Tester (công thức dựng dữ liệu, đặc tính service), hết hạn theo basis (`arch/07` mục 5).
- Service có bản mới giữa hai run: unit và finding cũ có basis đổi thành `stale` (F25 phần snapshot, diff).
- UI (F38) hiện summary và nhận yêu cầu cho run mới.
