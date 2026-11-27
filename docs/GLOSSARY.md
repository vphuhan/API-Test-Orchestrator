# Thuật ngữ

Code dùng term tiếng Anh. Docs viết nội dung bằng tiếng Việt nhưng dùng đúng các term này, để docs và code khớp nhau. Term mới phải thêm vào đây trước khi dùng.

## Tổ chức
| Term | Nghĩa |
| --- | --- |
| Department | Một phòng API testing ảo, phụ trách một repo (một service) |
| Campaign | Một lần department làm việc cho một mục tiêu; kéo dài qua nhiều session, có thể nhiều ngày |
| Session | Một lần chạy LLM cho một role, trong sandbox |
| Task | Việc giao cho một role, gồm một hoặc vài work unit, có budget và lease |
| Escalation | Đẩy một quyết định lên role cao hơn hoặc lên người |

## Role
| Term | Làm bằng | Việc |
| --- | --- | --- |
| Manager | LLM | Nhận yêu cầu, lập kế hoạch campaign, chia budget, xử lý escalation, tóm tắt cho người |
| Analyst | LLM | Đọc spec, repo, docs; lập area map, expectation, task |
| Tester | LLM | Làm task: viết và chạy test, kết luận từng work unit |
| Reviewer | LLM | Review finding theo lô, context sạch |
| Dispatcher | Code | Queue, giao task, lease, budget, gọi Manager khi cần |
| Scanner | Code | Schemathesis, `authz-matrix`, `lifecycle`, rà traffic |
| Verifier | Code | Chạy lại test của finding, kiểm tự chứa, kiểm câu trích, delta debugging |
| EnvOps | Code | Sức khỏe service, data zone, reset, dọn dẹp, circuit breaker |
| Reporter | Code | Progress report, campaign report, diagnostic bundle |

## Công việc và dữ liệu
| Term | Nghĩa |
| --- | --- |
| Ledger | Sổ chung bền của department (SQLite, event chỉ ghi nối) |
| Event | Một thay đổi trong ledger |
| Area | Nhóm 5 đến 15 operation liền nhau về nghiệp vụ và code |
| Area map | Tài liệu Analyst viết cho một area |
| Work unit | Một câu hỏi kiểm thử: (subject, aspect), có thể gắn expectation |
| Subject | Thứ được kiểm: operation, resource, hoặc luồng |
| Aspect | Mặt được kiểm, mã K1 đến K8 (`docs/arch/05-work-and-state.md`) |
| Skeleton unit | Work unit do code sinh từ spec |
| Triage unit | Work unit sinh từ một nhóm lỗi của Scanner hoặc từ rà traffic |
| Expectation | Hành vi đúng, có nguồn trích (docs, RFC, test của repo, hành vi anh em) |
| Basis | Những gì một kết luận dựa vào (hash spec, file code, câu trích); đổi thì kết luận stale |
| Finding | Một lỗi được báo; draft finding là bản tester ghi, chưa qua Verifier và Reviewer |
| Knowledge | Điều đã biết về service, có nguồn, phạm vi và basis |
| Regression suite | Các test đã kiểm chứng, chạy lại được không tốn token |
| Baseline snapshot | Ảnh chụp spec, repo, docs, phiên bản service của một campaign |

## Trạng thái của work unit
`new` → `ready` hoặc `waiting` → `in_progress` → `passed` · `defect` · `inconclusive` · `blocked`; ngoài ra `dropped` và `stale`.

## Môi trường
| Term | Nghĩa |
| --- | --- |
| Data zone | Vùng dữ liệu riêng của một tester (tiền tố, tài khoản, tổ chức thử) |
| Object registry | Danh sách object department đã tạo, do proxy ghi |
| System operation | Thao tác ảnh hưởng toàn hệ thống (sao lưu, khôi phục, nhập...) |
| Zone write | Thao tác ghi chỉ trên object trong data zone |
| Circuit breaker | Ngừng giao việc cần service khi service lỗi liên tục |
| Reset mode, no-reset mode | Môi trường có hoặc không đưa về trạng thái ban đầu được |

## Người và chất lượng
| Term | Nghĩa |
| --- | --- |
| Autonomy level | Mức A (Auto), B (Notify), C (Propose: làm theo mặc định, chờ duyệt không chặn), D (Gate: chặn chờ người) |
| Inbox | Nơi người gửi yêu cầu |
| Human queue | Các mục mức C và D chờ người |
| Quality funnel | Task gate, Verifier, gộp thô, Reviewer, người |
| Task gate | `kit done` theo task |
| Minimal chain | Chuỗi request ngắn nhất vẫn tái hiện lỗi |
| Soft cap, hard cap | Trần budget mềm và cứng |
| Budget checkpoint | Mốc 25%, 50%, 75% budget |
| Progress report, campaign report, diagnostic bundle | Báo cáo định kỳ, báo cáo cuối campaign, gói gửi về để gỡ lỗi |
