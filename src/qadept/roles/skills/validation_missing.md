# validation_missing

## 1. Khi nào nạp
- Work unit K2 được giao kiểm giới hạn nghiệp vụ, ràng buộc giá trị hoặc điều kiện hợp lệ khi tạo/sửa object.
- Ưu tiên biên có luật từ spec, docs hoặc repository tests; không lặp quét đầu vào sai kiểu, thiếu trường, quá dài mà Scanner đã bao phủ.

## 2. Dấu hiệu nghi lỗi
- Giá trị ngoài biên được chấp nhận và lưu, hoặc API trả lỗi nhưng dữ liệu đã đổi.
- Cùng một luật được áp trên một đường ghi nhưng bỏ qua trên đường ghi khác.

## 3. Cách dựng phép thử
1. Ghi rõ miền hợp lệ, hai phía biên, quy tắc làm tròn/chuẩn hóa nếu có và nguồn. Chọn một giá trị ngay trong biên và một giá trị ngay ngoài biên, chỉ đổi một yếu tố.
2. Dùng một tài khoản có quyền; tạo object hợp lệ mới trong data zone, lưu id và giá trị ban đầu.
3. Gửi cập nhật ngoài biên; đọc lại object. Với lỗi khi tạo, tìm lại bằng dấu nhận diện duy nhất để xác nhận không có object được lưu.
4. Viết `kit scenario add <file.json>` với `source`, `account`, `steps`, `body`, `save`, `check: true`, `expect`; chạy lại bằng `kit scenario run <name>` để chuỗi tự dựng tiền đề trên dữ liệu mới.

## 4. Ca đối chứng
- Gửi giá trị sát biên nhưng hợp lệ qua cùng operation, cùng tài khoản và loại object; response thành công, đọc lại giữ đúng giá trị hoặc chuẩn hóa đúng nguồn.
- Nếu kiểm cả tạo và sửa, dựng đối chứng hợp lệ riêng cho mỗi operation.

## 5. Assertion
- Request ngoài biên phải bị từ chối bằng status/mã lỗi theo contract; response không được thông báo đã lưu giá trị sai.
- GET sau cập nhật sai giữ nguyên giá trị ban đầu; tìm kiếm sau tạo sai không có object mới. Ca đối chứng phải lưu giá trị hợp lệ đúng luật.
- Kiểm giá trị cụ thể và hiệu ứng lưu trữ, không chỉ `status < 500` hay bất kỳ 4xx nào.

## 6. Không được coi là hành vi đúng khi
- Lấy giá trị đã được server lưu trái luật làm expectation chỉ vì response trả 2xx.
- Coi 4xx là đủ dù một phần request đã được áp dụng, hoặc ca hợp lệ cũng bị từ chối.
- Đánh dấu `passed` khi chưa có nguồn xác định biên; ghi `inconclusive` và câu hỏi về luật còn thiếu.

## 7. Nguồn
- [RFC 9110, §15.5.21](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.21): “semantically erroneous”. RFC mô tả 422, còn biên hợp lệ phải lấy từ nguồn của project.
- [Strix, semantic_confusion](https://github.com/usestrix/strix/blob/main/strix/skills/vulnerabilities/semantic_confusion.md): “paired inputs that differ at one boundary”.
