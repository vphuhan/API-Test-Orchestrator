# F09. Verifier tối thiểu

Trạng thái: xong (có lỗ hổng đã biết, mục 7) · Mốc: W0 · Kiến trúc liên quan: `docs/arch/09-quality.md` mục 1 (tầng 2), `docs/arch/08-environment.md` mục 3

## 1. Mục tiêu
Finding nháp của Tester phải được code chạy lại từ trạng thái sạch trước khi tin (t1 đến t3: giai đoạn 2 của pipeline cũ đã bắt test không tự chứa). W0 cần bản tối thiểu: chạy lại test của finding hai lần, sau reset nếu môi trường cho phép.

## 2. Thiết kế
- **`qadept/verify/verifier.py`:** `Verifier(ledger, tool, campaign)`.
  - `tool` là một đối tượng có:
    - `sh(cmd)`: chạy lệnh trong tool container có kit;
    - `out_dir`: thư mục `/work/out` của container nhìn từ host;
    - `reset()`: trả `True`, `False`, hoặc `None` khi không hỗ trợ.
  - Eval dùng `DockerBackend` có sẵn (`auth=False`) làm tool.
- **`verify_drafts()`:** với mỗi finding `draft` của campaign:
  - Lấy test đầu tiên của finding từ ledger (`tests.spec`, có từ F05) và ghi vào `out_dir/tests/` với tên hợp lệ cho kit.
  - Chạy hai lần. Trước mỗi lần thì `reset()` nếu được hỗ trợ.
  - Ghi `test.run` cho mỗi lần chạy.
  - Hai lần đều FAIL thì `finding.verified`. Ngược lại `finding.returned`, kèm kết quả từng lần.
  - Finding không có test chạy được thì `finding.returned` với lý do.
- **Gắn vào Dispatcher:** tham số `verifier`. Khi không còn session chạy mà có finding `draft`, Dispatcher gọi `verify_drafts()` trước khi giao việc mới. Đây là "lô" của W0.
- **Chưa có trong W0:**
  - kiểm câu trích nguyên văn (F14);
  - delta debugging và chuỗi tối thiểu (dùng lại `isolation.py` ở W1);
  - đưa finding bị trả về lại cho Tester.

## 3. Tiêu chí xong
1. L0 với tool giả: hai lần FAIL thì `verified`; một lần PASS thì `returned`; không có test thì `returned`; `reset` được gọi trước mỗi lần khi hỗ trợ.
2. L0: Dispatcher gọi Verifier khi rảnh và có `draft`; không gọi khi đang có session.
3. L1: trên Mealie, finding thật của fake tester được xác minh sau reset (lượt trọn luồng).
4. Không có tên riêng của case trong code.

## 4. Thay đổi code
- `src/qadept/verify/verifier.py`: `Verifier` (`drafts`, `verify_one`, `verify_drafts`), `kit_name`.
- `src/qadept/dispatch/dispatcher.py`: tham số `verifier`; gọi `verify_drafts()` khi không có session chạy và có finding `draft`.
- `tests/test_w0_parts.py`: 3 test của F09, có `FakeTool`.

## 5. Kiểm thử
- **27/11, L0** (`pytest`, 0 token): 3/3 đạt.
  - `test_verifier_xac_minh_va_tra_ve`: FAIL, FAIL thì `verified`; FAIL, PASS thì `returned` kèm kết quả từng lần; finding không có test thì `returned`. `reset` được gọi trước mỗi lần chạy (4 lần cho 2 finding). **Tiêu chí 1 đạt.**
  - `test_verifier_khong_reset_van_chay_hai_lan`: môi trường không reset được thì vẫn chạy 2 lần.
  - `test_dispatcher_goi_verifier_khi_ranh`: không gọi khi session đang chạy; gọi sau khi session xong; finding thành `verified`. **Tiêu chí 2 đạt.**
- **27/11, L1** (`eval/results/w0-l1-165625`, phần B, 0 token):
  - 4 finding thật của lượt t3 (`tests/fixtures/t3`) nạp qua `ingest_tester`: 4 finding, 4 test.
  - Verifier chạy lại mỗi test 2 lần, mỗi lần sau warm reset Mealie, trong tool container thật.
  - Kết quả: **4/4 `verified`.** Cả bốn lỗi tái hiện ổn định từ trạng thái sạch, khớp với review của t3 (4/4 accept).
  - **Tiêu chí 3 đạt.** Tiêu chí 4: đạt.

## 6. Đánh giá theo phần
- **Chạy lại sau reset:** chắc với test dạng `kit test`. Test dạng scenario mới được ghi vào ledger, chưa chạy lại.
- **Chỉ dùng test đầu tiên của finding.** Finding có nhiều test chỉ được kiểm bằng một test.
- **Kiểm tự chứa** của pipeline cũ (`chains`, `minimize.py`) chưa nối vào. Hiện chỉ biết test FAIL ổn định, chưa biết nó có cần tiền đề ngoài không. W1 sẽ nối.
- **Finding bị trả về chưa quay lại Tester** (W1).

## 7. Sửa sau lượt L2 với Tester thật (27/11)
- **Lỗi 1, test sai thứ tự:** ingest gộp mọi test của unit vào finding rồi sắp theo chữ cái, nên Verifier chạy nhầm test. Ví dụ F004 chạy test `DELETE` một id không tồn tại (PASS) thay cho scenario tạo trùng. Sửa: test của chính finding (`findings.jsonl`, trường `test`) đứng đầu, giữ thứ tự, bỏ trùng (`ledger/ingest.py`).
- **Lỗi 2, không chạy được scenario:** Verifier gọi `kit test run` cho cả scenario nên ra `ERROR`. Sửa: test có `kind = scenario` được ghi vào `scenarios/` và chạy bằng `kit scenario run` (`verify/verifier.py`).
- **Kiểm sau sửa:**
  - L0: 50/50 đạt, thêm `test_verifier_chay_scenario` và `test_test_cua_finding_dung_dau`.
  - L1 (`eval/harness/reverify_session.py --run-id w0-l2c --session s0002`, 0 token): nạp lại output của session Haiku vào ledger mới, Verifier chạy lại sau reset. Kết quả 6/6 `verified`.
- **Lỗ hổng còn lại, FAIL vì lý do khác:**
  - Test tái hiện của F002 và F003 gọi `PUT` và `DELETE` trên một id bịa, kỳ vọng 403.
  - Sau reset chúng FAIL vì service trả 500 và 400 cho id không tồn tại, không phải vì lỗi phân quyền. Verifier vẫn đánh `verified`.
  - Cần kiểm thêm: status khi chạy lại phải khớp status đã quan sát trong finding, hoặc test phải tự chứa (`selfcontained.py` không bắt được id bịa vì id đó không do ai tạo).
  - Việc này thuộc F14 (W1).
