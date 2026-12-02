# state_transition

## 1. Khi nào nạp
- Work unit K5 có luật về trạng thái, thứ tự hành động, thao tác lặp, hoặc sửa object sau khi đã khóa.
- Spec, docs hoặc repository tests mô tả trạng thái trước và sau, hay một hành động chỉ hợp lệ khi đã hoàn tất bước trước.

## 2. Dấu hiệu nghi lỗi
- Bỏ qua bước bắt buộc, đảo thứ tự, lặp hành động, hoặc thao tác ở trạng thái cấm mà response vẫn báo thành công.
- Response báo từ chối nhưng lần đọc lại cho thấy trạng thái hoặc dữ liệu đã đổi.

## 3. Cách dựng phép thử
1. Ghi rõ trạng thái ban đầu, chuyển đổi được phép, chuyển đổi bị cấm và nguồn của từng luật. Không lấy code đang kiểm làm expectation.
2. Dùng một tài khoản có quyền cho cả hai luồng; tạo object mới trong data zone, lưu id và trạng thái ban đầu.
3. Đi theo chuỗi hợp lệ đến trạng thái tiền đề, đọc lại để xác nhận tiền đề đã đạt. Sau đó gửi hành động bị cấm, rồi đọc lại cùng object.
4. Viết JSON cho `kit scenario add <file.json>` với `name`, `source: "SOURCED: ..."`, `account`, `steps`; bước tạo dùng `build` và `save`, bước gọi dùng `request`, bước kiểm luật có `check: true` và `expect`. Chạy lại bằng `kit scenario run <name>`.

## 4. Ca đối chứng
- Cùng tài khoản và loại object, bắt đầu ở trạng thái mà hành động đó được phép; xác nhận response thành công và trạng thái mới khi đọc lại.
- Nếu thử hành động lặp, đối chứng là một lần thực hiện hợp lệ trước khi lặp; tránh nhầm operation hỏng hoàn toàn với guard đúng.

## 5. Assertion
- Bước dựng tiền đề kiểm status và `body.status` theo trạng thái cần đạt, không chỉ kiểm request có phản hồi.
- Bước bị cấm kiểm status hoặc mã lỗi đúng theo nguồn; response không được khẳng định đã chuyển trạng thái.
- GET sau bước bị cấm phải cho `body.status` và các thuộc tính liên quan bằng ảnh chụp trước đó; ca đối chứng phải cho trạng thái mới đúng luật. Không dùng riêng `status < 500`.

## 6. Không được coi là hành vi đúng khi
- Ghi chính response thành công của luồng bị cấm thành expectation chỉ vì code hiện làm vậy.
- Chỉ nhìn 4xx mà bỏ qua thay đổi đã lưu, hoặc chỉ nhìn 2xx mà không đọc trạng thái sau thao tác.
- Bước tiền đề chưa đạt, thiếu quyền, hoặc proxy chặn mà vẫn kết luận `passed`; ghi `blocked` hoặc `inconclusive` kèm lý do.

## 7. Nguồn
- [Strix, business_logic](https://github.com/usestrix/strix/blob/main/strix/skills/vulnerabilities/business_logic.md): “Step skipping, repetition, reordering, late mutation”.
- [RFC 9110, §15.5.10](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.10): “conflict with the current state of the target resource”. RFC giải thích 409, còn luật chuyển trạng thái lấy từ nguồn của project.
