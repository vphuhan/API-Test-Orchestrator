# Nhiệm vụ grader: dựng case mới `gitea-eval` cho lượt đánh giá buổi sáng (02/12/2026)

Đọc trước: `CLAUDE.md`, `docs/RUNBOOK.md`, `docs/METRICS.md`, `docs/features/F47-miss-analysis.md` (mục 2.3, 2.5),
`research_notes/new-repo-candidates.md` (Gitea được chọn), toàn bộ `eval/cases/vikunja-eval/` (mẫu case đã chạy được:
`case.yaml`, `env/compose.yml`, `env/init.sh`, `env/fixture.py`, `env/reset.sh`, `env/freeze.sh`, `env/build.sh`,
`env/Dockerfile.planted`, `agent_input/`), `eval/harness/env.py`, `smoke.py`, `upstream_check.py`, `blind_grade.py`,
và cách bạn đã làm lỗi cài sẵn cho Vikunja trong `eval/private/vikunja-eval/` (patch, oracle, card, kiểm hai chiều).
Hạn chót: 08:00. Ghi tóm tắt sau mỗi phần vào outbox (ghi đè).

Session phát triển và agent chưa từng thấy Gitea. Không chạy agent (`qadept_run.py` mode claude) trên case này.

## A. Chọn cặp phiên bản
- Bản lỗi và bản vá đều có image chính thức (`gitea/gitea:<tag>` hoặc ghcr). Chọn cửa sổ đủ rộng để có ít nhất 20 bản
  sửa lỗi phía API (quyền org, team, repo, collaborator, issue, label, milestone, release, branch protection, token
  scope, validation, trạng thái), nhưng API giữa hai bản không đổi nhiều (ít route bị đổi tên hoặc xóa). Đề xuất xét
  vài minor release liên tiếp (ví dụ một bản 1.2x.0 tới bản vá mới nhất của 1.25), không chỉ một bản patch.
- Ghi lý do chọn và số bản sửa lỗi API ước tính vào `eval/private/gitea-eval/README.md`.

## B. Case chạy được
- `eval/cases/gitea-eval/`: `case.yaml` (cổng proxy riêng, ví dụ 19053; `upstream_check` đổi image qua biến), compose
  (Postgres hoặc SQLite, mạng svc internal như Vikunja), init và fixture qua API: ít nhất 4 tài khoản (admin site, chủ
  org, thành viên team chỉ đọc, người ngoài), 2 org, team có quyền khác nhau, repo public và private, issue, label,
  milestone, release, collaborator; token dài hạn cho mỗi tài khoản trong `accounts`; reset bằng DB template.
- `agent_input/`: `service.md` (mô tả ngắn, cách xác thực, tài khoản và vai trò, không nói gì về lỗi) và spec OpenAPI
  (Swagger của Gitea ở `/swagger.v1.json`, chuyển sang OpenAPI 3 nếu harness cần, như Vikunja).
- `source/`: source đúng bản lỗi (gồm `docs/` nếu repo có), không có `.git`. Source không đưa vào git (như Vikunja).
- Smoke: `python3 eval/harness/smoke.py --case gitea-eval` đạt (ghi mục nào không áp dụng và vì sao).
- RAM: đo `docker stats` khi chạy fixture; phải dưới 1,5 GB.

## C. Khoảng 30 lỗi cài sẵn
- Theo danh mục defect class chung, trải K1 đến K7: K3 khoảng 6, K4 khoảng 6, K5 khoảng 5, K6 khoảng 5, K2 khoảng 4,
  K7 khoảng 2, K1 khoảng 2. Trên ít nhất 6 vùng chức năng. Thay đổi nhỏ, giống lỗi thật; không chạm code của các bản sửa
  lỗi upstream đã chọn ở phần D.
- Patch, `source/` đã áp patch, image `m2-gitea-planted:<tag>`, oracle `eval/private/gitea-eval/oracle/oracle.py`
  (giao diện như Vikunja), bug card `planted-cards.json` có `repro`, kiểm hai chiều trên image cài lỗi và image gốc.

## D. Catalog upstream
- Từ changelog và diff giữa hai bản, viết card cho các bản sửa lỗi phía API có `repro` FAIL trên bản lỗi gốc và PASS trên
  bản vá (dùng cách của `upstream_check.py` hoặc công cụ bạn đã dùng cho Vikunja). Mục tiêu ít nhất 15 card qua kiểm.
  Card vào `eval/private/gitea-eval/catalog/upstream-cards.json`.

## E. Tóm tắt (`eval/results/grader/gitea-case.md`, chỉ số đếm)
Cặp phiên bản, số lỗi cài sẵn theo aspect, số qua kiểm hai chiều, số card upstream qua kiểm, smoke, RAM, việc còn lại
cho session phát triển (ví dụ thêm `blind_grade.ORACLE`). Không tên lỗi, path, tên trường, giá trị.
