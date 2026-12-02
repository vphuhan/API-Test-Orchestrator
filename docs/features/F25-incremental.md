# F25 phần 2. Baseline snapshot, diff, stale (cùng basis của F13)

Trạng thái: kiểm · Mốc: W5 · Kiến trúc liên quan: `docs/arch/07-incremental.md` mục 1, 2; `docs/arch/05-work-and-state.md` (basis). Phần 1 (`qadept retest`) ở `docs/features/F25-retest.md`.

## 1. Mục tiêu
Khi service có bản mới, department chỉ làm lại phần bị ảnh hưởng. Cần: ảnh chụp bản cũ, so với bản mới, biết unit nào phải làm lại (stale) hoặc bỏ (dropped), 0 token. F13 còn thiếu basis của unit (dấu vân tay của nguồn kết luận dựa vào); basis là đầu vào của stale nên làm cùng.

## 2. Thiết kế
- **Snapshot** (`src/qadept/incremental.py`, `qadept snapshot`): hash từng operation của spec (tham số, request body, response, security; giải `$ref`, bỏ mô tả và ví dụ), hash từng file code và docs trong các root của Analyst (`repo`, `docs`, `input`), câu trích expectation (hash, còn có nguyên văn trong file không), phiên bản service (`--version`). Ghi `ws/snapshots/SNNN.json`, event `snapshot.taken` (chỉ ghi).
- **Basis của unit** (F13), tính lúc chụp: operation unit phủ (unit resource phủ mọi operation trên path và path con) cùng hash; file code của area là các đường dẫn Analyst nhắc trong area map mà có trong repo; hash câu trích của expectation gắn unit.
- **Diff và ảnh hưởng** (`qadept diff [--against SNNN] [--apply]`), theo `arch/07` mục 2:
  - mọi operation của unit bị xóa: `dropped`;
  - spec của operation đổi: `stale`;
  - file code trong basis đổi hoặc bị xóa: `stale`;
  - câu trích không còn nguyên văn trong nguồn: `stale`;
  - area không ghi được file nào (basis thiếu) mà repo có file code đổi: cả area `stale` (không chắc thì coi là đổi);
  - operation mới: sinh skeleton (`plan_skeleton`).
- `--apply`: ghi `unit.status` stale hoặc dropped kèm lý do; unit stale về `ready` bằng `unit.requeued` (lịch sử giữ event stale) để run sau làm lại; chụp snapshot mới.
- Chưa làm: unit stale mà chỉ code đổi và hồi quy vẫn PASS thì về passed (`arch/07` mục 3); cần chạy lại regression suite trước, nối với `qadept retest`.

## 3. Tiêu chí xong
1. L0: hash spec không đổi khi chỉ mô tả đổi, đổi khi schema qua `$ref` đổi; stale theo spec, file trong basis, câu trích; file ngoài basis không ảnh hưởng; operation bị xóa thành dropped, unit còn operation khác thì không; basis thiếu thì cả area stale; apply về ready, giữ event; rebuild được.
2. Chạy trên ledger thật với hai bản source thật (0 token).
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/incremental.py`: mới.
- `src/qadept/cli.py`: `snapshot`, `diff`.
- `src/qadept/ledger/events.py`: event `snapshot.taken`.
- `tests/test_f25_incremental.py`: 5 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 5 test mới đạt. **Tiêu chí 1 đạt.**
- **01/12, dữ liệu thật** (0 token): bản chép ledger `f41-cal-1` (6 area, 192 unit); source Mealie lấy bằng `docker cp` từ image chính thức `v3.0.0` và `v3.31.0`. Snapshot trên v3.0.0: 247 operation, 721 file code, 3 file docs; basis area có 6 đến 11 file mỗi area (từ area map của Analyst). Diff với v3.31.0 (cùng spec): file code thêm 437, xóa 322, đổi 245; cả 6 area có file trong basis đổi, 192/192 unit stale. Đúng với 31 bản phát hành giữa hai bản; chưa thử cặp bản gần nhau (ít thay đổi) để xem độ chọn lọc. **Tiêu chí 2 đạt một phần.**

## 6. Đánh giá theo phần
- Snapshot, diff, stale: chạy đúng; độ chọn lọc phụ thuộc area map nhắc đủ file. Area map nhắc ít file thì bỏ sót, nhắc file dùng chung thì stale rộng.
- Chưa có bước "hồi quy PASS thì về passed"; M3, M4 cần bước này để không làm lại toàn bộ.

## 7. Còn mở
- Thử trên hai bản gần nhau (ví dụ v3.30.0 và v3.31.0) để đo độ chọn lọc.
- Hồi quy tự động sau `diff --apply`.
