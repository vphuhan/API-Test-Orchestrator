# Nhiệm vụ Codex: nháp skill theo defect class (kiểu Strix), 02/12/2026

Bạn là trợ lý nghiên cứu, không phải người sửa code chính. Chỉ GHI vào `research_notes/skills-draft/`. Không sửa file
nào khác, không commit, không đổi branch. KHÔNG đọc `eval/private/`, `eval/results/`, `eval/cases/*/source*`
(chống overfit). Viết tiếng Việt, giọng trang trọng, không dùng em dash; term tiếng Anh theo `docs/GLOSSARY.md`.

Đọc trước: `CLAUDE.md`, `docs/GLOSSARY.md`, `docs/features/F47-miss-analysis.md` (mục 2.1 detection funnel, 2.2 nhãn
phụ, 2.5 defect class), `research_notes/strix/README.md` và `research_notes/strix/skills/`, prompt hiện tại của Tester
và Analyst ở `src/qadept/roles/prompts/tester.md`, `analyst.md`, `analyst_followup.md`, các lệnh kit ở `src/agent_kit/`
(để skill chỉ dẫn đúng lệnh có thật).

Việc: viết 6 skill nhỏ, mỗi skill một file `research_notes/skills-draft/<defect_class>.md`, cho các defect class:
`state_transition`, `reference_integrity`, `object_ownership`, `scope_leak_list`, `validation_missing`,
`sibling_inconsistency`. Mỗi skill tối đa khoảng 60 dòng, gồm đúng các mục:
1. Khi nào nạp (aspect, dấu hiệu trong spec hoặc unit).
2. Dấu hiệu nghi lỗi (chung cho mọi HTTP API).
3. Cách dựng phép thử: chuỗi bước cụ thể, tài khoản cần, dữ liệu cần dựng trước; nêu lệnh kit hoặc định dạng scenario
   có thật trong repo.
4. Ca đối chứng: phép thử tương tự nhưng KHÔNG được kích hoạt lỗi, để phân biệt lỗi với hành vi đúng.
5. Assertion: kiểm gì ở response và ở lần đọc lại; tránh assertion lỏng (ví dụ chỉ `status < 500`).
6. Không được coi là hành vi đúng khi: các lý do thường khiến tester chấp nhận hành vi sai (khâu G7 `accepted_behavior`).
7. Nguồn: trích ngắn (dưới 15 từ mỗi trích) từ nguồn công khai (OWASP API Security Top 10 2023, RFC 9110, skill Strix),
   có đường dẫn.
Không được nhắc tên service, path, tên trường hay giá trị cụ thể của bất kỳ case nào (Mealie, Vikunja, Superset, VAmPI,
NetBox); ví dụ dùng tài nguyên giả định chung (`/items/{id}`, `owner`, `status`).

Thêm `research_notes/skills-draft/README.md`: bảng defect class, khâu funnel nhắm tới, ý tưởng cải tiến đi kèm
(kịch bản nhiều bước dùng `state_transition`; unit theo quan hệ dùng `reference_integrity`, `object_ownership`; giá trị
biên dùng `validation_missing`; rà unit passed dùng mục 4 và 6), và đề xuất cách nạp skill theo defect class của unit
(chỉ mô tả, không sửa code).

Kết thúc: in ra danh sách file đã ghi và 3 dòng tóm tắt.
