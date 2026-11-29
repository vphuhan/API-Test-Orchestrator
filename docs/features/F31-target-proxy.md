# F31. Proxy cho target thật: tài khoản, token, rào an toàn

Trạng thái: kiểm (L0, L1 đạt; chưa chạy trên môi trường hệ thống đích thật) · Mốc: W3 (một phần của F19, làm sớm cho bàn giao 30/11) · Kiến trúc liên quan: `docs/arch/08-environment.md` mục 2 đến 4, `docs/features/F30-analyze-handover.md`

## 1. Mục tiêu
Sau analyze mode (F30), anh chọn vài area để chạy full mode trên môi trường test của hệ thống đích (staging, không reset được, có người dùng chung). Ba vấn đề chặn:
1. **Token sống ngắn.** Token do auth-server cấp sống 10 đến 15 phút; session Tester chạy 15 đến 20 phút, campaign nhiều giờ. Hiện `accounts.json` giữ header tĩnh, kit đọc trong container.
2. **Bí mật nằm trong tầm agent.** Header trong `accounts.json` nằm ở `/work/input`, agent đọc được. Client secret của client credentials càng không được đưa vào.
3. **Không có rào cho môi trường dùng chung.** Proxy hiện có (`eval/harness/proxy.py`) chỉ ghi traffic. Trên staging cần chặn system operation, chặn sửa hoặc xóa object không do department tạo, và giới hạn tốc độ (`arch/08` mục 2 đến 4).

Thêm từ spec hệ thống đích (29/11): `service-b` dùng cookie phiên `app_sid`, lệnh ghi cần `X-CSRF-Token` và `Origin`; `service-a` dùng bearer token có claim `oid`. Cách đăng nhập khác nhau giữa các service.

## 2. Thiết kế

### 2.1. Vị trí
`src/qadept/proxy/server.py`: proxy chỉ dùng thư viện chuẩn, chạy trong container riêng (image agent, đã có Python). `src/qadept/proxy/launch.py`: tạo mạng docker riêng cho campaign, bật container proxy, dừng khi xong. Agent, tool container và Verifier chỉ thấy proxy qua `BASE_URL=http://<tên proxy>:8000`.

`eval/harness/proxy.py` giữ nguyên cho case eval.

### 2.2. Tài khoản
File tài khoản **chỉ mount vào container proxy**, nằm ngoài repo (ví dụ `~/.qadept/app-stg.accounts.json`, quyền 600):
```json
{"accounts": [
  {"name": "org_admin", "role": "ORG_ADMIN", "org": "A", "auth": {"type": "static", "headers": {"Authorization": "Bearer ..."}}},
  {"name": "viewer", "role": "VIEWER", "org": "A",
   "auth": {"type": "oauth", "token_url": "https://id.../token", "grant_type": "password", "client_id": "...",
            "params": {"username": "...", "password": {"env": "APP_VIEWER_PASSWORD"}}}},
  {"name": "device_b", "role": "DEVICE", "org": "B",
   "auth": {"type": "oauth", "token_url": "...", "grant_type": "client_credentials", "client_id": "...",
            "client_secret": {"env": "APP_DEVICE_SECRET"}}},
  {"name": "portal_admin", "role": "ORG_ADMIN", "org": "B", "auth": {"type": "command", "command": "python3 /secrets/login_portal.py"}}
]}
```
- `static`: header cố định.
- `oauth`: proxy POST form tới `token_url` (`grant_type`, `client_id`, `client_secret`, `scope`, `audience`, `params`), lấy `access_token` và `expires_in`, đặt `Authorization: Bearer`. Xin lại khi còn dưới 60 giây.
- `command`: proxy chạy lệnh (trong container proxy, thư mục của file tài khoản mount ở `/secrets`), lệnh in JSON `{"headers": {...}, "expires_in": 600}`. Dùng cho đăng nhập lấy cookie và CSRF (service-b) hoặc mọi cách đăng nhập khác.
- Giá trị dạng `{"env": "TÊN"}` lấy từ biến môi trường của container proxy (qadept truyền theo tên, như xác thực model).
- Upstream trả 401 thì proxy làm mới thông tin của tài khoản đó một lần và gửi lại request.

**Agent thấy gì:** qadept sinh `accounts.json` cho agent: `name`, `role`, `org`, và `headers: {"X-QA-Account": "<name>"}`. Kit không phải đổi (vẫn gửi `headers` của tài khoản). Proxy bỏ `X-QA-Account` và chèn thông tin thật. Request không có `X-QA-Account` đi thẳng, không xác thực.

### 2.3. Rào an toàn (cấu hình `target.guard`)
- **`write_scope`: `own` (mặc định khi không reset) hoặc `any`.** Với `own`, `PUT`, `PATCH`, `DELETE`, và `POST` lên path có tham số, chỉ được qua khi mọi đoạn path trông như id (số, UUID, chuỗi dài có chữ số) đã nằm trong object registry. Proxy ghi vào registry mọi giá trị của trường `id` hoặc tên kết thúc bằng `id`, `_id`, `Id`, `uuid`, `code` trong response 2xx của request ghi, cùng giá trị trong header `Location`. Vậy agent sửa được object nó vừa tạo, không sửa được dữ liệu có sẵn.
- **`allow_ids`**: id của dữ liệu có sẵn được phép ghi (ví dụ Organization thử thứ hai), do người cấu hình.
- **System operation:** ghi lên path khớp mẫu hệ thống (như `kitcore.SYSTEM_OP_RE`), cộng `guard.block` (regex trên `METHOD path`), cộng `input/system-ops.txt`, bị chặn.
- **`rate_per_sec`** (mặc định 5) và **`max_concurrency`** (mặc định 4): hàng đợi chung cho mọi request.
- **`allow_hosts`**: proxy chỉ gọi tới `upstream`; `token_url` phải nằm trong `allow_hosts`.
- Request bị chặn nhận `403` với body `{"qa_proxy": "blocked", "reason": "..."}` và được ghi vào traffic với `blocked: true`, để Tester biết đây không phải phản hồi của service.

### 2.4. Traffic và registry
`ws/proxy/traffic.jsonl` (cùng định dạng với proxy eval, thêm `account`, `blocked`), `ws/proxy/registry.jsonl` (id, method, path, account, ts). Header xác thực được chèn **không** ghi vào traffic. Registry đọc lại khi proxy khởi động lại (chạy tiếp campaign).

### 2.5. Cấu hình campaign
```json
"mode": "full",
"target": {"upstream": "https://gateway.stg.example", "accounts_file": "~/.qadept/x.accounts.json",
           "env": ["APP_VIEWER_PASSWORD"], "guard": {"write_scope": "own", "rate_per_sec": 5}}
```
Khi có `target`, `qadept run` tự đặt `sandbox.network` và `sandbox.base_url`, sinh `input/accounts.json` (từ chối ghi đè file không do qadept sinh), không có `reset_cmd` (Verifier chạy lại không reset).

### 2.6. Lệch kiến trúc
- `arch/08` mục 4 muốn proxy gắn mã session vào từng request và giới hạn theo session. Bản này giới hạn chung, chưa theo session (chạy tuần tự nên tương đương).
- Mạng của agent vẫn ra được Internet (cần cho API model). Agent có thể gọi thẳng gateway nếu biết địa chỉ, nhưng không có thông tin xác thực. Chặn hẳn cần cho model đi qua proxy (để sau).

## 3. Tiêu chí xong
1. L0: proxy chèn đúng header theo `X-QA-Account`, bỏ header đó; agent không thấy giá trị bí mật trong `accounts.json` sinh ra.
2. L0: `oauth` xin token, dùng lại khi còn hạn, xin lại khi gần hết hạn và khi upstream trả 401 (gửi lại request một lần).
3. L0: `command` chạy lệnh, lấy header; lỗi lệnh thì trả 502 có lý do, không treo.
4. L0: `write_scope: own` chặn sửa object có sẵn, cho sửa object vừa tạo (id từ body và từ `Location`); chặn system operation; `allow_ids` mở được id có sẵn.
5. L0: giới hạn tốc độ giữ đúng số request mỗi giây (đo trên 20 request).
6. L1: `qadept run` với `target` trỏ tới một service giả trên host, Tester giả trong container gọi qua proxy, ledger có kết luận, traffic có `account`, không có token trong traffic và output session.
7. Test cũ vẫn đạt; không có tên riêng của case trong code.

## 4. Thay đổi code
- `src/qadept/proxy/server.py` (mới): `Accounts` (static, oauth, command; cache, làm mới), `Guard` (write scope theo template path của spec, object registry, system operation, `block`, `allow_ids`), `RateLimiter`, `Proxy.forward` (chèn header, gửi lại sau 401, lọc token khỏi traffic), HTTP server, `build`, `main`.
- `src/qadept/proxy/launch.py` (mới): `TargetProxy` (mạng docker riêng, container proxy chạy `/opt/tools/bin/python3`, chờ `/__qa__/health`), `write_agent_accounts` (sinh `accounts.json` cho agent, từ chối ghi đè file người dùng viết).
- `src/qadept/cli.py`: khối `target` (kiểm `upstream`, `accounts_file`, `write_scope`, không cho `reset_cmd`); full mode có `target` thì bật proxy, đặt `sandbox.network`, `base_url`, `api_url`, dừng proxy khi xong.
- `eval/harness/f31_l1.py` (mới): L1 với service giả trên host.
- `src/qadept/roles/prompts/tester.md`: phản hồi có trường `qa_proxy` là của proxy, không phải finding; unit `blocked` với `missing_permission` hoặc `env_error`. Từ ngữ chung, không mang tên case.
- `src/qadept/preflight.py`: `check_target` (mức C): kiểm file tài khoản (số vai trò, số Organization, quyền file), biến môi trường, rồi bật proxy thật để gọi `target.health_path` và đăng nhập từng tài khoản từ trong mạng docker; endpoint `/__qa__/auth/<tên>` của proxy chỉ trả tên header.
- `src/qadept/proxy/launch.py`: container proxy không dùng `--rm` để còn đọc log khi proxy thoát sớm.
- `tests/test_f31_proxy.py` (mới): 10 test.

## 5. Kiểm thử
- **29/11, L0** (`pytest`, 0 token): 93/93 đạt, 9 test mới.
  - `test_forward_chen_header_401_gui_lai_va_khong_lo_token`: header chèn theo `X-QA-Account`, header đó không tới upstream; 401 thì làm mới và gửi lại một lần; traffic không có header đã chèn, token upstream phản hồi lại bị thay bằng `<redacted>`. `test_accounts_cho_agent_khong_co_bi_mat`: `accounts.json` của agent không có giá trị bí mật; không ghi đè file người dùng viết. **Tiêu chí 1 đạt.**
  - `test_oauth_dung_lai_va_lam_moi`: dùng lại khi còn hạn, xin lại khi còn dưới 60 giây, xin lại khi bị ép; `test_oauth_token_url_ngoai_allow_hosts`. **Tiêu chí 2 đạt.**
  - `test_command_va_loi_lenh`: lệnh in JSON cookie và CSRF; lệnh lỗi thì 502 `auth_error`. **Tiêu chí 3 đạt.**
  - `test_guard_write_scope_own`, `test_forward_bi_chan_va_ghi_registry`: chặn sửa object có sẵn, cho sửa object vừa tạo (id trong body lồng nhau và trong `Location`), `allow_ids`, path cụ thể khớp trước template có tham số, system operation, `block`; request bị chặn không tới upstream và được ghi `blocked`. **Tiêu chí 4 đạt.**
  - `test_rate_limiter`: 20 request ở 5 request mỗi giây mất đúng 3,8 giây (đồng hồ giả). **Tiêu chí 5 đạt.**
  - Lần chạy đầu có một test sai do chính em viết (ví dụ path `settings-page` khớp mẫu system operation `/settings`); đã đổi ví dụ, code không đổi.
- **29/11, L1** (`python3 eval/harness/f31_l1.py`, 0 token, `eval/results/f31-l1/summary.json`): service giả trên host (OAuth client credentials, token sống 90 giây, route 500), full mode có `target`, Tester giả trong container, Verifier chạy lại không reset. Kết quả: 4 unit có kết luận (passed 1, defect 1, blocked 2 vì fake tester chỉ làm GET không tham số), finding `GET /api/broken trả 5xx` verified; proxy xin 1 token và dùng lại cho 5 request, upstream không nhận request nào thiếu xác thực; traffic có `account: svc`; không có token hay secret trong output session, traffic và `input/`; không còn container `qa-`. **Tiêu chí 6 đạt.** Chặn ghi chưa được kiểm ở L1 vì fake tester không ghi; đã kiểm ở L0.
- **29/11, preflight mức C** (0 token, service giả của L1): (a) đủ điều kiện: `upstream: GET / trả 200 từ trong container`, `login svc: lấy được Authorization`, ra mức C; (b) secret sai: `login svc: token_url trả 401`, không ra mức C; (c) `token_url` ngoài `allow_hosts`: lần đầu báo `No such container` (container `--rm` bị xóa trước khi đọc log), đã sửa, nay in đúng lỗi của proxy; (d) upstream không tới được: `upstream: không gọi được ... từ trong container`. Sau mỗi lần không còn container hay mạng `qa-preflight`.
- **29/11, rà lại sau preflight** (0 token): khi bỏ `--rm`, em lỡ đưa `"--network", self.net` vào trong comment của `launch.py`, nên proxy không vào mạng của campaign. Preflight không bắt được lỗi này vì nó gọi proxy qua `docker exec` tới localhost; session Tester sẽ không gọi được proxy. Đã sửa. Chạy lại L0 95/95 và L1 (`eval/results/f31-l1/summary.json`): kết quả như lần đầu (passed 1, defect 1, blocked 2, finding verified, 1 token, không lộ secret, không còn container). Để lỗi này không lọt nữa, `TargetProxy.start` giờ gọi `/__qa__/health` từ một container khác trong mạng campaign (`reachable`), đúng đường session đi; không tới được thì dừng và báo lỗi. Preflight in dòng `proxy: gọi được ...`. L1 chạy lại với bước này: kết quả như trên.
- **29/11, L2** (`python3 eval/harness/f31_l2.py run`, relay, 0,49 USD, 11 phút; `eval/results/f31-l2-mealie/`): Tester LLM thật gọi service qua proxy, không reset, như trên hệ thống đích. Stack Mealie của case eval đóng vai môi trường stg; tài khoản `static` nằm trong file của proxy, `input/` chỉ có tên tài khoản và `X-QA-Account`; area `recipe-comments`, K3 đến K5 (Analyst và Reviewer Sonnet, Tester Haiku).
  - Campaign xong trọn luồng: 19 unit (passed 6, defect 9, inconclusive 3, blocked 1), 9 finding đều verified và Reviewer chấp nhận, gộp thành 3 gốc lỗi (từ chối quyền trả 500; sửa hoặc xóa comment đã xóa trả 500; danh sách comment của recipe thiếu hoặc khác household trả 500). Report: `ws/reports/c01.md`.
  - Proxy: 359 request, Tester dùng cả 4 tài khoản qua header (alice 305, bob 27, limited 23, admin 3), 1 request không chọn tài khoản (401). Không có token trong traffic, `input/`, output session. Verifier chạy lại không reset. Không còn container `qa-`.
  - Chặn ghi: 5 request bị chặn. 4 là PUT hoặc DELETE trên id Tester tự bịa để thử "id không tồn tại": đúng chủ ý, proxy không phân biệt được id bịa với id của người khác; Tester chuyển sang tạo rồi xóa object của mình rồi thử lại, không báo các request bị chặn thành finding. 1 là **chặn sai**: `DELETE` một recipe Tester vừa tạo, vì API trả slug dạng chuỗi JSON trần nên registry không ghi. Đã sửa: registry nhận body là chuỗi hoặc số trần và khóa `slug`; thêm `test_registry_id_tran_va_slug`, 96/96 đạt.
  - **Đạt:** luồng full qua proxy với LLM thật ra finding đã xác minh.
- Test cũ vẫn đạt, `test_no_case_names` đạt. **Tiêu chí 7 đạt.**

## 6. Đánh giá theo phần
- **Chèn tài khoản và làm mới token:** chắc ở mức cơ chế (L0, L1). Chưa thử với auth-server thật: tên trường của token endpoint có thể khác (ví dụ cần `audience`), lệnh đăng nhập cho `service-b` (cookie, CSRF) phải do người chạy viết.
- **Write scope `own`:** dựa vào template path của spec và id lấy từ response tạo (khóa kiểu id, uuid, code, slug; header `Location`; body là id trần). API trả id ở chỗ khác thì object của chính department bị chặn; xem `blocked` trong traffic và thêm `allow_ids` nếu cần. Thử "id không tồn tại" bằng id bịa bị chặn; Tester phải tạo rồi xóa object của mình. Nếu spec cũ hơn bản deploy, path mới rơi vào nhánh đoán id (đoạn có chữ số, dài từ 8 ký tự), có thể bỏ lọt mã ngắn kiểu `STD`. Đây là hướng ít an toàn hơn; nên dùng spec mới nhất.
- **POST lồng dưới object có sẵn** (ví dụ `POST /orgs/{oid}/roles` với Organization thử) bị chặn cho tới khi người chạy thêm id đó vào `allow_ids`. Đây là chủ ý.
- **Bỏ qua proxy:** agent vẫn ra Internet (cần cho API model) nhưng không có thông tin xác thực; ghi chú ở mục 2.6.


## 7. Còn mở
- Dọn dẹp theo registry khi campaign xong (xóa object đã tạo) chưa làm: báo cáo liệt kê object còn lại.
- Giới hạn theo session khi có N session song song (F21).
