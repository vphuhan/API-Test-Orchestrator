# VAmPI: API quản lý người dùng và sách

Service: một API REST nhỏ để đăng ký, đăng nhập, quản lý thông tin người dùng và danh sách sách của từng người. Mỗi
người dùng sở hữu các cuốn sách mình thêm; mỗi cuốn sách có nội dung bí mật (`secret`) chỉ dành cho chủ sở hữu.
Người dùng có cờ `admin`; chỉ admin được xóa người dùng.

Gọi service qua `API_URL` (kit dùng sẵn). Spec: `openapi.json` trong thư mục này.

## Tài khoản
| Tên | Vai trò | Ghi chú |
| --- | --- | --- |
| admin | admin | quản trị (username `admin`) |
| alice | user | người dùng thường, username `name1`, có sách riêng |
| bob | user | người dùng thường, username `name2`, có sách riêng |

Header xác thực của từng tài khoản nằm trong `accounts.json`; dùng `kit ... --account <tên>`.
Người dùng tự đăng ký thêm được (`POST /users/v1/register`); đặt tên có tiền tố task để không trùng.
