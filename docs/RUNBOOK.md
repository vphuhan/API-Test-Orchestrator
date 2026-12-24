# RUNBOOK: chạy department API testing trên một hệ thống thật

Tài liệu cho người nhận bàn giao. Ví dụ dùng hệ thống đích, nhưng cách làm giống nhau cho mọi service có spec OpenAPI. Thiết kế chi tiết: `docs/features/F30-analyze-handover.md` (analyze mode, preflight) và `docs/features/F31-target-proxy.md` (proxy, tài khoản, rào an toàn). Thuật ngữ: `docs/GLOSSARY.md`.

## 0. Tóm tắt luồng
1. **Analyze mode** cho cả service: Analyst (LLM) đọc spec, code, tài liệu; không gọi service. Ra analysis report: area map, expectation có trích dẫn, rule unit (giả thuyết lỗi), xếp hạng area. Khoảng 0,3 USD mỗi area.
2. **Chọn 2 đến 3 area** từ mục "Xếp hạng area" của report.
3. **Full mode** trên các area đó, gọi môi trường test qua proxy: Tester viết và chạy test, Verifier chạy lại, Reviewer duyệt. Ra campaign report.
4. **Người đọc lại từng finding** trước khi gửi cho bên phát triển. Finding được Reviewer chấp nhận vẫn có thể sai (trên case thử, ít nhất 38% chắc chắn đúng, phần còn lại chưa đo được).

Ba mức chạy, preflight cho biết đang ở mức nào:

| Mức | Cần | Chạy được |
| --- | --- | --- |
| A | Docker, image agent, xác thực model, spec | Analyze mode |
| B | A, cộng service dựng được trong Docker và cách reset | Full mode có reset (như case eval) |
| C | A, cộng URL môi trường test, tài khoản test, gọi được từ trong container | Full mode qua proxy, không reset |

## 1. Cài đặt (một lần)
Cần hai thứ trên máy, cài theo hướng dẫn chuẩn của từng thứ:
- **Python 3.11 trở lên** (macOS: `brew install python@3.12`).
- **Docker Desktop**, mở lên và để chạy nền. Không cần biết dùng Docker: tool tự gọi Docker để chạy từng session LLM trong một container cách ly, và chạy proxy.

Rồi từ thư mục gốc của repo, chạy một lệnh:
```bash
./scripts/setup.sh
```
Lệnh này kiểm Python và Docker, tạo môi trường Python riêng ở `.venv` (cài lệnh `qadept`), và build image `bench-agent:3` (khoảng 1,7 GB, lần đầu mất 5 đến 10 phút; Dockerfile ở `docker/agent.Dockerfile`). Chạy lại không sao: bước nào xong rồi thì bỏ qua. Báo `[fail]` thì làm theo dòng hướng dẫn in ra rồi chạy lại.

Mỗi lần mở terminal mới, trước các lệnh ở mục dưới:
```bash
source .venv/bin/activate
```

## 2. Xác thực model
Session LLM chạy trong container, nhận biến môi trường theo tên (giá trị không nằm trong lệnh hay file). Đặt **một** trong các bộ:
- Relay hoặc egress proxy: `ANTHROPIC_BASE_URL` và `ANTHROPIC_AUTH_TOKEN`.
- API key: `ANTHROPIC_API_KEY`.
- Subscription: `CLAUDE_CODE_OAUTH_TOKEN` (tạo bằng `claude setup-token`).

Tên biến phải có trong `auth.vars` của file cấu hình (các mẫu đã có đủ bốn tên).

**Lưu ý dữ liệu:** prompt, code và tài liệu Analyst đọc được gửi tới endpoint model. Với relay của bên thứ ba, toàn bộ nội dung đó đi qua host của relay. Kiểm chính sách của dự án trước khi đưa code và tài liệu nội bộ vào.

## 3. Chuẩn bị nguồn đọc
Cấu trúc gợi ý cho một service (ví dụ `targets/example/service-a/`):
```
targets/example/
  docs/wiki/                    tài liệu của hệ thống đích, dạng văn bản (tự thêm)
  service-a/                    tạo bằng `qadept init --dir targets/example/service-a --name service-a`
    input/openapi.json          spec của service (tự thêm)
    input/service.md            mô tả service, vai trò, tài khoản
    qadept.yaml                 cấu hình department
  qadept.full.example.json      mẫu cấu hình full mode
  accounts.example.json         mẫu file tài khoản
  login_portal.example.py       mẫu lệnh đăng nhập
```
- **Repo GitLab:** clone về máy (ngoài thư mục này), khai trong `sources.repos` của cấu hình: `{"service-a": "/đường/dẫn/clone"}`. Nhiều repo thì thêm nhiều dòng; mỗi repo mount chỉ đọc ở `/work/repo/<tên>`.
- **Confluence, Jira, wiki:** xuất ra thư mục (Confluence: Space export dạng HTML; Jira: xuất issue ra CSV, JSON hoặc copy user story dạng văn bản như `US-1.txt`). HTML nên chuyển sang văn bản:
  ```bash
  qadept prepare-docs <thư mục xuất> targets/example/docs/confluence
  ```
  rồi khai trong `sources.docs`: `{"wiki": "../docs/wiki", "confluence": "../docs/confluence"}`.
- **User story có AC dạng Given/When/Then** là nguồn expectation tốt nhất (Analyst trích nguyên văn, Tester kiểm theo đó). Nên đưa các user story của area sẽ chạy vào `sources.docs`.
- **Spec:** nếu gateway phục vụ spec (ví dụ `/v3/api-docs`), lấy bản đang deploy thay cho bản trong wiki. Proxy dùng template path của spec để biết đoạn nào là id; spec cũ làm rào kém chính xác.

## 4. Analyze mode
```bash
qadept preflight --config targets/example/service-a/qadept.yaml
qadept run --config targets/example/service-a/qadept.yaml --new "Phân tích service-a"
```
- Preflight in từng mục `ok`, `warn`, `fail`, số area và ước chi phí; mã thoát 0 khi mức A chạy được. `fail` ở `auth` nghĩa là chưa đặt biến ở mục 2.
- Chạy thử ít area trước: đặt `"areas": ["roles", "role-assignments"]` (tên area in trong preflight).
- Trần chi phí: `budget.hard_usd` (campaign dừng khi chạm). `budget.analyst.usd` là trần mỗi session.
- Dừng giữa chừng (Ctrl+C) rồi chạy lại lệnh `run` **không có** `--new` để chạy tiếp.
- Kết quả: `targets/example/service-a/ws/reports/c01-analysis.md`; area map từng area ở `ws/area-maps/`; log chi tiết từng session ở `ws/sessions/<id>/out/agent-events.jsonl`.
- `qadept status --config ...` xem tiến độ; `qadept report --config ...` dựng lại report.

Đọc report: mục 2 xếp hạng area theo số rule unit rủi ro cao; mục 3 liệt kê giả thuyết rủi ro cao; mục 4 có từng area với expectation kèm nguồn. Mỗi giả thuyết là việc cần kiểm, chưa phải lỗi.

## 5. Full mode qua proxy (mức C)

### 5.1. Cần từ môi trường test
- URL gateway của từng service; gọi được **từ trong container Docker** (VPN hay allowlist IP trên máy host có thể không áp vào container; preflight kiểm điểm này).
- Tài khoản test: ít nhất hai vai trò (ví dụ `ORG_ADMIN` và một vai trò chỉ xem) để kiểm quyền, và hai tài khoản cùng vai trò ở hai Organization để kiểm cô lập dữ liệu.
- Với service gọi bằng client credentials: client id, secret, token endpoint.
- Biết môi trường có ai dùng chung, có seed lại được không, giới hạn tốc độ là bao nhiêu.

### 5.2. File tài khoản (chỉ proxy đọc)
Chép `targets/example/accounts.example.json` ra **ngoài repo**, ví dụ `~/.qadept/app-stg/accounts.json`, rồi `chmod 600`. Ba kiểu:
- `oauth`: proxy tự xin token (`grant_type` `password` hoặc `client_credentials`) và xin lại trước khi hết hạn. Host của `token_url` phải có trong `target.allow_hosts`.
- `command`: lệnh in `{"headers": {...}, "expires_in": giây}`. Dùng cho service đăng nhập bằng cookie và CSRF. Mẫu: `targets/example/login_portal.example.py` (đọc cookie `app_sid` chép từ trình duyệt, lấy `csrf_token`).
- `static`: header cố định (token dài hạn).

Mật khẩu và secret để dạng `{"env": "TÊN"}`, khai tên biến trong `target.env`, đặt biến trong shell trước khi chạy. Agent chỉ thấy tên, vai trò, Organization của tài khoản; không thấy token hay mật khẩu.

### 5.3. Cấu hình
Chép `targets/example/qadept.full.example.json` vào thư mục service. Quan trọng:
- `workspace`: **dùng cùng workspace với lượt analyze** (`"ws"`) để Tester dùng lại area map, không tốn tiền Analyst lần nữa.
- `areas`: chỉ các area đã chọn. Campaign chỉ làm trong các area này.
- `aspects`: mẫu để `K3` (quyền), `K4` (cô lập Organization), `K5` (vòng đời), `K6` (quan hệ); rule unit `K7` (luật nghiệp vụ) do Analyst sinh từ tài liệu. Không bật `K1`, `K2` (hợp đồng, validation đầu vào): loại này chủ yếu ra lỗi 500 do đầu vào sai, để cho Scanner sau này, giao cho Tester tốn tiền mà ít giá trị với dev.
- `target.upstream`: URL gateway; `target.base_path` nếu spec không ghi tiền tố của gateway.
- `target.guard`:
  - `write_scope: "own"` (mặc định): chỉ được sửa, xóa object do department tạo trong lượt này. Giữ nguyên trên môi trường dùng chung.
  - `allow_ids`: id dữ liệu thử có sẵn được phép ghi lên (ví dụ id của Organization thử thứ hai, nếu cần tạo object con dưới nó).
  - `block`: regex trên `METHOD path` cần chặn thêm, ví dụ `"^POST /iam/v1/invitations"` nếu lệnh đó gửi email thật.
  - `rate_per_sec`, `max_concurrency`: giữ thấp (mặc định 5 và 4; mẫu đặt 3 và 2).
- Không có `environment.reset_cmd` (môi trường không reset). Verifier chạy lại test hai lần, test tự dựng dữ liệu.

### 5.4. Chạy
```bash
qadept preflight --config targets/example/service-a/qadept.full.json
qadept run --config targets/example/service-a/qadept.full.json --new "Kiểm roles, role-assignments trên stg"
```
Preflight mức C bật proxy thật trong vài giây: gọi thử `target.health_path`, đăng nhập từng tài khoản (in tên header lấy được, không in giá trị). Có gọi tới môi trường test, không gọi model.

Kết quả:
- `ws/reports/c02.html`: campaign report để đọc (mở bằng trình duyệt, gửi được qua chat): bảng finding lọc theo trạng thái, bấm vào để xem bước tái hiện, nguồn của kỳ vọng, kết luận của Verifier và Reviewer. `c02.md` cùng nội dung dạng Markdown, finding đã xác minh viết như bug ticket (dán được vào Jira) kèm đoạn `bash` tái hiện: đặt `BASE` là URL proxy của qadept rồi chạy; gọi thẳng service thì thay header `X-QA-Account` bằng thông tin xác thực thật. Tạo lại bằng `qadept report --config ...`.
- `ws/proxy/log/traffic.jsonl`: mọi request qua proxy (có `account`, `blocked`), làm bằng chứng.
- `ws/proxy/log/registry.jsonl`: object department đã tạo. Dọn bằng `qadept cleanup` (mục 5b), hoặc đặt `"target": {"cleanup": true}` để tự dọn khi campaign kết thúc.

### 5.5. Khi có lỗi
| Hiện tượng | Nguyên nhân thường gặp |
| --- | --- |
| Preflight `upstream: không gọi được ... từ trong container` | VPN hoặc allowlist IP chỉ áp cho host; DNS nội bộ không thấy trong Docker |
| Preflight `login <tên>: token_url trả 401` | Sai client id, secret, mật khẩu, hoặc sai `grant_type` |
| Proxy không lên, log báo `token_url ... không nằm trong allow_hosts` | Thêm host của auth-server vào `target.allow_hosts` |
| Unit `blocked` với ghi chú `qa_proxy` | Proxy chặn đúng chủ ý (ghi lên dữ liệu có sẵn, system operation). Thêm `allow_ids` nếu đó là dữ liệu thử được phép |
| Campaign `paused` vì lỗi API model | Hết hạn mức hoặc token model hết hạn; chạy lại `run` không có `--new` |
| `accounts.json có sẵn và không do qadept sinh` | Xóa `input/accounts.json` cũ (agent đọc được file trong `input/`) và khai tài khoản trong file của proxy |

## 5b. Lệnh thêm (30/11)
- **Test brief thay cho chọn area bằng tay** (F22): `qadept intake --config ... "<yêu cầu của dev>" [--diff f] [--ticket f]` ra brief (khoảng 0,1 USD); xem `qadept brief --config ... show B001`, duyệt `qadept brief --config ... approve B001`, rồi `qadept run --config ... --new "..." --brief B001` (area lấy từ brief).
- **Câu hỏi chờ người** (F23): unit không kết luận được vì tài liệu không nói hành vi đúng được gom thành câu hỏi khi campaign kết thúc. `qadept queue --config ...` xem; `qadept decide --config ... Q001 "<câu trả lời>"` trả lời. Câu trả lời ghi vào `input/decisions.md` (nguồn kỳ vọng); unit về ready cho campaign sau.
- **Rà traffic** (F18, mặc định bật, 0 token): cuối campaign, 5xx trong traffic của proxy mà chưa có finding thành unit cho Tester xem lại. Tắt bằng `"traffic_review": {"enabled": false}`.
- **Scanner** (F17, mặc định tắt): `"scanner": {"enabled": true, "minutes_per_area": 2}` chạy Schemathesis qua proxy (GET, POST) trước Tester, không tốn token; 5xx tái hiện được thành finding nhãn Scanner. Trên case thử, Scanner không làm tăng số lỗi thật và phần lớn tín hiệu là báo nhầm (`notes/REPORT-3011.md` mục 4.2), nên chỉ bật khi muốn thêm 5xx do đầu vào sai.
- **Chạy song song** (F21): `"budget": {"max_parallel": 2}` (mặc định 1). Mỗi session vẫn giữ trần riêng; ngân sách campaign tính cả session đang chạy.
- **UI web** (F38): `qadept serve --config ... [--port 8780]`, mở http://127.0.0.1:8780: campaign, finding, unit, trả lời câu hỏi, duyệt brief.
- **Retest khi có bản mới** (F25): `qadept retest --config ... --label <bản>` chạy lại test của finding cũ (0 token); `fixed` là lỗi đã được sửa (bằng chứng lỗi thật).
- **Dọn object đã tạo** (F39): `qadept cleanup --config ...` liệt kê object department tạo mà chưa xóa; thêm `--apply` để xóa qua proxy bằng đúng tài khoản đã tạo.
- **Công cụ cho Tester** (F37): `kit cross-account`, `kit mass-assign` (agent dùng trong container).

## 5c. Lệnh thêm (01/12)
- **Bắt đầu nhanh** (F26): `qadept init --dir <thư mục> --name <department>` tạo `qadept.yaml` mẫu có chú thích, `input/`, `ws/`. Cấu hình viết YAML hoặc JSON, cùng schema. `qadept preflight` kiểm thêm workspace ghi được, mức tự quyết, URL kiểm sức khỏe.
- **UI cho cả pipeline** (F48): `qadept serve --config ...` có Trợ lý (gõ yêu cầu bằng lời thường thành test brief; `tiến độ`, `chi phí` trả lời ngay), Chạy campaign (mới, thêm run, từ inbox, chạy tiếp, dừng, log), Inbox, Thiết lập môi trường (preflight, sửa cấu hình), tab Tiến độ và chi phí của campaign.
- **Thêm một run vào campaign** (F45): `qadept run --config ... --request "<yêu cầu>"`. Run mới nhận lịch sử của các run trước; trên bench, run 2 ra nhiều lỗi hơn chạy lại từ đầu với chi phí tương đương.
- **Inbox** (F23): `qadept inbox --config ... "<yêu cầu>"`, rồi `qadept run --config ... --from-inbox`.
- **Mức tự quyết** (F23): `autonomy: {question: C, budget: C}`; A tự quyết, B tự quyết có báo trong report, C làm theo mặc định và chờ người, D chặn việc liên quan tới khi người trả lời.
- **Ngân sách** (F22, F24): `budget.soft_usd` (chạm thì hỏi người, chỉ làm tiếp unit rủi ro cao); progress report ở 25, 50, 75% `hard_usd` trong `ws/reports/`; `qadept progress` và `qadept coverage` xem bất cứ lúc nào (0 token). Campaign report có mục 10, độ phủ và chi phí theo role, area.
- **Sức khỏe service** (F20): `health: {url: http://127.0.0.1:<cổng>/...}` bật circuit breaker: service hỏng thì ngừng giao việc cho Tester, kết quả trong lúc hỏng không tính, hỏng quá 30 phút thì tạm dừng campaign.
- **Bản mới của service** (F25): `qadept snapshot --config ... --version 1.0` trước; khi có bản mới, `qadept diff --config ... --version 1.1` xem phần đổi, `--apply` đưa unit bị ảnh hưởng về làm lại; rồi `qadept retest` và `qadept run --request "Kiểm lại phần đổi."`.
- **Gửi về để gỡ lỗi** (F28): `qadept bundle --config ...` ra một file zip đã lọc bí mật (ledger, log session, traffic, cấu hình, preflight, phiên bản).
- **Cờ thử nghiệm, mặc định tắt:** `analyst_followup` (F40, Analyst vòng hai), `standards` (F43, kỳ vọng chung có nguồn RFC, OWASP), `clarify` (F46, Tester hỏi Analyst), `cross_area` (F29, Analyst xuyên area). Số đo ở `notes/REPORT-0112.md`.
- **Bí mật** (F27): agent nhìn thấy token model (cần để chạy); không thấy tài khoản của target (proxy giữ). Dùng token relay có hạn mức và thu hồi được.

## 5d. Cấu hình khuyến nghị (02/12)
Cấu hình tốt nhất đã đo trên bench Mealie (`notes/REPORT-0212.md`) là mặc định của `qadept init`, `targets/example/qadept.full.example.json` và `eval/harness/qadept_run.py`:

| Khóa | Giá trị | Tác dụng đo được |
| --- | --- | --- |
| `aspects` | `[K2, K3, K4, K5, K6]` | K2 cho Analyst và Tester kiểm luật giá trị |
| `analyst_followup` | `true` | Analyst vòng hai đọc kết quả Tester rồi viết giả thuyết mới (+12 upstream fixed bug khi đo riêng) |
| `scanner` | `{enabled: true, real_ids: true, background: true}` | Schemathesis chạy nền với id thật, đẩy tín hiệu thành unit cho Tester |
| `boundary_units` | `{enabled: true, max_per_area: 8}` | Unit giá trị biên theo ràng buộc của spec (OpenAPI 3 và Swagger 2.0): 49 so với 44 |
| `sequence_units` | `{enabled: true}` | Unit K5 dạng chuỗi trạng thái, skill `state_transition`: 51 so với 44 |

- Trên môi trường thật, Scanner gửi request ngẫu nhiên (cả ghi); chỉ bật khi được phép quét, nếu không đặt `scanner.enabled: false`.
- Với `qadept_run.py`, tắt từng phần bằng `--no-scanner`, `--no-analyst-followup`, `--no-boundary-units`, `--no-sequence-units`; `--aspects K3,K5` cho cấu hình cũ (lượt đối chứng `f41-cal`).
- Chưa bật mặc định: `relation_units` (F52, không nhận), `review_passed_sample` (F54, không nhận), `auto_runs` (F56, đang đo).

## 6. Chi phí tham khảo (case thử Mealie, 28/11)
| Việc | Chi phí |
| --- | --- |
| Analyst Sonnet, một area | 0,20 đến 0,33 USD |
| Full mode, 3 area (Analyst Sonnet, Tester Haiku, Reviewer Sonnet) | khoảng 2 USD |
| Analyze cả `service-c` (23 area) | ước 6,9 USD |

## 7. Giới hạn đã biết
- Chia area theo tag và path; với `area_sizing` area nhỏ được gộp theo quan hệ resource (F29). Lỗi xuyên area có bước `cross_area` (thử nghiệm, chưa đo).
- Mặc định mỗi lúc một session; ba area full mode mất khoảng 55 phút, hoặc khoảng 25 phút với `budget.max_parallel: 2`.
- Agent vẫn ra được Internet (cần cho API model); nó không có thông tin xác thực của target nên không gọi được API có bảo vệ ngoài proxy.
- Kết quả một lượt dao động lớn; một lượt chỉ là tín hiệu.
