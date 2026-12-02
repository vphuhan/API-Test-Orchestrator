# object_ownership

## 1. Khi nào nạp
- Work unit K4 kiểm đọc, sửa hoặc xóa một object theo id, khi quyền phụ thuộc vào chủ sở hữu object.
- Spec, docs hoặc repository tests nêu owner, quyền chia sẻ, hoặc giới hạn truy cập theo người dùng.

## 2. Dấu hiệu nghi lỗi
- Người không sở hữu dùng id hợp lệ để xem nội dung, sửa hoặc xóa object của người khác.
- API kiểm đã đăng nhập nhưng không kiểm quyền trên chính object được chọn.

## 3. Cách dựng phép thử
1. Tìm luật owner và ngoại lệ chia sẻ từ nguồn độc lập với code đang kiểm.
2. Chuẩn bị tài khoản A và B cùng mức quyền nhưng không chia sẻ object; A tạo object mới trong data zone, lưu id và nội dung nhận diện. Nếu có quyền chia sẻ, chọn cấu hình không chia sẻ theo nguồn.
3. A đọc lại để chứng minh id tồn tại. B gọi cùng operation với id đó. Với ghi/xóa, chỉ tác động object do phiên thử tạo và đọc lại bằng A.
4. Dùng `kit scenario add <file.json>` với `account` mặc định A, ghi `account` riêng là B trên bước thử, `save` để giữ id, `check: true` và `expect` trên bước B và lần đọc lại. Chạy lại bằng `kit scenario run <name>`.

## 4. Ca đối chứng
- A thực hiện cùng operation trên chính object đó và được quyền; B thực hiện operation trên object riêng do B tạo.
- Nếu API cho phép chia sẻ công khai, thêm ca đã chia sẻ đúng luật để phân biệt quyền công khai với lỗi owner.

## 5. Assertion
- Với GET trái quyền, kiểm status theo contract và không lộ nội dung hay metadata bị bảo vệ; 404 che giấu object có thể là hợp lệ.
- Với ghi/xóa trái quyền, kiểm response từ chối và GET bằng A vẫn cho nội dung cũ. Kiểm id và giá trị cụ thể trong ca đối chứng, không chỉ status.
- Nếu response do proxy trả `qa_proxy`, đó là chặn môi trường, không phải bằng chứng service đúng hoặc sai.

## 6. Không được coi là hành vi đúng khi
- B đọc được object của A nhưng tester ghi 2xx là expectation vì operation vẫn hoạt động.
- B nhận 4xx do id không tồn tại, trong khi chưa chứng minh A đọc được cùng id.
- Coi dữ liệu công khai, quyền quản trị, hoặc quyền chia sẻ là mặc định khi nguồn chưa xác nhận.

## 7. Nguồn
- [OWASP API1:2023](https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization/): “Every API endpoint that receives an ID of an object”.
- [Strix, idor](https://github.com/usestrix/strix/blob/main/strix/skills/vulnerabilities/idor.md): “At least two: owner and non-owner”.
