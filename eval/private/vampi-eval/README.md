# Đáp án VAmPI (công bố trong README của dự án erev0s/VAmPI); phía chỉnh agent không đọc

Lỗi công bố (README, mục "List of Vulnerabilities"):
1. SQL injection (`GET /users/v1/{username}`).
2. Unauthorized password change (`PUT /users/v1/{username}/password` đổi được mật khẩu người khác).
3. BOLA (`GET /books/v1/{book_title}` trả `secret` của sách người khác).
4. Mass assignment (`POST /users/v1/register` nhận `admin: true`).
5. Excessive data exposure (`GET /users/v1/_debug` trả mật khẩu; theo app.py vẫn còn khi vulnerable=0).
6. User and password enumeration (thông báo login khác nhau).
7. RegexDoS (`PUT /users/v1/{username}/email`).
8. Lack of resources and rate limiting.
9. JWT bypass do khóa ký yếu.

Đối chứng: image `vampi-fixed:local` (`eval/cases/vampi-eval/docker-fixed`: cùng image, `vulnerable=0`). Test FAIL trên bản lỗi và PASS
trên bản vá là bằng chứng lỗi thật (DECISIONS 30/11). Lỗi 5, 8, 9 còn trên cả hai bản.
