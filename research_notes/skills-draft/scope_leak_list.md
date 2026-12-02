# scope_leak_list

## 1. Khi nào nạp
- Work unit K4 kiểm danh sách, tìm kiếm hoặc kết quả tổng hợp có phạm vi theo tài khoản, nhóm hoặc tổ chức.
- Spec, docs hoặc repository tests nói kết quả chỉ gồm object trong phạm vi được phép xem.

## 2. Dấu hiệu nghi lỗi
- Danh sách của B chứa object chỉ thuộc phạm vi A, dù truy cập chi tiết của B bị chặn.
- Lọc, tìm kiếm hoặc phân trang làm xuất hiện object ngoài phạm vi hoặc làm sai tổng số bản ghi.

## 3. Cách dựng phép thử
1. Xác định ranh giới phạm vi và ngoại lệ công khai từ nguồn, tránh suy ra chỉ từ tên endpoint.
2. Chuẩn bị hai tài khoản A và B cùng vai trò nhưng khác phạm vi. Mỗi bên tạo ít nhất một object nhận diện riêng trong data zone; A và B đọc được object của mình.
3. Gọi danh sách bằng B không lọc, rồi dùng điều kiện tìm kiếm/lọc có trong contract để nhắm object của A; kiểm các trang nếu API có phân trang.
4. Dùng `kit scenario add <file.json>` với các bước `build` theo `account`, `save` id, rồi `request` GET danh sách. Đặt `check: true` ở bước kiểm kết quả; `expect` có thể dùng `all(...)`, `any(...)` và `len(...)` trên `body` theo schema thực tế.

## 4. Ca đối chứng
- A thấy object của A trong danh sách cùng kiểu truy vấn; B thấy object của B. Kết quả B không rỗng giúp chứng minh truy vấn hoạt động.
- Nếu có object được chia sẻ theo thiết kế, đối chứng riêng cho object đó và giữ object riêng tư của A làm mẫu không được lộ.

## 5. Assertion
- Response của B phải có status đúng contract; từng phần tử không chứa id hoặc nội dung riêng của A, còn tổng số/trang phản ánh đúng tập B được phép xem.
- Đọc chi tiết bằng A xác nhận object của A còn tồn tại; đọc danh sách lại bằng B sau khi tạo cả hai object để loại trừ dữ liệu cũ hoặc truy vấn rỗng.
- Không chấp nhận assertion chỉ kiểm `status == 200` hoặc chỉ kiểm một trang nếu kết quả được phân trang.

## 6. Không được coi là hành vi đúng khi
- Một object ngoài phạm vi xuất hiện trong danh sách nhưng tester lấy chính danh sách đó làm expectation.
- Danh sách B rỗng vì B thiếu quyền hoặc điều kiện lọc sai mà vẫn kết luận đã kiểm cách ly phạm vi.
- Coi số lượng hoặc metadata lộ là vô hại khi nguồn quy định chúng thuộc phạm vi riêng.

## 7. Nguồn
- [OWASP API1:2023](https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization/): “a user can only access the objects that they should have permissions to access”.
- [Strix, idor](https://github.com/usestrix/strix/blob/main/strix/skills/vulnerabilities/idor.md): “Test cross-tenant reports/analytics rollups and admin views”.
