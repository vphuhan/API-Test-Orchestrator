# F02. `kit load-probe`: số worker của Scanner và giới hạn tốc độ của proxy

Trạng thái: kiểm (luật mới đã qua L0, chưa chạy lại L1) · Mốc: P · Kiến trúc liên quan: `docs/arch/08-environment.md` mục 4, `11-experiments.md` mục 3

## 1. Mục tiêu
- **Mục tiêu ban đầu (bỏ):** đo để đặt số tester song song N. Lần kiểm 1 và 2 cho thấy điều này không đúng. Một tester LLM gửi rất ít request, nên N bị giới hạn bởi budget, hạn mức model và xung đột dữ liệu, không bởi sức chịu của service.
- **Mục tiêu hiện tại (anh duyệt 27/11/2026):** đo sức chịu tải để đặt:
  - số worker của Scanner (Schemathesis, trước đây cố định 4);
  - giới hạn tốc độ của proxy.

  Tải lớn đến từ Scanner, và quét sai mức có thể làm hỏng môi trường dùng chung.

## 2. Thiết kế
- Lấy tối đa 40 collection không có tham số path từ `surface-map.json`. Chỉ gửi GET.
- **Khởi động:** gọi mỗi path một lần, bỏ path tự nó trả 5xx (lỗi của service, không do tải).
- Đo p50, p95, số lỗi và request/giây ở 1, 2, 4, 8, 16 luồng, mỗi mức 200 request.
- **Một mức là "tốt"** khi không lỗi và p95 không quá `--p95-cap-ms` (mặc định 1000).
- **Dừng tăng tải ngay khi một mức không tốt.** Lý do: không đẩy service, có thể là service dùng chung, vào quá tải lâu hơn cần thiết.
- **Luật đề xuất (`recommend`, điểm bão hòa):**
  - Trong các mức tốt, lấy số luồng nhỏ nhất đạt ít nhất 90% thông lượng lớn nhất.
  - Nếu mức ngay trên số đó đã không tốt thì lùi một mức, vì chưa biết điểm sập nằm ở đâu giữa hai mức.
  - Giới hạn tốc độ đề xuất là 80% thông lượng ở mức được chọn.
- **Đầu ra:** `/work/out/load-probe.json` gồm `recommended_scanner_workers`, `recommended_rate_limit_rps`, các mức đã đo, các path bị loại.
- **`kit st-scan`** đọc số worker từ file này khi không truyền `--workers`. Không có file thì dùng 4 như cũ.

## 3. Tiêu chí xong
1. Chạy trong container agent, chỉ gửi GET.
2. Luật đề xuất cho đúng kết quả trên các bộ số đo đã có (L0), kể cả khi service sập ở mức cao.
3. `kit st-scan` dùng số worker từ `load-probe.json`.
4. Chạy lại trên Mealie (L1): dừng ở mức sập, không có request chậm hơn 20 giây ngoài mức sập đó.
5. Không có tên riêng của case trong code.

## 4. Thay đổi code
- `src/agent_kit/lib/loadprobe.py`: lệnh mới. Gồm `_measure`, `_good`, `recommend`, dừng sớm.
- `src/agent_kit/bin/kit`: đăng ký `load-probe` (`--account`, `--limit`, `--requests`, `--p95-cap-ms`); `st-scan --workers` mặc định đọc từ `load-probe.json`.
- `src/agent_kit/lib/stscan.py`: hàm `_workers`.
- `tests/test_loadprobe.py`: 4 test cho `recommend`.

## 5. Kiểm thử
- **27/11, lần 1** (L1, `eval/results/verify-fix-155249`, 0 token):
  - Ở mọi mức có 10/200 lỗi, nên đề xuất ra 1.
  - Nguyên nhân: `/api/auth/oauth` và `/api/auth/oauth/callback` luôn trả 5xx. Đây là lỗi hoặc cấu hình của service, không do tải.
  - Sửa: thêm bước khởi động.
- **27/11, lần 2** (L1, `eval/results/verify-loadprobe-*`, 0 token), luật cũ "N lớn nhất có p95 không quá gấp đôi mức 1 luồng":
  - Ra 8, trong khi E3a ra 2.
  - Kết luận: luật theo tỷ lệ p95 không ổn định vì phụ thuộc độ nặng của request. Vì vậy đổi mục đích và đổi luật.
- **27/11, lần 3** (L1, `eval/results/verify-f02-161042`, 0 token, khoảng 6 phút), luật điểm bão hòa nhưng chưa có dừng sớm:

  | Luồng | p50 (ms) | p95 (ms) | Lỗi | Request/giây |
  | --- | --- | --- | --- | --- |
  | 1 | 53,9 | 63,1 | 0 | 19,0 |
  | 2 | 51,0 | 61,3 | 0 | 37,9 |
  | 4 | 51,5 | 69,3 | 0 | 76,6 |
  | 8 | 61,8 | 134,9 | 0 | 88,4 |
  | 16 | 155,5 | 30.026 | 16 | 6,2 |

  - **Mealie sập ở 16 luồng.** 16 request timeout 30 giây, và đây là 16 request chậm duy nhất trong traffic của lượt. Service hồi lại sau đó (kiểm sức khỏe 200).
  - Luật lúc đó chọn 8 worker, sát điểm sập.
  - `st-scan` sau đó chạy với 8 worker, `rc=0`. **Tiêu chí 3 đạt.**
  - Sửa sau lần này: thêm dừng sớm và luật lùi một mức.
- **27/11, L0** (`pytest tests/test_loadprobe.py`): 4/4 đạt. **Tiêu chí 2 đạt.**
  - Số đo thật của lần 3 cho ra 4 worker và 61,3 request/giây (lùi một mức vì 16 sập).
  - Trường hợp thông lượng còn tăng ở 16 luồng cho ra 16.
  - Số đo của E3a (bão hòa sớm) cho ra 2.
  - Trường hợp không mức nào tốt cho ra 1.
- **Tiêu chí 1 và 5:** đạt (chỉ GET; code không có tên riêng của case).
- **Chưa làm:** chạy lại L1 với dừng sớm (tiêu chí 4).

## 6. Đánh giá theo phần
- **Đo:** chạy đúng, chỉ GET, có loại lỗi sẵn của service.
- **Luật điểm bão hòa và lùi một mức:** khớp mọi bộ số đã có. Mới kiểm trên một service. Tỷ lệ 90% và 80% là chọn theo lẽ thường, chưa có căn cứ đo.
- **An toàn:** lần 3 cho thấy chính phép đo có thể làm sập service. Dừng sớm hạn chế việc này nhưng không loại bỏ: mức sập đầu tiên vẫn bị gửi đủ 200 request. Với môi trường dùng chung (hệ thống đích), nên cho cấu hình mức tối đa và chạy load-probe ngoài giờ cao điểm.
- **Liên kết:** giới hạn tốc độ mới là con số đề xuất, chưa có proxy thực thi (F19, W3).

## 7. Còn mở
- Chạy lại L1 với dừng sớm.
- Thêm cấu hình mức tối đa (`--max-threads`) cho môi trường dùng chung.
- N tester đặt theo budget và hạn mức model. Kiểm ở E3b.
