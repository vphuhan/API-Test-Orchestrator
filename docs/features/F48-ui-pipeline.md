# F48. UI cho cả pipeline

Trạng thái: kiểm · Mốc: W6 (sau kế hoạch đêm 01/12, mục 4b) · Kiến trúc liên quan: `docs/arch/04-human-in-the-loop.md` mục 3, `docs/features/F38-ui.md`

## 1. Mục tiêu
UI của F38 chỉ xem report, trả lời human queue và duyệt brief. Người dùng vẫn phải dùng terminal để thiết lập môi trường, chạy campaign, gửi yêu cầu, xem tiến độ và chi phí. Anh yêu cầu (01/12) UI hoàn chỉnh cho cả pipeline: chatbot, chỗ thiết lập môi trường, tham khảo prototype `v2-qc` của repo cũ và `qc-hub`.

## 2. Thiết kế
- **Nguyên tắc:** UI không có logic nghiệp vụ. Mọi thao tác tốn token chạy đúng lệnh CLI (`qadept run`, `qadept intake`) trong tiến trình con, như người gõ ở terminal; thao tác 0 token gọi thẳng hàm của F23, F24, F26 qua `src/qadept/ui/ops.py`. `qadept serve --config <cfg>` truyền đường dẫn cấu hình cho UI.
- **Bố cục** (theo prototype `v2-qc`: sidebar nhóm theo việc, trang có nhãn loại, tag bo tròn; theo `qc-hub`: trang Settings, danh sách và chi tiết lượt chạy):
  - Làm việc: **Trợ lý** (chat; yêu cầu bằng lời thường thành `qadept intake` ra test brief, duyệt ngay trong chat; `tiến độ`, `chi phí` trả lời từ ledger, 0 token), **Chạy campaign** (campaign mới, run mới theo yêu cầu, từ inbox, chạy tiếp; trạng thái tiến trình, dừng gọn bằng SIGTERM, log), **Inbox** (F23).
  - Kết quả: **Campaign** (thêm tab "Tiến độ và chi phí": thanh ngân sách có mốc 25, 50, 75% và soft cap, chi phí theo role và area, chi phí mỗi unit và mỗi finding, operation chưa có kết luận, sự cố môi trường), **Câu hỏi chờ người**, **Test brief** (như F38).
  - Cấu hình: **Thiết lập môi trường** (tóm tắt service, nguồn, target, ngân sách, model, mức tự quyết; chạy preflight F26 và hiện từng mục; sửa file cấu hình, chỉ lưu khi nạp được, giữ `.bak`). Bí mật không nhập qua UI: tên biến môi trường và file tài khoản ngoài repo (F31).
- **Giao diện:** token màu cho sáng và tối (theo hệ thống, nút đổi giữ trong `localStorage`), focus nhìn thấy được, bố cục một cột ở màn hẹp, tab cuộn ngang, không cuộn ngang cả trang. Dùng nguyên tắc của skill `artifact-design` cho UI vận hành (tóm tắt trước chi tiết, trạng thái bằng tag và thanh, số căn bảng).
- **Không đổi pipeline:** F48 làm sau khi đóng băng code cho lượt đánh giá cuối (tag `final-freeze`); chỉ sửa `src/qadept/ui/`, `cli.py` (truyền `--config` cho `serve`).

## 3. Tiêu chí xong
1. L0: đọc và lưu cấu hình (từ chối cấu hình sai, giữ bản cũ), inbox, chat nhanh 0 token, chặn chạy chồng.
2. Trình duyệt: mọi màn hiện dữ liệu thật của một ledger, không lỗi console; sáng, tối, điện thoại không cuộn ngang.
3. Thao tác thật: gửi inbox, hỏi tiến độ, chạy và đọc log một lệnh `run`.

## 4. Thay đổi code
- `src/qadept/ui/ops.py`: mới (cấu hình, preflight, tiến độ, inbox, chạy, dừng, trợ lý).
- `src/qadept/ui/server.py`: endpoint `/api/config`, `/api/preflight`, `/api/progress`, `/api/inbox`, `/api/run`, `/api/run/stop`, `/api/chat`.
- `src/qadept/ui/static/index.html`, `pipeline.js` (mới), `app.js` (router mở rộng, tab tiến độ), `styles.css` (theme tối, thành phần mới).
- `src/qadept/cli.py`: `serve` truyền `--config`.
- `tests/test_f48_ui_ops.py`: 3 test.

## 5. Kiểm thử
- **01/12, trình duyệt lần một** (bản chép `f41-cal-1`, `qadept serve` cổng 8791): trang trắng. `app.js` lỗi cú pháp vì lệnh thay chuỗi `route();` đổi cả lời gọi trong hàm. Sửa, kiểm cú pháp bằng `node`.
- **01/12, trình duyệt lần hai:** Thiết lập, Tiến độ và chi phí, Chạy, Trợ lý hiện đúng dữ liệu (4,28 USD trên trần 6, 41/41 operation có kết luận, chi phí theo 6 area). Hai lỗi giao diện: chấm "đang chạy" luôn hiện (CSS đè thuộc tính `hidden`), đường dẫn dài xuống dòng xấu; đã sửa. Theme tối và màn 375 px: không cuộn ngang (`scrollWidth` 375). Không lỗi console. **Tiêu chí 2 đạt.**
- **01/12, thao tác thật** (0 token): hỏi `tiến độ` trả lời từ ledger; gửi inbox ra `I001`; "Chạy tiếp" chạy `qadept run`, log hiện "không có campaign đang dở" đúng với campaign đã xong. **Tiêu chí 3 đạt.**
- **01/12, L0:** 3 test mới; lần đầu một test lỗi vì `job()` đọc `Path("")` (thư mục hiện tại) khi chưa có log, lỗi thật, đã sửa. Cả bộ 225/225. **Tiêu chí 1 đạt.**

- **01/12 12:39, trợ lý qua intake thật** (relay, bản chép `f24-cal1`, server UI khởi động với biến relay): gửi "Kiểm kỹ phân quyền giữa các household cho mealplan và shopping list item trước khi release"; tiến trình con `qadept intake` chạy, khi xong trợ lý hiện test brief B001 (draft): 3 area, 6 luật, phần không kiểm, 4 câu hỏi cho người, nút duyệt brief. Lỗi nhỏ thấy được: `job()` chỉ thu hồi tiến trình con khi có request tới API, nên ngoài UI tiến trình đã xong vẫn hiện như đang sống tới lần hỏi kế tiếp; không ảnh hưởng UI.

## 6. Đánh giá theo phần
- Chạy và theo dõi: đủ cho một người dùng một máy. Chưa có hàng đợi nhiều lượt, chưa có xác thực (chỉ nghe 127.0.0.1).
- Trợ lý: mới là intake cộng câu hỏi nhanh; chưa trả lời câu hỏi tự do về finding.

## 7. Còn mở
- Chat tự do về campaign (một session LLM đọc campaign summary F45).
- Sửa cấu hình bằng form thay cho sửa file.
