# F18. Rà traffic tất định thành triage unit

Trạng thái: xong (mặc định bật từ 30/11) · Mốc: W2 · Kiến trúc liên quan: `docs/arch/09-quality.md` mục 3.1

## 1. Mục tiêu
- Lỗi đã lộ trong traffic mà không thành finding là bỏ sót rẻ nhất để lấy lại. Prompt F35 dặn Tester ghi 5xx do request sai dạng vào ghi chú, không báo finding; Tester cũng có thể gặp 5xx ở bước dựng dữ liệu rồi bỏ qua.
- Traffic đã được ghi đủ: proxy F31 (`ws/proxy/log/traffic.jsonl`, có `account`) và proxy của eval (`eval/results/<run>/<case>/traffic.jsonl`, có header xác thực).

## 2. Thiết kế
- **Khi nào:** một lần mỗi campaign, lúc Dispatcher hết unit `ready` và không còn task mở (trước khi kết thúc campaign). Ghi event `traffic.reviewed`; triage unit mới làm campaign chạy tiếp một vòng Tester, sau đó kết thúc bình thường.
- **Oracle (bản đầu):** response 5xx. Bỏ dòng `internal`, response của chính proxy (`qa_proxy`, `bench-proxy`).
- **Gom:** chuẩn hóa path theo template của spec (`{id}`) để ra operation; nhóm theo (operation, status). Mỗi nhóm giữ request ngắn nhất, tài khoản (từ `account`, hoặc so header xác thực với `accounts.json`).
- **Đã có ai báo chưa:** bỏ nhóm nếu đã có finding (mọi trạng thái) mà bước hỏng là cùng operation và 5xx, hoặc đã có unit `origin: scanner` hay `origin: traffic` cùng operation và aspect.
- **Thành:** triage unit `origin: traffic`, aspect K2 nếu thao tác ghi có body, K1 nếu không; `basis.traffic` chứa ví dụ (method, path, body rút gọn, tài khoản, status, đầu response); hạng 4. Tối đa `max_units` (mặc định 10) mỗi campaign.
- **Cấu hình:** `"traffic_review": {"enabled": true, "path": "<file traffic>", "max_units": 10}`; không có `path` thì dùng `ws/proxy/log/traffic.jsonl`. Mặc định bật (anh duyệt 30/11): không có khóa `traffic_review` vẫn rà; tắt bằng `"enabled": false`. Không có file traffic thì rà ra 0 unit. Eval: `qadept_run.py --no-traffic-review` để tắt.
- Lệch kiến trúc: `arch/09` rà sau mỗi lô và gồm cả lệch schema. Bản đầu rà một lần cuối campaign và chỉ 5xx (lệch schema cần spec mới, hệ thống đích lấy spec từ wiki có thể cũ).

## 3. Tiêu chí xong
1. L0: traffic mẫu có 5xx đã có finding (bỏ), 5xx chưa có (thành triage unit), 5xx của proxy (bỏ); gom hai request cùng template; không chạy lại lần hai.
2. Chạy trên traffic của `f35-l2` (0 token): số nhóm 5xx chưa có finding, ví dụ.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/scan/traffic.py` (mới): `review_traffic` (đọc traffic, gom theo operation và status, bỏ nhóm đã có finding hoặc unit Scanner, tạo triage unit, ghi `traffic.reviewed`).
- `src/qadept/dispatch/dispatcher.py`: `end_hook` gọi một lần khi hết việc; có unit mới thì chạy tiếp.
- `src/qadept/cli.py`: `traffic_review` (đường dẫn tương đối theo file cấu hình; mặc định traffic của proxy F31).
- Test chung `tests/test_f17_scanner.py`.

## 5. Kiểm thử
- **30/11, L0** (0 token): `test_ra_traffic`: 5xx đã có finding bị bỏ; hai request POST cùng template gom một nhóm, giữ request ngắn nhất; 502 bị bỏ khi body là của proxy (`qa_proxy`); dòng `internal` bị bỏ; lần rà thứ hai trả `None`. `test_ra_traffic_doan_tai_khoan_theo_header`: tài khoản đoán từ header. **Tiêu chí 1, 3 đạt.**
- **30/11, trên traffic của `f35-l2`** (bản chép ledger, 0 token): 8 nhóm 5xx, 7 đã có finding của Tester, **1 nhóm bị bỏ sót** thành triage unit: `POST /api/households/shopping/lists/{item_id}/recipe/{recipe_id}` trả 500, gặp 6 lần (tài khoản alice). Đúng nhóm này Scanner ở `f17-l1` cũng bắt. **Tiêu chí 2 đạt.**
- **30/11, trong lượt `f17-l1`:** hook chạy khi hết việc, 0 unit mới (5xx trong traffic đã có finding hoặc unit Scanner).
- **30/11, mặc định bật** (0 token): L0 135/135, thêm `test_ra_traffic_khong_co_file_thi_khong_loi` (không có file traffic thì 0 unit, không lỗi, không rà lần hai).

## 6. Đánh giá theo phần
- Với prompt F35, Tester đã báo gần hết 5xx gặp phải (7/8 nhóm), nên giá trị chính của F18 là lưới an toàn, rẻ.
- Chỉ oracle 5xx; bỏ sót kiểu khác (dữ liệu sai trong 200) cần oracle khác.

## 7. Còn mở
- Oracle lệch schema và vai trò thấp nhận 2xx (cần area map ghi quyền).
- Rà sau mỗi lô thay vì cuối campaign.
