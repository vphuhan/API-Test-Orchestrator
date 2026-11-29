# 04. Con người trong vòng lặp và autonomy level

Bước 4 của kế hoạch kiến trúc. Tài liệu quy định chỗ người gặp department, quyết định nào department tự làm, và quyết định nào cần người. Mục tiêu: người can thiệp được bất cứ lúc nào, nhưng department không dừng chờ người, trừ việc có thể gây hại.

## 1. Bốn autonomy level

![Bốn autonomy level](diagrams/autonomy.svg)


| Mức | Tên | Department làm gì | Người làm gì |
| --- | --- | --- | --- |
| A | Tự quyết | Làm, ghi vào ledger | Không cần biết |
| B | Tự quyết, có báo | Làm, nêu trong báo cáo campaign kèm lý do | Đọc khi muốn, đảo lại được |
| C | Đề xuất, không chặn | Làm tiếp theo mặc định ghi sẵn, đưa vào human queue | Duyệt bất đồng bộ; department áp quyết định từ lúc nhận |
| D | Chặn chờ người | Không làm việc đó. Làm tiếp các việc độc lập | Cho phép hoặc từ chối |

Quy tắc:
- **Mức D chỉ dành cho việc có thể gây hại ngoài department hoặc không đảo lại được.**
- **Mức là cấu hình của dự án, có revision** (R 05 §2.2, AutomationPolicy). Bên nhận có thể nâng hoặc hạ từng loại quyết định. Bảng dưới là mặc định.
- **Người không trả lời thì mặc định của mức C giữ nguyên.** Mục đó còn trong queue và được nhắc lại ở báo cáo sau. Không có mục nào làm dừng cả campaign.

## 2. Mặc định cho từng loại quyết định

| # | Quyết định | Ai quyết | Mức | Mặc định khi người không trả lời |
| --- | --- | --- | --- | --- |
| 1 | Lập kế hoạch campaign khi người không nêu phạm vi | Manager | B | Phủ theo rủi ro, area rủi ro cao trước |
| 2 | Chia ngân sách giữa các area | Manager | B | Theo mức rủi ro và số work unit |
| 3 | Chạm soft cap của campaign | Dispatcher báo, Manager quyết | C | Chỉ làm tiếp việc ưu tiên cao, đến hard cap |
| 4 | Chạm hard cap | Dispatcher | A | Dừng giao việc, viết báo cáo |
| 5 | Mức rủi ro của từng operation | Analyst đề xuất | C | Dùng mức đề xuất |
| 6 | Cách hiểu khi docs mơ hồ | Analyst, Tester | B | Chọn cách hiểu có căn cứ nhất, ghi giả định; finding dựa trên giả định có độ tin thấp |
| 7 | Câu hỏi nghiệp vụ cho người | Manager gom | C | Làm theo giả định ở dòng 6. Giới hạn số câu mỗi campaign (mặc định 10) |
| 8 | Luật thiết kế do agent đề xuất | Analyst đề xuất | C | Chưa duyệt thì vi phạm chỉ là nghi vấn, không thành finding (DECISIONS 27/11) |
| 9 | Finding vào báo cáo | Reviewer | B | Đã được reviewer chấp nhận thì vào báo cáo, nhãn "AI đã review, người chưa xác nhận" |
| 10 | Người xác nhận finding | Người | C | Giữ nhãn "chưa xác nhận" |
| 11 | Đưa test vào regression suite | Verifier và Reviewer | B | Vào regression suite với nhãn "chưa người duyệt"; người gỡ được |
| 12 | Giao lại, chia nhỏ, thử lại task | Dispatcher | A | Theo luật số lần thử |
| 13 | Tạm dừng khi service treo | EnvOps | A | Circuit breaker, chờ, kiểm lại sức khỏe |
| 14 | Service treo kéo dài hoặc lặp lại | EnvOps báo, Manager quyết | C | Giảm tốc độ và số tester song song, tiếp tục |
| 15 | Bắt đầu kiểm tăng dần khi thấy bản mới | Analyst | B | Chỉ chạy lại phần bị ảnh hưởng (bước 7) |
| 16 | Đóng finding khi retest đạt | Verifier | B | Đóng, giữ lịch sử (R 05 §6) |
| 17 | Dừng campaign sớm vì không còn việc có giá trị | Manager | B | Dừng, nêu phần chưa làm |
| 18 | Thao tác phá hủy trên dữ liệu không do department tạo; endpoint quản trị hệ thống (sao lưu, khôi phục, xóa người dùng, đổi cấu hình) | Tester đề xuất | D (A khi cấu hình cho phép, ví dụ môi trường reset được như Mealie) | Không làm; ghi task bị chặn có lý do |
| 19 | Gọi host ngoài danh sách cho phép | Không ai | Cấm | Proxy và sandbox chặn |
| 20 | Sửa kit, prompt, vai trò lúc đang chạy | Không ai | Cấm | Ghi đề xuất cải tiến vào báo cáo cho người làm framework |
| 21 | Gửi finding ra ngoài (tạo ticket, nhắn tin) | Người | D | Không gửi; báo cáo chỉ nằm trong thư mục kết quả |

## 3. Chỗ người gặp department

| Hướng | Kênh | Nội dung |
| --- | --- | --- |
| Người → department | Inbox: file trong thư mục `inbox/` và lệnh CLI | Phạm vi ("test kỹ IAM"), ưu tiên, loại trừ ("bỏ qua module X"), "kiểm lại sau bản sửa", trả lời câu hỏi, dừng hoặc tạm dừng |
| Người → department | Duyệt queue: lệnh CLI hoặc sửa file có cấu trúc | Xác nhận hoặc loại finding, duyệt luật thiết kế, chỉnh mức rủi ro, trả lời câu hỏi |
| Department → người | Progress report (định kỳ) và campaign report | Độ phủ, finding theo độ tin, giả định đã dùng, chi phí, việc chưa làm |
| Department → người | Human queue | Các mục mức C và D, xếp theo giá trị |

Quy tắc:
- Yêu cầu có mã và chống trùng: gửi lại cùng một yêu cầu không tạo việc hai lần (R 06, receipt).
- Câu trả lời của người thành một nguồn có revision (R 05 §2.1). Kết quả cũ dựa trên giả định không bị sửa. Department tạo task kiểm lại theo câu trả lời.
- Người loại một finding kèm lý do thì lý do đó thành knowledge cho các session sau, ví dụ "đây là thiết kế, không báo nữa". Knowledge này có nguồn, và hết hạn khi spec đổi.
- Bản đầu dùng file và CLI. Giao diện web để sau; ledger và queue có cấu trúc để giao diện đọc được về sau.
- **Đã có (30/11, `develop`):** human queue bản gọn cho câu hỏi nghiệp vụ dòng 7 (F23: `qadept queue`, `qadept decide`, câu trả lời thành nguồn kỳ vọng `input/decisions.md`); duyệt test brief thay cho lập kế hoạch dòng 1 khi dev gọi tay (F22); UI web tối thiểu `qadept serve` cho hai việc này (F38). Inbox và autonomy level theo cấu hình chưa có.

## 4. Giới hạn công người duyệt
- Queue có trần mỗi campaign (mặc định 20 mục). Mục dư được gộp hoặc để campaign sau, xếp theo giá trị: rủi ro của operation, độ tin, số finding bị ảnh hưởng.
- Gom các mục giống nhau thành một quyết định. Ví dụ: cùng một luật thiết kế áp cho 12 operation chỉ hỏi một lần.
- Làn nhanh (P): finding có expectation trích nguyên văn từ docs, tái hiện ổn định và reviewer chấp nhận với độ tin cao thì không cần người xác nhận để vào regression suite.

## 5. Điểm cần kiểm khi thiết kế các bước sau
- Bước 5: ledger phải ghi được mức, mặc định đã áp, và trạng thái queue của từng quyết định.
- Bước 8: dòng 18 cần danh sách thao tác nguy hiểm do bên nhận cấu hình. Department không tự đoán từ tên endpoint là đủ.
- Bước 10: báo cáo phải tách được việc department tự quyết (B) và việc đang chờ người (C, D).
