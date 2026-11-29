# 12. Entry point: dev gọi tay và CI theo MR (bản nháp)

Trạng thái: **nháp, chưa chốt**. Phần intake và test brief đã có bản gọn (F22, 30/11): `qadept intake`, `qadept brief approve`, `qadept run --brief`; chưa có trò chuyện nhiều lượt và CI. Ghi lại hướng anh chốt khi trao đổi ngày 29/11/2026. Chưa có code. Bàn giao 30/11 không phụ thuộc tài liệu này.

## 1. Bối cảnh
Kiến trúc hiện tại (`04-human-in-the-loop.md`, `06-workflow.md`) giả định một kiểu bắt đầu: Manager nhận yêu cầu, lập kế hoạch phủ cả service theo rủi ro, rồi chạy. Kiểu này hợp để quét cả repo một lần, nhưng không khớp cách dùng trong thực tế:
- Tool có thể được gắn vào từ sớm, khi service còn đang phát triển, chứ không chờ xong một stage.
- Nhu cầu test có nhiều điểm bắt đầu: người dùng có sẵn một plan trong đầu, có plan theo góc nhìn khác với Manager, chỉ muốn test một luật mới, hoặc tài liệu hay code vừa đổi.

## 2. Các điểm đã chốt
| # | Điểm | Nội dung |
| --- | --- | --- |
| 1 | Người dùng chính | **Dev.** QA vẫn test end to end. Tool giúp phát hiện lỗi sớm ở tầng API, không thay QA |
| 2 | Thời điểm | Dev đã code xong tính năng và chạy unit test, hoặc đã tạo MR. Không chạy trước khi implement |
| 3 | Trigger | Cả hai: dev gọi tay, và CI gọi theo MR |
| 4 | Dạng plan | Dev không viết plan. Dev trao đổi với agent (intake), agent tự xác định ý đồ và viết test brief |
| 5 | Branch | Kiểm trên branch dev giao (target branch), thường là `develop`. Không mặc định `main` |

## 3. Hệ quả cho thiết kế
### 3.1. Vì người dùng là dev
- **Độ chính xác quan trọng hơn độ phủ.** Báo nhầm vài lần là dev bỏ tool. Report mặc định chỉ hiện finding Reviewer chấp nhận với độ tin cao; các finding khác để ở phần phụ.
- **Finding đọc như một bug ticket.** Có bước tái hiện chạy được ngay (dự kiến xuất chuỗi `curl`), mong đợi và thực tế, vị trí code, câu trích nguồn. Report HTML (F32) đã gần mức này; còn thiếu body request và lệnh `curl`.
- **Không có màn hình duyệt plan riêng.** Dev xác nhận test brief là bước duyệt.

### 3.2. Vì tool chạy sau khi code xong
- Không cần trạng thái chờ implement cho work unit, cũng không cần nhánh chạy chỉ trên spec. `spec_issue` (spec và code lệch nhau) vẫn có thể xuất hiện như một loại finding phụ.
- Tool tập trung vào chỗ unit test thường bỏ sót: kịch bản qua nhiều endpoint, phân quyền giữa các tài khoản, chuyển trạng thái, chỗ code làm khác spec. Intake đọc unit test sẵn có của repo để tránh test trùng.

### 3.3. Vì kiểm trên target branch
- Area map, expectation và baseline snapshot (`07-incremental.md`) gắn với target branch, không gắn với `main`.
- Analyze mode (F30) chạy trên target branch một lần. Khi branch có commit mới, cập nhật theo `07-incremental.md` (chỉ phần đổi), không phân tích lại cả repo.
- Môi trường test phải chạy đúng code của target branch. Với hệ thống đích, môi trường test hiện có thường deploy từ `develop`.

## 4. Luồng đề xuất
1. **Chuẩn bị (một lần cho mỗi target branch):** analyze mode, ra area map và analysis report.
2. **Entry point:**
   - **Dev gọi tay:** mở một session intake. Intake đọc diff của branch hoặc MR, ticket (nếu dev đưa), docs chung, unit test của repo; hỏi lại dev khi ý đồ chưa rõ (giới hạn số câu hỏi, như dòng 7 của `04-human-in-the-loop.md`); viết test brief. Dev sửa hoặc xác nhận.
   - **CI theo MR:** không có trao đổi. Test brief được suy ra từ mô tả MR, diff so với target branch và ticket gắn với MR (nếu có). Chạy ở mức C: làm theo brief tự suy, trong ngân sách cố định cho mỗi MR. Về sau có thể cho dev chỉnh brief bằng comment vào MR.
3. **Test brief → work unit:** ánh xạ diff sang area và operation bị ảnh hưởng (F25), cộng phạm vi dev nêu; chỉ sinh unit trong phạm vi đó. Rule unit lấy từ luật dev nêu và expectation sẵn có của area.
4. **Thực thi:** Tester, Verifier, Reviewer như hiện tại, qua proxy (F31).
5. **Đầu ra:**
   - Gọi tay: report HTML và Markdown (F32).
   - CI: comment vào MR chỉ nêu finding mới (bỏ known finding), cộng exit code và JSON cho CI. Ban đầu chỉ để tham khảo, không chặn merge.

## 5. Test brief (dự kiến)
| Trường | Nội dung |
| --- | --- |
| `target_branch`, `ref` | Branch và commit được kiểm |
| `intent` | Ý đồ của dev bằng một hai câu, ví dụ "thêm luật giới hạn số lần đổi PIN trong ngày" |
| `scope` | Area và operation, suy từ diff và lời dev |
| `rules` | Các luật cần kiểm, mỗi luật có nguồn (ticket, docs, lời dev) |
| `accounts` | Tài khoản cần dùng (tên trong accounts file của proxy) |
| `out_of_scope` | Phần không kiểm, ví dụ phần unit test đã phủ |
| `budget` | Trần USD và thời gian |
| `source` | `intake` (dev xác nhận) hoặc `mr` (tự suy) |

Test brief là một object trong ledger, có revision và nguồn của từng trường, để report ghi được finding nào xuất phát từ ý đồ nào.

## 6. So với code hiện có
| Phần | Trạng thái |
| --- | --- |
| Analyst, area map, analyze mode, giới hạn theo `areas` | Có (F12, F13, F30) |
| Tester, Verifier, Reviewer, proxy, report HTML | Có (F14, F15, F31, F32) |
| Intake (bản gọn của Manager F22) | Chưa có |
| Test brief trong ledger | Chưa có |
| Ánh xạ diff sang area, cập nhật area map theo commit | Chưa có (F25, `07-incremental.md`) |
| Known finding, khử trùng lặp giữa các lượt | Chưa có |
| Đầu ra cho CI (comment MR, exit code, JSON) | Chưa có |
| Môi trường cho từng MR | Chưa có, phụ thuộc hạ tầng bên dự án |

Bàn giao 30/11: người nhận gọi tay, tự chọn `areas` sau analyze mode. Việc chọn area này là test brief làm bằng tay.

## 7. Còn mở
- Môi trường cho MR: dùng review app riêng cho từng MR, hay chỉ chạy CI khi MR đã merge vào `develop` và môi trường test đã deploy lại.
- Intake chạy ở đâu: CLI trò chuyện, hay một trang web đơn giản.
- Ngân sách mặc định cho mỗi MR, và khi nào được phép chặn merge.
- Quan hệ giữa intake và Manager (F22): intake là một chế độ của Manager, hay một role riêng.
