# F38. UI web cho luồng qadept (bản tối thiểu)

Trạng thái: kiểm (bản tối thiểu) · Mốc: Việc 4 đêm 30/11 · Kiến trúc liên quan: `docs/arch/04-human-in-the-loop.md` mục 3 (bản đầu dùng CLI, web để sau), `docs/arch/12-entry-points.md`

## 1. Mục tiêu
- Report HTML (F32, F33) chỉ xem một campaign, tĩnh. Người dùng cần một chỗ xem các campaign, tiến độ unit, finding, và làm các việc của người: duyệt test brief (F22), trả lời human queue (F23).
- Repo cũ `API Test Orchestrator` có prototype `prototype/v2-qc` (HTML, JS tĩnh, phong cách kiểu Notion) được `src/orchestrator/web.py` (FastAPI) phục vụ kèm JSON API. Bản cũ tổ chức theo user story, ticket, Task QC; luồng mới theo campaign, brief, area, work unit, finding, decision.

## 2. Thiết kế
### 2.1. Giữ và đổi so với prototype
| Phần | Giữ | Đổi |
| --- | --- | --- |
| Stack | Trang tĩnh HTML, JS thuần, không build | Phục vụ bằng `http.server` của Python chuẩn thay FastAPI (qadept không thêm phụ thuộc) |
| Giao diện | Bảng màu, tag bo tròn, sidebar, khối thuộc tính, tab (chép phần CSS dùng được từ `styles.css`) | Bỏ font tải từ Google (dùng font hệ thống, chạy được không cần mạng) |
| Điều hướng | Hash route, sidebar | Mục sidebar: Campaign, Câu hỏi chờ người, Test brief |
| Dữ liệu | JSON API, trang gọi `fetch` | API đọc ledger (chỉ đọc) và gọi hàm của qadept cho hai thao tác ghi |

Chép phần dùng được sang repo này; không import từ repo cũ.

### 2.2. Màn
- **Campaign** (`#/`): danh sách campaign (mục tiêu, trạng thái, brief, chi phí, số unit, số finding theo F33).
- **Trang campaign** (`#/c/<id>/<tab>`): khối thuộc tính (mục tiêu, trạng thái, thời gian, chi phí, brief); tab:
  - Tổng quan: ô số liệu, bảng độ phủ area × aspect.
  - Finding: lỗi logic trước, 5xx theo nhóm và `reach` (dùng lại `kind.py`, `repro.py`); bấm vào finding xem bước tái hiện, response, lệnh `curl` (dùng lại dữ liệu của F32).
  - Unit: lọc theo area, aspect, trạng thái; ghi chú kết luận.
  - Session: role, task, chi phí.
- **Câu hỏi chờ người** (`#/queue`): decision mở, ô trả lời, nút Gửi (gọi `answer` của F23).
- **Test brief** (`#/briefs`): brief nháp và đã duyệt; nút Duyệt (gọi `approve` của F22).

### 2.3. Lệnh và API
- `qadept serve --config <cfg> [--port 8780]`, chỉ nghe `127.0.0.1`.
- `GET /api/campaigns`, `GET /api/campaign/<id>`, `GET /api/queue`, `GET /api/briefs`, `POST /api/decide` (`{id, answer, by}`), `POST /api/brief/approve` (`{id, by}`).
- Không có logic nghiệp vụ trong UI: số liệu tính ở Python bằng các hàm có sẵn của report.

## 3. Tiêu chí xong
1. `qadept serve` trên workspace của `f35-l2` mở được trong trình duyệt: danh sách campaign, trang campaign có đủ 4 tab, finding mở ra thấy bước tái hiện và lệnh `curl`.
2. Trên bản chép ledger: trả lời một decision và duyệt một brief qua UI, ledger ghi đúng event.
3. L0 cho API (dữ liệu JSON đúng, thao tác ghi kiểm đầu vào); test cũ đạt.

## 4. Thay đổi code
- `src/qadept/ui/api.py` (mới): `campaigns`, `campaign` (unit, độ phủ, finding theo F33 kèm bước tái hiện, response, lệnh tái hiện của F32), `queue`, `briefs`, `decide`, `approve_brief`.
- `src/qadept/ui/server.py` (mới): `http.server` chuẩn, chỉ `127.0.0.1`, file tĩnh không thoát khỏi thư mục `static`.
- `src/qadept/ui/static/` (mới): `index.html`, `styles.css` (bảng màu, tag, khối thuộc tính, tab chép từ `prototype/v2-qc/styles.css` của repo cũ, bỏ font tải từ mạng), `app.js` (hash route, 4 màn).
- `src/qadept/cli.py`: `qadept serve --config <cfg> [--port]`; `pyproject.toml`: đóng gói `ui/static`.
- `tests/test_f38_ui.py` (mới, 3 test).

## 5. Kiểm thử
- **30/11, L0** (0 token): 124/124 đạt. JSON của campaign có ba phần finding và lệnh tái hiện; `decide` từ chối câu trả lời rỗng; duyệt brief; server trả JSON, trang chính, path `..` không thoát `static`, POST thiếu trường trả 400. **Tiêu chí 3 đạt.**
- **30/11, trình duyệt** trên bản chép ledger `f35-l2` cộng 7 decision và 3 brief của `f22-intake`: danh sách campaign; trang campaign 4 tab; tab Finding có ba phần (lỗi logic 5 nhóm, 5xx 6 nhóm, chưa xác minh 3 nhóm), bấm dòng mở chi tiết có bước tái hiện, response và lệnh tái hiện; sidebar đếm 7 câu hỏi, 3 brief. Trả lời Q002 qua UI: ledger `resolved` (người trả lời `ui`), `input/decisions.md` có câu trả lời; gửi lại bị từ chối (400). Duyệt B001 qua UI: `approved`. **Tiêu chí 1, 2 đạt.**

- **30/11, campaign đang chạy** (`f17-l2`, workspace thật, chỉ đọc): trang campaign hiện trạng thái `running`, 118 unit, độ phủ cập nhật; thêm tự tải lại mỗi 15 giây khi campaign còn chạy, và dòng Retest (F25) trong chi tiết finding.

## 6. Đánh giá theo phần
- **Xem:** đủ cho campaign đã chạy; chưa tự tải lại khi campaign đang chạy.
- **Thao tác của người:** trả lời câu hỏi và duyệt brief chạy được; tạo campaign và intake vẫn phải dùng CLI.
- **Giao diện:** giữ phong cách prototype, bố cục gọn hơn (không có chat, không có Tracker).

## 7. Còn mở
- Tạo campaign và chạy intake từ UI (cần chạy nền session dài).
- ~~Theo dõi tiến độ trực tiếp~~: tự tải lại mỗi 15 giây (30/11).
