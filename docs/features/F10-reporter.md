# F10. Reporter tối thiểu

Trạng thái: xong · Mốc: W0 · Kiến trúc liên quan: `docs/arch/10-observability-eval.md` mục 4

## 1. Mục tiêu
Cuối campaign, người cần một campaign report đọc được: đã kiểm những gì, kết luận ra sao, finding nào đã xác minh, tốn bao nhiêu. W0 chỉ cần bản Markdown dựng từ ledger.

## 2. Thiết kế
- **`qadept/report/reporter.py`:** `campaign_report(ledger, campaign) -> str` (Markdown), `write_report(ledger, campaign, path)`. Các mục:
  1. Tóm tắt: trạng thái campaign, chi phí, số session, số unit theo trạng thái.
  2. Bảng area × aspect: số unit theo trạng thái.
  3. Finding đã xác minh: tiêu đề, unit, request của test, nguồn kỳ vọng và câu trích, quan sát.
  4. Finding nháp hoặc bị trả về, kèm lý do.
  5. Unit `inconclusive` và `blocked`, kèm mã lý do và ghi chú.
  6. Session: role, task, chi phí, mã thoát.
- Chỉ đọc ledger, không ghi event.

## 3. Tiêu chí xong
1. L0: report của một campaign mẫu có đủ 6 mục, đúng số đếm.
2. L1: report của lượt trọn luồng trên Mealie đọc được (đính kèm vào tài liệu này).
3. Không có tên riêng của case trong code.

## 4. Thay đổi code
- `src/qadept/report/reporter.py`: `campaign_report`, `write_report`.
- `tests/test_w0_parts.py`: 1 test của F10.

## 5. Kiểm thử
- **27/11, L0** (`pytest`, 0 token): `test_report_du_muc` đạt. Report có đủ 6 mục; số đếm "Work unit: 7; passed 6, defect 1."; finding đã xác minh có request `GET /api/items`; bảng session đúng. **Tiêu chí 1 đạt.**
- **27/11, L1** (`eval/results/w0-l1-165625`, phần A): report `ws/reports/c1.md` đọc được. Có 16 unit trong bảng area × aspect, 12 unit `blocked` kèm lý do, 2 session.
  - Lỗi định dạng lộ ra: khi không có finding, dòng tóm tắt in "Finding: 0; .". Đã sửa thành "Finding: 0.". **Tiêu chí 2 đạt** sau khi sửa. Tiêu chí 3: đạt.

## 6. Đánh giá theo phần
- **Đủ cho W0.** Report là Markdown thuần, đọc trực tiếp từ ledger.
- **Lọc unit theo campaign** dựa vào task của campaign, cộng unit còn chờ. Đúng khi mỗi department có một campaign mở; cần sửa khi có nhiều campaign (giống F07).
- **Chưa có:** coverage ledger, cost ledger theo role và area, progress report, diagnostic bundle (F24, F28).
