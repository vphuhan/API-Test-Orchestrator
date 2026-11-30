# Báo cáo đêm 01/12/2026

Kế hoạch: `notes/NIGHT-PLAN-0112.md`. Mọi tính năng mới vào `develop` sau khi qua L0 và có số đo; `main` chưa đổi.

## 1. Tóm tắt
- **Tính năng ban đầu còn thiếu đã làm:** F24, F25 phần 2 (basis của F13), F20, F22 phần 2, F23 phần 2, F26, F28, F27, F19, F29 phần 1; UI cả pipeline F48. Chỉ còn phần LLM của F29 và Manager LLM của F22 chưa làm.
- **Đánh giá chẩn đoán (F47) chạy được trên dữ liệu thật**, có catalog 117 lỗi đã biết cho Mealie (32 cài sẵn, 60 trong bug pool, 25 lỗi upstream chưa lượt nào tìm ra do grader session dựng và kiểm).
- **Đo cải tiến trên bench v2** (6 area Mealie, so với 3 lượt hiệu chỉnh, trung bình 21,7 bug key): `KẾT_QUẢ_ĐO`.
- **Lượt đánh giá cuối trên repo mới (NetBox 4.2.1), code đóng băng tag `final-freeze`:** `KẾT_QUẢ_NETBOX`.

## 2. Tính năng

| Mã | Việc | Kiểm | Tài liệu |
| --- | --- | --- | --- |
| F24 | Coverage ledger, cost ledger, progress report, `qadept progress`, `qadept coverage` | L0, ledger thật | `docs/features/F24-progress-coverage-cost.md` |
| F25 phần 2, F13 | Baseline snapshot, diff, stale theo basis của unit | L0, source thật v3.0.0 so với v3.31.0 | `docs/features/F25-incremental.md` |
| F20 | Circuit breaker nối Dispatcher | L0, L1 VAmPI | `docs/features/F20-env-health.md` |
| F22 phần 2 | Budget checkpoint 25, 50, 75%, soft cap mức C | L0 | `docs/features/F22-budget-checkpoint.md` |
| F23 phần 2 | Inbox, autonomy level A đến D theo cấu hình | L0 | `docs/features/F23-inbox-autonomy.md` |
| F26 | `qadept.yaml`, `qadept init`, preflight thêm | L0, thử tay | `docs/features/F26-config-init.md` |
| F28 | Diagnostic bundle lọc bí mật | L0, lượt thật | `docs/features/F28-bundle.md` |
| F27 | Phép thử mức lộ bí mật | Docker thật | `docs/features/F27-secret-exposure.md` |
| F19 | Proxy gắn session theo IP, giới hạn theo session | L0, Docker thật | `docs/features/F19-proxy-sessions.md` |
| F29 phần 1 | Gộp area theo đồ thị quan hệ | L0, 5 spec thật | `docs/features/F29-cross-area.md` |
| F47 | Miss analysis, differential replay, catalog | L0, 20 lượt thật, kiểm tay 15 nhãn | `docs/features/F47-miss-analysis.md` |
| F48 | UI cả pipeline | L0, trình duyệt | `docs/features/F48-ui-pipeline.md` |

## 3. Lượt đo
`BẢNG_ĐO`

## 4. Đánh giá chẩn đoán: department bỏ sót lỗi ở đâu
Catalog Mealie: 117 lỗi đã biết sau khi bỏ trùng (32 cài sẵn, 60 trong bug pool, 25 lỗi upstream chưa lượt nào tìm ra, mỗi lỗi có repro FAIL trên v3.0.0, PASS trên v3.31.0). Trên 6 area bench có 65 lỗi. Gán khâu bằng `miss_attrib.py` với differential replay (nhiễu dưới 2% ở 18/20 lượt), kiểm tay 15 nhãn: khâu đúng 15/15, nhãn phụ 13/15 (đã sửa).

**Ba lượt hiệu chỉnh, trung bình mỗi lượt trên 65 lỗi:** bắt được 22,7 theo bug key, cộng 26,3 lỗi đã báo dưới key khác (`found_alias`); lỗi bỏ sót: G0 (tài liệu không có nguồn) 4, G6 (chưa kích hoạt) 4, G7 (kích hoạt mà không thành finding) 3,7, G2 (Analyst không nhắm tới) 2,7, G8 (Verifier, Reviewer loại) 1,7. Không lỗi nào rơi ở G4 (unit không được làm) hay G5 (không gọi tới operation).

**Theo yêu cầu kích hoạt** (gộp 3 lượt, đếm theo lượt × lỗi):

| Lỗi cần | Bắt được | Rơi chủ yếu ở |
| --- | --- | --- |
| tài khoản thứ hai | 85% | G6, G7, G8 |
| phạm vi khác (household, tenant) | 92% | G7, G8 |
| trạng thái trước | 72% | G6, G8 |
| quan hệ giữa object | 54% | G2 |
| giá trị cụ thể (biên, định dạng) | 49% | G0, G2 |
| chuỗi nhiều bước | 0% | G0, G6 |

**Đọc kết quả:**
- Department mạnh ở phân quyền và phạm vi dữ liệu (K3, K4). Đây là phần tool quét bỏ sót, đúng hướng đã chốt 30/11.
- Yếu ở kiểm dữ liệu (giá trị cụ thể) vì cấu hình bench chỉ K3 đến K6 (K1, K2 để Scanner, mà Scanner tắt trong các lượt hiệu chỉnh): đo bằng F42 L2 có Scanner.
- Yếu ở quan hệ giữa object và chuỗi nhiều bước: đã build bước Analyst xuyên area (F29 phần 2), chưa đo L2.
- Phần lớn dao động giữa các lượt cùng cấu hình là lệch nhãn aspect của bug key (`found_alias`), không phải lỗi bị bỏ sót: tính cả lỗi báo dưới key khác, ba lượt hiệu chỉnh ổn định 32 đến 33 trên 35 lỗi của pool cũ. Đề xuất cho F41: gộp key theo chữ ký replay.
- G7 ở lượt F43 cao hơn (8) vì 4 lỗi K3 được kích hoạt nhưng Tester kết luận `inconclusive` do tài liệu không nêu luật quyền theo vai trò; đúng hành vi (chuyển lên human queue), không phải lỗi của Tester. Muốn bắt nhóm này cần người trả lời hoặc case có tài liệu nghiệp vụ.

## 5. Lượt đánh giá cuối: NetBox
**Thiết lập:** NetBox 4.2.1, image chính thức có sẵn trên máy, chưa dùng trong dự án này. Case mới `eval/cases/netbox-eval` (dựng 02:25 đến 02:38): Postgres, Redis, fixture hai tenant (North, South) với quyền theo object, bốn tài khoản (admin, alice biên tập North, bob biên tập South, viewer chỉ đọc), reset bằng DB template. Spec 1.124 operation, 12 tag, `area_sizing` tách thành 121 area; chọn 6 area quanh quyền theo tenant (site, rack, device, prefix, VLAN, tenant). Code đóng băng ở tag `final-freeze`; cấu hình mặc định lúc đóng băng (F40, F43, F46, Scanner tắt; rà traffic bật).

**Kết quả** (`eval/results/final-netbox/`): 3,39 USD, 57 phút, 53 session. 260 unit (239 passed, 11 defect, 10 inconclusive), 7 câu hỏi lên người. 12 finding; grader session đối chiếu với docs và source của NetBox:

| Trạng thái trong department | Số | Grader xếp loại |
| --- | --- | --- |
| accepted (báo cho người) | 3 | 3 đúng: 2 lỗi thật (500 thay vì 400), 1 lệch tài liệu rõ |
| returned (Verifier) | 4 | 3 lỗi thật hoặc lệch rõ, 1 thiết kế |
| rejected (Reviewer) | 4 | 4 thiết kế có chủ ý (Reviewer loại đúng) |
| review_returned | 1 | không rõ, nhiều khả năng thiết kế |

- **Độ chính xác của finding báo cho người: 3/3.** Reviewer loại đúng cả 4 finding sai (ràng buộc quyền của NetBox áp lên chính object, không lên object liên kết).
- **Mất 3 lỗi thật ở Verifier vì case, không vì pipeline:** sau mỗi lần reset, request đầu tới NetBox lỗi `OperationalError: the connection is closed` (NetBox giữ kết nối DB cũ khi DB được tạo lại), nên lần chạy lại thứ nhất `BLOCKED`, lần thứ hai `FAIL` đúng. Reset của case cần khởi động lại app hoặc đặt `DB_CONN_MAX_AGE=0`. Theo yêu cầu, không sửa và chạy lại sau lượt cuối. Nếu tính cả 3 lỗi này, department tìm được 6 lỗi thật hoặc lệch tài liệu trên 6 area của một phần mềm trưởng thành, 3,39 USD.
- **Đọc thêm:** lỗi tìm được thuộc K2, K6, K7 (ràng buộc dữ liệu, 500 ở ràng buộc DB, luật tên duy nhất trong group); 10 unit `inconclusive` và 7 câu hỏi lên người chủ yếu là luật quyền mà docs không nêu, giống Mealie.

## 6. Quyết định Claude chọn, chờ anh duyệt
- Dùng tiêu chí đề xuất ở `docs/arch/10-observability-eval.md` mục 5 cho M1 đến M6.
- F46 giữ tắt sau L2 không đạt (17/17 câu lên người vì tài liệu không nêu luật quyền).
- Rút làn đo từ 6 lượt lặp xuống 2 (F40 lượt 2, F43 lượt 2) để có giờ cho lượt đánh giá cuối; đối chứng là 3 lượt hiệu chỉnh (gồm cả dao động của Analyst nên chặt hơn đối chứng cùng stage).
- Repo mới cho lượt cuối là NetBox 4.2.1 (image có sẵn, không tải gì); chọn 6 area quanh quyền theo tenant; code đóng băng ở tag `final-freeze` trước khi chạy. Sau tag có UI (F48, không đụng pipeline), F29 phần 2 và Manager của F22 (code pipeline, mặc định tắt); lượt NetBox và các lượt Mealie từ 02:21 đều chạy trên checkout ở `final-freeze`, không gồm hai phần này.
- Lượt M5 Superset chạy với tag `m5-freeze` (develop lúc 00:45).

## 7. Việc còn lại
`CÒN_LẠI`

## 8. Chi phí
`CHI_PHÍ`
