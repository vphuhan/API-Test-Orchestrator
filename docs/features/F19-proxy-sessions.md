# F19. Proxy trong `qadept`: gắn session, giới hạn theo session

Trạng thái: kiểm · Mốc: W3 · Kiến trúc liên quan: `docs/arch/08-environment.md` mục 4 (proxy là điểm thực thi chung)

## 1. Mục tiêu
Proxy của `qadept` (F31, `src/qadept/proxy/server.py`) đã có: chuyển request, giữ tài khoản ngoài tầm agent, chặn system operation, write scope `own`, object registry, giới hạn tốc độ tổng. Còn thiếu hai việc của `arch/08` mục 4: gắn và ghi mã session của từng request (để biết request nào của Tester nào khi chạy song song, F21) và giới hạn tốc độ theo session.

## 2. Thiết kế
- **Gắn session theo IP:** proxy lấy IP nguồn của request, phân giải ngược qua DNS của mạng docker ra tên container (`<tiền tố>-<session>`, runner đặt), lấy mã session (`sNNN`). Cache 30 giây vì IP được dùng lại khi container cũ đã xóa. Không phân giải được (request từ host, từ container khác) thì `session: null`. Không cần agent tự gửi header.
- Traffic và object registry có trường `session`.
- **Giới hạn theo session:** `guard.session_rate_per_sec` (mặc định 0: tắt), cộng với giới hạn tổng `rate_per_sec`, `max_concurrency` đã có.
- Tắt gắn session: `guard.tag_sessions: false`.
- Proxy của harness eval (`eval/harness/proxy.py`) không đổi; phần eval vẫn tách nguồn theo User-Agent.

## 3. Tiêu chí xong
1. L0: tên container ra mã session, cache và hết hạn cache; giới hạn riêng từng session; traffic và registry ghi session.
2. Docker thật: DNS ngược trong mạng docker trả tên container, resolver ra đúng mã.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/proxy/server.py`: `SessionResolver`, `SessionLimiter`, `forward(..., client)`, trường `session`.
- `tests/test_f19_proxy_session.py`: 3 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 3 test mới và 11 test F31 đạt. **Tiêu chí 1 đạt.**
- **01/12, Docker thật** (0 token): mạng `f19-net`, container `qa-test-s0042`; từ container khác cùng mạng, `gethostbyaddr` trả `qa-test-s0042.f19-net`, resolver trả `s0042`. **Tiêu chí 2 đạt.**

## 6. Đánh giá theo phần
- Gắn session dựa vào tên container do runner đặt; chạy với backend khác Docker thì cần cách khác (header do kit chèn).
- Chưa chạy trọn lượt qua proxy target với N session song song để xem traffic tách đúng theo session.

## 7. Còn mở
- Dùng `session` trong traffic để chấm từng session ở eval (thay cho tách theo User-Agent).
