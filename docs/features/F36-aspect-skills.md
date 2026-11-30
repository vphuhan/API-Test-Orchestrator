# F36. Bộ skill theo aspect cho Tester (K3 đến K8), có nguồn

Trạng thái: kiểm, **không đạt**: chưa merge (branch `feature/F36-aspect-skills`) · Mốc: Việc 3 đêm 30/11 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 1 (aspect), `docs/arch/09-quality.md`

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
- `src/agent_kit/skills/README.md`, `K3.md` đến `K8.md` (mới): khi nào áp dụng, dựng dữ liệu, ca kiểm, oracle, báo nhầm hay gặp; mã nguồn OWASP, ASVS, WSTG, CWE, RFC trong ngoặc.
- `src/qadept/roles/prompts/tester.md`: đọc skill của aspect trước khi kết luận unit đầu tiên của aspect đó.

## 5. Kiểm thử
- **30/11, tĩnh** (0 token): không có tên riêng của Mealie, Superset, VAmPI trong skill (grep); ba lệnh `kit` trong skill đúng cú pháp (`KIT_PARSE_ONLY`). **Tiêu chí 1, 2 đạt.**
- **30/11, VAmPI, mỗi bên một lượt** (2 area `users`, `books`; Analyst Sonnet, Tester Haiku, Reviewer Sonnet; aspect K3 đến K6; chấm bằng `upstream_check.py` với bản vá `vulnerable=0` và `score_vampi.py`, 0 token):

  | | Không skill (`f36-vampi-base`) | Có skill (`f36-vampi-skill`) |
  | --- | --- | --- |
  | Chi phí | 0,76 USD | 0,69 USD |
  | Finding accepted | 14 (10 logic) | 13 (10 logic) |
  | PASS trên bản vá | 7/14 | 7/13 |
  | Finding ở operation của lỗi công bố | 6 | 7 (trước khi lọc theo bản vá: 10) |
  | Lỗi công bố phát hiện (9) | 2: V3 BOLA, V5 lộ dữ liệu qua debug | 2: V1 SQL injection, V3 BOLA |

  Lượt lặp nền (`f36-vampi-base-rep`, không skill, song song 2, 0,75 USD): 13 accepted, 6 PASS trên bản vá, **3/9** lỗi công bố (V1, V3, V5). Hai lượt nền 2/9 và 3/9, có skill 2/9: dao động khoảng một lỗi, VAmPI không phân biệt được hai cấu hình.

  Chưa thấy khác biệt rõ: cùng 2/9, khác lỗi. Có skill thì nhiều finding nằm ở operation của lỗi công bố hơn (10 so với 6), nhưng 3 cái (đăng nhập, email) vẫn FAIL trên bản vá nên không tính. Một lượt mỗi bên chỉ là tín hiệu.

- **30/11, Mealie, mỗi bên một lượt** (3 area như `f35-l2`, cùng model, aspect K3 đến K6; lượt có skill chạy `--parallel 2`; chấm bằng `upstream_check.py` v3.31.0 và `blind_grade.py --mechanical-only`, 0 token):

  | | Không skill (`f35-l2`) | Có skill (`f36-mealie-skill`) |
  | --- | --- | --- |
  | Chi phí, thời gian | 2,11 USD, 56 phút (tuần tự) | 2,03 USD, khoảng 25 phút (2 song song) |
  | Unit | 109 | 101 |
  | Finding accepted (logic) | 24 (8) | 22 (7) |
  | **Đã được upstream sửa** (logic) | **12 (5)** | **6 (2)** |
  | Lỗi cài sẵn kích hoạt (chính) | 2 (2) | 2 (2) |

  Lượt có skill có ít lỗi thật chứng minh được hơn (6 so với 12). Lượt lặp không skill `f35-l2-rep` (cũng chạy song song 2): 25 accepted, 12 đã sửa (logic 6), nên chênh lệch không do chạy song song mà do skill. **Tiêu chí 3: có số, kết quả không tốt hơn.**

- **30/11, bản skill ngắn** (branch `research/F36-short-skills`: mỗi skill chỉ giữ tiêu đề, nguồn, Oracle, False positives; 131 dòng cho cả sáu; Mealie 3 area như trên, song song 2): `f36-mealie-short` 2,19 USD, 28 accepted (14 logic), **15 đã được upstream sửa (logic 9)**, lỗi cài sẵn kích hoạt 1 (1 chính). So với không skill 12 và 12 (logic 5, 6), skill dài 6 (logic 2). Lượt lặp `f36-mealie-short-rep` (2,08 USD): 20 accepted (6 logic), **10 đã sửa (logic 3)**. Hai lượt bản ngắn 15 và 10 (trung bình 12,5), ngang không skill: dao động giữa hai lượt cùng cấu hình (5 lỗi thật) lớn hơn chênh lệch giữa hai cấu hình.

## 6. Đánh giá theo phần
- **Nội dung skill:** có nguồn, chung, không tên riêng của case.
- **Tác dụng:** trên VAmPI hòa (2/9 lỗi công bố mỗi bên, khác lỗi); trên Mealie kém hơn (lỗi thật 6 so với 12). Giả thuyết: skill dài làm Tester Haiku tốn lượt đọc và trải rộng ca kiểm (nhiều ca chung) thay cho bám luật cụ thể của unit; cần đo lặp và thử bản skill ngắn (chỉ oracle và báo nhầm) trước khi kết luận.
- **Quyết định (30/11, Claude chọn khi anh vắng):** không merge bản dài (kém hơn rõ: 6 so với 12 và 12) và bản ngắn (ngang không skill, chưa đáng thêm). Giữ hai branch và research để đo thêm khi có bench phân biệt tốt hơn (VAmPI không phân biệt được; Mealie dao động khoảng 5 lỗi thật mỗi lượt).


## 7. Còn mở
- Lặp mỗi cấu hình ít nhất hai lượt; cùng chế độ chạy (tuần tự hoặc song song) cho cả hai bên.
- Bản skill ngắn: chỉ oracle và báo nhầm, bỏ checklist dài.
