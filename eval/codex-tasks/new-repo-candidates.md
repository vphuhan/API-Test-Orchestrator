# Nhiệm vụ Codex: chọn ứng viên repo mới cho lượt đánh giá buổi sáng, 02/12/2026

Bạn là trợ lý nghiên cứu. Chỉ GHI file `research_notes/new-repo-candidates.md`. Không sửa file khác, không commit.
Không đọc `eval/private/`, `eval/results/`. Tiếng Việt, giọng trang trọng, không em dash.

Bối cảnh: dự án kiểm thử REST API bằng agent (đọc `CLAUDE.md`, `docs/METRICS.md`, `docs/RUNBOOK.md`). Cần một service
mã nguồn mở MỚI (không phải Mealie, Superset, VAmPI, Vikunja, NetBox) để: dựng case Docker, cài khoảng 30 lỗi đa dạng
aspect K1 đến K7 (`docs/arch/05-work-and-state.md`), và đo upstream fixed bug (bản lỗi là một release, bản vá là
release sau có nhiều bản sửa lỗi API).

Tiêu chí (chấm từng tiêu chí 0 đến 2, có bằng chứng và đường dẫn):
1. Maintain tích cực: release đều trong 12 tháng gần nhất, nhiều commit hoặc PR sửa lỗi phía API giữa hai release gần
   nhau (ước số lượng bản sửa lỗi liên quan API, quyền, validation, trạng thái).
2. Image Docker chính thức cho từng release (tag theo phiên bản), dựng bằng docker compose, chạy được với RAM dưới 1,5 GB.
3. REST API có OpenAPI hoặc Swagger lấy được (file trong repo hoặc endpoint).
4. Nhiều user, role hoặc tenant, quan hệ giữa object, object có trạng thái (đủ chỗ cho K3 đến K7).
5. Có tài liệu người dùng trong repo để agent suy ra hành vi đúng.
6. Ngôn ngữ backend dễ cài lỗi bằng patch và build lại image (Python, Go, PHP, Node, Java đều được; ghi thời gian build ước).
7. DB reset được (Postgres, MySQL, SQLite), fixture dựng qua API được.

Ứng viên tối thiểu: Immich, Paperless-ngx, Kimai, Baserow; thêm 2 đến 4 ứng viên bạn thấy hợp (ví dụ Gitea, Plane,
Directus, Wallabag, Grocy, Firefly III, Actual, Linkding). Dùng thông tin công khai (GitHub, docs); nếu không truy cập
mạng được thì dùng hiểu biết sẵn có và ghi rõ mức chắc chắn.

Đầu ra: bảng điểm, đề xuất 1 lựa chọn chính và 1 dự phòng, cặp phiên bản (bản lỗi, bản vá) đề xuất cho từng lựa chọn,
rủi ro khi dựng case, và danh sách khoảng 10 vùng chức năng giàu lỗi tiềm năng (chỉ tên vùng chức năng, không lỗi cụ thể).
Kết thúc: in đường dẫn file và 3 dòng tóm tắt.
