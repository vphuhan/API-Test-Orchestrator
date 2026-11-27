# Tech 06. Kiểm thử

Bốn tầng, từ rẻ tới đắt. Mỗi tài liệu tính năng ghi rõ đã chạy tầng nào và kết quả (CLAUDE.md).

| Tầng | Chạy gì | Cần gì | Token | Khi nào |
| --- | --- | --- | --- | --- |
| L0. Đơn vị | `pytest tests/` | Không Docker, không mạng | 0 | Mỗi thay đổi code |
| L1. Tích hợp 0 token | Kit, Scanner, Verifier, proxy, data zone, preflight trên Mealie (và Superset khi có F23); session giả | Docker, case eval | 0 | Mỗi tính năng chạm môi trường hoặc ghép nối |
| L2. LLM nhỏ | Một task thật của một role, budget dưới 3 USD | Relay | nhỏ, hỏi anh | Khi prompt hoặc hợp đồng session đổi |
| L3. Đo | Phép đo M1 đến M6 (`arch/10` mục 5), thí nghiệm E1, E2, E3b | Relay, case đóng băng | lớn, hỏi anh từng cái | Cuối mỗi lần làm dày quan trọng |

## L0. Đơn vị
- **Ledger:**
  - ghi event và kiểm bảng trạng thái;
  - `rebuild` cho đúng kết quả của ghi trực tiếp (so từng bảng);
  - event của attempt cũ không cập nhật unit.
- **Planning:**
  - mã unit và expectation ổn định qua hai lần chạy;
  - area phủ mọi operation đúng một lần.
  - Dùng spec Mealie và Superset chụp sẵn trong `tests/fixtures/`.
- **Dispatcher:**
  - chạy với `FakeBackend`;
  - session giả trả output kịch bản sẵn: thành công, file sai schema, chết giữa chừng, hết lease, chạm hạn mức;
  - kiểm task, lease, attempt, budget, circuit breaker.
- **Ingest:** nạp output thật của lượt t3 (chép phần nhỏ vào `tests/fixtures/t3/`) cho đúng số finding, test, kết quả.
- **Verifier:** kiểm câu trích nguyên văn đúng và sai; kiểm tự chứa với backend giả.
- **Chống overfit:** một test tìm tên riêng của case (danh sách lấy từ `eval/cases/*/`) trong `src/`.

## L1. Tích hợp 0 token
- **Session giả trong container:** thay `claude -p` bằng một script phát lại đầu ra đã ghi (ví dụ `agent-events` và `out/` của t3). Toàn bộ đường chạy Dispatcher, container, ingest, Verifier và Reporter chạy thật mà không tốn token.
- **Đo trước khi tin:**
  - quét không làm service treo (như F01);
  - data zone dọn sạch (đếm object registry);
  - circuit breaker mở và đóng khi tạm dừng container service.
- **Smoke test của eval** (`eval/harness/smoke.py`) chạy lại sau mọi thay đổi ở `qadept/env/` hoặc `sessions/`.

## L2. LLM nhỏ
- Mỗi lần một role, một task, trên một area nhỏ của Mealie. Ghi chi phí thật vào tài liệu tính năng.
- Không chấm chất lượng tìm lỗi ở tầng này. Chỉ kiểm hợp đồng: output đúng schema, mọi unit có kết luận, ingest nạp được.

## L3. Đo
- Theo quy trình ở `arch/10` mục 5: đóng băng (tag git), chấm mù, lặp ít nhất 2 lượt.
- Superset là case giữ lại, không tune theo nó.

## Cấu trúc thư mục test
```
tests/
  fixtures/          spec chụp sẵn, output t3 rút gọn, session giả
  test_ledger.py, test_planning.py, test_dispatcher.py, test_ingest.py, test_verifier.py, test_no_case_names.py
  integration/       L1, đánh dấu pytest -m docker, chạy riêng
```
