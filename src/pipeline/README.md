# pipeline (Mode 2)

Điều phối các giai đoạn quanh agent. Không biết Docker hay nền tảng: chỉ gọi `Backend` (`backend.py`).

| Giai đoạn | Hàm | Việc |
| --- | --- | --- |
| 0 | `prescan` | `kit surface`, `st-scan` (Schemathesis), `authz-matrix`, `lifecycle` |
| 1 | `agent_stage` | phiên agent theo `kit/playbooks/explore.md`; cổng `kit done`, chưa đạt thì nối tiếp phiên với danh sách thiếu (tối đa `max_rounds`) |
| 2 | `postscan`, `chains`, `feedback` | reset, chạy lại `kit test run --all` `rerun_times` lần, ghi test không ổn định vào `postscan.json`; delta debugging (`minimize.py`, lõi `isolation.py`) tìm tiền đề thiếu của test mỗi phát hiện; có vấn đề thì nối tiếp phiên agent một lần với danh sách thiếu |
| 3 | `review_stage` | phiên LLM độc lập, context sạch, ghi `review.json` (accept, reject, return); `return` đưa phát hiện về agent tối đa `max_review_returns` lần |
| 4 | `report` | dựng `report.md` từ phát hiện đã `accept` |

## Chưa làm
- Giai đoạn 2 đã có mã, mới chạy với Backend giả. Cần kiểm trên service thật; cần reset được môi trường.
- Giai đoạn 0: quét docs và route của repo thành mục lục (cần `kit routes`).
- `design-rules.json` do agent đề xuất và người duyệt (DECISIONS 27/11).
- Backend thật cho eval (Docker, proxy, reset) trong `eval/harness/`.
- Giai đoạn 2 cần `kit test run` in dòng bắt đầu bằng `PASS`/`FAIL` (kiểm khi có Backend thật; `_results` đang đoán định dạng).
