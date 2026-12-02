# F43. Standard invariant: kỳ vọng chung có nguồn chuẩn

Trạng thái: build (L0 đạt, chưa đo trên bench) · Mốc: W2 · Kiến trúc liên quan: `docs/arch/09-quality.md` (nguồn kỳ vọng), `src/agent_kit/principles/code-is-not-the-oracle.md`

## 1. Mục tiêu
- Analyst chỉ được ghi expectation có `kind` là `docs|tests|spec`, và quote phải có nguyên văn trong file của project. Nhiều kỳ vọng hiển nhiên không nằm trong docs của project (đọc lại sau khi ghi, đã xóa thì không dùng được, request bị từ chối thì không đổi state). Unit của các kỳ vọng này hiện không có nguồn, bị xếp hạng thấp, hoặc bị kết luận `inconclusive` với `ambiguous_expectation`.
- `code-is-not-the-oracle` cho phép dùng "HTTP semantics" và "common sense" nhưng không định nghĩa chúng, nên mỗi session tự hiểu một kiểu.
- Bất biến không được tự đặt, để không bias theo một project: chỉ nhận rule có trong tài liệu công khai, độc lập với mọi service được kiểm, trích nguyên văn được.

## 2. Thiết kế
### 2.1. Danh mục và nguồn
- `src/agent_kit/standards/invariants.md` (agent đọc ở `/kit/standards/invariants.md`): 16 standard invariant, mã S01 đến S16. Mỗi rule có câu phát biểu, mức (`MUST`, `DEF`, `SHOULD`), aspect, nguồn, câu trích nguyên văn, cách kiểm và trường hợp không áp dụng.
- `src/agent_kit/standards/sources/`: bản gốc của nguồn, để Verifier kiểm câu trích:
  - RFC 9110 (HTTP Semantics), RFC 5789 (PATCH), RFC 2119 (từ khóa MUST, SHOULD): tải từ rfc-editor.org, IETF Trust cho phép chép lại nguyên văn.
  - OWASP API Security Top 10 2023, mục API1, API3, API5: tải từ repo `OWASP/API-Security`, giấy phép CC BY-SA 4.0.
  - `docs/user-guide/Checkers.md` của RESTler (Microsoft Research), giấy phép MIT.
- Tiêu chí nhận một rule: (1) nguồn là chuẩn (IETF, OWASP) hoặc công cụ hay nghiên cứu đã đánh giá trên nhiều API; (2) có câu trích nguyên văn; (3) không mang tên trường, path hay giá trị của service nào. Rule thiếu nguồn trích (quan hệ metamorphic của Segura và cộng sự, IEEE TSE 2018) để ở mục "Not yet sourced" và không được dùng làm nguồn.
- Tương ứng với `kit invariants` (I1 đến I12, kiểm offline trên traffic): I5 ứng với S03, I7 với S13, I8 với S08, I12 với S06 và S07. Mục 2.3 nói việc gắn mã S vào kết quả của lệnh này.

### 2.2. Thứ tự ưu tiên và mức
- Nguồn của project thắng: docs > test của repo và spec > standard invariant > không nguồn. Khi project mô tả hành vi khác (soft delete, đọc có side effect, object công khai) thì invariant không áp dụng.
- `MUST`: vi phạm là defect. `DEF`: hành vi trái với định nghĩa của method hoặc status trong chuẩn, là defect khi quan sát được qua API. `SHOULD`: defect mức thấp, hoặc câu hỏi cho product owner.
- Dispatcher xếp rule unit có nguồn `standard` dưới `docs`, `tests`, `spec`, trên unit không nguồn: điểm nguồn 1,5 (docs 3, spec và tests 2, không nguồn 1), hạng = 3 x điểm nguồn + điểm rủi ro như F34.
- Trần độ tin của finding `standard` có câu trích đúng là `medium` (như `tests`), không lên `high`: Reviewer vẫn phải xét project có nguồn nói khác hay không.

### 2.3. Thay đổi khi build
1. Prompt Analyst: thêm `kind: standard` cho expectation. `source` là `kit/standards/sources/<file>:<dòng>` (bản gốc, không phải danh mục), để câu trích được kiểm với chính văn bản chuẩn. `kind: standard` chỉ được dẫn `kit/standards/sources/`, và ngược lại; root `kit` không dẫn được file nào khác của kit.
2. Prompt Tester và `kit finding add`: `--expect-from standard`, `--quote` là câu trích của rule.
3. `QuoteIndex` (`src/qadept/verify/checks.py`): thêm nhóm `standard`, lập chỉ mục `standards/sources/`; quote phải khớp nguyên văn như các nhóm khác.
4. `code-is-not-the-oracle.md`: thay "HTTP semantics ... common sense" bằng trỏ tới danh mục.
5. `kit invariants`: ghi mã S tương ứng vào vi phạm (I5, I7, I8, I12).

### 2.5. Cờ bật tắt (thêm 30/11, trước hiệu chỉnh bench F41)
- Cấu hình `"standards": true|false`, mặc định tắt; `qadept_run.py --standards`; `replay_run.py` chép cờ của lượt gốc.
- Phần F43 trong prompt (`analyst.md`, `tester.md`, `reviewer.md`) và principle `code-is-not-the-oracle.md` nằm trong marker `<!--if:standards-->...<!--endif-->` (phần thay thế dùng thêm `<!--ifnot:standards-->`). `src/qadept/flags.py` render khi nạp prompt (`sandbox_from`) và dựng bản kit đã render ở `<workspace>/.kit` (bỏ `standards/` khi tắt); session và tool container mount bản này.
- Lý do: anh chọn chạy hiệu chỉnh bench F41 với cấu hình F35 không có F43, để sau đó đo F43 riêng trên cùng bench. Code chấp nhận `kind: standard` (Analyst, Verifier, `kit finding add`) giữ nguyên; khi tắt, agent không được hướng dẫn dùng nên không sinh.

## 3. Tiêu chí xong
1. Mọi câu trích trong danh mục khớp nguyên văn nguồn theo `normalize` của Verifier.
2. L0: Verifier nhận quote `standard` đúng, trả về quote sai; Dispatcher xếp hạng đúng mục 2.2.
3. L0: `kit finding add --expect-from standard` được nhận (cú pháp lệnh qua `KIT_PARSE_ONLY`).
4. Đo trên bench F41 (tốn token, hỏi anh trước): số unit `inconclusive` vì `ambiguous_expectation` giảm; số lỗi thật không giảm; số finding bị Reviewer trả về vì "không phải lỗi" không tăng.
5. Test cũ đạt.

## 4. Thay đổi code
- `src/agent_kit/standards/invariants.md` (mới): danh mục S01 đến S16.
- `src/agent_kit/standards/sources/` (mới): bản gốc RFC 9110, RFC 5789, RFC 2119, OWASP API1, API3, API5 (2023), RESTler Checkers.
- `src/qadept/roles/analyst.py`: `KINDS` thêm `standard`, `SOURCE_SCORE["standard"] = 1.5`, root `kit` giới hạn ở `standards/sources/`, kiểm `kind` khớp root.
- `src/qadept/verify/checks.py`: `QuoteIndex` có nhóm `standard` (mặc định `src/agent_kit/standards/sources/`).
- `src/qadept/roles/reviewer.py`: `ceiling` cho `standard` tối đa `medium`.
- `src/agent_kit/lib/findings.py`, `src/agent_kit/bin/kit`: `--expect-from standard`.
- `src/agent_kit/lib/invariants.py`: vi phạm I5, I7, I8, I12 mang trường `standard` (S03, S13, S08, S07).
- `src/qadept/roles/prompts/analyst.md`, `tester.md`, `reviewer.md`, `src/agent_kit/principles/code-is-not-the-oracle.md`: dùng danh mục, nguồn của project luôn thắng.
- `tests/test_f43_standard.py` (mới, 4 test).

## 5. Kiểm thử
- **30/11, câu trích khớp nguyên văn** (script dùng `qadept.verify.checks.normalize`, 0 token): 16/16 rule khớp, kể cả các quote nhiều đoạn nối bằng `...`. **Tiêu chí 1 đạt.**
- **30/11, L0** (`pytest tests`, 0 token): 154/154 đạt. `test_f43_standard.py`: danh mục 16/16 câu trích khớp (giữ làm test hồi quy); `QuoteIndex` nhóm `standard` tìm thấy câu trích đúng, trả `not_found` câu bịa; trần `standard` là `medium`; Analyst nhận expectation `standard` dẫn `kit/standards/sources/`, bỏ 3 trường hợp sai (kind `docs` dẫn kit, dẫn `kit/worker.md`, path thoát ra bằng `..`); hạng nằm giữa không nguồn và `spec`. Việc Dispatcher xếp theo hạng là code cũ, không sửa. `KIT_PARSE_ONLY` nhận `--expect-from standard`. **Tiêu chí 1, 2, 3, 5 đạt; tiêu chí 4 chưa đo.**

- **30/11, cờ `standards`** (0 token): render khi tắt trùng từng byte với bản ở HEAD (trước F43) cho cả 4 file, khi bật trùng bản F43; test `test_co_standards_render_prompt_va_kit`; L0 158/158.

- **01/12, component run `tester` có `--standards`** (relay; ledger chép từ `f41-cal-1` cắt ở `tester`, Analyst giữ nguyên, Tester, Verifier, Reviewer chạy lại; 3,9 USD cả lượt gốc phần Analyst). `bench_score.py` trên 6 area: **24 bug key** (nguồn Analyst 18, skeleton 6), so với trung bình 3 lượt hiệu chỉnh 21,7 (+2,3; khoảng 20 đến 23). Theo area: `recipe-bulk-actions` +5,3, `households-shopping-list-items` -1,7, `households-recipe-actions` -1,3. Finding `accepted` 36 (ít hơn 45 của lượt gốc) nhưng nhiều bug key hơn. Một lượt, chưa kết luận; xếp thêm 2 lượt lặp.

- **01/12, lượt lặp `f43-c-standards-2`** (1,71 USD mới): 22 bug key. Hai lượt 24 và 22, trung bình 23,0 so với 21,7: **+1,3, khoảng tin 90% [-0,3; 3,0]**, chưa kết luận được; giữ cờ tắt. Lượt kết hợp với F40 (`combo-f40-f43-1`): 25, thấp hơn F40 một mình (27,0). Miss analysis: lỗi mức tài liệu `standard` vẫn rơi chủ yếu ở G6 (chưa kích hoạt).

## 6. Đánh giá theo phần
- **Danh mục:** có nguồn và câu trích cho cả 16 rule. Chưa có rule nào cho phân trang, lọc và sắp xếp, vì chưa có nguồn trích được.
- **Mức của rule:** S09 đến S12 (OWASP) chỉ có mức SHOULD, vì nguồn dùng "should". Ai được làm gì vẫn phải lấy từ project; invariant chỉ nói phải có check.
- **Nối vào department:** prompt, Verifier, Reviewer, Analyst đã nối, L0 đạt. Chưa biết agent thật có dùng danh mục đúng không (dùng quá tay, hoặc bỏ qua nguồn của project): cần đo tiêu chí 4.

## 7. Còn mở
- Tìm nguồn trích được cho quan hệ phân trang, lọc, sắp xếp (ví dụ JSON:API, Google AIP-158 về pagination), rồi thêm rule.
- ~~Có nên coi vi phạm `DEF` là defect ngay~~: anh chốt 30/11, qua Reviewer như finding thường (DECISIONS 30/11).
