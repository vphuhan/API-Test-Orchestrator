# Gitea (bản 1.24.0)

Gitea là dịch vụ lưu trữ Git tự host (repo, issue, pull request, release, tổ chức và team). REST API ở `/api/v1/`, xác
thực bằng header `Authorization: token <token truy cập cá nhân>` (Gitea cũng nhận Basic auth, nhưng các tài khoản thử
dùng token). Đặc tả API là `openapi.json` (Swagger của chính bản này, path đã gắn tiền tố `/api/v1`). Source của bản
đang chạy nằm trong `source/` (thư mục `routers/api/v1/` là các handler REST, `models/` là dữ liệu và quyền). Tài liệu
người dùng của Gitea không nằm trong repo; tài liệu chính thức cho nhánh 1.24 ở https://docs.gitea.com/1.24/ (agent
không truy cập mạng ngoài thì dựa vào spec và source).

## Mô hình quyền
- Người dùng có repo cá nhân; chủ repo mời cộng tác viên (`/repos/{owner}/{repo}/collaborators/{collaborator}`) với
  quyền `read`, `write` hoặc `admin`.
- Tổ chức (org) có team. Team `Owners` có toàn quyền trên org. Team khác có quyền `read`, `write` hoặc `admin` trên từng
  đơn vị của repo (code, issues, pulls, releases, wiki, projects) và chỉ trên các repo được thêm vào team (trừ khi team
  bao gồm mọi repo).
- Repo `private` chỉ người có quyền mới thấy; org có độ hiển thị `public`, `limited` hoặc `private`.
- Issue, pull request, nhãn, milestone, release, nhánh bảo vệ, webhook thuộc repo và theo quyền trên repo đó. Org cũng có
  nhãn riêng dùng chung cho các repo của org.
- Token truy cập có scope (ví dụ `read:repository`, `write:issue`); các token thử có scope `all`.
- Admin site có quyền quản trị toàn hệ thống (`/admin/...`).

## Tài khoản thử
| Tên | Quyền trong dữ liệu mẫu |
| --- | --- |
| admin | admin site |
| alice | chủ org acme (team Owners); chủ repo riêng alice/notes |
| bob | thành viên team readers của acme (chỉ đọc trên acme/api, acme/web); cộng tác viên chỉ đọc trên alice/notes |
| carol | thành viên team developers của acme (ghi trên acme/api, acme/web); chủ org riêng labs |
| dave | không thuộc org nào; chủ repo công khai dave/playground |

## Dữ liệu mẫu
- Org acme (công khai): repo acme/api (riêng), acme/web (công khai), acme/internal (riêng, chỉ team Owners); team
  developers (ghi) và readers (chỉ đọc) trên acme/api và acme/web; một nhãn của org.
- acme/api: nhãn bug và feature, milestone v1.0 (mở) và v0.9 (đóng), hai issue (một có nhãn, milestone, người được giao
  carol, một bình luận), một webhook đang tắt.
- acme/web: một issue của bob, release v1.0.0 và bản nháp v1.1.0, nhánh `main` được bảo vệ (cần một duyệt), nhánh
  `feature-x` và một pull request của carol từ `feature-x` vào `main`.
- Org labs (riêng) của carol với repo labs/secret (riêng). alice/notes (riêng) có một issue. dave/playground (công khai).

Môi trường thử được reset về dữ liệu mẫu trước campaign và trước Verifier.
