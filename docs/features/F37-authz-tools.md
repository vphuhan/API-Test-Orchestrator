# F37. Công cụ tất định cho K3, K4, K6: `kit cross-account`, `kit mass-assign`

Trạng thái: kiểm · Mốc: Việc 3 đêm 30/11 · Kiến trúc liên quan: `docs/arch/03-organization.md` (kit), skill theo aspect (F36)

## 1. Mục tiêu
- Lỗi quyền và cô lập dữ liệu (BOLA, BFLA) cần gửi cùng một request bằng nhiều tài khoản và đọc lại dữ liệu của chủ sau một request bị từ chối. Tester đang tự viết scenario dài cho việc này mỗi lần (`f35-l2`: 7/8 lỗi logic là ghi xuyên household phát hiện nhờ đọc lại).
- Mass assignment (OWASP API3 2023) cần gửi trường do server quản lý rồi đọc lại; Tester hiếm khi thử.

## 2. Thiết kế
- `kit cross-account --request 'METHOD /path [body]' --owner <tk> [--others a,b,none] [--read 'GET ...']`: gửi bằng chủ, rồi bằng từng tài khoản khác; với `--read`, chủ đọc lại trước và sau mỗi lần để thấy dữ liệu có đổi dù response từ chối. In status, độ dài, cờ "body giống hệt của chủ", "dữ liệu của chủ đã đổi". Ghi `/work/out/cross-account/*.json`.
- `kit mass-assign --create 'POST /path {body}' [--account] [--fields] [--read 'GET /path/{id}'] [--read-account]`: tạo bình thường, lấy trường có trong response mà không có trong body (hoặc `--fields`), tạo lại với giá trị khác cho từng trường, đọc lại. In trường nào server nhận.
- Cả hai chỉ in bằng chứng, không kết luận: dòng cuối nhắc đối chiếu với kỳ vọng có nguồn (2xx của người khác chỉ là lỗi khi nguồn nói họ không được phép; 403 hay 404 đều có thể đúng).
- Không mang tên trường hay path của case nào; tên trường dùng để tránh trùng khi tạo lại là danh sách chung (`name`, `title`, `username`, `email`, `slug`...).

## 3. Tiêu chí xong
1. `cross-account` trên VAmPI bản lỗi thấy người khác đọc được `secret` của sách (body giống hệt); trên bản vá (`vulnerable=0`) người khác nhận 404.
2. `mass-assign` chạy được trên một API thật, in trường ứng viên và giá trị đọc lại.
3. Lệnh có trong `kit -h`; test cũ đạt.

## 4. Thay đổi code
- `src/agent_kit/lib/authztools.py` (mới); `src/agent_kit/bin/kit`: hai lệnh mới.

## 5. Kiểm thử
- **30/11, L1 trên VAmPI** (container chạy tay, 0 token): `cross-account --request 'GET /books/v1/<sách của alice>' --owner alice --others bob,none`: bản lỗi bob nhận 200 "body giống hệt của chủ" (có `secret`), none 401; bản vá bob 404, none 401. **Tiêu chí 1 đạt.**
- `mass-assign --create 'POST /users/v1/register {...}' --fields admin --read 'GET /users/v1/{username}'`: chạy được, nhưng API này không trả cờ `admin` ở cả response tạo lẫn lần đọc, nên không thấy được giá trị đọc lại (cần đăng nhập bằng người dùng mới rồi đọc chính mình). **Tiêu chí 2 đạt một phần**: công cụ chạy, nhưng không phủ trường hợp chỉ thấy được qua phiên của chính object.

## 6. Đánh giá theo phần
- `cross-account`: chắc cho đọc và ghi khi có `--read`; phụ thuộc agent chọn đúng object của chủ.
- `mass-assign`: hữu ích khi API trả lại trường đã lưu; với trường ẩn (cờ quyền chỉ hiện ở `/me` của người đó) cần bước đăng nhập mà công cụ chưa có.

## 7. Còn mở
- `mass-assign` có bước đăng nhập bằng object vừa tạo (cần biết lệnh đăng nhập của API).
- Test L0 với server giả.
