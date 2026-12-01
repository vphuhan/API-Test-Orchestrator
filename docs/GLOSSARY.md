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
| Write scope | Phạm vi ghi proxy cho phép: `own` (chỉ object trong object registry) hoặc `any` (F31) |
| Target | Môi trường thật department gọi vào qua proxy, cấu hình ở `target` (F31) |
| Circuit breaker | Ngừng giao việc cần service khi service lỗi liên tục |
| Reset mode, no-reset mode | Môi trường có hoặc không đưa về trạng thái ban đầu được |
| Analyze mode | Campaign chỉ chạy Analyst, không gọi service: ra area map, expectation, rule unit (F30) |
| Full mode | Campaign chạy trọn luồng: Analyst, Tester, Verifier, Reviewer (mặc định) |
| Preflight | Lệnh kiểm môi trường trước khi chạy, 0 token; báo mức chạy được (F30) |

## Người và chất lượng
| Term | Nghĩa |
| --- | --- |
| Autonomy level | Mức A (Auto), B (Notify), C (Propose: làm theo mặc định, chờ duyệt không chặn), D (Gate: chặn chờ người) |
| Inbox | Nơi người gửi yêu cầu |
| Human queue | Các mục mức C và D chờ người |
| Decision | Một mục trong human queue: câu hỏi, mặc định đang áp, trạng thái (`open`, `resolved`), câu trả lời của người, các unit bị ảnh hưởng (F23) |
| Clarification | Câu hỏi một role ghi vào ledger cho role khác (bản đầu: Tester hỏi Analyst về expectation mơ hồ), mã `CL001`; câu trả lời phải có nguồn trích được, câu không trả lời được thành decision cho người (F46) |
| Quality funnel | Task gate, Verifier, gộp thô, Reviewer, người |
| Task gate | `kit done` theo task |
| Minimal chain | Chuỗi request ngắn nhất vẫn tái hiện lỗi |
| Failure signature | Status (và bước) của lần FAIL; Verifier so với status finding đã nêu để biết test FAIL đúng lý do (F14) |
| Near (quote check) | Câu trích không có nguyên văn nhưng có đoạn gần giống trong nguồn (tỷ lệ từ 0,85); không trả về, trần độ tin `medium` (F14) |
| Standard invariant | Kỳ vọng chung cho mọi HTTP API, lấy từ nguồn chuẩn (RFC, OWASP, RESTler) có câu trích nguyên văn, mã S01 trở đi; nguồn của project luôn thắng (F43) |
| Confidence cap | Độ tin cao nhất mà bằng chứng cho phép; độ tin cuối là mức thấp hơn giữa Reviewer và trần (F15) |
| Rule unit | Work unit do Analyst sinh từ một expectation hoặc giả thuyết, gắn mã expectation (F13) |
| Follow-up analysis | Analyst vòng hai trên một area sau khi Tester xong area đó: đọc finding và kết luận unit để đặt giả thuyết mới (F40) |
| Cross-area pass | Lượt Analyst cấp campaign (role `analyst_cross`), chạy khi mọi area đã có area map: đọc area map và cạnh nối giữa area, sinh unit cho hành vi trải qua nhiều area (F29) |
| Progress report | Báo cáo định kỳ: độ phủ, finding mới từ lần báo trước, chi phí, sự cố môi trường, câu hỏi mới; dựng ở budget checkpoint hoặc `qadept progress` (F24) |
| Coverage ledger, cost ledger | Bảng độ phủ (area × aspect theo trạng thái unit, operation có 2xx, có kết luận) và bảng chi phí (theo role, area, mỗi unit, mỗi finding) (F24) |
| Run | Một lần gọi `qadept run` trong một campaign, có thể kèm yêu cầu riêng của người dùng; campaign gồm một hoặc nhiều run (F45) |
| Run brief | Test brief cho một run: intake diễn giải yêu cầu của người dùng dựa trên campaign summary (F45) |
| Campaign summary | Bản tóm tắt code sinh từ ledger của một campaign (mọi run): ma trận aspect × trạng thái unit theo area, finding, hypothesis đã thử và kết quả, unit dở, operation chưa đụng (F45) |
| Soft cap, hard cap | Trần budget mềm và cứng |
| Budget checkpoint | Mốc 25%, 50%, 75% budget |
| Progress report, campaign report, diagnostic bundle | Báo cáo định kỳ, báo cáo cuối campaign, gói gửi về để gỡ lỗi |
| Analysis report | Báo cáo của analyze mode: area map, rule unit, expectation theo area (F30) |

## Đo
| Term | Nghĩa |
| --- | --- |
| Bench | Bộ case, area và cách chấm cố định dùng để so cấu hình (F41) |
| Bug key | Khóa nhận diện một lỗi thật: (operation của bước hỏng, aspect); gộp các finding cùng gốc giữa các lượt (F41) |
| Bug pool | Tập bug key đã chứng minh là lỗi thật (FAIL trên bản gốc, PASS trên bản vá upstream), lớn dần qua các lượt (F41) |
| Core bug, tail bug | Bug key được ít nhất 75% lượt tham chiếu tìm ra, và phần còn lại (F41) |
| Component run | Lượt đo chỉ chạy lại một phần (Analyst, Tester, hoặc follow-up) trên bản chép ledger của lượt tham chiếu (F41) |
| Detection funnel | Chuỗi khâu một lỗi phải qua để được báo đúng: nguồn, phạm vi, nhắm tới, luật, thực thi, chạm, kích hoạt, nhận ra, giữ được (G0 đến G8, F47) |
| Miss analysis | Phân tích lỗi đã biết mà một lượt bỏ sót: gán mỗi lỗi khâu đầu tiên làm rơi nó, gom theo loại lỗi, aspect, mức tài liệu (F47) |
| Miss cause | Khâu đầu tiên của detection funnel mà một lỗi không qua trong một lượt (F47) |
| Bug card | Mô tả một lỗi đã biết: vị trí, aspect, defect class, hành vi đúng, nguồn tài liệu, yêu cầu kích hoạt, test tái hiện (F47) |
| Bug catalog | Tập bug card của một case: lỗi cài sẵn, lỗi trong bug pool, lỗi upstream đã kiểm; lưu ở `eval/private` (F47) |
| Defect class | Loại lỗi mịn hơn aspect, theo danh mục chung (OWASP API 2023, RESTler), ví dụ `object_ownership` (F47) |
| Differential replay | Chạy lại test của một lượt trên bản lỗi và bản vá, so từng bước để biết test nào kích hoạt lỗi (F47) |
| Grader session | Session chấm, đọc được `eval/private`; tách khỏi session phát triển agent để chống overfit (F47) |
| Reported finding | Finding ở trạng thái `accepted` hoặc `verified`, tức finding báo cho người; report gọi là "finding accepted" (`docs/METRICS.md`) |
| Planted bug | Lỗi cài sẵn vào case, có đáp án và oracle trên traffic; khác lỗi upstream là lỗi có thật, được sửa ở bản sau (`docs/METRICS.md`) |
| `fixed_upstream` | Test của finding FAIL trên bản gốc, PASS trên bản upstream: bằng chứng lỗi thật; các nhãn khác là `still_fails`, `drift`, `no_repro`, `unstable` (`docs/METRICS.md`) |
| Test kích hoạt | Test có bước gọi operation của một bug card và cho kết quả khác nhau giữa bản lỗi và bản vá; không nhất thiết FAIL (khâu G6, `docs/METRICS.md`) |
| Recall | Số bug card bắt được (đạt G8) trên tổng bug card trong phạm vi lượt (`docs/METRICS.md`) |
| Precision | Số lỗi thật trên số reported finding, do grader session xếp loại (`docs/METRICS.md`) |
| `found_alias` | Lỗi đã báo dưới bug key khác; đo mức bug key tách một gốc lỗi thành nhiều key (F47) |

## Điểm vào (bản nháp, `docs/arch/12-entry-points.md`)
| Term | Nghĩa |
| --- | --- |
| Entry point | Cách một campaign được bắt đầu: dev gọi tay qua intake, hoặc CI gọi theo MR |
| Intake | Session LLM trao đổi với dev để làm rõ ý đồ kiểm thử, ra test brief |
| Test brief | Bản ngắn nêu phạm vi, ý đồ, luật cần kiểm, tài khoản và phần không kiểm của một campaign; dev xác nhận thay cho bước duyệt plan |
| Target branch | Branch dev giao để kiểm (thường là `develop`); area map và baseline gắn với branch này |
| Known finding | Finding đã báo trên target branch hoặc ở MR trước; không báo lại |
