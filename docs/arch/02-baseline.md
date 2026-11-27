# 02. Bằng chứng và mô hình chi phí

Bước 2 của kế hoạch kiến trúc. Tài liệu chỉ phân tích số liệu đã có, không chạy lượt mới. Số tiền là USD do relay báo trong `agent-events-*.jsonl`.

## 1. Nguồn
- **Pipeline Mode 2:** `eval/results/t1..t3` (27/11/2026, Mealie bản lỗi, điều kiện C, `claude-opus-5-5`).
- **Agent v4 kiểu playbook:** `API Test Orchestrator/experiments/benchmark-s2/runs/v4-eval-25-11/README.md` (25/11/2026, cùng case, chấm mù tầng 3), và `research/reports/Lỗi đã lộ nhưng không được tính ở eval-v1.md`.
- **Prototype Phase 3:** `Phase 3/prototypes/api-testing-mvp/docs/RESULTS.md` (hệ thống đích IAM trên mock tự viết).

## 2. Ba lượt Mode 2

| | t1 | t2 | t3 |
| --- | --- | --- | --- |
| Ngân sách | 20 phút | 20 phút | 35 phút |
| Thời gian thật | 10,7 phút | 7,5 phút | 12,8 phút |
| Quét sẵn | khoảng 6,3 phút | khoảng 6 phút | khoảng 6,5 phút (kèm reset) |
| Agent làm việc thật | khoảng 4 phút (4 session) | dưới 1 phút | 5,2 phút (2 session agent, 1 review) |
| Chi phí | 0,64 | 0,17 | 1,03 |
| Finding được chấp nhận | 0 (1 bị trả về) | 0 | 4 |
| Request qua proxy | 1.141 | 1.042 | 1.254 |
| 500 / 502 | 21 / 94 | 19 / 87 | 58 / 88 |

Đọc số:
- **Quét sẵn ăn khoảng một nửa thời gian** ở cả ba lượt. Nó chạy tuần tự trước agent, và agent không làm gì trong lúc đó.
- **Agent làm việc thật rất ngắn.** Ở t3, ba session cộng lại khoảng 5 phút trên 12,8 phút. Chi phí agent khoảng 0,20 USD mỗi phút làm việc.
- **Service không ổn định ở cả ba lượt:**
  - `kit lifecycle` trả `rc=1` (ReadTimeout).
  - `authz-matrix` ở t3 có mọi dòng `status null`, nên agent loại bỏ toàn bộ.
  - Khoảng 90 phản hồi 502 mỗi lượt, rải từ đầu đến cuối lượt, có cái chờ tới 300 giây.
  - t1 và t2 có test của agent bị timeout.
  - Nguyên nhân chưa rõ, sẽ tìm ở bước 8.
- **Phủ hẹp (t3):**
  - Quét Schemathesis chạm 130 trên 166 operation của spec đã lọc. `surface-map.json` đếm 247 operation.
  - Test của agent chỉ chạm khoảng 6 endpoint: tags, categories, `recipes/{slug}`, comments.
  - Agent tự ghi trong `todo.md` rằng nó chưa xử lý hết các nhóm 5xx (GET `/api/recipes`, POST `/api/households/invitations`).
  - `repo-map.md` ghi các điểm kiểm quyền (`can_invite`, `can_manage_household`) nhưng không có test nào cho chúng.
- **Chất lượng tốt:** 4/4 finding được review độc lập chấp nhận. Giai đoạn 2 bắt và cho sửa 1 test không tự chứa. Đây là phần pipeline đã làm đúng.

## 3. Mốc trước (v4 và eval-v1, cùng case)
- **Độ chính xác cao, độ phủ thấp** là xu hướng lặp lại.
  - v4 Discovery có độ chính xác 1,00 trên 17 unit, nhưng chỉ ra 11 lỗi gốc thật, so với 22 của EvoMaster lượt mạnh nhất.
  - v4 Triage có độ chính xác 0,95 nhưng mất 2 lỗi gốc mà báo cáo thô của Schemathesis có.
- **Lỗi lộ mà không được tính.**
  - Trên 16 ticket: v4 mất 5 trong 8 lỗi đã lộ, mốc không kit mất 7 trong 11.
  - Lý do: không có test bao, hoặc test chạm tới nhưng agent kết luận là đạt.
  - Nghĩa là traffic đã chứa tín hiệu, nhưng không có ai đối chiếu nó một cách có hệ thống.
- **Thời gian:** lượt v4 Discovery dài 1.196 giây. Session chính dùng 1.125 trên 1.260 giây. Chi phí không được ghi trong README.

## 4. Prototype Phase 3 (định hướng, mock tự viết)
- **Phủ tường minh là đòn bẩy lớn nhất.** Checklist câu luật đưa tỷ lệ bắt bug từ 67% lên 92 đến 97%, với chi phí agent khoảng 2,9 USD cho 9 API và 80 test.
- **Trên wiki hệ thống đích thật (bản 3):**
  - Gom 470 API thành 48 nhóm: 1,23 USD.
  - Bản hiểu một nhóm 3 đến 6 API: khoảng 3 USD.
  - Viết test, chạy và phân loại: 4 đến 5 USD mỗi nhóm.
  - Toàn đợt khoảng 18 USD cho 2 nhóm.
- Docs mơ hồ làm tỷ lệ bắt bug tụt khoảng 10 đến 15 điểm. Dao động giữa các lần chạy khoảng 3 điểm.

## 5. Mô hình chi phí ước lượng cho hệ thống đích (470 operation)

| Mức sâu | Căn cứ | Chi phí mỗi operation | 470 operation | Thời gian tuần tự |
| --- | --- | --- | --- | --- |
| Nông (dẫn bởi 5xx của quét) | t3: khoảng 0,85 USD agent cho khoảng 6 endpoint | khoảng 0,15 USD | khoảng 70 USD | khoảng 7 giờ agent |
| Có checklist | Phase 3 gen-1: 2,9 USD cho 9 API | khoảng 0,3 USD | khoảng 150 USD | chưa đo |
| Sâu (đọc luật từ docs, viết test, phân loại) | Phase 3 bản 3: 7 đến 8 USD cho nhóm 3 đến 6 API | 1,3 đến 2,7 USD | 600 đến 1.300 USD | chưa đo |

Giới hạn của ước lượng:
- Mỗi dòng dựa trên một hoặc hai lượt. t3 chỉ chạm khoảng 6 endpoint, nên đơn giá ở dòng "nông" có sai số lớn.
- Phase 3 chạy trên mock tự viết, không có source.
- Chưa tính chi phí review, chạy lại và báo cáo ở quy mô lớn.
- Chưa tính chi phí điều phối (vai trò quản lý, phân công).

Kết luận cho thiết kế:
- Phủ hết hệ thống đích ở mức sâu cần khoảng vài trăm đến hơn một nghìn USD và nhiều giờ agent. Không thể làm trong một lượt tuần tự, nên cần chạy song song, có ledger bền và tiếp tục qua session (F3).
- Kiểm thử tăng dần (F4) là bắt buộc về kinh tế. Chạy lại toàn bộ sau mỗi bản cập nhật sẽ lặp lại toàn bộ chi phí trên.
- Mức sâu nên đi theo rủi ro của từng operation (P, `risk.yaml`), không đồng đều.

## 6. Khâu tụt cần kiến trúc xử lý

| Khâu tụt | Bằng chứng | Bước xử lý |
| --- | --- | --- |
| Quét chạy tuần tự, chặn agent | Khoảng 50% thời gian ở t1 đến t3 | 6 (quy trình), 8 (môi trường) |
| Một agent tự chọn vài mục rồi dừng | t3 chạm khoảng 6 endpoint trên 247 operation; tự bỏ B6 | 3 (vai trò), 5 (work unit), 6 |
| Service treo, quét không kết luận được | `authz-matrix` toàn null, 502 suốt lượt | 8 |
| Tín hiệu trong traffic không được đối chiếu | 5 trên 8 lỗi lộ mà không tính (v4) | 5, 9 (rà traffic tất định) |
| Kiến thức chỉ ghi lại, không thành việc | `repo-map.md` có điểm kiểm quyền nhưng không có test | 3 (analyst giao việc cho tester), 5 |
| Không tiếp tục được sang session sau | "skip: out of time" ở t2, t3 | 5 (ledger bền), 6 |

## 7. Ứng viên cho case thứ hai (câu hỏi 5 ở `01-requirements.md`)
Repo cũ đã dựng sẵn nhiều case có lỗi cài: `awx-multi` (đã dùng làm tập tune), `netbox-multi-eval`, `superset-multi-eval`, `dolibarr` (ở `experiments/benchmark-s2/bench/build`). Nếu anh muốn có case thứ hai, em đề xuất chọn một case chưa dùng để tune, để kiểm tính di động. Trạng thái dựng và độ khớp của từng case cần kiểm trước khi chọn.
