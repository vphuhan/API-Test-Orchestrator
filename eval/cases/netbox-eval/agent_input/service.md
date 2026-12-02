# NetBox (bản 4.2.1)

NetBox là ứng dụng quản lý hạ tầng mạng: site, rack, device, địa chỉ IP (prefix, IP address), VLAN, tenant. REST API ở
`/api/`, xác thực bằng header `Authorization: Token <key>`. Tài liệu chính thức của dự án nằm trong repo ở `docs/`
(đặc biệt `docs/administration/permissions.md` và `docs/integrations/rest-api.md`).

## Quyền
NetBox dùng quyền theo object (ObjectPermission): mỗi quyền gồm loại object, hành động (view, add, change, delete) và
ràng buộc (constraints) trên trường của object. Người dùng chỉ thấy và chỉ sửa được object khớp ràng buộc của quyền.

## Tài khoản thử
| Tên | Vai trò | Quyền |
| --- | --- | --- |
| admin | superuser | mọi thứ |
| alice | biên tập tenant North | view, add, change, delete site, rack, device, prefix, VLAN có tenant North; xem tenant, device role, device type, manufacturer |
| bob | biên tập tenant South | như alice nhưng với tenant South |
| viewer | chỉ đọc | view site, rack, device, prefix, VLAN, tenant, device role, device type, manufacturer |

## Dữ liệu mẫu
Hai tenant (North, South). North có site north-hq, north-dc; South có site south-hq; mỗi site một rack và một device.
Mỗi tenant một prefix và một VLAN. Môi trường thử được reset về dữ liệu mẫu trước campaign và trước Verifier.
