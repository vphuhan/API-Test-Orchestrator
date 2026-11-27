# Thiết kế sơ bộ Mode 2 (chờ duyệt)

## 1. Đầu vào của agent
- `/work/repo`: source của dự án đúng bản build (Mealie v3.0.0), chỉ đọc, không có `.git`. Gồm code, tests, docs, migration của upstream.
- `/work/input/service.md`: địa chỉ qua proxy và tài khoản thử.
- Không có spec đưa sẵn. Agent tự gọi `GET /openapi.json` của service hoặc tự dựng endpoint từ route trong source. **Runner phải để proxy cho đường này đi qua**, và các lệnh kit cần `/work/input/openapi.json` (surface, st-scan...) thì runner tải về lúc khởi động, ghi traffic đánh dấu nội bộ.
- `/work/out`: nơi agent ghi kết quả.
- Agent không thấy: `eval/private/`, `eval/cases/*/env`, bản vá, bản fixed.

## 2. Môi trường cô lập
Container `bench-agent` (Dockerfile.agent) chạy Claude Code:
- mạng nội bộ, chỉ tới proxy (proxy ghi toàn bộ traffic, `eval/harness/proxy.py`); service và DB nằm trong mạng `svc` internal như cũ;
- không Docker socket, không internet ngoài đường gọi model;
- agent chỉ gọi bản **lỗi** (v3.0.0 không overlay). Bản vá chỉ phía chấm dùng.

## 3. Ba điều kiện đo (cùng 32 lỗi)
| | Source | Kit |
| --- | --- | --- |
| A | không (có spec) | không (mốc eval-v1: 3/11 nhóm chính) |
| B | có | không |
| C | có | có (lõi tất định + oracle) |

Trục thêm (chưa quyết): chặn `/openapi.json` trên proxy để mô phỏng dự án không có spec, đo xem agent tự dựng endpoint từ source đạt đến đâu.

## 4. Cách đo

Rút từ note 11 (đo 4 tầng, 22/11) của repo cũ; chỉ giữ tầng 1, 3, 4. Tầng 2 (mutation score) đã tạm bỏ từ 23/11. Cách chấm vi sai ở `eval/docs/14-cham-vi-sai-co-lap.md`.

| Tầng | Câu hỏi | Độ đo | Vai trò |
| --- | --- | --- | --- |
| 1. Phạm vi | Agent đi được tới đâu? | Tỷ lệ operation có ít nhất một 2xx (từ traffic, `process_metrics.py` đã có); độ phủ code line và branch của service | Chẩn đoán, không dùng để đạt/không đạt |
| 3. Lỗi thật | Agent tìm được bao nhiêu lỗi thật, báo đúng tới đâu? | Số lỗi thật khác nhau (gộp trùng theo endpoint, nhóm status, nguyên nhân); độ chính xác = lỗi thật / phát hiện đã xác nhận (quá 30 thì mẫu 30) | Độ đo chính |
| 4. Lỗi chọn sẵn | Có bắt được 32 lỗi đã biết không? | Chạm, kích hoạt, báo đúng; tách theo nhóm chính/thách thức và mức tài liệu rõ, mơ hồ, không nêu | Kiểm tra cuối, không dùng để tune |

Chỉ số quá trình (`process_metrics.py`) đi kèm mọi lượt để tìm khâu tụt.

**Tầng 1, phần độ phủ code:** đo bằng `coverage.py` nạp vào tiến trình Mealie, chỉ tính module xử lý API (routes, services, schema, repos, core/security). Công cụ này (lệnh `coverage` của `mutation.py` và khối `coverage` trong `case.yaml`) đã bỏ khi làm sạch, còn ở repo cũ; cần phục hồi nếu muốn đo. Với Mode 2 độ phủ code đáng giá hơn: so phần code agent đã chạm với phần code nó đã đọc.

**Tầng 3, bước xác nhận:** phiên chấm không biết phát hiện thuộc điều kiện nào (A/B/C), chạy lại request trên bản sạch, đối chiếu spec, docs, code; xếp: lỗi thật, lệch tài liệu, thiết kế (không phải lỗi), không tái hiện được. Lỗi trùng với 32 lỗi chọn sẵn vẫn tính là lỗi thật. Phiên chấm chưa viết.

**Quy trình:** chạy khô, đóng băng (tag git), chạy hết công suất, chấm, review chống overfit (kit và prompt không mang tên trường, path hay giá trị riêng của Mealie). Mỗi điều kiện đo 1 vòng trước, nhiều vòng khi anh duyệt.

**Mốc so sánh:** Schemathesis chạy hết sức, không giới hạn 60 giây, là mốc không phải agent mạnh nhất đã đo trên Mealie. Điều kiện A của ta tương ứng mốc agent không source.

## 5. Delta debugging thuộc pipeline

Thu gọn một chuỗi request gây lỗi về chuỗi ngắn nhất vẫn gây lỗi. Là bước tất định, không tốn token, nên thuộc giai đoạn 2 của pipeline (docs/04 mục 9.1), không phải tool của agent. Agent không có `kit reset`: reset làm mất trạng thái đang dùng, đụng subagent chạy song song, tốn thời gian và là quyền lên môi trường.

Kết quả đi hai hướng:
- **Chuỗi tối thiểu gắn vào phát hiện:** sản phẩm giao cho người dùng (3 request gây lỗi, không phải 30).
- **Phản hồi cho agent:** test không tái hiện từ trạng thái reset thì pipeline thu gọn ra tiền đề thiếu ("thiếu bước X") và nối tiếp phiên agent qua `continue.md`. Không để phát hiện thật bị loại chỉ vì test thiếu tiền đề.

Mã dùng chung với chấm eval: lõi ở `src/pipeline/isolation.py` (pipeline dùng qua `minimize.py`), `eval/harness/isolate.py` chỉ còn `DockerBackend` và nạp lại lõi.

**Rủi ro lớn nhất:** ở dự án thật có thể không có cách reset môi trường (môi trường test dùng chung). Khi đó giai đoạn 2 chỉ chạy lại được trên object do chính test tạo, và thu gọn chuỗi phụ thuộc trạng thái không làm được. Cần hỏi nền tảng.

**Cổng `kit done`** kiểm heuristic trên file test (không nhắc object do lượt này tạo, lần chạy gần nhất là FAIL) để agent sửa sớm; giai đoạn 2 mới là bằng chứng (reset thật).
