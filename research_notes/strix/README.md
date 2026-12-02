# Skill của Strix: ghi chép để thử lại F36

Nguồn: `usestrix/strix` (Apache-2.0), commit `e458d8a76152c34f35965326cf484f7803be923f`, đọc ngày 01/12/2026. Thư mục `skills/` chép nguyên văn 11 skill liên quan tới API testing, giữ nguyên license gốc (Apache-2.0, ghi nguồn khi dùng lại). Chưa chạy thử Strix.

## 1. Strix tổ chức skill thế nào
- **Vị trí:** `strix/skills/<category>/<name>.md`. Category gồm `vulnerabilities` (30 file, theo loại lỗ hổng), `analysis` (cách kết luận: `counterevidence`, `severity_calibration`, `fix_verification`, `source_aware_discovery`), `tooling` (cú pháp công cụ: `hurl`, `ffuf`, `sqlmap`, `nuclei`...), `scan_modes` (`quick`, `standard`, `deep`, `diff`), `frameworks`, `technologies`, `reconnaissance`, `cloud`, `custom`.
- **Định dạng:** frontmatter `name`, `description` (một dòng), có thể `template: jinja` để bật hoặc tắt đoạn theo tool đang có (ví dụ `counterevidence.md` chỉ nhắc `record_coverage` khi có coverage tool).
- **Độ dài:** 100 đến 220 dòng mỗi file, khoảng 6 đến 11 KB. Dài ngang skill dài của F36, nhưng mỗi file chỉ một loại lỗi.

### Khung mục chung của skill loại lỗ hổng
Ví dụ `idor.md`, `mass_assignment.md`, `business_logic.md`:
1. Một đoạn mở đầu nêu nguyên tắc ("treat every object reference as untrusted until proven bound to the caller").
2. **Attack Surface, High-Value Targets:** chỗ nào trong hệ thống hay có loại lỗi này.
3. **Reconnaissance:** cách dò ra surface, tín hiệu nhận biết.
4. **Key Vulnerabilities:** các biến thể con, mỗi biến thể một mục ngắn (ví dụ IDOR: ngang và dọc, thao tác lô, IDOR thứ cấp qua id lấy từ response khác, job và task, file storage, multi-tenant).
5. **Advanced Techniques, Bypass Techniques, Chaining Attacks:** cách vượt kiểm tra và nối lỗi.
6. **Testing Methodology:** các bước làm theo thứ tự.
7. **Validation:** điều kiện để coi là lỗi thật. Ví dụ IDOR: truy cập được object không phải của mình; cùng request đó bị từ chối đúng khi sửa lại; có request và response của chủ và người không phải chủ.
8. **False Positives:** các trường hợp trông như lỗi nhưng không phải. Ví dụ IDOR: tài nguyên công khai theo thiết kế; trả mảng rỗng hoặc null cho object người khác là đã chặn, phải so với góc nhìn của chủ.
9. **Impact, Pro Tips, Summary.**

## 2. Strix nạp skill thế nào
- **Gán khi sinh agent:** agent gốc gọi `create_agent(name, task, skills=[...])`, mỗi agent con 1 đến 3 skill (tối đa 5). Prompt hệ thống có ví dụ đúng ("SQLi Validation Agent" với `sql_injection`) và sai ("General Web Testing Agent" với 5 skill khác nhau, "Everything Agent").
- **Nhúng vào prompt:** skill đã gán được chèn nguyên văn vào system prompt trong thẻ `<specialized_knowledge>`. Các skill còn lại chỉ liệt kê tên trong `<available_skills>`.
- **Nạp thêm khi cần:** tool `load_skill(skills=[...])` trả nội dung skill thành kết quả tool. Prompt dặn: sắp kiểm một loại lỗi mà skill chưa được nhúng thì phải `load_skill` trước, không đoán payload từ trí nhớ.
- **Gắn với coverage:** agent mang skill `vulnerabilities/X` mà không ghi dòng coverage nào về X thì báo cáo đánh dấu là gap (`report/coverage.py`, bảng `_SKILL_PHRASINGS` ánh xạ tên skill sang cách viết trong ledger).

## 3. Khác F36 ở đâu
| | F36 (đã đo, không merge) | Strix |
| --- | --- | --- |
| Đơn vị skill | Aspect K3 đến K8, mỗi file gom nhiều loại lỗi | Một loại lỗi mỗi file |
| Lúc nạp | Tester luôn đọc skill của aspect trước khi kết luận unit | Gán theo chuyên môn của agent, hoặc agent tự nạp khi sắp kiểm loại lỗi đó |
| Người dùng skill | Tester Haiku, mỗi task vài unit khác loại | Agent con chuyên một loại lỗi trong cả lượt |
| Mục Validation và False Positives | Có (bản ngắn chỉ giữ phần này) | Có, nằm cuối file |
| Gắn với coverage | Không | Có (skill được gán mà không có dòng coverage thì báo gap) |

Kết quả F36 trên Mealie: không skill 12 và 12 lỗi thật, skill dài 6, skill ngắn 15 và 10. Giả thuyết của F36: skill dài làm Tester trải rộng sang nhiều ca chung, thay vì bám luật cụ thể của unit.

## 4. Ánh xạ sang defect class của F47
| Defect class (F47) | Skill Strix gần nhất |
| --- | --- |
| `object_ownership`, `scope_leak_list` | `idor.md` (mục Multi-Tenant, Bulk & Batch) |
| `property_authz` | `mass_assignment.md` |
| `role_check_missing` | `broken_function_level_authorization.md` |
| `state_transition`, `business_rule` | `business_logic.md` (State Machine Abuse, Quotas, Numeric) |
| `read_after_write`, chống trùng (K8) | `race_conditions.md` (Idempotency and Dedup Bypass, Atomicity Gaps) |
| `sibling_inconsistency`, `validation_missing` | `semantic_confusion.md` (Field and Type Overloading, Normalization Drift, Lifecycle and State Drift) |
| `unhandled_error` | `information_disclosure.md` (Errors and Exceptions) |
| `reference_integrity`, `contract_mismatch` | Không có skill tương ứng (Strix không kiểm nghiệp vụ hay hợp đồng) |

Skill phân tích dùng chung, không theo loại lỗi: `counterevidence.md` (khi nào được đóng một nghi vấn là không lỗi), `severity_calibration.md`, `hurl.md` (chuỗi request có assert, ca đối chứng không kích hoạt lỗi).

## 5. Thiết kế đề xuất cho lần thử lại
1. **Một skill nhỏ cho mỗi defect class** của F47, viết theo khung mục 1 nhưng chỉ giữ: nguyên tắc một câu, biến thể con, cách dựng dữ liệu, Validation, False Positives. Bỏ Bypass, Chaining, Impact (phần pentest, không hợp kiểm nghiệp vụ). Mục tiêu dưới 60 dòng mỗi file.
2. **Nạp theo unit:** Analyst hoặc code skeleton gắn defect class cho unit; Tester chỉ đọc skill của defect class đó, không đọc cả aspect. Unit không có defect class thì không nạp skill.
3. **Cho Tester tự nạp:** liệt kê tên skill trong prompt, Tester đọc `/kit/skills/<defect_class>.md` khi định kết luận một loại lỗi chưa có trong task (giống `load_skill`).
4. **Gắn với coverage:** unit có defect class mà kết luận không nhắc tới oracle của skill thì đánh dấu để Reviewer xem.
5. **Viết lại, không chép:** nội dung phải chung, không mang tên trường, path hay giá trị của Mealie, Superset, VAmPI. Lấy nguồn từ OWASP, CWE như `research_notes/aspects/`, Strix chỉ là tham khảo khung.

## 6. Điều kiện đo
- Chỉ đo khi có bench phân biệt được cấu hình: trên Mealie hai lượt cùng cấu hình chênh khoảng 5 lỗi thật, VAmPI không phân biệt được (F36 mục Kiểm thử, branch `feature/F36-aspect-skills`).
- So ba cấu hình: không skill, skill ngắn F36 (`research/F36-short-skills`), skill theo defect class. Mỗi cấu hình ít nhất hai lượt. Chỉ số chính: lỗi thật đã được upstream sửa. Chỉ số canh: chi phí, số finding bị Reviewer loại.
- Lượt đo tốn token: hỏi anh trước, nêu chi phí ước (lượt Mealie 3 area khoảng 2 USD).
