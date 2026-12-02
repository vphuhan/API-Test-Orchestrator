# Nháp skill theo defect class

Mỗi file là một hướng dẫn ngắn cho một defect class của work unit. Đây là đề xuất cách nạp và cách thử, chưa thay đổi prompt, schema hay hành vi chạy. Expectation của project luôn được kiểm tra trước khi dùng gợi ý từ skill hoặc standard invariant.

| Defect class | Khâu detection funnel nhắm tới | Ý tưởng cải tiến đi kèm |
| --- | --- | --- |
| [`state_transition`](state_transition.md) | G5 tiền đề trạng thái; G6 `prior_state`, `multi_step`; G7 assertion | Kịch bản nhiều bước dựng trạng thái, thử chuyển đổi bị cấm, đọc lại. |
| [`reference_integrity`](reference_integrity.md) | G5 object liên kết; G6 `relation`, `multi_step`; G7 hậu quả sau xóa | Rule unit theo quan hệ, dựng đích và object tham chiếu trước khi thử. |
| [`object_ownership`](object_ownership.md) | G5 hai tài khoản; G6 `second_account`; G7 quyền trên id thật | Rule unit theo quan hệ chủ sở hữu, cặp chủ và người khác cùng vai trò. |
| [`scope_leak_list`](scope_leak_list.md) | G5 hai phạm vi; G6 `other_scope`; G7 nội dung danh sách | Kiểm danh sách, tìm kiếm, phân trang và lần đọc đối chứng. |
| [`validation_missing`](validation_missing.md) | G5 dữ liệu hợp lệ để tới luật; G6 `specific_value`; G7 dữ liệu lưu | Giá trị sát biên hợp lệ và ngoài biên, mỗi lần chỉ đổi một yếu tố. |
| [`sibling_inconsistency`](sibling_inconsistency.md) | G3 luật chung; G6 hai operation; G7 so hậu quả | Rà operation anh em với cùng luật và cùng tiền đề. |

## Đề xuất cách nạp

1. Khi Analyst hoặc skeleton unit tạo work unit, gắn một `defect_class` phù hợp với hypothesis và aspect; chỉ chọn trong danh mục F47, không suy class từ tên case. Hợp đồng `units.jsonl` hiện chỉ có `aspect`, nên đây là đề xuất cho thay đổi sau, không giả định trường đã hoạt động.
2. Trước khi Tester bắt đầu unit có `defect_class`, nạp đúng file của class đó cùng expectation và nguồn của unit. Unit chưa có class thì không nạp skill. Nếu hypothesis bao trùm hai class, tách unit khi có thể để mỗi phép thử có một luật rõ.
3. Mục 3 của skill giúp dựng request tới đúng điều kiện G5/G6; mục 4 là ca đối chứng; mục 5 và 6 buộc kiểm G7 để tránh `no_assertion` và `accepted_behavior`.
4. Khi rà các unit `passed`, đối chiếu lại mục 4 và 6: đã có ca hợp lệ, ca không được kích hoạt lỗi, và lần đọc lại hay chưa. Thiếu bằng chứng thì xem lại kết luận, không tự đổi thành `defect`.
