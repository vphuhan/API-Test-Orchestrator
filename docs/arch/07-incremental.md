# 07. Khi có bản phát hành mới: kiểm thử tăng dần

Bước 7 của kế hoạch kiến trúc. Khi service có bản mới, department chỉ làm lại phần bị ảnh hưởng. Mọi phần phát hiện thay đổi là code, 0 token. LLM chỉ đọc phần đã đổi.

## 1. Nhận biết bản mới
Department so **baseline snapshot** của campaign trước với hiện tại. Ảnh chụp gồm:
- **Spec:** hash từng operation (tham số, schema, `security`), lấy từ `/openapi.json` hoặc từ route trong code.
- **Repo:** hash từng file. Có `.git` thì dùng `git diff` (bắt được đổi tên). Không có thì so hash file, và coi đổi tên là xóa cộng thêm.
- **Docs và wiki:** hash từng file và hash từng câu trích đã dùng làm expectation.
- **Service:** phiên bản quan sát được (header, endpoint phiên bản nếu có).

Người có thể báo bản mới qua inbox ("kiểm lại bản 3.1"). Department cũng tự phát hiện khi bắt đầu campaign (mức B, `04-human-in-the-loop.md` dòng 15).

## 2. Phân tích ảnh hưởng (code)

| Thay đổi | Work unit bị ảnh hưởng | Việc sinh ra |
| --- | --- | --- |
| Operation mới | Chưa có unit | Sinh skeleton; Analyst area đó đọc phần mới |
| Operation bị xóa | Mọi unit của operation | Chuyển dropped (lý do: không còn trong spec); finding liên quan ghi "không retest được" |
| Operation đổi (tham số, schema, quyền) | Mọi unit của operation | Chuyển stale; chạy lại hồi quy; Analyst đọc phần spec đổi |
| File code đổi | Unit có file đó trong basis | Chuyển stale; chạy lại hồi quy; Analyst đọc **diff** (không đọc lại cả area) để tìm giả thuyết mới |
| File code mới, chưa thuộc basis nào | Chưa biết | Analyst xếp file vào area, rồi xử lý như "file code đổi" |
| Câu trích expectation đổi hoặc mất | Unit gắn expectation đó | Expectation có revision mới; unit stale; test của nó được kiểm lại expectation trước khi chạy |
| File docs mới hoặc đổi | Chưa biết | Analyst đọc phần đổi, tách expectation mới |
| Công thức dựng dữ liệu dùng một operation đã đổi | Unit dùng công thức đó | Chạy lại hồi quy; công thức hỏng thì knowledge đó hết hạn |

Unit stale được ưu tiên cao trong queue của campaign (C ở `06-workflow.md` mục 1).

## 3. Hai lớp làm lại
1. **Hồi quy tất định (0 token):**
   - Chạy lại toàn bộ regression suite, không chỉ phần bị ảnh hưởng. Chạy lại chỉ là gửi HTTP, tốn vài phút mà không tốn token. Bước này còn là lưới an toàn khi phân tích ảnh hưởng bỏ sót.
   - Test FAIL mới thì thành draft finding và đi qua Verifier như thường.
   - Finding cũ được retest theo R 05 §6. RETEST_PASSED trên mọi case thì đóng (mức B).
2. **Khám phá lại (tốn token):**
   - Chỉ cho unit stale mà test cũ không còn đủ: expectation đổi, spec đổi nghĩa, hoặc Analyst thấy giả thuyết mới trong diff.
   - Unit stale mà chỉ code đổi, hồi quy vẫn PASS, và Analyst không thấy giả thuyết mới trong diff, thì về lại passed với ghi chú "xác nhận lại trên bản mới". Không tốn session tester.

## 4. Khi nào buộc làm lại cả area
Không chắc thì coi là đổi. Cả area chuyển stale và Analyst đọc lại toàn bộ khi:
- unit nằm trong area có basis thiếu (Analyst không ghi được file liên quan);
- tỷ lệ file đổi trong area vượt ngưỡng (mặc định 30%);
- file đổi là code dùng chung cho nhiều area, ví dụ base class hay mixin. Trường hợp này tự lộ ra vì file nằm trong basis của nhiều area, nên mọi area đó đều stale;
- framework hoặc thư viện chính đổi phiên bản;
- người yêu cầu ("kiểm lại toàn bộ").

## 5. Knowledge và quyết định khi có bản mới
- Knowledge có basis chạm phần đổi thì chuyển "cần kiểm lại", không dùng làm căn cứ cho tới khi xác nhận lại.
- Luật "không báo" do người đặt vẫn giữ. Nếu operation của luật đổi, luật được nhắc lại trong human queue (mức C).
- Mức rủi ro giữ nguyên. Operation mới nhận mức do Analyst đề xuất.

## 6. Kiểm trên Mealie
Dùng 32 bản vá (`env/overlay-fixed`, chỉ phía chấm thấy) theo hai chiều:
- **Bản lỗi sang bản vá:** campaign 1 chạy trên bản lỗi, campaign 2 trên bản vá.
  - Mong đợi: finding của lỗi đã vá được đóng (RETEST_PASSED); area không đổi thì không tốn session tester.
  - Đo: số finding đóng đúng, số đóng sai, token của campaign 2 so với campaign 1.
- **Bản vá sang bản lỗi**, mô phỏng commit gây lỗi:
  - Mong đợi: campaign 2 bắt được lỗi trong phần đổi mà không chạy lại toàn bộ.
  - Đo: số lỗi bắt được và token của campaign 2, so với một campaign đầy đủ trên bản lỗi. Đây là phép đo chính cho F4.
- **Lưu ý khi chạy:** bản vá là overlay file, nên diff gần giống một commit sửa lỗi thật. Agent không được thấy thư mục bản vá. Phía chấm dựng hai ảnh chụp repo cho hai campaign.

## 7. Câu còn mở
- Basis do Analyst ghi có thể thiếu file thật sự liên quan. Hồi quy toàn bộ ở mục 3 giảm rủi ro này, nhưng không bắt được lỗi mới ở chỗ chưa có test. Cần đo bằng chiều "bản vá sang bản lỗi".
- Repo không có `.git` (đầu vào hiện tại của Mealie) thì không bắt được đổi tên file. Nên đề nghị bên nhận cung cấp `.git` hoặc danh sách commit.
