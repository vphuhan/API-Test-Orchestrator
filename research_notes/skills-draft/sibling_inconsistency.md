# sibling_inconsistency

## 1. Khi nào nạp
- Work unit K6 có hai operation cùng resource, quan hệ hoặc luật, như tạo và sửa, chi tiết và danh sách, hay hai cách thực hiện cùng hành động.
- Area map hoặc follow-up analysis thấy một operation kiểm luật còn operation anh em có vẻ bỏ qua.

## 2. Dấu hiệu nghi lỗi
- Hai operation nhận cùng điều kiện nghiệp vụ nhưng cho kết quả khác nhau mà contract không giải thích.
- Một đường ghi cho phép tạo quan hệ hoặc trạng thái mà đường kia từ chối; đọc lại cho thấy hậu quả khác nhau.

## 3. Cách dựng phép thử
1. Tìm nguồn độc lập nói luật áp cho cả hai operation; ghi mọi khác biệt được phép về quyền, input và trạng thái.
2. Dùng cùng tài khoản và quyền, tạo hai object tương đương trong data zone; dựng cùng quan hệ và trạng thái tiền đề cho mỗi nhánh.
3. Gửi cùng biến thể đầu vào hoặc hành động qua từng operation, giữ nguyên mọi yếu tố khác; đọc lại hai object. Nếu cần hai tài khoản, dùng cùng cặp quyền ở cả hai nhánh.
4. Viết `kit scenario add <file.json>` với `source`, `steps`, `build`, `save`, `request`, `account`, `check: true`, `expect`; lưu kết quả của từng nhánh để đối chiếu. Chạy lại bằng `kit scenario run <name>`.

## 4. Ca đối chứng
- Dùng đầu vào hợp lệ trên cả hai operation và xác nhận cả hai đều hoạt động, cùng hậu quả đọc lại theo luật.
- Nếu contract cho phép hai operation khác nhau, dùng ca thể hiện khác biệt đó để không ép chúng phải đồng nhất giả tạo.

## 5. Assertion
- Mỗi response phải đúng status, mã lỗi và dữ liệu theo contract riêng; sau mỗi nhánh, GET phải xác nhận cùng invariant của resource.
- Nếu một nhánh nhận dữ liệu bị cấm, kiểm giá trị sai thực sự được lưu; nếu nhánh kia từ chối, kiểm không có hiệu ứng phụ.
- So cùng điều kiện, cùng luật, và cả response lẫn trạng thái lưu; không suy lỗi chỉ từ chênh lệch status.

## 6. Không được coi là hành vi đúng khi
- Dùng hành vi của operation anh em làm oracle duy nhất, rồi mặc nhiên coi nhánh dễ dãi là đúng.
- Bỏ qua khác biệt về quyền hoặc tiền đề khiến hai request thực ra không tương đương.
- Một nhánh không chạy đến logic cần kiểm mà vẫn ghi `passed`; thiếu nguồn luật chung thì kết luận `inconclusive`.

## 7. Nguồn
- [Strix, semantic_confusion](https://github.com/usestrix/strix/blob/main/strix/skills/vulnerabilities/semantic_confusion.md): “paired inputs that differ at one boundary”.
- [Strix, counterevidence](https://github.com/usestrix/strix/blob/main/strix/skills/analysis/counterevidence.md): “A control that runs on a different path”.
