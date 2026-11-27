# 00. Kiểm kê thiết kế đã có

Bước 0 của kế hoạch kiến trúc department API testing ảo. Tài liệu ghi những gì đã được thiết kế hoặc thử ở ba nơi, và đề xuất giữ, sửa hay bỏ từng thành phần. Đây là đề xuất, chưa phải quyết định.

## Nguồn đã đọc
- **R (repo cũ, `API Test Orchestrator/docs`):** `04-workflow-and-orchestration.md`, `05-data-model-and-traceability.md`, `07-architecture-and-technical-design.md` (`06-platform-integration-contract.md` đọc mục lục).
- **P (prototype Phase 3, `Phase 3/prototypes/api-testing-mvp`):** `docs/GOAL.md`, `MVP_FLOW.md`, `RESULTS.md`, `pipeline/orchestrator.py`, `targets/example-iam/risk.yaml`.
- **M (repo này):** `src/agent_kit` (router, `worker.md`, playbook `explore.md`, principles), `src/pipeline`, `notes/DECISIONS.md`, `notes/REVIEW.md`.

## Nhận xét chung
- R là thiết kế đầy đủ nhất nhưng xoay quanh requirement và platform. Mỗi task bắt buộc gắn requirement, có nhiều cổng duyệt, và tích hợp qua inbox/outbox. Mode 2 không có requirement đưa sẵn, và anh muốn department không cứng nhắc. Vì vậy em đề xuất giữ phần mô hình dữ liệu và các bất biến của R, nhưng nới các cổng.
- P là bằng chứng thực nghiệm duy nhất trên tài liệu hệ thống đích thật (470 API, 34 tài liệu). Nó cho thấy phủ tường minh từng unit (checklist câu luật) là đòn bẩy lớn nhất. P dùng mock tự viết, nên con số chỉ để định hướng.
- M có lõi chạy được trên Mealie (kit, cổng `kit done`, giai đoạn 2, review), nhưng gom mọi việc vào một agent.

## Thành phần

| # | Thành phần | Nguồn | Đề xuất | Lý do |
| --- | --- | --- | --- | --- |
| 1 | Tách Task, Activity và Run; run giữ snapshot cố định, chạy lại tạo run mới | R 04 §1, 05 §2.4 | Giữ | Là nền của ledger công việc bền và của việc chạy lại. Sửa: task không bắt buộc gắn requirement, mà gắn work unit liệt kê tất định (bước 5) |
| 2 | Revision và bất biến: không sửa verdict cũ, nguồn mới tạo revision mới | R 05 §5 | Giữ | Cần cho kiểm thử tăng dần và truy vết qua nhiều session |
| 3 | ChangeSet, chọn regression có `selection_basis`, `impact=UNKNOWN` thì không đoán | R 04 §5, 05 §2.1 | Giữ | Đúng nhu cầu chỉ chạy lại phần bị ảnh hưởng (bước 7) |
| 4 | Trạng thái retest theo case rồi tổng hợp theo finding | R 05 §6 | Giữ | Đóng finding khi có bản sửa; luật tổng hợp đã nghĩ kỹ |
| 5 | Trạng thái xác nhận finding (UNCONFIRMED, CONFIRMED_API/TEST/ENV/SOURCE, DISMISSED) | R 05 §6 | Sửa | Gộp với `accept/reject/return` của `review.json` (M) và bốn nhóm phân loại của P |
| 6 | AutomationPolicy có revision, mức tự động pin vào run, ngân sách, nút dừng | R 04 §5a, 05 §2.2 | Sửa | Làm nền cho chính sách tự chủ (bước 4). Bỏ mặc định duyệt từng task (`require_task_approval`); chỉ chặn chờ người ở việc nguy hiểm |
| 7 | Lease, fencing token, các điểm crash, `data_effect=UNKNOWN` | R 04 §6, 07 §4 | Giữ ý, làm nhẹ | Cần khi nhiều tester song song. R tự ghi rõ giới hạn: lease không thu hồi request đã gửi |
| 8 | Vòng chẩn đoán sau FAIL có giới hạn số vòng, thời gian, ngân sách | R 04 §8 | Giữ | Khớp với `continue.md` và lượt trả về của review (M) |
| 9 | Phân chia code cố định, người và AI; "phát hiện là tất định, diễn giải là agent" | R 04 §9.1, 07 §3 | Giữ | Đã là nguyên tắc của M. Dùng để quyết vai trò nào là code, vai trò nào là LLM (bước 3) |
| 10 | Integration boundary, inbox/outbox, hợp đồng platform | R 06, 07 §2 | Để sau | Chưa có platform; bên nhận chạy độc lập. Chỉ giữ ý receipt chống trùng cho kênh yêu cầu của người |
| 11 | Nhóm nghiệp vụ 10 đến 15 API, gom theo tag; test được gọi API nhóm khác để dựng dữ liệu | P MVP_FLOW | Giữ làm ứng viên | Một cách chia việc theo module (bước 6). Đã chạy thật: 470 API ra 48 nhóm, chi phí gom $1.23 |
| 12 | Checklist theo từng câu luật | P RESULTS | Giữ | Bắt bug tăng từ 67% lên 92 đến 97%. Đây là bằng chứng cho mô hình work unit tường minh (bước 5) |
| 13 | Mức rủi ro API 1/2/3 quyết độ sâu test | P `risk.yaml` | Sửa | Dùng để xếp ưu tiên và độ sâu. Sửa: hệ thống đề xuất mức, người chỉnh khi muốn, không bắt duyệt |
| 14 | Hai chế độ "có người duyệt" và "tự động"; bug xếp theo độ tin; chuyển từ tự động sang duyệt không tốn thêm agent | P MVP_FLOW | Giữ | Gần với hình dung "người can thiệp khi muốn" (bước 4) |
| 15 | Mã câu luật ổn định; diff tài liệu chỉ viết lại test bị ảnh hưởng | P MVP_FLOW, RESULTS | Giữ, có rủi ro | Đã chạy thật: tài liệu đổi một câu thì một test viết lại. Giữ mã ổn định khi tài liệu đổi lớn thì chưa thử |
| 16 | Phân loại `api_bug`, `test_bug`, `environment`, `docs_unclear` | P orchestrator | Giữ | 13/13 đúng trên bộ đo. Dùng cho reviewer |
| 17 | Giới hạn số câu hỏi; làn duyệt nhanh | P RESULTS | Giữ | Câu hỏi giảm từ 16 xuống 5 khi giới hạn. Cần cho giới hạn công người duyệt (bước 4, 9) |
| 18 | Vòng sửa test chỉ sửa lỗi kỹ thuật, không đổi expectation | R 04 §6, P | Giữ | Research và P: LLM sửa test trên service lỗi sẽ làm test khớp theo lỗi |
| 19 | `worker.md`: child session, ledger chỉ ghi nối, không hỏi, báo cáo 20 dòng | M | Giữ, mở rộng | Hạt giống cho vai trò tester. Hiện không có cơ chế sinh child session (`kit spawn` đã bỏ) |
| 20 | Playbook B1 đến B8 cho một agent | M | Sửa | t3 cho thấy một agent ôm hết thì chỉ phủ một góc. Tách theo vai trò, ví dụ phân tích làm B1 đến B3, tester làm B4 đến B7 |
| 21 | Cổng `kit done`, giai đoạn 2 (chạy lại, delta debugging), review độc lập | M | Giữ | Đã chạy đúng trên Mealie (t3) |
| 22 | Principles (`code-is-not-the-oracle`, `cite-the-source`...) | M | Giữ | Không dính Mealie; dùng chung cho mọi vai trò |
| 23 | Mutation, docs discovery, ticket/BRD | M DECISIONS | Giữ nguyên quyết định bỏ | Không liên quan tới yêu cầu mới |

## Bài học cần mang theo
- Độ rõ của tài liệu ảnh hưởng chất lượng nhiều hơn mọi chỉnh prompt (P: docs mơ hồ làm bắt bug tụt từ 92 đến 97% xuống 82%). Department cần đo và báo phần làm theo giả định.
- Trích dẫn có thật chưa đủ: agent có thể suy thêm ý nguồn không nói (P, `TC-IAMROL-06-13`). Reviewer phải xét ý nghĩa, không chỉ kiểm câu trích có tồn tại.
- Dao động giữa các lần chạy khoảng 3 điểm (P), nên không kết luận từ một lần đo.
- Phủ nhiều thì số test người phải đọc cũng tăng (P: từ 29 lên 80 test). Công người duyệt là ràng buộc thiết kế, không phải chi tiết.
- Công cụ lỗi mà pipeline vẫn đi tiếp là lỗi nghiêm trọng (R 07 §7). Không có kết quả hợp lệ thì phải ra ERROR, không được coi là PASS.

## Câu hỏi để các bước sau trả lời
- Work unit là "câu luật" (P), "operation và loại kiểm tra" (M), hay kết hợp cả hai (bước 5)?
- Nới cổng của R đến mức nào mà vẫn giữ được bất biến 1 đến 4 (bước 4)?
- Sinh child session bằng gì khi bên nhận có thể không dùng Claude Code (bước 3, phụ thuộc câu trả lời ở bước 1)?
