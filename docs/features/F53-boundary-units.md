# F53. Unit giá trị biên theo schema

Trạng thái: đạt, chờ merge · Mốc: W5 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` (aspect K2), `docs/features/F12-areas-aspects.md`, `docs/features/F52-relation-units.md`

## 1. Mục tiêu
Lỗi cần giá trị cụ thể (biên, định dạng, enum) chỉ bắt được 49%, rơi chủ yếu ở G0 và G2 (`notes/REPORT-0112.md`, bảng yêu cầu kích hoạt). `research_notes/improvement-analysis-0212.md` xếp ý này hạng 2 (2,50 lỗi ước cứu được trên mỗi USD tăng thêm). Hiện skeleton K2 chỉ có một unit cho mỗi operation ghi, liệt kê tên trường, không nói ràng buộc nào cần thử; Scanner thử giá trị ngẫu nhiên nhưng chỉ báo 5xx, không kiểm dữ liệu đã lưu.

## 2. Thiết kế
- **Sinh unit 0 token từ ràng buộc trong schema request body** (`src/qadept/planning/boundaries.py`): với mỗi operation ghi (POST, PUT, PATCH), đọc thuộc tính cấp đầu (gộp `allOf`) và ràng buộc khai báo: `required`, `enum`, `format` (uuid, date, date-time, email, uri), `minLength`, `maxLength`, `minimum`, `maximum`, `pattern`. Mỗi cặp (trường, ràng buộc) là một unit K2, `origin: boundary`, basis gồm trường, ràng buộc, giá trị thử (ngay ngoài biên) và giá trị đối chứng (ngay trong biên).
- **Kỳ vọng chung theo chuẩn:** giá trị vi phạm ràng buộc của spec phải bị từ chối bằng 4xx (RFC 9110 mục 15.5.1, 15.5.21) và không được lưu; giá trị hợp lệ ở biên phải được nhận và đọc lại đúng. Không dùng tên trường hay giá trị riêng của case.
- **Thứ tự và trần:** ưu tiên `required`, `enum`, `format`, rồi độ dài và khoảng số; trần số unit mỗi area (`boundary_units.max_per_area`, mặc định 8), xoay vòng giữa các operation để không dồn vào một operation.
- **Skill:** unit `boundary` nạp `validation_missing.md` (nháp Codex, đã rà) vào `/work/task/skills/`, như F52.
- **Cấu hình:** `boundary_units: {enabled, max_per_area}`, mặc định tắt; cờ `qadept_run.py --boundary-units`, `--boundary-max-per-area`.
- Làm trên branch tách từ F52 vì cùng sửa `plan_skeleton`, `tester.py`, `cli.py`; đo với F52 tắt.

## 3. Tiêu chí xong
1. L0: sinh unit đúng ràng buộc trên spec mẫu (required, enum, format, độ dài, khoảng số), id ổn định, trần mỗi area, tắt thì không sinh; Tester nhận skill cho unit `boundary`.
2. Test cũ đạt.
3. L1 0 token: lượt giả trên stack Mealie tạo unit `boundary` và giao cho Tester.

### Đo tác động
- Khâu mục tiêu: G2 (không có unit nhắm tới) và G0 cho lỗi cần giá trị cụ thể.
- Component run: không; đo bằng một lượt full Mealie bench, cấu hình đo chuẩn cộng `--boundary-units`, so với `night-base-1`.
- Chỉ số chính: upstream fixed bug; số bug key aspect K2.
- Chỉ số canh: finding mỗi bug key không tăng quá 0,2; chi phí mỗi upstream fixed bug không tăng quá 30%; tỷ lệ `inconclusive` không tăng quá 5 điểm.
- Ngưỡng nhận: upstream fixed bug tăng ít nhất 3 so với `night-base-1`, hoặc bug key K2 tăng mà upstream fixed bug không giảm.

## 4. Thay đổi code
- `src/qadept/planning/boundaries.py` (mới): đọc ràng buộc của thuộc tính cấp đầu trong schema request body (gộp `allOf`, bỏ `readOnly`, `anyOf [X, null]` lấy X), sinh unit K2 `boundary` xoay vòng giữa operation ghi, tối đa trần mỗi area.
- `src/qadept/planning/__init__.py`: `plan_skeleton(..., boundary_limit=0)`.
- `src/qadept/cli.py`: `boundary_units` trong cấu hình, kiểm kiểu; `src/qadept/flags.py`: cờ `boundary`.
- `src/qadept/roles/tester.py`: unit `boundary` nạp `skills/validation_missing.md`; `src/qadept/roles/prompts/tester.md`: đoạn `<!--if:boundary-->` hướng dẫn gửi giá trị thử và giá trị đối chứng rồi đọc lại.
- `src/qadept/roles/skills/validation_missing.md`: skill từ nháp của Codex (`research_notes/skills-draft/`), đã rà.
- `eval/harness/qadept_run.py`: `--boundary-units`, `--boundary-max-per-area`.
- `tests/test_f53_boundary_units.py` (mới, 3 test).

## 5. Kiểm thử
- **02/12, L0** (0 token): `tests/test_f53_boundary_units.py` 3/3 (ràng buộc required, enum, format, độ dài; bỏ readOnly; trần và xoay vòng; tắt thì không sinh; chạy lại không thêm; Tester nhận skill); `pytest tests` 248/248. **Tiêu chí 1, 2 đạt.**
- **02/12, kiểm offline trên spec Mealie** (0 token): 108 operation ghi; ràng buộc tìm được: required 128, format 26, enum 21, minLength 4. Spec không khai báo maxLength, minimum, maximum.
- **L1 giả:** không chạy riêng; lượt thật dùng làm kiểm luồng (107 unit, unit `boundary` được giao cho Tester). **Tiêu chí 3 đạt.**
- **02/12, lượt full `night-boundary`** (stack Mealie chính, relay, 5,97 USD, 79 phút), so với `night-base-1` r01. Scorecard: `eval/results/night-boundary/mealie-multi-eval/scorecard.md`.

| Độ đo | Đo chuẩn | Lượt này | Ngưỡng |
| --- | --- | --- | --- |
| Upstream fixed bug | 44 | 49 | tăng ít nhất 3: đạt (+5) |
| Bug key | 30 | 31 | |
| Finding mỗi bug key | 1,47 | 1,58 | tăng không quá 0,2: đạt (+0,11) |
| USD mỗi upstream fixed bug | 0,15 | 0,12 | tăng không quá 30 %: đạt |
| Unit `inconclusive` | 23,2 % | 18,0 % | tăng không quá 5 điểm: đạt |

**Đạt ngưỡng nhận.** Giới hạn: một lượt, nhiễu khoảng ±2,6; traffic log của lượt bị session chính xóa nhầm khi chấm, nên planted bug kích hoạt (0/32) và miss cause (G5 8) của scorecard không đúng, không dùng.

- **02/12, sửa sau khi merge:** lượt holdout Vikunja đầu tiên với cờ bật không sinh unit nào (69 unit, bằng lượt không cờ) vì `boundaries.py` chỉ đọc `requestBody` (OpenAPI 3), còn spec Vikunja là Swagger 2.0 (body là tham số `in: body`). Đã thêm đường đọc Swagger 2.0 và test `test_probes_swagger2_body_param`; L0 249/249. Spec Vikunja nay cho 42 phép thử trên 65 operation ghi (minLength 15, maxLength 19, minimum 2, maximum 6). Lượt đó bị dừng sau 1 phút, chạy lại với code đã sửa.

## 6. Đánh giá theo phần
(điền khi kiểm)

## 7. Còn mở
- Spec Mealie chủ yếu khai báo `format`, `enum` và `required`, ít ràng buộc độ dài hay khoảng số; tác động trên case có spec giàu ràng buộc hơn có thể khác.
