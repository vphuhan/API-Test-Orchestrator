# F28. Diagnostic bundle

Trạng thái: kiểm · Mốc: W6 · Kiến trúc liên quan: `docs/arch/10-observability-eval.md` mục 4, `docs/arch/01-requirements.md` N3

## 1. Mục tiêu
Bên nhận gặp sự cố phải gửi về nhiều thứ rời rạc (ledger, log session, traffic, cấu hình), dễ lộ bí mật (traffic có header `Authorization`, ledger có thể chứa token model in ra). Cần một lệnh ra một file, đã lọc bí mật.

## 2. Thiết kế
- `qadept bundle --config <cfg> [--out f.zip] [--no-traffic]` (`src/qadept/report/bundle.py`), mặc định `ws/reports/diagnostic-bundle.zip`.
- Nội dung: `config.json` (đã lọc), `versions.json` (commit framework, có sửa dở không, Python, nền tảng, số file kit, model theo role, image), `preflight.txt`, `ledger.db` (bản chép bằng backup API, event đã lọc, bảng trạng thái dựng lại từ event đã lọc), `reports/`, `area-maps/`, `snapshots/`, `sessions/` (file văn bản), `traffic.jsonl` (20.000 dòng cuối), `MANIFEST.json` (danh sách file, phần bị bỏ).
- Lọc bí mật: giá trị các biến khai ở `auth.vars`, `target.env` (độ dài từ 8), JWT, `Bearer` và `Basic`, khóa dạng `sk-...`, `ghp_...`, `xox?-...`; trong JSON, giá trị của khóa có tên chứa password, secret, token, cookie, authorization, api key, session id.
- Không gồm repo và docs của dự án (bên nhận có sẵn; tránh gửi mã nguồn).

## 3. Tiêu chí xong
1. L0: lọc text và JSON; bundle có đủ file; không file nào (kể cả event và bảng trạng thái của ledger) còn JWT hay giá trị biến bí mật.
2. Chạy trên lượt thật, quét toàn bundle.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/report/bundle.py`: mới.
- `src/qadept/cli.py`: lệnh `bundle`.
- `tests/test_f28_bundle.py`: 2 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 2 test đạt; cả bộ 217/217. Lần đầu bảng trạng thái của ledger chưa lọc (chỉ event); sửa bằng dựng lại từ event đã lọc. **Tiêu chí 1, 3 đạt.**
- **01/12, lượt thật** (bản chép `f41-cal-1`, 0 token): 914 file, khoảng 76 MB trước nén. Traffic gốc có 2.603 dòng chứa JWT; trong bundle 0 file văn bản, 0 event còn JWT; 2.611 chỗ `<redacted>` trong traffic. **Tiêu chí 2 đạt.**

## 6. Đánh giá theo phần
- Lọc theo mẫu: bắt được token dạng phổ biến và biến đã khai. Bí mật không theo mẫu và không khai tên biến (ví dụ mật khẩu gõ thẳng vào docs) không bắt được.
- Kích thước: log session chiếm phần lớn; chưa có tùy chọn bỏ log session.

## 7. Còn mở
- Tùy chọn `--max-mb`, bỏ log session cũ.
