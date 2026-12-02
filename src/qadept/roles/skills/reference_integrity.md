# reference_integrity

## 1. Khi nào nạp
- Work unit K6 có object tham chiếu object khác, hoặc thao tác xóa object đang được tham chiếu.
- Spec, docs hoặc repository tests nêu quan hệ, điều kiện tạo/sửa tham chiếu, và cách xử lý khi xóa object đích.

## 2. Dấu hiệu nghi lỗi
- API nhận tham chiếu tới object đã không còn tồn tại, hoặc trả thành công khi quan hệ bắt buộc bị đứt.
- Sau xóa, object phụ thuộc vẫn trỏ tới id mất hiệu lực và lần đọc tiếp theo trả dữ liệu sai hoặc 5xx.

## 3. Cách dựng phép thử
1. Xác định luật cho tham chiếu hợp lệ và hậu quả xóa: từ chối xóa, xóa theo, hay gỡ liên kết. Không tự áp một chính sách cho mọi API.
2. Dùng một tài khoản đủ quyền; tạo hai object mới trong data zone theo thứ tự object đích trước, object tham chiếu sau. Lưu cả hai id.
3. Kiểm object tham chiếu đọc được và trỏ đúng đích. Với biến thể `nonexistent`, dùng id hợp lệ theo định dạng và xác nhận không có object tương ứng bằng tài khoản có quyền kiểm, trước khi gửi request tạo/sửa tham chiếu. Với `deleted`, xác nhận object thử nghiệm từng tồn tại, xóa thành công và đọc lại để xác nhận đã xóa trước khi dùng id này trong thao tác ghi.
4. Với biến thể xóa đích đang được dùng, gửi DELETE trên đích còn tham chiếu, rồi đọc lại cả đích và object tham chiếu theo chính sách đã xác định.
5. Mã hóa chuỗi bằng `kit scenario add <file.json>`: `steps` có `build`, `save`, `request`, `account`, `expect`; đánh dấu các bước kiểm luật bằng `check: true`. `source` phải bắt đầu `SOURCED:`, `ASSUMED:` hoặc `INFERRED:`.

## 4. Ca đối chứng
- Tạo cùng loại tham chiếu tới một đích còn tồn tại và được phép dùng; response thành công, đọc lại thấy đúng id.
- Xóa một đích không có object tham chiếu trong cùng điều kiện quyền, để phân biệt ràng buộc quan hệ với lỗi DELETE chung.

## 5. Assertion
- Request tham chiếu sai phải có kết quả từ chối phù hợp nguồn; đọc lại object gốc và danh sách không thấy liên kết hoặc object rác mới.
- Sau DELETE, kiểm đúng một trong các hậu quả được tài liệu cho phép; GET object tham chiếu không được trả liên kết treo hoặc 5xx.
- Kiểm id và quan hệ thực tế trong response lẫn lần đọc lại, không chỉ kiểm `status < 500`.

## 6. Không được coi là hành vi đúng khi
- Chấp nhận tham chiếu treo vì response của DELETE là 2xx, hoặc vì lần đọc object phụ thuộc chưa được thực hiện.
- Mặc định một kiểu cascade là đúng chỉ vì code làm vậy; nếu thiếu nguồn để chọn hậu quả xóa, kết luận `inconclusive`.
- Dùng id đoán bừa khiến request bị chặn ở định dạng/xác thực trước khi chạm luật quan hệ.

## 7. Nguồn
- [RFC 9110, §15.5.10](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.10): “could not be completed due to a conflict”. RFC cho phép diễn đạt xung đột, không quy định chính sách xóa.
- [Strix, business_logic](https://github.com/usestrix/strix/blob/main/strix/skills/vulnerabilities/business_logic.md): “Validate persistence boundaries”.
