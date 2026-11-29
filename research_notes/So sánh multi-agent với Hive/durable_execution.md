# Durable execution cho agent workflow: Temporal, Restate, DBOS, Inngest, LangGraph, ledger append-only

Ghi chú nghiên cứu (ngày soạn 2026-11-28). Nguồn có ghi ngày khi biết. Nhiều trang tài liệu trả về qua công cụ tóm tắt, nên các số liệu cụ thể nên được kiểm lại trên docs trước khi đưa vào thiết kế. Các mục "Inferences" là suy luận của người soạn, không phải kết luận của nguồn.

## 1. Khi nào dùng workflow engine (Temporal, v.v.) so với SQLite ledger tự làm cộng lease?

### Takeaway
Engine cho sẵn replay, timer, retry, heartbeat, versioning và nhận dạng lỗi worker, nhưng đổi lại là ràng buộc determinism, giới hạn history và một lớp hạ tầng. Một ledger SQLite cộng lease đủ cho một Dispatcher đơn nút có đơn vị việc thô (một LLM session dài mỗi work unit), miễn là chấp nhận tự làm lease, fencing, retry và idempotency.

### Cited Findings
- Durable execution là mô hình lập trình trong đó runtime ghi lại kết quả từng bước chạm thế giới ngoài (LLM call, API); sau crash chương trình chạy lại từ đầu, bước đã ghi trả kết quả từ log, trạng thái được dựng lại từ log. Chi phí replay tăng theo độ dài log; snapshot hoặc `continue_as_new` giúp giảm — [Martin Fowler / Kiran Prakash, 10/11/2026](https://martinfowler.com/articles/durable-execution-agents.html)
- Engine loại bỏ glue code cho ghi, retry, timer, resume, nhưng "runtime không thể tự làm cho retry an toàn"; các điểm khó còn lại: kết quả agent không thấy, thế giới đổi trong lúc chờ, đổi code khi task đang chạy, history phình, input không tin cậy — [Martin Fowler](https://martinfowler.com/articles/durable-execution-agents.html)
- Temporal: toàn bộ code gọi API, LLM, DB phải nằm trong Activity; Workflow code phải deterministic. Khi replay, mỗi Command sinh ra được so với event trong Event History; lệch thì lỗi non-deterministic — [Temporal docs, workflow-definition](https://docs.temporal.io/workflow-definition)
- Temporal Event History: cảnh báo ở 10,240 event, workflow bị terminate khi vượt 51,200 event (hoặc 2,000 Update, 10,000 Signal); khuyến nghị Continue-As-New — [Temporal docs, workflow-execution/event](https://docs.temporal.io/workflow-execution/event)
- Tích hợp OpenAI Agents SDK với Temporal Python: GA từ 23/03/2026 (public preview 30/07/2025). Agent loop, chọn tool, handoff chạy trong Workflow; model call chạy như Activity — [Temporal blog](https://temporal.io/blog/announcing-openai-agents-sdk-integration.md) (qua tóm tắt tìm kiếm; kiểm lại ngày trên blog gốc)
- Trong tích hợp đó: model call mặc định `start_to_close_timeout` 60s, `heartbeat_timeout` 10s; `activity_as_tool()` biến tool thành Activity; MCP server không bền; `LocalShellTool`, `ComputerTool` và `SQLiteSession` không được hỗ trợ; hội thoại dài làm event history phình, khuyên Continue-as-New; sandbox agent mất khi worker restart (lỗi `SandboxLost`, không retry) — [Temporal docs, OpenAI Agents SDK integration](https://docs.temporal.io/develop/python/integrations/openai-agents-sdk)
- DBOS: thư viện Postgres-native, mọi input workflow và output step lưu vào system database. Recovery: phát hiện workflow PENDING bị gián đoạn, gọi lại với input đã checkpoint, step đã có output trả output đó, tiếp tục ở step đầu chưa có checkpoint. Workflow phải deterministic, step nên idempotent — [DBOS architecture](https://docs.dbos.dev/architecture)
- DBOS có tích hợp OpenAI Agents, LlamaIndex, Pydantic AI, Vercel AI SDK; chạy như thư viện, không cần server riêng — [DBOS](https://dbos.dev), [CockroachDB blog](https://cockroachlabs.com/blog/embedded-durable-execution-dbos-cockroachdb)
- Restate: ghi journal mọi bước (service call, DB update, timer) kèm kết quả; sau crash replay journal, bỏ qua bước xong. Virtual Objects có single-writer cho mỗi key, state ghi cùng journal — [Restate docs](https://docs.restate.dev/foundations/key-concepts)
- Inngest: mỗi tool call chạy trong `step.run()`, kết quả bước thành công được lưu, bước xong không chạy lại — [Inngest docs, Durable Agents](https://www.inngest.com/docs/learn/durable-agents)
- LangGraph: có checkpointer (Postgres, SQLite cho dev) cộng `thread_id` là durable execution; side effect và thao tác không deterministic phải bọc trong task. Checkpoint tích lũy theo thời gian, nên có retention — [LangGraph durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution)
- Anthropic (13/06/2025): agent có trạng thái và lỗi cộng dồn; khởi động lại từ đầu quá đắt nên họ xây hệ thống resume từ điểm lỗi, kết hợp agent thích nghi với "retry logic và checkpoint" mang tính tất định — [Anthropic, multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Dev.to (bên thứ ba): DBOS hợp đội đã dùng Postgres muốn ít đổi kiến trúc; Temporal vẫn có lợi thế khi không muốn Postgres hoặc cần ngôn ngữ DBOS chưa có — [Dev.to](https://dev.to/mr_manushukla/durable-ai-agents-without-temporal-exactly-once-workflows-on-postgres-with-dbos-2026-5a6n) (blog, độ tin cậy thấp)

### Inferences
- Hầu hết engine mô hình hóa agent loop ở mức từng LLM call/tool call (replay từng bước). Với mode2-explore, mỗi work unit là một LLM session ngoại vi (Claude Code subprocess) mà Dispatcher không điều khiển từng bước, nên "bước" thực chất là cả session. Lợi thế replay-từng-bước của engine giảm mạnh; phần còn lại cần là lease, retry, timeout, dedup, ledger. Đây là phần ledger SQLite làm được.
- Engine đáng cân nhắc khi: nhiều node/worker, cần timer dài và chờ human approval nhiều ngày, hàng nghìn workflow đồng thời, cần UI quan sát sẵn. Không đáng khi: một máy, SQLite sẵn, session là hộp đen. Docs Temporal cho thấy `SQLiteSession` và sandbox cục bộ không hợp, tức mô hình "session là tiến trình cục bộ có trạng thái trên đĩa" ngược với giả định của engine.
- Ledger append-only SQLite đổi lấy: không có replay deterministic (không cần vì không dựng lại code), nhưng phải tự viết reaper, fencing, backoff, versioning của schema sự kiện, và tự chịu lỗi "đã chạy tool nhưng chưa ghi".

### Gaps
- Không tìm thấy so sánh định lượng (chi phí vận hành, độ trễ) giữa SQLite ledger tự làm và engine cho tác vụ agent.
- DBOS có hỗ trợ SQLite hay không: trang kiến trúc chỉ nói Postgres; tìm kiếm không xác nhận thêm.
- Chi tiết Restate `ctx.run` và xử lý non-determinism không có trong trang đã đọc; chưa đọc Restate AI docs.
- Giới hạn kích thước 50 MB của Temporal history chưa xác nhận được từ nguồn.

## 2. Các failure mode đã biết (non-determinism, side effect trùng, zombie lease)

### Takeaway
Ba họ lỗi chính: (a) non-determinism khi replay hoặc đổi code dưới workflow đang chạy; (b) at-least-once nên side effect lặp lại nếu không có idempotency key và reconciliation; (c) lease không phân biệt được worker chết và worker chậm, nên cần fencing token kiểm tra ở lần ghi cuối.

### Cited Findings
- Hai nguyên nhân non-determinism thường gặp ở Temporal: sửa code của workflow đang chạy, và logic bất định nội tại (thời gian cục bộ, random); phải dùng API replay-safe. Cách vá: Worker Versioning (khuyến nghị) hoặc patching — [Temporal docs](https://docs.temporal.io/workflow-definition)
- Trong tích hợp OpenAI Agents, `@function_tool` chạy trong Workflow phải deterministic, không I/O; `tool_filter` và `on_approval_request` cũng chạy lúc replay nên phải deterministic — [Temporal docs](https://docs.temporal.io/develop/python/integrations/openai-agents-sdk)
- Runtime cung cấp at-least-once; exactly-once effect cần idempotency key do harness giữ nguyên qua attempt và replay (ví dụ mã đơn mua hàng). Log ghi cái agent thấy, không phải cái thực sự xảy ra; giảm thiểu: hành động bù, hạn dùng của approval, kiểm lại sự kiện trước bước không đảo ngược — [Martin Fowler](https://martinfowler.com/articles/durable-execution-agents.html)
- Temporal: Activity được kỳ vọng chạy lại sau lỗi nên phải chịu được lặp; không retry cả Workflow, retry Activity — [Temporal retry policies](https://docs.temporal.io/encyclopedia/retry-policies)
- Thiết kế journal: ghi "begin effect" kèm idempotency key trước khi gọi tool ngoài; timeout sau khi gửi không phải thất bại đã xác nhận, cần reconcile bằng cách truy vấn hệ thống ngoài theo key trước khi thử lại; key nên định danh hành động nghiệp vụ, không phải lần thử mạng — [Vamsi Ramakrishnan, journal](https://vamsiramakrishnan.github.io/durable-agents/concepts/journal/), [HackerNoon](https://hackernoon.com/durable-agent-workflows-need-idempotency-before-they-need-checkpoints) (bài của cá nhân/blog, chất lượng hỗn hợp)
- Zombie: heartbeat không giải quyết hết; GC pause hoặc mất kết nối làm ngừng heartbeat trong khi worker còn chạy, worker khác nhận việc; lease không phân biệt chết và chậm. Cách vá: token (attempt counter) đổi mỗi lần claim, gia hạn lease có điều kiện token, kiểm token ở mọi lần ghi cuối; xóa claim token khi unclaim — [tổng hợp tìm kiếm: DEV Community SQLite queue](https://dev.to/minnzen/building-a-durable-message-queue-on-sqlite-for-ai-agent-orchestration-335m), [lash-sqlite-store](https://docs.rs/crate/lash-sqlite-store/latest/source/src/leases.rs)
- Lease ngắn hơn thời gian xử lý thật gây chạy trùng; đo thời lượng thật trước khi chọn — [oneuptime SQS visibility timeouts, 22/07/2026](https://oneuptime.com/blog/post/2026-07-22-sqs-visibility-timeouts-concurrent-processing/markdown)
- Temporal Server không tự phát hiện worker mất kết nối hoặc crash; phát hiện nhờ Start-To-Close và Heartbeat Timeout — [Temporal docs, detecting activity failures](https://docs.temporal.io/encyclopedia/detecting-activity-failures)
- Sandbox của agent mất khi worker restart giữa step; lỗi `SandboxLost` không retry — [Temporal docs](https://docs.temporal.io/develop/python/integrations/openai-agents-sdk)
- LangGraph: chế độ durability `async` có rủi ro nhỏ mất checkpoint khi crash; `sync` ghi trước khi chạy tiếp; nếu một node lỗi giữa super-step, pending writes của node thành công được giữ để không chạy lại — [LangGraph durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution) (chi tiết này đến từ tóm tắt tìm kiếm; trang fetch không xác nhận được)
- Prompt injection qua input không được durable execution giải quyết — [Martin Fowler](https://martinfowler.com/articles/durable-execution-agents.html)

### Inferences
- Với session LLM ngoại vi, non-determinism replay không phải vấn đề của Dispatcher (không replay code), nhưng tương đương của nó là "phiên resume khác phiên cũ": session mới đọc ledger và có thể quyết khác. Cần coi ledger là sự thật, không phải ký ức session.
- Side effect trùng trong mode2-explore: gọi API đích qua proxy (POST tạo tài nguyên) khi session crash sau khi gửi. Proxy có thể ghi request/response vào ledger kèm key (work unit id, request fingerprint) và dùng làm nơi reconcile; đây là chỗ đặt "begin effect" tự nhiên.
- Zombie session trong sandbox còn nguy hiểm hơn queue thường vì nó vẫn gọi proxy. Fencing nên được thực thi ở proxy (từ chối request mang lease token cũ) và ở ledger (từ chối append kết quả).

### Gaps
- Không tìm thấy nghiên cứu độc lập về tần suất các failure mode này trong agent thực tế; phần lớn là blog và tài liệu nhà cung cấp.

## 3. Chính sách dead-letter và retry chuẩn cho tác vụ do LLM điều khiển

### Takeaway
Không có chuẩn riêng cho LLM. Các engine dùng retry mũ có trần và giới hạn số lần recovery, rồi chuyển workflow sang trạng thái dead-letter để người xử lý. Với LLM, thực hành thông dụng là phân biệt lỗi hạ tầng (retry) với lỗi nội dung hoặc mất tiến triển (không retry mù), và giới hạ số lần thử thấp hơn so với tác vụ thường.

### Cited Findings
- Temporal mặc định cho Activity: initial interval 1s, backoff 2.0, max interval 100x initial (100s), max attempts không giới hạn, không có non-retryable error nào; dùng non-retryable error ít, cho input sai — [Temporal retry policies](https://docs.temporal.io/encyclopedia/retry-policies)
- Temporal: Schedule-To-Start (mặc định vô hạn, không kích hoạt retry), Start-To-Close (mỗi attempt, nên luôn đặt), Schedule-To-Close (tổng gồm retry). Heartbeat Timeout bị cắt bằng Start-To-Close; heartbeat có thể mang payload tiến độ để attempt sau resume; hủy chỉ đến Activity khi nó heartbeat — [Temporal docs](https://docs.temporal.io/encyclopedia/detecting-activity-failures)
- DBOS: vượt giới hạn recovery thì workflow chuyển trạng thái `MAX_RECOVERY_ATTEMPTS_EXCEEDED` (Go docs) và không tự recover nữa, được mô tả như dead letter queue chống workflow lỗi làm sập app lặp lại. Docs Python mirror ghi mặc định 50 lần, trạng thái ERROR, có thể restart thủ công qua client. Hai nguồn khác tên trạng thái — [DBOS Go reference](https://docs.dbos.dev/golang/reference/workflows-steps), [mirror Python](https://www.mintlify.com/dbos-inc/dbos-transact-py/concepts/durability)
- DBOS queue: deduplication ID, chỉ một workflow cùng ID được enqueue/đang chạy trong queue tại một lúc; có worker concurrency và rate limit — [DBOS Go reference](https://docs.dbos.dev/golang/reference/workflows-steps), [DBOS architecture](https://docs.dbos.dev/architecture)
- Restate: retry mũ khi `run` timeout, cấu hình trong service config; idempotency key trên header để deduplicate request — [Restate docs](https://docs.restate.dev/foundations/key-concepts)
- Inngest AgentKit: mặc định retry 4 lần với backoff mũ cho Agent và Tool call; chỉnh bằng cách chuyển network thành Inngest function — [AgentKit retries](https://agentkit.inngest.com/advanced-patterns/retries)
- Upstash Workflow có DLQ dành cho workflow lỗi hết retry — [Upstash DLQ](https://upstash.com/docs/workflow/features/dlq) (chỉ thấy tiêu đề, chưa đọc nội dung)
- Anthropic: kết hợp agent thích nghi với retry và checkpoint tất định; để agent tự thông báo lỗi tool và thích nghi — [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system) (câu thứ hai là diễn giải, chưa trích nguyên văn)

### Inferences
- Chính sách đề xuất cho Dispatcher (suy luận, không phải chuẩn): phân loại lỗi thành (1) hạ tầng (crash, lease hết hạn, 429/5xx của model) retry với backoff mũ cộng jitter, tối đa vài lần; (2) hết budget hoặc stall (watchdog) retry tối đa một lần với trạng thái thu hẹp hoặc đổi prompt/model; (3) lỗi xác định (input hỏng, sandbox thiếu) không retry. Quá ngưỡng `max_attempts` thì đánh dấu poison và giữ trong ledger như một dead-letter unit chờ người hoặc campaign sau.
- Số lần mặc định "vô hạn" của Temporal không phù hợp với LLM vì mỗi attempt tốn token; nên đặt trần chặt (ví dụ 2 đến 3 attempt cho session đầy đủ), và đếm theo chi phí lũy kế chứ không chỉ số lần.
- Poison work unit nên là sự kiện first-class trong ledger (`unit.poisoned` kèm lý do, lịch sử attempt, chi phí), để báo cáo như một finding về chính quá trình test.

### Gaps
- Không tìm thấy nguồn chính thức nào quy định "chuẩn" retry/DLQ riêng cho tác vụ LLM; các số đề xuất ở trên là suy luận.
- Chưa đọc docs DLQ của Temporal, Restate hay Inngest (failure handler/`onFailure`).

## 4. Phát hiện stall và loop của agent LLM, và kiểm soát chi phí

### Takeaway
Kỹ thuật phổ biến: băm (tên tool, tham số) và đếm trong cửa sổ trượt, leo thang từ cảnh báo sang chặn sang tạm dừng chờ phê duyệt; băm thêm kết quả để bắt vòng lặp không tiến triển; trần số lượt và trần USD ở tầng SDK; watchdog thời gian tường lửa bên ngoài. Ngưỡng là lựa chọn kỹ thuật, chưa có benchmark.

### Cited Findings
- Bài arXiv về coding agent terminal (2603.05344): băm tên và tham số mỗi tool call, theo dõi 20 call gần nhất, cảnh báo khi một fingerprint đạt 3 lần, chèn `[SYSTEM WARNING]`, bỏ qua thực thi lượt đó, nếu còn lặp thì leo thang sang tạm dừng phê duyệt; lập luận rằng trần số vòng lặp quá thô — [arXiv 2603.05344](https://arxiv.org/pdf/2603.05344)
- Thư viện Rust: tách mức warning (báo model, vẫn chạy) và critical (chặn); guard khác băm SHA-256 của call cộng result để bắt vòng không tiến triển khi tham số khác; có ping-pong detection, chuỗi lỗi giống nhau, backoff cho tool polling hợp lệ — [zeptoclaw loop_guard](https://docs.rs/crate/zeptoclaw/0.8.0/source/src/agent/loop_guard.rs), [lean-ctx loop_detection](https://docs.rs/lean-ctx/3.4.4/src/lean_ctx/core/loop_detection.rs.html)
- Hạn chế: băm tham số đầy đủ dễ hỏng (tìm "orders 2026-04-01" rồi "2026-04-02" cho hai fingerprint khác); nên có kiểm riêng cho cùng lỗi lặp với tham số khác; cửa sổ phải tinh chỉnh theo trace thật. Ngưỡng thường 3, cửa sổ 10 đến 30, là lựa chọn kỹ thuật — [DEV Community](https://dev.to/alanwest/how-to-stop-your-llm-agent-from-looping-itself-into-oblivion-27eh), [DEV Community](https://dev.to/gabrielanhaia/tool-calling-loops-the-bug-that-burns-4000-overnight-and-the-7-line-fix-pp1) (blog)
- Claude Agent SDK: `maxTurns`/`max_turns` và `maxBudgetUsd`/`max_budget_usd` mặc định tắt; chạm trần thì kết thúc với result subtype `error_max_turns` hoặc `error_max_budget_usd`; trần turn chỉ đếm vòng tool-use — [Agent SDK configuration](https://code.claude.com/docs/en/agent-sdk/configuration.md), [agent loop](https://code.claude.com/docs/en/agent-sdk/agent-loop)
- Trần ngân sách là mềm: kiểm giữa các turn, không giữa lúc sinh, chi phí cuối có thể vượt chút (README SDK bên thứ ba); nguồn bên thứ ba còn khuyên kết hợp turn limit với workflow timeout và concurrency control — [claude-agent-sdk-rust README](https://docs.rs/crate/claude-agent-sdk-rust/latest/source/README.md), [Towards AI](https://pub.towardsai.net/claude-agent-sdk-budgeting-how-developers-should-control-programmatic-ai-agent-costs-a24855fd96f4)
- Có trang budgets riêng cho Claude Managed Agents — [platform.claude.com budgets](https://platform.claude.com/docs/de/managed-agents/budgets.md) (chỉ thấy URL, chưa đọc)
- Chi phí token (Anthropic, 13/06/2025): agent dùng khoảng 4 lần token của chat, multi-agent khoảng 15 lần; quy tắc theo độ khó: 1 agent 3 đến 10 tool call cho tra cứu đơn giản, 2 đến 4 subagent mỗi cái 10 đến 15 call cho so sánh, hơn 10 subagent cho nghiên cứu phức tạp — [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system)
- Temporal heartbeat chỉ chứng minh tiến trình còn sống/tiến triển nếu code gọi nó đúng chỗ; hủy chỉ giao khi heartbeat — [Temporal docs](https://docs.temporal.io/encyclopedia/detecting-activity-failures)

### Inferences
- Phân biệt hai loại heartbeat cho session LLM: liveness (tiến trình còn) và progress (có sự kiện mới có ý nghĩa trong ledger: tool call mới khác fingerprint, file/finding mới, token đều). Lease chỉ nên gia hạn bởi progress thật, không chỉ liveness, nếu không session lặp vô hạn sẽ giữ lease mãi.
- Watchdog nên nằm ngoài session (Dispatcher đọc stream sự kiện): wall-clock tối đa, idle tối đa (không event), trần USD tích lũy riêng của Dispatcher (không tin hoàn toàn vào trần mềm của SDK), trần turn, và fingerprint (tool, đối tượng chuẩn hóa) + fingerprint outcome. Chuẩn hóa tham số (bỏ ngày, id) để giảm hạn chế "tham số khác một chút".
- Leo thang theo bậc: nhắc trong session, ép kết thúc có tóm tắt, kill và ghi `unit.stalled`, rồi tính vào số attempt.

### Gaps
- Không có benchmark so sánh độ chính xác của các phương pháp phát hiện loop; ngưỡng phải tự hiệu chỉnh.
- Chưa đọc trang cost-tracking và budgets đầy đủ; chưa xác nhận hành vi trần USD khi nhiều subagent.

## 5. Saga, compensation, work-queue leasing và event sourcing append-only cho agent

### Takeaway
Saga: đăng ký bước bù sau mỗi tool call có side effect, chạy ngược khi lỗi; khó với agent đồng thời và với tác động ngoài không hoàn tác được. Leasing hàng đợi trên SQLite thực hiện được bằng một lệnh UPDATE nguyên tử nhờ single-writer, kèm token fencing.

### Cited Findings
- SagaLLM (VLDB 2025, arXiv 2503.11951): nới ACID nhưng giữ nhất quán workflow-wide qua checkpoint mô-đun và thực thi có bù; bù ở mức thao tác và mức workflow, dựa vào ngữ cảnh lịch sử được lưu nên vẫn bù được khi agent gốc không còn — [arXiv 2503.11951](https://arxiv.org/abs/2503.11951v3)
- Bài blog đề xuất đăng ký rollback vào Temporal Saga builder sau mỗi tool call thành công, giữ LLM call trong Activity — [Dev.to](https://dev.to/machinecodingmaster/stop-letting-ai-agents-break-your-database-transactional-multi-agent-workflows-with-temporal-and-47dc) (blog, minh họa)
- Bài arXiv 2606.17182 (2026): engine bền đảm bảo exactly-once completion của activity và saga qua replay tất định; một bài khác lập luận bù khó hơn khi agent đồng thời vì hành động xen kẽ, và log cục bộ không đủ khi có external call, hệ thống có thể ghi bằng chứng rollback mà không bù trạng thái bên provider — [arXiv 2606.17182](https://arxiv.org/pdf/2606.17182) (kết quả đọc qua tóm tắt tìm kiếm; chưa đọc toàn văn)
- SQLite queue: visibility timeout làm lease, claim bằng một UPDATE nguyên tử, single-writer của SQLite tránh race; heartbeat đẩy `lease_until` tới; reaper chạy định kỳ (forge-jobs: heartbeat 10s); job quay lại pending khi không heartbeat trong `lease_ttl_secs`; xóa/gia hạn có điều kiện token — [DEV Community](https://dev.to/minnzen/building-a-durable-message-queue-on-sqlite-for-ai-agent-orchestration-335m), [forge-jobs](https://docs.rs/crate/forge-jobs/0.3.0/source/src/storage/sqlite/jobs.rs), [lash-sqlite-store](https://docs.rs/crate/lash-sqlite-store/latest/source/src/leases.rs)
- Journal là nguồn sự thật, tiến trình agent thay thế được; vị trí hiện tại = số thứ tự đầu tiên chưa có bản ghi; ghi ý định trước, kết quả sau — [Vamsi Ramakrishnan, journal](https://vamsiramakrishnan.github.io/durable-agents/concepts/journal/)
- Restate: state cập nhật được journal cùng execution nên state và thực thi luôn đồng bộ — [Restate docs](https://docs.restate.dev/foundations/key-concepts)
- Akka có guide "agent fails mid task" về durability và failure — [Akka guide](https://akka.io/guides/agent-fails-mid-task) (chỉ thấy tiêu đề, chưa đọc)

### Inferences
- Trade-off ledger SQLite so với engine: (+) một file, dễ audit và replay như dữ liệu, truy vấn SQL cho báo cáo, không phụ thuộc dịch vụ, phù hợp ledger append-only sẵn có của mode2-explore; (+) event là sản phẩm (findings, evidence) chứ không chỉ cơ chế; (-) tự viết reaper, backoff, fencing, versioning schema, dọn dẹp và quan sát; (-) một writer, không scale ngang; (-) không có timer bền, không có versioning code tự động; (-) rủi ro tự phát minh lại engine nếu thêm nhiều tính năng (signal, child workflow, timer dài).
- Ngưỡng chuyển sang engine: khi cần nhiều Dispatcher trên nhiều máy, chờ human approval kéo dài nhiều ngày với nhiều workflow, hoặc phải tự viết tới timer, signal và versioning. Nếu chuyển, DBOS (thư viện, DB) có vẻ gần mô hình hiện tại nhất; Temporal nặng hơn nhưng mạnh về versioning và quan sát.
- Saga trong mode2-explore: tác động lên API đích chạy trong sandbox, nên "bù" chủ yếu là reset sandbox/dữ liệu thay vì bước bù từng thao tác; chỉ autonomy cao (C, D) với side effect lên hệ thống thật mới cần bù cụ thể. Ghi nhận mọi mutation qua proxy vào ledger để có danh sách bù.
- Bài học thiết kế cho Dispatcher: (1) claim = UPDATE nguyên tử đổi attempt/lease_token và `lease_until`; (2) gia hạn chỉ khi token khớp và có progress thật; (3) mọi append kết quả kiểm token (fencing); (4) proxy từ chối request mang token cũ; (5) idempotency key = hash(work unit, nội dung request chuẩn hóa) ghi trước khi gửi, reconcile khi lease hết giữa chừng; (6) reaper tách riêng, đưa unit về pending hoặc poisoned theo `max_attempts` và ngân sách còn lại; (7) lease TTL dựa trên phân phối thời lượng thật, đặt dài hơn chu kỳ heartbeat nhiều lần; (8) ngân sách (USD, turn, thời gian) là trường của work unit và được ledger tính lũy kế qua các attempt; (9) resume = session mới nhận bản tóm tắt dựng từ ledger, không phải transcript cũ, để tránh phình ngữ cảnh.

### Gaps
- Không tìm được nguồn uy tín nào về event sourcing append-only riêng cho agent ngoài các bài journal blog; tài liệu event sourcing kinh điển (Fowler, Young) chưa được thu thập ở đợt này.
- SQLite queue: nguồn là blog và source crate, không phải tài liệu chính thức; chi tiết WAL, `BEGIN IMMEDIATE` và busy timeout chưa xác nhận từ docs SQLite.
- Chưa xác nhận các điểm của Restate (ctx.run, versioning deployment) và Inngest (concurrency, throttling, failure handler) từ trang chuyên đề.
