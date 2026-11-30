# Bug catalog vampi-eval (F47, grader session 01/12/2026)

- `planted-cards.json`: 9 lỗi công bố (`vulns.json`); `detect` = id rule trong `oracle/oracle.py` (oracle trên traffic
  viết ở phiên này, cùng giao diện với oracle Mealie). `evidence` từ chấm cơ học có sẵn (`score-<run>.json` của
  `eval/harness/score_vampi.py`), `status` lấy từ ledger. Sinh bằng `tools/planted_cards.py`, cũng ghi
  `miss/<run>/triggered.json` và `triggered-detail.json` (số request kích hoạt theo nguồn traffic).
- Kiểm hai chiều oracle: `check/verify_oracle.py` (container `grader-vampi-bug`, `grader-vampi-fixed`, cổng 19051, 19052,
  gỡ sau khi chạy). Kết quả 01/12: bản lỗi 9/9 kích hoạt; bản vá (`vulnerable=0`) chỉ V5, V8, V9, đúng ba lỗi còn trên cả
  hai bản theo README của case. V2, V4 chỉ tính kích hoạt khi về sau thấy tác dụng (bản vá trả cùng status).
- `doc_basis` chỉ xét `input/service.md` và `input/openapi.json`. Lỗi đặt ở operation cụ thể kể cả lỗi toàn cục (V8 ở
  đăng nhập, V9 ở `GET /me`) vì schema đòi ít nhất một operation.
- Defect class ngoài `taxonomy.json`: `injection` (K2), `account_enumeration` (K3), `resource_consumption` (K2, K7; OWASP
  API4:2023), `weak_authentication` (K3; OWASP API2:2023). Đề xuất thêm vào taxonomy.
