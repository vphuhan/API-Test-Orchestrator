# F24. Progress report, coverage ledger, cost ledger

Trạng thái: kiểm · Mốc: W4 · Kiến trúc liên quan: `docs/arch/10-observability-eval.md` mục 2 đến 4, `docs/tech/01-code-layout.md` (`coverage.py`, `cost.py`)

## 1. Mục tiêu
Người đọc và người gỡ lỗi cần biết department đã phủ tới đâu và tiền đi về đâu, không phải tự truy vấn ledger. Trước F24, campaign report chỉ có ma trận unit và bảng session; chi phí theo area, chi phí mỗi finding, phần mất vào session lỗi và độ phủ theo operation phải đếm tay (ví dụ `notes/REPORT-3011.md`). Progress report ở mỗi budget checkpoint (`arch/10` mục 4) chưa có.

## 2. Thiết kế
### 2.1. Coverage ledger (`src/qadept/report/coverage.py`)
- Ma trận area × aspect, đếm unit theo trạng thái.
- Theo operation: có ít nhất một 2xx trong traffic; số request của agent (bỏ traffic của Scanner và probe theo User-Agent, như `eval/harness/process_metrics.py`); có ít nhất một unit đã kết luận (unit operation, hoặc unit resource phủ path).
- Traffic: `ws/proxy/log/traffic.jsonl` ở bản giao, hoặc `traffic.jsonl` cạnh `ws` trong harness eval. Không có traffic thì chỉ báo phần unit.

### 2.2. Cost ledger (`src/qadept/report/cost.py`)
- Tổng, theo role, theo area, mỗi unit đã kết luận, mỗi finding được chấp nhận, phần mất vào session có mã thoát khác 0.
- Area của session lấy từ `units` của task: id unit (Tester), id area (Analyst, vòng hai, clarify), id finding (Reviewer). Task nhiều area chia đều theo số mục mỗi area.
- Đơn vị USD của relay. Subscription (phút, số session) để F27.

### 2.3. Progress report (`src/qadept/report/progress.py`)
- Độ phủ, finding mới từ lần báo trước, chi phí, sự cố môi trường (lease hết hạn, campaign tạm dừng, event của circuit breaker khi có F20), câu hỏi mới chờ người.
- Mỗi lần báo ghi event `progress.reported` (chỉ ghi) với seq tới đâu; lần sau chỉ tính phần sau seq đó.
- Ghi `ws/reports/<campaign>-progress-NN.{md,json}`.
- Lệnh `qadept progress --config`; budget checkpoint của F22 gọi cùng hàm.
- `qadept coverage --config [--json]`: coverage và cost, không ghi event.
- Campaign report thêm mục 10 "Độ phủ operation và chi phí".

## 3. Tiêu chí xong
1. L0: ma trận, 2xx và request của agent tách khỏi Scanner, operation đã kết luận; cost theo role, area (không còn phần "không gắn area" khi task có unit, area hoặc finding), session lỗi; progress lần hai chỉ tính phần mới; rebuild ledger giữ được event mới; campaign report có mục 10.
2. Chạy trên ledger thật (bản chép `f41-cal-1`, 0 token): số khớp đếm tay ở `sessions` (tổng USD), coverage có traffic.
3. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/report/coverage.py`, `cost.py`, `progress.py`: mới.
- `src/qadept/report/reporter.py`: mục 10.
- `src/qadept/cli.py`: `progress`, `coverage`.
- `src/qadept/ledger/events.py`: event `progress.reported`.
- `tests/test_f24_progress.py`: 4 test.

## 5. Kiểm thử
- **01/12, L0** (0 token): 4 test mới đạt; cả bộ ở mục dưới. Lần chạy đầu trên ledger thật cho 3,47/4,28 USD vào "không gắn area" vì task Analyst ghi id area và task Reviewer ghi id finding vào `units`; đã sửa cách gắn area, thêm kiểm vào test.
- **01/12, ledger thật** (bản chép `f41-cal-1` trong scratchpad, 0 token): tổng 4,28 USD khớp `SUM(cost_usd)` (47 session), mất vào session lỗi 0,62 USD; theo role Analyst 2,42, Reviewer 1,05, Tester 0,81; theo area 0,43 đến 1,12 USD; 0,023 USD mỗi unit đã kết luận (189), 0,095 USD mỗi finding được chấp nhận (45). Coverage: 41/41 operation có 2xx và có unit kết luận. Progress lần một 51 finding mới, lần hai 0. **Tiêu chí 1, 2 đạt.**

## 6. Đánh giá theo phần
- Coverage và cost: chạy đúng trên dữ liệu thật. Chia chi phí task nhiều area theo số mục là ước lượng.
- Progress report: chưa có checkpoint tự động; nối vào Dispatcher ở F22.

## 7. Còn mở
- Độ phủ code (`coverage.py` nạp vào service) chỉ trong eval, chưa làm.
- Đơn vị subscription (phút, số session) để F27.
