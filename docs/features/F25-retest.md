# F25 (phần 1). Retest finding cũ trên bản mới: `qadept retest`

Trạng thái: kiểm · Mốc: W5, Khi rảnh 8 đêm 30/11 · Kiến trúc liên quan: `docs/arch/07-incremental.md` mục 3.1 (hồi quy tất định, retest finding cũ)

## 1. Mục tiêu
- Trên dự án thật không có "bản vá upstream" để so như Mealie. Bằng chứng lỗi thật đến khi dev sửa: test của finding FAIL trên bản cũ, PASS trên bản mới (DECISIONS 30/11). Cần chạy lại test của finding cũ mỗi khi có bản mới, 0 token.
- Đây là phần nhỏ nhất của F25. Baseline snapshot, diff và đánh dấu `stale` theo `arch/07` mục 1, 2 để sau.

## 2. Thiết kế
- `qadept retest --config <cfg> [--label v1.2.3]`: với mỗi finding `accepted` hoặc `verified` có test, chạy lại 2 lần (reset trước mỗi lần nếu môi trường hỗ trợ), qua proxy nếu có `target`.
- Kết quả: `fixed` (PASS cả hai lần), `still_fails` (FAIL cả hai), `unstable`. Ghi event `finding.retested` (kèm nhãn bản). Không tự đổi trạng thái finding: người quyết đóng (`arch/04` dòng 16 để mức B; bản này giữ người quyết cho an toàn).
- Dùng lại `Verifier._run` (cùng cách chạy test với Verifier).

## 3. Tiêu chí xong
1. L0: phân loại `fixed`, `unstable`; event có nhãn; trạng thái finding không đổi.
2. Chạy thật: finding của lượt VAmPI chạy lại trên bản vá (`vampi-fixed:local`), ghi số `fixed`.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/verify/retest.py` (mới): `retest`, `latest_retest`.
- `src/qadept/ledger/events.py`: `finding.retested`.
- `src/qadept/cli.py`: `qadept retest`.
- `tests/test_f25_retest.py` (mới).

## 5. Kiểm thử
- **30/11, L0** (0 token): 130/130 đạt. **Tiêu chí 1, 3 đạt.**

- **30/11, chạy thật trên VAmPI bản vá** (`vampi-fixed:local`, ledger `f36-vampi-base`, 0 token): `qadept retest --label vampi-fixed`: **đã sửa 7, còn lỗi 7**, không ổn định 0; khớp `upstream_check.py` trên cùng lượt (7 PASS trên bản vá). **Tiêu chí 2 đạt.**

## 6. Đánh giá theo phần

## 7. Còn mở
- ~~Report hiện retest~~: Markdown (dòng Retest trong bảng thông tin) và HTML đã hiện (30/11, `test_report_hien_retest`).
- Baseline snapshot, diff spec và code, unit `stale` (`arch/07` mục 1, 2).
