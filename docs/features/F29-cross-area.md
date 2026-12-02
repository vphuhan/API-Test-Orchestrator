# F29. Ranh giới area và lỗi xuyên area

Trạng thái: kiểm (phần 1, phần 2 bước tổng hợp) (bản nháp, chưa duyệt, chưa build) · Mốc: W1 (không chặn tiêu chí W1; cần trước khi chuyển case sang hệ thống đích) · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1 (subject loại luồng, K6), `docs/arch/06-workflow.md` mục 2, `docs/arch/03-organization.md` mục 4 (luồng xuyên service ngoài bản đầu)

## 1. Mục tiêu
Chia area (F04, F12) là cắt bài toán thành các phần vừa ngữ cảnh một session. Mỗi Analyst và Tester chỉ thấy area của mình, nên lỗi nằm ở quan hệ giữa hai area không có ai phụ trách: subject loại luồng và K6 hiện chỉ sinh trong một area.

Bằng chứng (29/11, 0 token): chạy `areas.build` và `areas.size` trên ba spec hệ thống đích trong wiki của repo cũ (`references/target-wiki/contracts/services/*/v1/openapi.yaml`, chỉ đọc):

| Service | Operation | Area theo tag | Area sau `size` |
| --- | --- | --- | --- |
| `service-c` | 261 | 7 | 23 |
| `service-b` | 245 | 9 | 23 |
| `service-a` | 41 | 11 | 8 |

Các vấn đề thấy được:
1. **Tách theo thứ tự path, không theo quan hệ.** `catalog-1` gồm `attributes` và `benefit-rules`; `catalog-2` gồm `categories`, `events/{id}/plan-items`, `files`, `imports`. Các resource có quan hệ (ví dụ `categories` và `attributes` qua `/categories/{id}/attributes`) có thể rơi vào hai area.
2. **Gộp theo chữ đầu của tag bỏ sót cặp liên quan.** `roles` (7) và `role-assignments` (3) tách riêng; `devices` (5) và `device-activation` (3) tách riêng; `scope-tree` (2), `system` (3) đứng lẻ.
3. **Lỗi xuyên area không có unit.** Ví dụ dạng chung: tạo đơn với sản phẩm đã ngừng bán; bán hàng có trừ tồn kho đúng không; vô hiệu hóa role thì assignment còn hiệu lực không.
4. **Đọc lặp code dùng chung** (base class, middleware kiểm quyền) ở mỗi area, tốn token và có thể cho kết luận không nhất quán.

Trên Mealie vấn đề ít lộ vì area khá độc lập.

## 2. Thiết kế

### 2.0. Hướng anh chọn (29/11): LLM rà cách chia area
Code chỉ thấy chữ của tag và path, thiếu ngữ nghĩa nghiệp vụ. Hướng chính: code chia bản nháp, một task Analyst loại `area-plan` (một lượt cho mỗi service, trước các task Analyst theo area) rà bản nháp và đề xuất sửa.
- **Đầu vào gọn:** danh sách operation (method, path, tag, summary, trường tham chiếu), bản nháp area của code, mục lục docs. Không đọc toàn bộ code. Ước khoảng 20 đến 40 nghìn token đầu vào cho 250 operation, dưới 0,3 USD mỗi service với Sonnet (chưa đo).
- **Đầu ra:** `area-plan.json` gồm các thao tác `merge`, `split`, `move` (một operation hoặc sub-resource sang area khác), mỗi thao tác có lý do; và danh sách **quan hệ giữa area** (cặp area, loại quan hệ, ví dụ "đơn hàng trừ tồn kho") làm đầu vào cho unit xuyên area ở 2.2.
- **Code kiểm khi ingest** (như F13: output của LLM là đề xuất): mỗi operation thuộc đúng một area, cỡ area trong giới hạn (cho phép vượt `MAX_OPS` một mức nếu có lý do), id area tất định từ nội dung. Thao tác sai thì bỏ, giữ phần đúng.
- **Ổn định:** kết quả lưu theo hash của spec; cùng spec thì dùng lại, không gọi LLM lần nữa. Mã unit vẫn ổn định vì gắn theo area đã chốt. Khi spec đổi (W5), chỉ rà lại phần đổi.
- **Người duyệt:** theo autonomy level (`arch/04`), thay đổi cách chia có thể vào human queue; mặc định tự nhận và ghi vào report.

Các phương án 0 token dưới đây vẫn làm, để bản nháp của code tốt hơn và LLM ít phải sửa.

### Phương án bổ trợ
1. **Cắt theo đồ thị quan hệ (0 token).** Dựng đồ thị giữa resource: path lồng nhau, trường tham chiếu (`ref_fields` của F12) trỏ tới resource khác. Khi tách, giữ nguyên mỗi sub-resource và ưu tiên đặt resource có cạnh nối vào cùng area nếu còn dưới `MAX_OPS`. Khi gộp, gộp area nhỏ có tên trùng tiền tố hoặc có cạnh nối, không chỉ theo chữ đầu của tag.
2. **Bước tổng hợp sau area map.** Khi mọi area có area map, một session (Analyst cấp campaign hoặc Manager) đọc các area map, vốn ngắn hơn code nhiều, để tìm quan hệ giữa area và sinh unit có subject loại luồng hoặc K6 trải qua nhiều area. Task của unit này mang area map của mọi area liên quan.
3. **Ngữ cảnh láng giềng.** Task Tester và Analyst mang thêm bản tóm tắt area map của area có cạnh nối (tương tự phần gối giữa các chunk).
4. **Area chung cho code dùng chung.** Phân tích một lần middleware, base class; area khác tham chiếu.

Thứ tự đề xuất: 1 trước (0 token, giảm số quan hệ bị cắt), rồi 2 (thêm token, bắt phần còn lại), 3 và 4 sau khi có số đo.

Lệch kiến trúc: phương án 2 thêm một lượt Analyst cấp campaign chưa có ở `arch/03`, `arch/06`; cần sửa kiến trúc trước khi build. Luồng xuyên service vẫn ngoài phạm vi (quyết định 27/11).

## 3. Tiêu chí xong (nháp)
0. L0: ingest `area-plan.json` bỏ thao tác sai (operation mất, trùng, area quá cỡ không lý do), giữ phần đúng; cùng spec dùng lại kết quả lưu. L2 trên ba spec hệ thống đích: ghi các thao tác LLM đề xuất, anh đánh giá hợp lý hay không; chi phí.
1. L0: trên spec mẫu, resource có cạnh nối nằm cùng area sau `size`; kết quả tất định; không tên riêng của case.
2. Trên ba spec hệ thống đích: ghi số area, phân bố cỡ, số cạnh nối bị cắt trước và sau.
3. L2 (khi có case hệ thống đích hoặc case có quan hệ dày): campaign có bước tổng hợp sinh unit xuyên area và có finding được Reviewer chấp nhận từ các unit đó; so chi phí với không có bước tổng hợp.

## 4. Thay đổi code
- Phần 1 (phương án bổ trợ 1, 0 token): `src/qadept/planning/areas.py`: `edges` (cạnh nối giữa area theo tag: trường tham chiếu `...Id` không phải trường phạm vi, và đoạn path trỏ tới resource chính của area khác; so khớp số ít, số nhiều chung), `cut_edges` (đếm cạnh bị cắt), `size(built, ops)` (area nhỏ lẻ loi ưu tiên gộp vào area nối mạnh nhất, khác họ cũng được, khi nối mạnh hơn host cùng họ). `src/qadept/planning/__init__.py` truyền `ops`. Chỉ áp khi `area_sizing` bật; bench F41 không bật nên không đổi.
- `tests/test_f29_graph.py`: 2 test.
- Phần 2 (phương án bổ trợ 2, bước tổng hợp): `src/qadept/roles/cross.py` (role `analyst_cross`: một task mỗi campaign khi mọi area trong phạm vi, ít nhất hai, đã có area map; task gồm area map của mọi area, cạnh nối phần 1, số unit theo aspect và trạng thái), `src/qadept/roles/prompts/analyst_cross.md`, `src/qadept/sessions/fake_analyst_cross.py`; `analyst.ingest_analyst` gắn unit về area sở hữu operation (`op_area`), `basis.cross` là các area liên quan, event `campaign.cross_analyzed`; Dispatcher `cross_area` (cấu hình `cross_area: true`, harness `--cross-area`), mặc định tắt. Aspect của bước này: K4, K5, K6, K7.
- `tests/test_f29_cross.py`: 2 test.

## 5. Kiểm thử
- **29/11, đo hiện trạng** (script tạm chạy `areas.build`, `areas.size` trên ba spec hệ thống đích, 0 token): bảng và vấn đề ở mục 1. Không ghi file vào repo cũ.

- **30/11, đo cạnh cha con bị cắt** (script tạm, 0 token; cạnh là resource con `/a/{id}/b` với resource cha `/a`): `service-c` 90 cạnh, 16 bị cắt sang area khác; `service-b` 75 cạnh, 10 bị cắt; `service-a` 11 cạnh, 1 bị cắt. Số cạnh bị cắt **giống nhau trước và sau `size`**: phần cắt đến từ cách gắn tag của spec, không từ bước tách gộp. Không resource nào nằm ở hai area. Hệ quả: phương án 1 (đồ thị trong `size`) ít tác dụng; phần đáng làm là bước tổng hợp (phương án 2) hoặc `area-plan` của LLM (2.0).

- **01/12, phần 1, L0** (0 token): 2 test mới đạt; cả bộ đạt. **Tiêu chí 1 đạt.**
- **01/12, phần 1, đo trên spec thật** (0 token; số cạnh đếm theo lần, giữa các area theo tag):

  | Spec | Operation | Area theo tag | Cạnh | Trước: area, cạnh bị cắt | Sau: area, cạnh bị cắt |
  | --- | --- | --- | --- | --- | --- |
  | hệ thống đích access | 41 | 11 | 54 | 8, 52 | 5, 34 |
  | hệ thống đích admin | 245 | 9 | 277 | 23, 277 | 23, 277 |
  | hệ thống đích core | 261 | 7 | 342 | 23, 342 | 23, 342 |
  | Mealie | 247 | 54 | 1.383 | 39, 1.337 | 36, 1.305 |
  | Superset | 239 | 35 | 589 | 30, 577 | 29, 563 |

  Giảm rõ khi spec có nhiều tag nhỏ (hệ thống đích access, giảm 35%); không đổi khi tag lớn phải tách (hệ thống đích admin, core: cạnh giữa các tag lớn luôn bị cắt). Cạnh đếm rộng (một resource như user được tham chiếu khắp nơi), nên số tuyệt đối cao. **Tiêu chí 2 đạt** (đã ghi số). Phần LLM rà cách chia (2.0) và bước tổng hợp sinh unit xuyên area (phương án 2, tiêu chí 3) chưa làm.

- **01/12, phần 2, L0** (0 token): 2 test đạt (chỉ tạo task khi mọi area có map và một lần; task có map của mọi area; unit gắn về area sở hữu, unit ngoài phạm vi bị bỏ, rebuild được).
- **01/12, phần 2, L1** (VAmPI, session giả, `--analyst --cross-area`, area `users`, `books`): lần đầu với aspect K4 đến K6 campaign kết thúc ngay vì không có skeleton unit (không phải lỗi F29); lần hai với K3 đến K6 (`eval/results/f29-l1-cross-b/`): 2 task Analyst, 1 task `analyst_cross`, unit K6 ở area `users` có `basis.cross` `[books, users]`, Tester kết luận unit đó, campaign `done`. **Phần code của tiêu chí 3 đạt;** L2 đo số finding từ unit xuyên area chưa chạy (tốn token).

## 6. Đánh giá theo phần
Chưa build.

## 7. Còn mở
- Có cần case hệ thống đích (hoặc case khác có quan hệ dày) trong repo này để đo tiêu chí 3 không.
- Bước tổng hợp do Analyst hay Manager làm.
