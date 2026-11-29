# Tiến độ đêm 29/11 sang 30/11/2026

Kế hoạch: `notes/NIGHT-PLAN-3011.md`. Chi phí LLM cộng dồn (relay): xem dòng "Tổng chi" ở mỗi mốc. Trần 50 USD.

## Tóm tắt (viết lúc 8h)
(chưa có)

## Nhật ký
- **02:15** Bắt đầu. Trước đó trong tối: F33, F34, F35 (merge `develop` và `main`), đóng gói (`scripts/setup.sh`), F17 và F18 đã build và kiểm 0 token (`f17-l1`: 4 finding Scanner xác minh, 13 triage unit; Scanner chỉ chạm 1/9 operation có lỗi của `f35-l2`). Tổng chi đêm nay: 0 USD (lượt `f35-l2` 2,11 USD chạy trước khi bắt đầu kế hoạch).
- **02:20** F23 human queue bản gọn xong (L0 117/117): `qadept queue`, `qadept decide`; câu trả lời ghi `input/decisions.md` làm nguồn kỳ vọng. Trên `f35-l2`: 22 unit thiếu kỳ vọng gom thành 7 câu hỏi. Lượt `f17-l2` (Scanner với Tester thật) đang chạy nền. Tổng chi: chưa tính (chờ `f17-l2`).
- **02:24** F22 intake bản gọn xong (L0 121/121): `qadept intake` ra test brief, `qadept brief approve`, `qadept run --brief`. Thử 3 yêu cầu trên Mealie qua relay: 0,27 USD, brief chọn đúng phạm vi khi yêu cầu cụ thể, rộng khi mơ hồ (tự hỏi lại dev). Sửa prompt: nguồn `code`, `area-map`. Tổng chi đêm: 0,27 USD cộng `f17-l2` đang chạy.
- **02:28** Việc 3 (phần không cần research): case `vampi-eval` (VAmPI, lỗi bảo mật công bố, bản vá đối chứng `vulnerable=0`); F37 `kit cross-account` (bắt được BOLA đọc `secret` trên bản lỗi, 404 trên bản vá) và `kit mass-assign`. Research nguồn (OWASP API Top 10, ASVS, WSTG, CWE, tool, paper) đang chạy bằng subagent.
- **02:31** Việc 4: F38 UI tối thiểu `qadept serve` (stdlib, phong cách prototype v2-qc): campaign, finding, unit, human queue, test brief; kiểm trên trình duyệt với ledger `f35-l2` (trả lời câu hỏi, duyệt brief ghi vào ledger). L0 124/124.
- **02:33** Khi rảnh 1: `blind_grade.py --mechanical-only` (0 token, chỉ in số đếm). Lỗi cài sẵn kích hoạt: `w1-l2c` 2 (1 chính), `f35-l2` 2 (2 chính), `f17-l1` 1. Tiêu chí 4 của F35 đạt.
- **02:36** Khi rảnh 6: F39 `qadept cleanup` (dọn object department tạo trên target, chọn từ traffic, không từ registry vì registry có cả id người dùng). Dry-run trên `f31-l2-mealie`: 87 object. Kiểm upstream 4 finding Scanner `f17-l1`: 1 đã được sửa ở v3.31.0. RUNBOOK mục 5b. Lượt `f17-l2` và lượt nền VAmPI `f36-vampi-base` đang chạy; research đang chạy.
- **02:38** Khi rảnh 7, 8: F21 chạy song song N session (`budget.max_parallel`, Tester chờ Analyst cùng area, ngân sách tính cả session đang chạy), F25 phần 1 `qadept retest` (chạy lại test finding cũ trên bản mới, 0 token). L0 130/130. Chưa đo lượt thật cho cả hai.
- **02:45** Vướng: Docker hết dải địa chỉ cho mạng mới ("all predefined address pools have been fully subnetted", 32 mạng; 8 mạng không còn container chạy nhưng thuộc repo cũ hoặc dự án khác nên không xóa). Hệ quả: chỉ chạy được hai lượt eval cùng lúc. Superset dời tới khi `f17-l2` hoặc lượt VAmPI xong. Lần đầu chạy VAmPI hỏng cũng vì lý do này.
- **02:47** Việc 3: research xong (`research_notes/aspects/` K3 đến K8, sources, tools-and-papers; OWASP API Top 10 2023, ASVS 5.0, WSTG, CWE, RESTler, Schemathesis, BolaRay, BOLABuster). Skill K3 đến K8 viết trên branch `feature/F36-aspect-skills` (tiếng Anh, không tên riêng của case; lệnh `kit` trong skill đúng cú pháp). Chờ lượt nền VAmPI xong để chạy lượt có skill. Thêm: `upstream_check.py` dùng được cho case khác Mealie, `score_vampi.py`, analysis report HTML, UI tự tải lại, F39 tự dọn cuối campaign, sửa lỗi F21 (Analyst hết lượt chặn Tester). Tổng chi tới giờ khoảng 1,9 USD.
