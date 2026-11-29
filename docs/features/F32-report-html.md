# F32. Campaign report dễ đọc: bước tái hiện và bản HTML

Trạng thái: kiểm · Mốc: bàn giao 30/11 · Kiến trúc liên quan: `docs/arch/04-human-in-the-loop.md` mục 3 (department → người: campaign report)

## 1. Mục tiêu
- Campaign report Markdown (F10) khó đọc: mỗi finding là một khối chữ dài, không có bảng tổng hợp, không lọc được.
- Dòng "Request" gần như luôn là "(không có)": reporter chỉ đọc trường `request` của test đơn, còn phần lớn finding đến từ scenario nhiều bước. Ví dụ `eval/results/f31-l2-mealie/ws/reports/c01.md`: 8/9 finding không có request. Người đọc phải mở file scenario mới biết request nào gây lỗi.
- Người nhận bàn giao và bên phát triển cần đọc được finding mà không mở ledger hay file JSON.

## 2. Thiết kế
### 2.1. Bước tái hiện (dùng chung cho Markdown và HTML)
Hàm `repro_steps(led, finding)` trong `src/qadept/report/repro.py`:
- Lấy spec của test đầu tiên trong `finding.tests`. Test đơn là một bước; scenario là danh sách `steps`.
- Ghép với `rerun_record` của sự kiện `finding.verified` mới nhất (Verifier chạy lại): status thật, path thật (đã thay biến), kết quả từng check.
- Mỗi bước: số thứ tự, tài khoản (của bước, không có thì của test), method và path mẫu, path thật, mong đợi, status thật, đạt hay không. Bước làm test FAIL được đánh dấu; bước sau đó ghi "không chạy" (scenario dừng ở bước hỏng).
- Không có `rerun_record` (finding chưa qua Verifier) thì chỉ hiện spec, không có status thật.

### 2.2. Markdown
Thay dòng "Request" bằng bảng các bước tái hiện, bước hỏng in đậm. Các phần khác của F10 giữ nguyên.

**Bổ sung 29/11 (anh yêu cầu): finding đã xác minh viết theo dạng bug ticket**, vì người đọc chính là dev (`docs/arch/12-entry-points.md`). Mỗi finding ở mục 3 có:
- Bảng thông tin: trạng thái và độ tin, người báo (Tester, theo task), unit, vị trí code, mong đợi, thực tế, nguồn kỳ vọng kèm câu trích.
- Bảng bước tái hiện (như trên).
- Response thực tế ở bước hỏng: status, check sai, 500 ký tự đầu của body (lấy từ `rerun_record`).
- Lệnh tái hiện: một đoạn `bash` chạy được, dựng từ spec của test (`repro_script` trong `repro.py`):
  - `BASE` là URL proxy của qadept; header `X-QA-Account: <tài khoản>` chọn tài khoản như agent đã dùng. Gọi thẳng service thì thay header này bằng thông tin xác thực của tài khoản đó.
  - Hàm `step` gọi `curl`, in status và điều mong đợi của từng bước.
  - `{{uniq}}` thành `$UNIQ` sinh ngẫu nhiên; `save` thành biến shell lấy bằng `jq` (`body.id` thành `.id`, `body` thành `.`). Biến dùng lại trong path và body.
  - Body JSON in nguyên; upload (`form`, `files`) thành `--form-string` và `-F`.
  - Không chuyển được thì ghi chú thích trong đoạn lệnh: bước `build` của kit, `wait`, `save` trên `status` hoặc `headers`.
  - Giới hạn: biến lưu bằng `jq -r` luôn là chuỗi; body có trường là đúng một biến mà giá trị gốc là số thì phải sửa tay.
- Finding ở mục 4 (chưa xác minh, bị trả về) giữ dạng gọn: bảng thông tin và bảng bước, không có lệnh và response.

### 2.3. HTML
`src/qadept/report/html.py` sinh `ws/reports/<campaign>.html` cạnh file `.md`, cùng lúc. Một file tự chứa (CSS và JS nội tuyến, không tải gì từ ngoài), mở bằng trình duyệt, gửi được qua chat hay email.
- **Đầu trang:** mục tiêu, trạng thái, thời gian, chi phí; ô số liệu cho unit và finding theo trạng thái.
- **Bảng finding:** mỗi dòng một finding: mã, tiêu đề, area và aspect, request của bước hỏng, mong đợi và thực tế, độ tin, kết luận của Reviewer. Các finding Reviewer gộp (`merge_with`) nằm chung một nhóm "cùng gốc" (thành phần liên thông). Nút lọc theo trạng thái (accepted, verified, returned, rejected).
- **Chi tiết** (bấm để mở): bảng bước tái hiện, câu trích và nguồn, vị trí code, kết quả các phép kiểm của Verifier, nhận xét của Reviewer, tên test. Finding accepted hoặc verified có thêm (bổ sung 29/11) response thực tế ở bước hỏng và lệnh tái hiện bash như Markdown (mục 2.2), thu gọn sẵn, có nút "Chép".
- **Độ phủ:** bảng area × aspect với số unit theo trạng thái, tô màu.
- **Unit không kết luận được hoặc bị chặn**, với lý do và ghi chú đầy đủ.
- **Session:** vai trò, task, chi phí.
- Sáng và tối theo `prefers-color-scheme`. Mọi chuỗi từ ledger đều được escape (nội dung do agent viết).

Đã cân nhắc: dùng template engine (Jinja) thì thêm phụ thuộc, không cần cho một trang; dùng trang web động đọc ledger thì phải chạy server, người nhận khó gửi đi. Chọn HTML tĩnh sinh bằng Python chuẩn.

### 2.4. Lệnh
`qadept run` và `qadept report` ghi cả `.md` lẫn `.html`. Analysis report (F30) giữ Markdown, chưa đổi.

## 3. Tiêu chí xong
1. Trên `eval/results/f31-l2-mealie`, mọi finding có bước tái hiện; bước hỏng có status thật khớp `observed`.
2. Report Markdown không còn "Request: (không có)" cho finding có test.
3. File HTML tự chứa: không có URL `http` tới tài nguyên ngoài; mở được và hiện đủ các phần ở mục 2.3; lọc và mở chi tiết chạy được.
4. Chuỗi có `<script>` trong ledger hiện dạng chữ, không chạy (test L0).
5. Sinh lại report cho các lượt cũ có sẵn (`w1-l2c`, `f31-l2-mealie`, `f31-l1`) không lỗi, 0 token.
6. Test cũ vẫn đạt.

## 4. Thay đổi code
- `src/qadept/report/repro.py` (mới): `repro_steps`, `failing_step`, `step_request`: ghép spec của test với `rerun_record` của Verifier.
- `src/qadept/report/reporter.py`: tách `campaign_data` dùng chung; dòng "Request" thay bằng bảng bước tái hiện, bước hỏng in đậm.
- `src/qadept/report/html.py` (mới): `campaign_html`, `write_html_report`; nhóm cùng gốc theo `merge_with`; lọc theo trạng thái, nút mở hoặc thu gọn tất cả; escape mọi chuỗi từ ledger.
- `src/qadept/cli.py`: `run` và `report` ghi thêm `<campaign>.html` ở full mode.
- `tests/test_f32_report.py` (mới): 3 test.

## 5. Kiểm thử
- **29/11, L0** (`pytest`, 0 token): 99/99 đạt, 3 test mới. `test_buoc_tai_hien_scenario_va_test_don`: scenario 3 bước, Verifier dừng ở bước 2 (500), bước 3 ghi "không chạy", tài khoản lấy theo bước rồi theo test; test đơn một bước. `test_markdown_co_bang_tai_hien`: không còn "Request: (không có)", bước hỏng in đậm. `test_html_tu_chua_va_escape`: chuỗi `<script>` trong ledger thành chữ, trang chỉ có một thẻ script của chính nó, không có `src` hay `href` tới `http`. **Tiêu chí 2, 4, 6 đạt.**
- **29/11, sinh lại report từ bản chép ledger** (0 token): `f31-l2-mealie` (9 finding), `w1-l2c` (33), `f31-l1` (1) đều không lỗi. Bước hỏng có status khớp `observed`: 9/9 ở `f31-l2-mealie`, 30/33 ở `w1-l2c`; 3 finding còn lại bị Verifier trả về nên không có lần chạy lại, report chỉ hiện spec (đúng thiết kế 2.1). File: `eval/results/f31-l2-mealie/ws/reports/c01.{md,html}`, `eval/results/w1-l2c/mealie-multi-eval/ws/reports/c01.html`, `eval/results/f31-l1/ws/reports/c01.html`. Markdown cũ của `w1-l2c` giữ nguyên làm bản ghi lượt. **Tiêu chí 1, 5 đạt.**
- **29/11, mở bằng trình duyệt** (khung 1280 px và hẹp): đủ các phần ở 2.3, bấm mở chi tiết hiện bảng bước tái hiện với bước hỏng tô đỏ. Lần kiểm đầu **không đạt**: nút "Mở tất cả" nằm trong nhóm nút lọc nên bấm vào thì bộ lọc ẩn hết các dòng (mở được 0/33). Đã sửa bộ chọn thành `button[data-s]`; kiểm lại: lọc "Reviewer loại" còn 1 dòng, "Reviewer chấp nhận" 23, "Tất cả" 33, "Mở tất cả" mở 33/33. **Tiêu chí 3 đạt.**

- **29/11, Markdown dạng bug ticket** (bổ sung 2.2, 0 token):
  - L0: 100/100 đạt, thêm `test_markdown_dang_bug_ticket_va_lenh_tai_hien` (biến `save` thành biến shell, tài khoản theo bước, `bash -n` đạt cho scenario và test đơn, report có bảng thông tin và lệnh).
  - Sinh lại từ bản chép ledger: `f31-l2-mealie` 9/9 finding có lệnh tái hiện, `w1-l2c` 23/23, `f31-l1` 1/1; không có `save` hay bước `build` phải sửa tay. Cả 33 đoạn lệnh qua `bash -n`.
  - Chạy thử 3 đoạn lệnh vào một server giả ghi lại request (không phải service thật): header `X-QA-Account` đúng tài khoản từng bước, `{{uniq}}` và `{{cid}}` được thay, không còn `{{` trong request gửi đi. Chưa chạy vào Mealie thật.
  - Ghi đè `eval/results/f31-l2-mealie/ws/reports/c01.md` (32 KB). Markdown của `w1-l2c` và `f31-l1` giữ nguyên làm bản ghi lượt.

- **29/11, lệnh tái hiện trong HTML** (0 token): L0 101/101 đạt, thêm `test_html_co_lenh_tai_hien` (đủ 2 đoạn lệnh, lệnh đã escape). Sinh lại HTML 3 lượt: `f31-l2-mealie` 9 đoạn lệnh (57 KB), `w1-l2c` 23 (162 KB), `f31-l1` 1. Mở trên trình duyệt: mở finding đầu, mở lệnh, bấm "Chép" thì nút đổi thành "Đã chép"; chữ trong khung lệnh trùng từng ký tự với đoạn lệnh của Markdown. **Đạt.**

## 6. Đánh giá theo phần
- **Bước tái hiện:** chắc cho finding đã qua Verifier. Path thật chỉ có ở các bước đã chạy; bước sau bước hỏng hiện path mẫu có biến `{{...}}`. Body của request hiện trong lệnh tái hiện của Markdown và HTML (bổ sung 29/11).
- **Nhóm cùng gốc:** dựa hoàn toàn vào `merge_with` của Reviewer, nên một nhóm có thể lẫn finding chấp nhận và finding bị trả về (Reviewer trả về vì trùng). Lọc theo trạng thái tách được.
- **HTML:** tự chứa, sáng và tối. Chưa thử trên Windows hay khi in ra giấy. Report lớn (vài trăm finding) chưa thử; 33 finding là 119 KB.

## 7. Còn mở
- Chạy đoạn lệnh tái hiện vào service thật một lần để chắc chắn.
- ~~Analysis report dạng HTML~~: làm 30/11 (`src/qadept/report/mdhtml.py`: Markdown của report sang HTML tự chứa, dùng chung CSS; `write_analysis_report` ghi thêm `.html`; link chỉ giữ http(s) và đường dẫn tương đối; `tests/test_mdhtml.py`). Mở thử `eval/results/f30-l2-superset/ws/reports/c01-analysis.html`: đủ 7 mục, 7 bảng.
- Xuất finding sang Jira (quyết định mức D, người làm).
