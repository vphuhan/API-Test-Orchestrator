# 09. Chất lượng ở quy mô lớn

Bước 9 của kế hoạch kiến trúc, cho vai trò Verifier và Reviewer (`03-organization.md`). Mục tiêu: giữ độ chính xác cao như các lượt trước (v4 đạt 0,95 đến 1,00; t3 đạt 4/4), đồng thời không để lọt lỗi đã lộ (v4 mất 5 trên 8 lỗi lộ, `02-baseline.md` mục 3).

## 1. Quality funnel

![Quality funnel](diagrams/funnel.svg)


| Tầng | Ai | Kiểm gì | Không đạt thì |
| --- | --- | --- | --- |
| 1. Task gate | Code (`kit done` theo task) | Mỗi unit có kết luận; mỗi finding có test, expectation có loại nguồn, đã chạy lại một lần | Tester sửa trong cùng session |
| 2. Verifier | Code | Test tái hiện hai lần từ trạng thái sạch; tự chứa; **câu trích có nguyên văn trong file nguồn ở đúng revision**; vị trí code (`file:dòng`) tồn tại; không chạy trong lúc circuit breaker | Trả về tester kèm lý do, hoặc "không kết luận: môi trường" |
| 3. Gộp thô | Code | Khóa trùng (`06-workflow.md` mục 6) | Gộp, giữ mọi test |
| 4. Review | LLM độc lập theo lô | Ý nghĩa của nguồn có thật sự nói điều đó không; có phải lỗi thật không; phân loại; độ tin | Loại có lý do, hoặc trả về tối đa 1 lần |
| 5. Người (tùy chọn) | Người | Xác nhận | Giữ nhãn "chưa xác nhận" (mức C) |

Tầng 2 là code mới, rẻ và bắt được lỗi trích dẫn bịa trước khi tốn session review.

## 2. Reviewer
- **Lô:** tối đa 10 finding cùng area, để reviewer gộp tinh được.
- **Context sạch:** chỉ đọc finding, test, response, đoạn nguồn quanh câu trích, và code được dẫn. Không đọc ghi chú của tester ngoài phần đó.
- **Phán quyết:** chấp nhận, loại hoặc trả về (`review.json` hiện có), cộng thêm:
  - **phân loại:** lỗi API, test sai, môi trường, docs không rõ (P, 13/13 đúng);
  - **độ tin**, theo luật:
    - **cao:** expectation trích nguyên văn từ docs, spec hoặc RFC; tái hiện ổn định; tự chứa;
    - **trung bình:** expectation từ hành vi anh em, test của repo, hoặc lẽ thường có lý do rõ;
    - **thấp:** dựa trên giả định khi docs mơ hồ, hoặc trên luật thiết kế chưa duyệt.
- **Phải xét ý nghĩa, không chỉ sự tồn tại của câu trích.** Ở P, `TC-IAMROL-06-13` có câu trích thật nhưng agent đã suy thêm ý nguồn không nói. Prompt review nêu rõ trường hợp này.

## 3. Chống bỏ sót
Độ phủ là điểm yếu lặp lại (`02-baseline.md` mục 3). Ba cơ chế, hai cái đầu là code:
1. **Rà traffic tất định:** sau mỗi lô, code chạy oracle trên toàn bộ traffic của department, không chỉ trên test.
   - Oracle gồm: 5xx; lệch schema (check của Schemathesis); vai trò thấp nhận 2xx ở operation mà `authz-matrix` hoặc area map nói là bị chặn.
   - Mỗi tín hiệu chưa thuộc finding nào thành triage unit.
   - **Cập nhật 30/11 (F17, F18):** 5xx tái hiện được của Scanner đi thẳng thành finding (Verifier chạy lại, không qua Reviewer: bằng chứng là lần chạy lại và RFC 9110); tín hiệu dễ báo nhầm (đầu vào sai vẫn được nhận, lệch spec, quyền) thành triage unit có trần mỗi area. Rà traffic bản đầu chỉ oracle 5xx, một lần cuối campaign.
   - Cơ chế này nhắm thẳng vào nhóm "lỗi đã lộ mà không được tính".
2. **Luật thiết kế đã duyệt** (`design-rules.json`, DECISIONS 27/11): chạy như oracle trên traffic, bằng `oracle_layers.py`. Vi phạm thành finding có nguồn. Luật chưa duyệt chỉ ra nghi vấn cho reviewer.
3. **Rà mẫu kết luận passed:** mỗi lô review kèm một mẫu nhỏ (mặc định 10%) các unit passed cùng area. Reviewer kiểm test có thật sự khẳng định expectation không, hay chỉ kiểm "không 5xx". Test yếu thì unit về ready.

## 4. Theo dõi chính reviewer
- Ghi tỷ lệ chấp nhận, loại và trả về theo area.
- Mỗi campaign, một mẫu nhỏ (mặc định 5 finding) được review hai lần độc lập để đo độ đồng thuận. Đồng thuận thấp thì báo trong báo cáo campaign. Đây là cách duy nhất biết reviewer có ổn định không khi không có đáp án.

## 5. Công người
Theo `04-human-in-the-loop.md` mục 4:
- queue có trần;
- gom mục giống nhau;
- làn nhanh cho finding độ tin cao.

Báo cáo xếp finding theo độ tin rồi theo rủi ro, để người đọc phần đáng đọc trước.

## 6. Chấm mù cho eval (không giao cho bên nhận)
Tách hẳn khỏi review sản phẩm (DESIGN mục 4, tầng 3):
- Session chấm không biết điều kiện và không đọc số đo của lượt (quy tắc ở HANDOFF).
- Chạy lại từng finding trên bản lỗi và bản vá, đối chiếu spec, docs và code.
- Xếp vào một trong bốn nhóm: lỗi thật, lệch tài liệu, thiết kế, không tái hiện được.
- Ánh xạ sang 32 lỗi (Mealie) và 10 lỗi (Superset).
- Độ chính xác lấy mẫu khi quá 30 finding.
- Dùng lại `eval/harness/diff_score.py` và `eval/docs/14-cham-vi-sai-co-lap.md`.

**Review chống overfit**, chạy trước mọi lần đo trên Superset:
- code tìm tên trường, path và giá trị riêng của Mealie trong kit, prompt và vai trò;
- một session LLM đọc lại prompt và playbook để tìm giả định ngầm theo Mealie.

## 7. Câu còn mở
- Tỷ lệ rà mẫu kết luận passed (10%) là đoán. Cần đo xem nó bắt được bao nhiêu test yếu so với chi phí.
- Oracle "vai trò thấp nhận 2xx" cần mô hình quyền đủ tin. Ở hệ thống đích, mô hình này đến từ docs IAM, và sai mô hình sẽ ra nhiều nghi vấn sai.
