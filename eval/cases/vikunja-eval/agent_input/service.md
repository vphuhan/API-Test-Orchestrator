# Vikunja (bản 0.22.1)

Vikunja là ứng dụng quản lý việc (to-do, kanban) mã nguồn mở. REST API ở `/api/v1/`, xác thực bằng header
`Authorization: Bearer <JWT>`. Tài liệu của dự án nằm trong repo ở `docs/content/doc/` (cài đặt, sử dụng) và đặc tả
API trong spec.

## Mô hình quyền
- Mỗi project có chủ. Chủ chia sẻ project cho người dùng (`/projects/{id}/users`) hoặc cho team (`/projects/{id}/teams`)
  với quyền (`right`): 0 chỉ đọc, 1 đọc và ghi, 2 quản trị. Project con kế thừa quyền của project cha.
- Link share (`/projects/{id}/shares`) cho phép truy cập project qua link với quyền tương tự.
- Task, nhãn gắn vào task, người được giao, bình luận, quan hệ giữa task, tệp đính kèm thuộc project chứa task và theo
  quyền của project đó. Nhãn thuộc người tạo; người khác chỉ dùng được nhãn họ thấy được.
- Team có thành viên và quản trị viên team.

## Tài khoản thử
| Tên | Quyền trong dữ liệu mẫu |
| --- | --- |
| alice | chủ các project Home (có project con Home / Garden), Work, Private; quản trị team Family |
| bob | thành viên team Family, có quyền đọc và ghi trên Home qua team; chủ project Bob Garage |
| carol | được chia sẻ riêng quyền chỉ đọc trên Work |
| dave | không được chia sẻ gì |

## Dữ liệu mẫu
Home có task "Mua đồ" (nhãn urgent của alice, giao cho bob, một bình luận, liên quan tới "Sửa vòi nước"), Work có hai
task và một link share chỉ đọc, Private một task, Home / Garden một task, Bob Garage một task. Môi trường thử được reset về
dữ liệu mẫu trước campaign và trước Verifier.
