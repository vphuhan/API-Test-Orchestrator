# F36. Bộ skill theo aspect cho Tester (K3 đến K8), có nguồn

Trạng thái: thiết kế · Mốc: Việc 3 đêm 30/11 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1 (aspect), `docs/arch/09-quality.md`

## 1. Mục tiêu
- Prompt Tester (F35) mô tả mỗi aspect bằng vài dòng. Lỗi tìm được phụ thuộc Tester tự nghĩ ra ca kiểm; các ca chuẩn của ngành (BOLA, BFLA, mass assignment, chuyển trạng thái bị cấm, chạy đua) không được dặn có hệ thống.
- Cần một bộ hướng dẫn theo aspect dựa trên nguồn công nhận (OWASP API Security Top 10 2023, ASVS, WSTG, CWE) và cách các tool, paper kiểm tự động, không dựa trên case thử nào.

## 2. Thiết kế
### 2.1. Research (đã làm, `research_notes/aspects/`)
Mỗi aspect một file ghi nguồn có trích dẫn; `sources.md` liệt kê nguồn; `tools-and-papers.md` tóm tắt oracle của từng tool và giới hạn.

### 2.2. Skill trong kit
`src/agent_kit/skills/K3.md` đến `K8.md`, mỗi file:
- **Khi nào áp dụng** và phân biệt với aspect gần nó (K3 và K4, K5 và K6).
- **Dựng dữ liệu:** hai tài khoản cùng vai trò, hai vai trò, hai tenant; object của chủ do chính test tạo.
- **Checklist ca kiểm**, mỗi ca một dòng, có mã nguồn (ví dụ OWASP API1:2023, CWE-639).
- **Oracle:** response hay trạng thái nào chứng minh lỗi; luôn đọc lại dữ liệu của chủ sau request bị từ chối.
- **Báo nhầm hay gặp** và cách tránh (403 hay 404 đều có thể đúng; tài nguyên công khai theo thiết kế; spec cũ).
- **Công cụ:** `kit cross-account`, `kit mass-assign` (F37), `kit scenario`.
- **Nguồn**, trỏ về `research_notes/aspects/sources.md`.

Không mang tên trường, path hay giá trị của Mealie, Superset hay VAmPI.

### 2.3. Nối vào Tester
Prompt Tester: trước khi kết luận unit của một aspect, đọc `/kit/skills/<aspect>.md`. Task không đổi (kit đã mount ở `/kit`).

### 2.4. Đo
Có skill so với không skill (prompt F35, không có dòng đọc skill), cùng area, mỗi bên một lượt:
- **VAmPI** (`eval/cases/vampi-eval`, lỗi công bố, bản vá `vulnerable=0`): số lỗi công bố bị phát hiện và số finding FAIL trên bản lỗi, PASS trên bản vá.
- **Mealie** (3 area như `f35-l2`): lỗi logic accepted, số đã được upstream sửa.
- Không tune skill theo kết quả trên hai case này; sửa skill chỉ khi lỗi chung (sai cú pháp lệnh, hướng dẫn mâu thuẫn).

## 3. Tiêu chí xong
1. Sáu skill có đủ các mục ở 2.2, mỗi ca kiểm có nguồn; không có tên riêng của case (kiểm bằng grep).
2. Lệnh `kit` trong skill đúng cú pháp (`KIT_PARSE_ONLY`).
3. Lượt đo trên VAmPI và Mealie có số so sánh; ghi kết quả kể cả khi không tốt hơn.
4. Test cũ đạt.

## 4. Thay đổi code
(điền khi build)

## 5. Kiểm thử
(điền khi kiểm)

## 6. Đánh giá theo phần

## 7. Còn mở
