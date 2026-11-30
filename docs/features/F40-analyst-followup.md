# F40. Follow-up analysis: Analyst vòng hai sau khi Tester xong một area

Trạng thái: kiểm · Mốc: sau bàn giao 30/11 · Kiến trúc liên quan: `docs/arch/06-workflow.md` (vòng Analyst, Tester), `docs/arch/12-entry-points.md` mục 6 (chạy nhiều vòng)

## 1. Mục tiêu
- Analyst quyết định kiểm cái gì: thêm Analyst thì gốc lỗi tăng từ 3 lên 15, đổi model Tester chỉ tăng từ 3 lên 5 (28/11, `notes/REPORT-2811.md`).
- Analyst hiện chỉ chạy một lần mỗi area, trước Tester, và tự dừng sớm. Trên 5 lượt Mealie gần nhất (`f35-l2`, `f35-l2-rep`, `f35-l2e-areas`, `f17-l2-rep`, `f36-mealie-short`), mỗi session Analyst dùng 0,19 đến 0,43 USD trên trần 1 đến 2 USD, 1,3 đến 2,4 phút trên 15 phút, sinh 21 đến 36 unit trên trần 40. Nới ngân sách không làm nó nghĩ thêm.
- Thứ Analyst chưa có là kết quả thật của Tester: lỗi đã tìm thấy (gợi ý lỗi cùng kiểu ở operation anh em), unit đã `passed` (chỗ đã chắc), unit `inconclusive` vì thiếu dữ liệu (chỗ cần cách dựng khác). Người làm QA đặt giả thuyết vòng sau từ kết quả vòng trước.
- Đây cũng là bước đầu của chạy nhiều vòng: area đã có area map hiện không bao giờ có giả thuyết mới.
- Phạm vi (ghi rõ 30/11): F40 là vòng hai tự động **trong cùng một campaign**. Ý anh về nhiều lượt chạy trong một campaign, mỗi lượt theo yêu cầu của người dùng và nắm được những gì đã làm, là F45 (`docs/features/F45-continuation.md`).

## 2. Thiết kế
### 2.1. Khi nào chạy
- Cấu hình `"analyst_followup": true` (mặc định tắt tới khi đo xong). Chỉ ở full mode, khi `analyst` bật.
- Mỗi area của campaign một lần mỗi campaign: khi area đã có area map, không còn unit `ready` hoặc `in_progress`, không còn task Tester mở chứa unit của area, và chưa có task follow-up của area trong campaign.
- Task role mới `analyst_followup`; model theo `role_models.analyst_followup`, không có thì theo `role_models.analyst`. Ngân sách như Analyst.
- Unit mới về `ready`, Tester làm như mọi rule unit; Reviewer chạy cuối campaign như cũ nên duyệt cả finding của vòng hai. Không có vòng ba.

### 2.2. Đầu vào của task
- Area (id, tên, operation), `aspects`, `brief` nếu có (như Analyst).
- `area-map.md` của vòng một (chép vào thư mục task).
- `units`: mọi unit của area với `subject`, `aspect`, `hypothesis`, `status`, `reason_code`, ghi chú kết luận (cắt 400 ký tự), mã finding nếu có.
- `findings`: finding của area (mọi trạng thái trừ `rejected`): mã, tiêu đề, `observed`, request ở bước hỏng.
- `max_units`: 20.

### 2.3. Việc của Analyst vòng hai (prompt `analyst_followup.md`)
1. **Mở rộng lỗi đã thấy.** Mỗi finding: cùng lỗ hổng có ở operation anh em không (cùng loại kiểm tra quyền, cùng cách lọc theo chủ sở hữu, cùng handler dùng chung); cùng operation với aspect khác; cùng thao tác với tài khoản hoặc vai trò khác. Đọc lại code ở chỗ finding chỉ ra.
2. **Lấp chỗ trống.** Operation hoặc aspect chưa có unit nào, hoặc chỉ có skeleton.
3. **Làm lại chỗ bị chặn.** Unit `inconclusive` vì `missing_data`, `env_error`: viết lại giả thuyết kèm cách dựng dữ liệu khác, nếu có cách.
4. Không lặp unit `passed` hay `defect` đã có; không viết unit chỉ để thử đầu vào sai dạng.

Mỗi unit mới ghi `followup_of`: mã finding, mã unit, hoặc `gap`.

### 2.4. Ingest
- Dùng chung phần kiểm của Analyst (expectation phải có nguyên văn, subject trong area, aspect trong cấu hình, K7 cần expectation, cắt theo hạng).
- Không bắt buộc và không ghi đè `area-map.md`; ghi chú vòng hai (nếu có) lưu thành `area-maps/<area>.followup.md`.
- **Mã unit:** unit vòng một không có expectation có mã theo (operation, aspect), nên mọi giả thuyết vòng hai không có expectation trên cùng operation và aspect sẽ bị bỏ vì "trùng unit đã có". Unit vòng hai không có expectation lấy mã theo (operation, aspect, `fu:` cộng hash của giả thuyết). Trùng ý với unit cũ do prompt tránh (task liệt kê đủ giả thuyết cũ).
- `basis` có `round: 2`, `followup_of`; `origin` vẫn là `analyst` để xếp hạng như rule unit.
- Event `area.followed_up` (area, task, số unit, unit bị bỏ) để không tạo lại task và để report đếm.

### 2.5. Đo
- Cấu hình như `f35-l2` (3 area: `households-shopping-lists`, `recipe-comments`, `households-cookbooks`; `--parallel 2`), thêm `--analyst-followup`. Hai lượt.
- So với `f35-l2` và `f35-l2-rep` (12 và 12 lỗi thật, logic 5 và 6): số finding đã xác minh, lỗi thật trên Mealie v3.31.0 (`upstream_check.py`), tách theo nguồn: unit vòng một và unit vòng hai. Chi phí thêm.
- Ước chi phí: khoảng 2,5 đến 3 USD mỗi lượt (vòng một khoảng 2,1; vòng hai thêm 3 session Analyst khoảng 0,3 mỗi cái và Tester cho unit mới).
- Không tune prompt theo Mealie (không tên trường, path, giá trị của case).

### 2.6. Term
`Follow-up analysis` (glossary): Analyst vòng hai trên một area, đọc kết quả Tester để đặt giả thuyết mới.

## 3. Tiêu chí xong
1. L0: task follow-up chỉ tạo khi area đã có map và Tester xong area, mỗi area một lần mỗi campaign; không tạo khi tắt cấu hình hay ở analyze mode; task có `units` và `findings` của area; unit vòng hai không có expectation không trùng mã unit vòng một; `basis.round == 2`; không ghi đè area map.
2. L1 (session giả, 0 token): một campaign 3 area đi hết vòng một, follow-up, Tester cho unit mới, Reviewer.
3. Hai lượt đo trên Mealie có số so sánh, kể cả khi không tốt hơn. Nhận nếu lỗi thật của hai lượt cộng lại hơn `f35-l2` cộng `f35-l2-rep` (24) rõ hơn mức dao động (khoảng 5) và có lỗi thật đến từ unit vòng hai.
4. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/roles/followup.py` (mới): `make_followup_tasks` (điều kiện ở 2.1, phải có ít nhất một unit của area được kết luận trong campaign), `build_followup_task` (area map, unit kèm kết luận, finding kèm request ở bước hỏng).
- `src/qadept/roles/prompts/analyst_followup.md` (mới): prompt vòng hai.
- `src/qadept/roles/analyst.py`: `ingest_analyst(..., followup=True)`: không cần area map, ghi chú vòng hai vào `area-maps/<area>.followup.md`, mã unit không expectation theo hash giả thuyết, `basis.round`, `basis.followup_of`, trần `max_units` của task, event `area.followed_up`.
- `src/qadept/ledger/events.py`: event `area.followed_up` (chỉ ghi).
- `src/qadept/dispatch/dispatcher.py`: `analyst_followup` trong cấu hình; tạo task vòng hai trong `_dispatch`; task vòng hai xếp cùng hạng với Analyst; model theo `role_models.analyst_followup` rồi `role_models.analyst`.
- `src/qadept/cli.py`: khóa `analyst_followup`, prompt của role mới.
- `src/qadept/sessions/fake_analyst_followup.py` (mới): session giả cho L1.
- `eval/harness/qadept_run.py`: `--analyst-followup`.
- `tests/test_f40_followup.py` (mới, 6 test).

## 5. Kiểm thử
- **30/11, L0** (0 token): 141/141 đạt, 6 test mới. Task vòng hai chỉ tạo khi area hết unit `ready` và hết task Tester mở, ngoài phạm vi campaign thì không tạo, mỗi area một lần, campaign chưa có unit nào được kết luận thì không tạo; task có area map, unit kèm `reason_code` và ghi chú, finding kèm request ở bước hỏng (tài khoản, status); unit vòng hai không có expectation không trùng mã unit vòng một cùng operation và aspect; giả thuyết trùng trong cùng output bị bỏ; area map vòng một không bị ghi đè; Dispatcher chạy Analyst, Tester, vòng hai, Tester cho unit mới rồi kết thúc; tắt cấu hình thì không có vòng hai; model vòng hai lấy theo Analyst. **Tiêu chí 1, 4 đạt.**
- **30/11, L1** (`qadept_run.py --run-id f40-l1 --mode fake --analyst --analyst-followup --no-traffic-review`, 3 area như `f35-l2`, session giả, 0 token, khoảng 1 phút): 3 session Analyst, 11 session Tester, 3 session vòng hai (mỗi area một, chạy khi Tester của area đó xong, xen giữa Tester của area khác); 3 unit vòng hai được Tester làm (2 `passed`, 1 `blocked`); campaign `done`. Kết quả `eval/results/f40-l1/`. **Tiêu chí 2 đạt.**
- **30/11, L2 `f40-l2`** (relay, Sonnet cho Analyst và vòng hai, Haiku cho Tester, 3 area như `f35-l2`, `--parallel 2`, tắt traffic review; 3,34 USD, khoảng 47 phút). Vòng hai: 3 session, 0,89 USD, 30 unit mới (10, 9, 11 theo area; không unit nào bị bỏ); Tester kết luận 11 `defect`, 14 `passed`, 3 `blocked`, 2 `inconclusive`. Finding `accepted`: 34 (vòng một 26, vòng hai 8). Lỗi thật trên Mealie v3.31.0 (`eval/results/upstream-v3.31.0/f40-l2.json`): **18** (vòng một 12, vòng hai 6), logic 6 (vòng một 4, vòng hai 2). So với `f35-l2`, `f35-l2-rep`: 12 và 12 lỗi thật, logic 5 và 6, khoảng 2,1 USD. Lỗi thật vòng hai gồm: bulk PUT cookbook chuyển cookbook sang group khác, bulk PUT lỗi giữa chừng để lại item đã sửa, đổi tên recipe trả slug mới nhưng recipe chỉ còn ở slug cũ, cùng các lỗi 500 khi người không sở hữu sửa hoặc xóa comment.
- **30/11, L2 `f40-l2-rep`** (cùng cấu hình; 2,51 USD): **hỏng, không tính.** Từ 12:09 một session khác chạy `f42-l1`, `f42-l1b`, `f17-l2-scanonly`, `f42-l1-scanonly` trên cùng case `mealie-multi-eval`; các lượt dùng chung tên tool container `qa-tool-<department>` và chung SUT, nên container Verifier của lượt này bị xóa. Từ 12:28 mọi lần chạy lại của Verifier là `ERROR`; 46 finding đều `returned`, Reviewer không chạy. Phần Analyst và Tester vẫn chạy: vòng hai 3 session, 0,87 USD, 38 unit mới (16 `defect`). Upstream check trên 46 finding chưa duyệt (chỉ tham khảo, chưa qua Verifier và Reviewer, có thể trùng): 18 `fixed_upstream`, trong đó 6 từ unit vòng hai. Kết quả ledger ở `eval/results/f40-l2-rep/`.
- **30/11, L2 `f40-l2-rep2`** (chạy lại lượt lặp, cùng cấu hình, đã kiểm không có lượt nào khác trên case; 3,47 USD, khoảng 41 phút). Vòng hai: 3 session, 1,16 USD, 34 unit mới (7, 13, 14), Tester kết luận 23 `defect`. Finding `accepted`: 32 (vòng một 19, vòng hai 13). Lỗi thật: **15** (vòng một 9, vòng hai 6), logic 8 (vòng một 5, vòng hai 3).
- **Đếm theo lỗi khác nhau** (`eval/harness/bench_score.py` của F41, gộp finding cùng operation và aspect, 0 token). Nhiều lỗi thật của vòng hai trùng lỗi vòng một trong cùng lượt (ví dụ người không sở hữu PUT, DELETE comment trả 500; bulk PUT chuyển cookbook sang household khác), Reviewer không gộp vì là finding của task khác nhau. Bug key khác nhau: `f35-l2` 10, `f35-l2-rep` 7 (trung bình 8,5); `f40-l2` 13, `f40-l2-rep2` 9 (trung bình 11,0). Hiệu +2,5, khoảng tin 90% từ -1,0 đến 6,0 (dưới 3 lượt mỗi bên, chỉ là tín hiệu). Vòng hai là nguồn của 4 và 3 bug key; 2 bug key mỗi lượt chưa có trong pool. Theo area: `households-cookbooks` +1,5, `households-shopping-lists` -0,5, `recipe-comments` +1,5.
- **Tiêu chí 3:** theo số finding lỗi thật như đã ghi ở 3, hai lượt cộng lại 33 so với 24, hơn mức dao động, và có 12 lỗi thật từ vòng hai: đạt theo chữ. Nhưng số này đếm trùng; theo bug key khác nhau mức tăng là +2,5 mỗi lượt, nằm trong dao động. **Chưa đủ để bật mặc định.** Ba area này đã bị coi là vắt kiệt (quyết định F41 ngày 30/11), nên đo tiếp trên 6 area của bench v2.

- **01/12, component run `followup` trên bench v2** (relay; ledger chép từ `f41-cal-1` cắt ở `followup`, bật `--analyst-followup`; thêm khoảng 2,8 USD: vòng hai 1,39, Reviewer 1,37). `bench_score.py` trên 6 area bench: **24 bug key** (vòng hai là nguồn của 4), so với `f41-cal-1` 22 và trung bình 3 lượt hiệu chỉnh 21,7 (+2,3). Finding `accepted` 45 lên 58. Một lượt, chưa kết luận; xếp thêm 2 lượt lặp (kế hoạch đêm 01/12).

- **01/12, lượt lặp `f40-c-followup-2`** (cùng cấu hình; SUT bị kill vì hết bộ nhớ lúc 03:06, gần cuối lượt, sau khi Reviewer đã chạy; khoảng 2,7 USD thêm): **30 bug key** (vòng hai là nguồn của 8), 72 finding accepted. Hai lượt: 24 và 30, trung bình 27,0 so với 21,7 của 3 lượt hiệu chỉnh, **hiệu +5,3, khoảng tin 90% [1,7; 9,0]**. So với đối chứng cùng stage (`f46-c-clarify`, cắt ở `followup`, không F40: 22): +2 và +8. Theo tiêu chí 3: hai lượt cộng 54 so với 43,3 (+10,7, vượt mức dao động khoảng 5), có bug key từ vòng hai. **Tiêu chí 3 đạt trên bench v2.** Chi phí thêm khoảng 2,7 đến 2,8 USD mỗi campaign 6 area (khoảng +65%). Đề xuất bật mặc định, chờ anh duyệt vì đổi chi phí.

## 6. Đánh giá theo phần
- **Tạo task và ingest:** đạt. Mỗi area một task vòng hai, chạy đúng lúc Tester xong area; không unit nào bị bỏ vì trùng mã (vòng một vẫn bỏ 4 đến 8 unit mỗi lượt vì lỗi mã cũ, xem 7).
- **Chất lượng giả thuyết vòng hai:** tỉ lệ `defect` 11/30 và 16/38, cao hơn vòng một (khoảng 1/4). Phần lớn unit vòng hai mở rộng từ finding (`followup_of` là mã finding), phần còn lại lấp chỗ trống.
- **Lỗi thật:** vòng hai sinh 6 finding lỗi thật mỗi lượt, nhưng phần lớn là lỗi vòng một đã thấy, tìm lại qua operation anh em hoặc tài khoản khác. Lỗi mới thật sự do vòng hai tìm: bulk PUT chuyển cookbook sang group khác, đổi tên recipe làm recipe chỉ còn ở slug cũ (`f40-l2`). Ba area đã vắt kiệt nên chỗ để tìm lỗi mới ít.
- **Trùng giữa hai vòng:** prompt vòng hai đã liệt kê finding cũ nhưng Analyst vẫn đặt giả thuyết có ý giống, Tester tìm lại cùng lỗi. Reviewer cần gộp finding vòng hai với finding vòng một cùng bug key.
- **Chi phí:** 3,34 và 3,47 USD so với khoảng 2,1 USD, tăng khoảng 63 phần trăm, hơn trần trên của ước (2,5 đến 3); vòng hai 0,89 và 1,16 USD.
- **Chạy chồng:** tên tool container và SUT chung giữa các lượt trên cùng case là lỗ hổng của harness: lượt sau xóa container của lượt trước mà không báo. Cần chặn (khóa theo case) hoặc đặt tên theo run id.

## 7. Còn mở
- Đo lại trên 6 area của bench v2 (F41), ít nhất 3 lượt mỗi bên, chấm theo bug key.
- Reviewer gộp finding vòng hai với finding vòng một cùng bug key.
- Vòng hai giữa các campaign (campaign sau trên cùng workspace), known finding.
- Analyst vòng một bỏ 4 đến 8 unit mỗi lượt vì unit không expectation trùng mã theo (operation, aspect); nên dùng cùng cách mã của vòng hai.
- Harness: chặn hai lượt chạy chồng trên cùng case (tool container `qa-tool-<department>` và SUT dùng chung).
- Nhặt lại unit bị cắt vì quá `max_units` ở vòng một.
