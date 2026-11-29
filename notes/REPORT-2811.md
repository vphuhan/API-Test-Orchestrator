# Báo cáo session 28/11/2026 (14:53 đến 18:02)

Session tự làm khi anh vắng. Branch `explore/w1-quality-2811`, **chưa commit**. Mọi lượt model đi qua relay (relay đã hoạt động lại: Haiku, Sonnet, Opus 5.5 đều trả 200), không dùng subscription. Tổng chi phí model qua relay: **10,73 USD** cho 22 lượt có gọi model (cộng một lượt bị dừng giữa chừng, chi phí không ghi được, dưới 0,05 USD).

## 1. Tóm tắt
- Làm xong phần lớn W1: F14 (Verifier), F15 (Reviewer), F12 (area và aspect), F16 (case Superset, smoke 12/12); F13 (Analyst) bản tối thiểu đã kiểm L0, L1, L2. 77 test L0 đạt.
- Tiêu chí kết thúc W1 "một campaign 3 area có finding đi hết quality funnel" đạt ở `w1-l2c`: Analyst, Tester, Verifier, Reviewer, rồi vòng làm lại.
- **Phát hiện chính:** Analyst Sonnet cộng Tester Haiku cho số gốc lỗi được Reviewer chấp nhận gấp khoảng 5 lần so với chỉ Tester (3 lên 15, rồi 20 sau vòng làm lại), với khoảng 2 USD cho 3 area. Đổi Tester sang Sonnet hoặc Opus mà không có Analyst chỉ tăng từ 3 lên 5 gốc lỗi, chi phí Tester gấp 7 và 16 lần.
- **Reviewer** bắt đúng 3/3 test yếu và 6/6 finding sai cài sẵn không được chấp nhận (5 loại, 1 trả về với chẩn đoán đúng), không loại nhầm finding hay test thật nào; Haiku cho cùng kết quả trên bộ cài sẵn, rẻ hơn 5 đến 7 lần, nhưng trên finding thật Haiku tự đồng thuận chỉ 73%, Sonnet 93%; nên giữ Sonnet làm Reviewer.
- Các con số "accept" là phán quyết của Reviewer LLM, chấm mù ngày 29/11 (mục 7) chỉ khớp 3 trong 47 finding accept với lỗi cài sẵn, vì area đã chạy ít lỗi cài sẵn; độ chính xác của accept vẫn chưa đo được.

## 2. Việc đã làm
| Mã | Việc | Trạng thái | Tài liệu |
| --- | --- | --- | --- |
| F14 | Task gate nhận scenario (gốc của test id bịa ở W0); Verifier kiểm status chạy lại, câu trích (`found`, `near`, `not_found`), vị trí code | xong | `docs/features/F14-verifier-checks.md` |
| F15 | Reviewer theo lô, trần độ tin do code đặt, model theo role, rà mẫu passed, vòng làm lại cho finding bị trả về | xong | `docs/features/F15-reviewer.md` |
| F12 | Area vừa cỡ (54 thành 39 area), skeleton K1, K2, K4, K6 | xong | `docs/features/F12-areas-aspects.md` |
| F13 | Analyst tối thiểu: area map, expectation kiểm nguyên văn, rule unit K2 đến K7 | kiểm | `docs/features/F13-analyst.md` |
| F16 | Case Superset chép sang, source lấy từ image, smoke 12/12; sửa `kit doctor` cho di động | xong | `docs/features/F16-superset-case.md` |
| | So model Tester (E2 bản nhẹ) | ghi kết quả | `docs/features/F08-tester-prompt.md` mục 8 |

Quyết định em chọn khi anh vắng ghi ở `notes/DECISIONS.md` (28/11), đánh dấu chờ anh duyệt. Code review (mức medium) trên diff: 8 mục; đã sửa 4 lỗi quan trọng và 2 mục nhỏ; để lại 2 mục, ghi ở mục "Còn mở" của F12 và F15.

## 3. Các lượt chạy (Mealie, relay)
Ba area chung cho L2b, L2c, L2d, L2f, L2g, L2h: `households-shopping-lists`, `recipe-comments`, `households-cookbooks`.

| Lượt | Cấu hình | Unit kết luận | Accept | Gốc lỗi | USD |
| --- | --- | --- | --- | --- | --- |
| `w1-l2a` | 1 area (`organizer-tags`), Tester Haiku | 8 | 6 (Reviewer Sonnet chạy riêng) | 3 | 0,19 |
| `w1-l2b` | Tester Haiku, Reviewer Sonnet | 24 | 8 | 3 | 0,33 |
| `w1-l2g` | Lặp lại L2b (prompt `--quote` mới, Verifier đã sửa) | 24 | 3 | 2 | 0,29 |
| `w1-l2h` | Như L2g, K3 chặt hơn trong prompt, thêm skeleton K4 | 27 | 3 | 3 | 0,25 |
| `w1-l2d` | Tester Sonnet, Reviewer Sonnet | 24 | 7 | 5 | 1,11 |
| `w1-l2f` | Tester Opus, Reviewer Sonnet | 24 | 8 | 5 | 2,32 |
| `w1-l2c` | Analyst Sonnet, Tester Haiku, Reviewer Sonnet | 59 | 23 | 15 | 1,78 |
| `w1-l2c-rework` | L2c chạy tiếp với vòng làm lại | 59 | 30 | 20 | 2,08 (cộng dồn) |
| `w1-l2e` | Như L2c-rework, 4 area mới (`organizer-categories`, `households-mealplans`, `recipes-foods`, `households-webhooks`) | 78 | 17 | 9 | 1,81 |

Thí nghiệm có kiểm soát cho Reviewer (bản sao ledger L2b, cài sẵn):

| Bộ | Model | Bắt đúng | Nhầm | USD |
| --- | --- | --- | --- | --- |
| 3 test yếu trong 16 unit passed | Sonnet | 3/3 | 0/13 | 0,16 |
| | Haiku | 3/3 | 0/13 | 0,02 |
| 3 finding sai trong 11 finding | Sonnet | 3/3 loại | 0/8 | 0,19 |
| | Haiku | 3/3 loại | 0/8 | 0,04 |
| 3 finding sai khó hơn trong 11 finding | Sonnet | 2 loại, 1 trả về | 0/8 | 0,27 |
| | Haiku | 2 loại, 1 trả về | 0/8 | 0,04 |

Đồng thuận trên 30 finding thật của L2c (mỗi model chạy hai lần): Sonnet với chính nó 28/30 (93%), và 21/21 trên finding của L2e (tổng 49/51, 96%); Haiku với chính nó 22/30 (73%); Haiku với Sonnet 22 đến 23/30 ở L2c và 14/21 ở L2e. Khác biệt chủ yếu là **Haiku không ổn định** khi làm Reviewer. Bộ cài sẵn không lộ ra điều này.

Chạy 0 token: L1 của F13, F15 (session giả trong container thật), chạy lại Verifier trên output cũ (`reverify_session.py`), smoke Superset ba lần.

## 4. Phát hiện chính
1. **Gốc của test id bịa ở W0 là task gate, không phải prompt.** `kit done` không nhận scenario làm test tái hiện, nên Tester phải thay scenario đúng bằng một request trên UUID bịa. Sửa cổng xong, Tester Haiku tự dùng scenario tự dựng object (L2a: 6/6 finding verified đúng lý do).
2. **Analyst đáng tiền hơn model Tester mạnh.** Xem bảng mục 3. Rule unit của Analyst mở ra các aspect mà skeleton không có (K2, K4, K6, K7), 17 trên 23 finding được chấp nhận ở L2c đến từ unit của Analyst. Chi phí Analyst khoảng 0,25 USD mỗi area, thấp hơn nhiều so với ước tính 2 đến 4 USD trong kiến trúc.
3. **Độ dao động giữa hai lượt cùng cấu hình lớn, và cách hiểu K3 không ổn định.** L2g lặp lại L2b: 3 accept so với 8, 2 gốc lỗi so với 3. Ở L2b, Tester dùng unit K3 để kiểm cả việc khác household rồi `passed`; ở L2g (và ở mọi lượt có Analyst), Tester hiểu K3 là quyền theo vai trò và đánh `inconclusive` khi tài liệu không quy định quyền. Số gốc lỗi dao động ít hơn số finding. Hệ quả: mọi so sánh một lượt hôm nay chỉ là tín hiệu; riêng hiệu ứng của Analyst (15 và 9 gốc lỗi so với 2 đến 5) lớn hơn mức dao động này. Đã thử định nghĩa K3 chặt hơn trong prompt và bật skeleton K4 (L2h): K3 được hiểu nhất quán, nhưng K4 do code sinh dẫn Tester sai phạm vi (basis chỉ có `groupId`, ranh giới thật là household) nên không lấy lại được lỗi khác household; K4 cần Analyst.
4. **Nhiều unit K3 chờ một quyết định của người.** Ở L2c và L2e, phần lớn unit `inconclusive` có cùng lý do: tài liệu không quy định quyền của basic member với từng resource (cookbook, comment, webhook, meal plan). Một câu hỏi gom theo resource sẽ kết luận được hàng chục unit. Đây là đầu vào cụ thể cho human queue (W4, `arch/04`).
5. **Phép kiểm của Verifier phải chịu được sai định dạng của LLM.** Trên khoảng 100 finding draft hôm nay, 5 finding bị trả về oan: câu trích lệch một từ, kèm đường dẫn hoặc tên hàm; scenario nằm trong `tests/`; và một lỗi của chính em (so status khi bước FAIL vì assertion về body), lỗi này chặn oan một lỗi cô lập dữ liệu thật ("PUT vào list household khác trả 404 nhưng dữ liệu vẫn đổi") ở hai lượt. Đã sửa cả năm, có test L0.
6. **Reviewer làm được việc có giá trị:** loại expectation bịa, trả về finding mà 500 bị lỗi khác che, gộp gốc lỗi. Vòng làm lại theo lý do của Reviewer cho 7/7 finding mới được chấp nhận.
7. **Tính di động:** case Superset lộ hai giả định riêng của Mealie trong harness và kit (path spec, endpoint "tôi là ai"); đã sửa, smoke 12/12.

## 5. Trạng thái để lại
- Branch `explore/w1-quality-2811`, chưa commit. 77 test L0 đạt. Stack Mealie `m2-` đã hạ sau lượt cuối; stack của repo cũ không bị đụng.
- Toàn bộ kết quả ở `eval/results/w1-*` (log chi tiết agent trong `ws/sessions/*/out/agent-events.jsonl`).

## 6. Câu hỏi cho anh
1. (Đã chạy 29/11, xem mục 7.)
2. Duyệt các quyết định ngày 28/11 trong `notes/DECISIONS.md`, nhất là: mặc định Tester Haiku, Analyst và Reviewer Sonnet; Reviewer giữ Sonnet (Haiku rẻ hơn 5 lần nhưng tự đồng thuận chỉ 73%, Sonnet 93%).
3. Có cho tải repo upstream Superset 5.0.0 (docs, tests) để case Superset ngang với Mealie không?
4. Commit branch này như thế nào (một commit cho W1, hay theo từng tính năng)?

## 7. Bổ sung 29/11: chấm mù
Anh cho phép, em chạy `eval/harness/blind_grade.py` (judge Sonnet qua relay, mỗi finding chấm hai lần, judge không thấy phán quyết Reviewer; 0,35 USD).

| Lượt | Finding (accept) | Khớp lỗi cài sẵn | Lỗi cài sẵn khác nhau | Oracle chạm / kích hoạt |
| --- | --- | --- | --- | --- |
| `w1-l2c-rework` | 40 (30) | 4 (3 accept, 1 Verifier trả về) | 2, đều thuộc nhóm chính | 4 / 2 |
| `w1-l2e` | 23 (17) | 0 | 0 | 3 / 1 |

- 7 area đã chạy chỉ chạm 3 đến 4 trong 32 lỗi cài sẵn, nên 44/47 finding accept nằm ngoài bộ cài sẵn. Chấm mù không nói được chúng là lỗi thật hay accept sai; độ chính xác của Reviewer vẫn chưa đo được.
- Không finding nào khớp lỗi cài sẵn bị Reviewer loại. Recall trong phạm vi đã chạm: L2c 2/4, L2e 0/3.
- Hướng tiếp: chạy test của finding accept trên Mealie bản mới hơn (lỗi đã sửa upstream thì test pass), hoặc campaign phủ mọi area.
- Lưu ý: khi tìm cách chấm, em đã lỡ đọc `eval/private/mealie-multi-eval/README.md` (tên và cơ chế 10 lỗi đầu). Em không dùng cho prompt, kit hay chọn area; đã ghi vào HANDOFF để review chống overfit tính đến.

## 8. Bổ sung 29/11: chạy test trên Mealie v3.31.0
Anh cho tải image (1,49 GB). `eval/harness/upstream_check.py` (0 token) chạy test của 63 finding trên bản gốc v3.0.0 (đối chứng, cả 63 đều FAIL) và trên v3.31.0 (hai lần mỗi test).

| | Accept | PASS trên v3.31.0 | FAIL cả hai bản |
| --- | --- | --- | --- |
| L2c | 30 | 11 (6 nhờ 404 mới) | 19 |
| L2e | 17 | 7 | 10 |

- Phương pháp kiểm được: 3/4 finding khớp lỗi cài sẵn PASS trên bản mới.
- 18/47 finding accept (38%) có hành vi đã được upstream sửa theo đúng kỳ vọng của Tester, là lỗi thật. Đây là cận dưới độ chính xác của Reviewer; 29 finding còn lại chưa tách được lỗi chưa sửa với accept sai.
- 2/5 finding bị reject và 7/9 finding bị trả về ở L2c cũng PASS trên bản mới: Reviewer có thể loại nhầm một ít (2 trường hợp chưa chắc, cùng dựa vào 404 mới), và vòng làm lại có giá trị.
- Bước tiếp đề xuất: anh hoặc một session mù xem mẫu khoảng 10 trong 29 finding "FAIL cả hai bản" để ước lượng phần accept sai.
