# Phân tích 6 area Mealie để xếp hạng ý tưởng cải tiến, 02/12/2026

**Thử unit theo quan hệ trước, rồi thử giá trị biên theo schema.** Hai ý đều có cơ hội đo ở G2 với chi phí tăng thêm thấp. Vòng hai có bằng chứng thực nghiệm mạnh nhất về số finding tăng, nhưng tỷ lệ báo trùng vượt ngưỡng trên cặp lượt gốc và phần tăng qua Reviewer chỉ có một bug key. Miss hiện thấy nhiều nhất ở G7 (22), G6 (21) và G0 (20). G0 lặp đều nhất về số đếm, còn G7 đứng đầu ở hai lượt hiệu chỉnh có cùng mẫu số 65.

## 1. Phạm vi và cách đếm

- Kiểm 13 ledger có cùng 6 area, trong đó 11 lượt hoàn tất. `f40-c-followup-3` dừng ở ledger chép có 192 unit đã kết luận và 51 finding đã được Verifier duyệt. `f43-c-standards-3` dừng ở 192 unit `ready` và 0 finding. Cả hai thiếu sự kiện kết thúc và kết quả upstream, nên không vào tỷ lệ.
- Có 5 bảng `miss-summary.json`, tương ứng 310 cặp lượt × card trong phạm vi. Ba bảng có mẫu số 60 và hai bảng có mẫu số 65. Các lượt cùng mẫu số có cùng phân bố số card theo nhãn. Báo cáo 01/12 dùng 65 cho cả ba lượt hiệu chỉnh. Số trong bảng phân tích này lấy theo từng tệp hiện có. Chỉ 5 bảng đó dùng để quy nguyên nhân. Hai lượt khác có differential replay vượt ngưỡng nhiễu 2% (`f40-c-followup-2` 54/1.411 bước, `f45-l2-run2` 64/1.688 bước). Cả hai vẫn có số upstream check riêng.
- Đếm unit và finding theo 11 ảnh chụp ledger cuối. Một số lượt component dùng lại phần đầu của `f41-cal-1` và F45 gồm hai vòng tích lũy. Các tỷ lệ gộp mô tả ảnh chụp, với nhóm đối chiếu gồm 4 lượt full độc lập (`f41-cal-1..3` và `f42-l2-scanner`). Chi phí lượt component trong bảng theo lượt là phần mới sau khi loại session chép. Giá vốn unit lấy từ session Tester trong từng ảnh chụp.
- `found` là card đã qua G8 theo F47. `found_alias` giữ riêng, cả 121 cặp mang nhãn `same_test`. Finding `fixed_upstream` là thước đo theo từng finding đã báo (`accepted` hoặc `verified`). Bug key F41 là cách gộp gần đúng theo operation bước hỏng và aspect. Tái tính bug key từ các sự kiện đã lưu rồi đối chiếu số công bố. Ghép upstream với ledger đủ 643/643 finding, khớp trạng thái toàn bộ, và số bug key khớp ở 11/11 lượt.
- Ba tệp oracle cài sẵn của nhóm hiệu chỉnh ghi 1, 3 và 2 ca kích hoạt trên 32 ca toàn case. Trong 5 bảng F47, riêng nhóm cài sẵn trong phạm vi có 5 `found`, 5 `found_alias`, 5 G0 và 5 G6 trên 20 cặp. Thiếu kết quả chấm mù công khai theo lượt để tính chỉ số *planted bug caught* hoặc precision từ bộ này.

Nguồn định nghĩa và đối chiếu. [METRICS](../docs/METRICS.md), [F47](../docs/features/F47-miss-analysis.md), [F41](../docs/features/F41-bench-v2.md), [Báo cáo 01/12](../notes/REPORT-0112.md), [Kế hoạch 02/12, mục 5](../notes/NIGHT-PLAN-0212.md#5-làn-b-vòng-cải-tiến-khoảng-0330-đến-0800).

## 2. Khâu rơi theo lượt và theo nhãn

| Lượt | Trong phạm vi | Found | Alias | G0 | G2 | G6 | G7 | G8 | Tổng miss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| f41-cal-1 | 60 | 19 | 23 | 4 | 3 | 8 | 1 | 2 | 18 |
| f41-cal-2 | 65 | 21 | 29 | 4 | 2 | 3 | 4 | 2 | 15 |
| f41-cal-3 | 65 | 24 | 26 | 4 | 3 | 1 | 6 | 1 | 15 |
| f40-c-followup | 60 | 20 | 23 | 4 | 3 | 5 | 3 | 2 | 17 |
| f43-c-standards | 60 | 21 | 20 | 4 | 2 | 4 | 8 | 1 | 19 |
| **Tổng** | **310** | **105** | **121** | **20** | **13** | **21** | **22** | **8** | **84** |

G0 là thiếu nguồn để xác lập hành vi đúng, G2 là thiếu unit đúng mục tiêu, G6 là chưa kích hoạt, G7 là đã kích hoạt nhưng chưa thành finding, G8 là finding bị loại hoặc trả về. G1 ngoài phạm vi nên bị lọc ở nguồn. G3 chưa có judge cho đúng/sai của luật. G4 và G5 đều ghi 0 trong cả 5 bảng. `G6-7` và `unknown` cũng ghi 0. Dùng quy ước này cho tất cả bảng chéo bên dưới.

- G7 chiếm 22/84 miss (26,2%), G6 21/84 (25,0%), G0 20/84 (23,8%), G2 13/84 (15,5%), G8 8/84 (9,5%). G6 và G7 cộng lại là 43/84 (51,2%). K3 chiếm 32/43 lượt rơi ở hai khâu này.
- **Ổn định về số đếm.** G0 có đúng 4 ở 5/5 bảng, G2 có 2 đến 3, G8 có 1 đến 2. Trong nhóm G0 có 7 nhãn phụ G2, 5 G7, 1 G8 và 7 `found_alias` bị ưu tiên gán G0. Mỗi bảng đều có một `multi_step` G0 và một `multi_step` G6.
- **Dao động giữa lượt.** G6 biến thiên 1 đến 8, G7 từ 1 đến 8. Trong hai lượt hiệu chỉnh có 65 card, `found` + alias đều bằng 50 và tổng miss đều bằng 15. G6 giảm 3 xuống 1, G7 tăng 4 lên 6. Ba bảng mẫu số 60 có tổng G6 17 và G7 12, hai bảng mẫu số 65 có G6 4 và G7 10. Bảng biên cho thấy dao động của khâu, chưa xác định từng card đổi khâu hay phần dao động do ngẫu nhiên. F47 từng xác nhận 1 miss G7 ổn định trên pool cũ 35 card. Con số đó áp dụng cho pool cũ.
- **Nhãn phụ.** Cả 13 G2 có unit ở cùng operation nhưng aspect khác. G6 có 21 `no_trigger`, gồm 20 `generic` và 1 `rule_unit`. G7 có 11 `blocked_by_doubt`, 7 `noticed_not_reported`, 3 `defect_unmapped`, 1 `accepted_behavior` và 0 `no_assertion` được gán. G8 có 4 `returned`, 2 `not_reproduced`, 2 `reviewer_rejected`. Đây là nhãn của card từ F47, nên mẫu số khác sự kiện xử lý finding ở mục 4.

### Theo aspect

| Aspect | N | Found | Alias | G0 | G2 | G6 | G7 | G8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| K1 | 10 | 0 | 2 | 0 | 8 | 0 | 0 | 0 |
| K2 | 25 | 0 | 5 | 15 | 5 | 0 | 0 | 0 |
| K3 | 100 | 21 | 46 | 0 | 0 | 16 | 16 | 1 |
| K4 | 63 | 48 | 7 | 0 | 0 | 0 | 5 | 3 |
| K5 | 45 | 18 | 24 | 0 | 0 | 0 | 0 | 3 |
| K6 | 62 | 15 | 35 | 5 | 0 | 5 | 1 | 1 |
| K7 | 5 | 3 | 2 | 0 | 0 | 0 | 0 | 0 |

### Theo defect class

| Lớp lỗi | N | Found | Alias | G0 | G2 | G6 | G7 | G8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| contract_mismatch | 10 | 0 | 2 | 0 | 8 | 0 | 0 | 0 |
| object_ownership | 30 | 25 | 4 | 0 | 0 | 0 | 0 | 1 |
| property_authz | 60 | 20 | 23 | 0 | 0 | 9 | 8 | 0 |
| read_after_write | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 |
| reference_integrity | 45 | 6 | 24 | 5 | 0 | 5 | 5 | 0 |
| role_check_missing | 60 | 15 | 28 | 0 | 0 | 7 | 9 | 1 |
| sibling_inconsistency | 40 | 15 | 20 | 0 | 0 | 0 | 0 | 5 |
| unhandled_error | 25 | 23 | 1 | 0 | 0 | 0 | 0 | 1 |
| uniqueness | 5 | 0 | 0 | 5 | 0 | 0 | 0 | 0 |
| validation_missing | 20 | 0 | 5 | 10 | 5 | 0 | 0 | 0 |
| Thiếu nhãn | 5 | 1 | 4 | 0 | 0 | 0 | 0 | 0 |

### Theo `trigger_needs`

Một card có thể mang nhiều yêu cầu, nên các dòng có thể đếm cùng một cặp lượt × card.

| Yêu cầu | N | Found | Alias | G0 | G2 | G6 | G7 | G8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| multi_step | 10 | 0 | 0 | 5 | 0 | 5 | 0 | 0 |
| other_scope | 100 | 63 | 27 | 0 | 0 | 0 | 6 | 4 |
| prior_state | 90 | 20 | 44 | 5 | 5 | 8 | 3 | 5 |
| relation | 40 | 2 | 20 | 0 | 8 | 5 | 5 | 0 |
| second_account | 115 | 49 | 46 | 0 | 0 | 7 | 9 | 4 |
| specific_value | 95 | 6 | 40 | 20 | 13 | 9 | 7 | 0 |

Báo đúng theo key hoặc có alias lần lượt là 0/10 với `multi_step`, 22/40 (55%) với `relation`, và 46/95 (48,4%) với `specific_value`. Toàn bộ 13 cặp G2 có nhãn `specific_value`, nên 8 cặp G2 mang nhãn `relation` cũng thuộc tập đó. Vì vậy cần đo phần giao trước khi cộng hiệu quả hai ý.

### Theo mức tài liệu

| Mức tài liệu | N | Found | Alias | G0 | G2 | G6 | G7 | G8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| explicit | 130 | 80 | 40 | 0 | 0 | 0 | 6 | 4 |
| implicit | 95 | 13 | 49 | 0 | 13 | 7 | 9 | 4 |
| standard | 60 | 11 | 28 | 0 | 0 | 14 | 7 | 0 |
| none | 20 | 0 | 0 | 20 | 0 | 0 | 0 | 0 |
| Thiếu nhãn | 5 | 1 | 4 | 0 | 0 | 0 | 0 | 0 |

Ở mức `standard`, 14/21 miss rơi ở G6. Lượt F43 có 8 G7, gồm 4 `blocked_by_doubt`. Kết quả F46 cho thấy 17/17 câu được chuyển lên người và Tester giữ nguyên 46 unit `inconclusive` của lượt gốc.

## 3. Unit và chi phí Tester

Mẫu số là tất cả unit trong ảnh chụp cuối cho mỗi aspect. Nối session Tester với task rồi chia đều turn và USD theo số unit được giao. Số theo aspect là ước phân bổ, làm tròn sau khi cộng. 387 session Tester đều có số turn và chi phí, tổng quy về 7.293 turn và 10,85 USD.

| Aspect | Unit | Inconclusive | Blocked | Turn Tester | USD Tester | Turn/unit | USD/100 unit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| K1 | 16 | 2 (12,5%) | 0 | 54 | 0,065 | 3,36 | 0,40 |
| K2 | 20 | 5 (25,0%) | 0 | 49 | 0,078 | 2,42 | 0,39 |
| K3 | 536 | 395 (73,7%) | 9 (1,7%) | 1.731 | 2,349 | 3,23 | 0,44 |
| K4 | 627 | 82 (13,1%) | 42 (6,7%) | 1.537 | 2,382 | 2,45 | 0,38 |
| K5 | 518 | 27 (5,2%) | 4 (0,8%) | 1.496 | 2,306 | 2,89 | 0,45 |
| K6 | 492 | 29 (5,9%) | 5 (1,0%) | 1.629 | 2,402 | 3,31 | 0,49 |
| K7 | 341 | 27 (7,9%) | 3 (0,9%) | 798 | 1,271 | 2,34 | 0,37 |
| **Tổng** | **2.550** | **567 (22,2%)** | **63 (2,5%)** | **7.293** | **10,852** | **2,86** | **0,43** |

Các ô ghi số và tỷ lệ `inconclusive` / `blocked` theo từng lý do. Mẫu số là toàn bộ unit trong cột tương ứng, với cột Tổng dùng 2.550 unit.

| reason_code | K1 | K2 | K3 | K4 | K5 | K6 | K7 | Tổng |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ambiguous_expectation | 1 (6,25%) / 0 | 5 (25%) / 0 | 389 (72,57%) / 0 | 17 (2,71%) / 0 | 22 (4,25%) / 0 | 19 (3,86%) / 0 | 22 (6,45%) / 0 | 475 (18,63%) / 0 |
| missing_data | 0 / 0 | 0 / 0 | 0 / 0 | 55 (8,77%) / 26 (4,15%) | 0 / 0 | 6 (1,22%) / 3 (0,61%) | 0 / 0 | 61 (2,39%) / 29 (1,14%) |
| env_error | 1 (6,25%) / 0 | 0 / 0 | 5 (0,93%) / 0 | 10 (1,59%) / 0 | 5 (0,97%) / 0 | 4 (0,81%) / 0 | 4 (1,17%) / 0 | 29 (1,14%) / 0 |
| missing_permission | 0 / 0 | 0 / 0 | 1 (0,19%) / 5 (0,93%) | 0 / 8 (1,28%) | 0 / 3 (0,58%) | 0 / 0 | 0 / 1 (0,29%) | 1 (0,04%) / 17 (0,67%) |
| needs_system_operation | 0 / 0 | 0 / 0 | 0 / 4 (0,75%) | 0 / 8 (1,28%) | 0 / 1 (0,19%) | 0 / 2 (0,41%) | 0 / 2 (0,59%) | 0 / 17 (0,67%) |
| out_of_budget | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 (0,29%) / 0 | 1 (0,04%) / 0 |

K3 có 389/395 ca `inconclusive` vì kỳ vọng mơ hồ. K4 chiếm 42/63 ca `blocked`, 26/42 do thiếu dữ liệu. Bốn lượt full độc lập cho kết quả tương tự, K3 có 154/198 (77,8%) `inconclusive`, K4 có 20/205 (9,8%) `blocked`. Ước 2,76/10,85 USD Tester (25,5%) được phân bổ cho hai trạng thái này trong 11 ảnh chụp. K6 có chi phí phân bổ trên unit cao nhất trong K3 đến K6.

## 4. Finding, báo trùng và bị trả về

| Lượt | USD mới | Finding đã báo / tổng | Trả bởi Verifier / đã xét | Trả bởi Reviewer / đã xét | Fixed upstream | Bug key | Finding/key |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| f41-cal-1 | 4,28 | 45/51 | 0/51 | 3/51 | 29 | 22 | 1,32 |
| f41-cal-2 | 3,26 | 47/50 | 1/50 | 0/49 | 29 | 20 | 1,45 |
| f41-cal-3 | 3,39 | 42/46 | 0/46 | 0/46 | 31 | 23 | 1,35 |
| f40-c-followup | 3,15 | 58/72 | 0/72 | 10/72 | 41 | 24 | 1,71 |
| f40-c-followup-2 | 3,73 | 72/82 | 0/82 | 5/82 | 43 | 30 | 1,43 |
| f43-c-standards | 1,48 | 36/44 | 5/44 | 1/39 | 28 | 24 | 1,17 |
| f43-c-standards-2 | 1,71 | 37/49 | 4/49 | 4/45 | 23 | 22 | 1,05 |
| combo-f40-f43-1 | 3,56 | 58/68 | 6/68 | 2/62 | 34 | 25 | 1,36 |
| f46-c-clarify | 1,64 | 45/51 | 0/51 | 2/51 | 29 | 22 | 1,32 |
| f42-l2-scanner | 3,78 | 50/54 | 0/54 | 2/48 | 31 | 21 | 1,48 |
| f45-l2-run2 | 3,89 | 69/76 | 0/76 | 4/56 | 49 | 30 | 1,63 |
| **Gộp ảnh chụp** | | **559/643** | **16/643** | **33/601** | **367** | **263** | **1,40** |

- **Báo trùng theo key.** Phần finding vượt một finding mỗi key là 104/367 (28,3%). Ba lượt hiệu chỉnh có 89/65 = 1,37 finding/key, tương ứng 24/89 (27,0%). Bốn lượt full độc lập có 120/86 = 1,40. Hai lượt F40 bình quân 42 finding upstream và 27 key, so với 29,7 và 21,7 ở hiệu chỉnh. Lợi ích theo key nhỏ hơn theo finding.
- **Verifier** trả 16/643 (2,5%). Có 15 vì trích dẫn không khớp nguồn và 1 vì lỗi hoặc chặn khi chạy lại. Trong 15 lượt trả vì trích dẫn có 9 finding `fixed_upstream` khi kiểm riêng. Bốn lượt full độc lập có 1/201 bị trả (0,5%).
- **Reviewer** trả 33/601 (5,5%), gồm 23 phân loại `api_bug` (3,8% trên đã xét) và 10 `docs_unclear` (1,7%). Đây là lớp phân loại của phán quyết `return`. Reviewer còn `reject` 35/601 (5,8%), gồm 20 `test_error`, 13 `docs_unclear`, 2 `api_bug`. Bốn lượt full độc lập có 5/194 bị trả (2,6%). Có 26 finding đã qua Verifier nhưng chưa có sự kiện Reviewer trong ảnh chụp cuối.
- Có 33 finding `fixed_upstream` không ở trạng thái báo, gồm 9 Verifier trả, 21 Reviewer trả (19 `api_bug`, 2 `docs_unclear`) và 3 Reviewer loại. Sau khi bỏ các key đã có finding khác được báo, còn 17 cặp lượt × key. Kết quả vi sai xác nhận khác biệt ổn định theo kiểm tra upstream, còn tính đúng của kỳ vọng và trích dẫn vẫn cần xác minh.

## 5. Xếp hạng năm ý tưởng

Xếp theo số lỗi đã biết ước cứu được trên mỗi USD tăng thêm cho một lượt 6 area. Với ý chưa chạy, các hệ số là giả định lập ngân sách và miền ước để thử, không phải hiệu quả đã đo. Với vòng hai, phép đếm là bug key F41, gần đúng với lỗi đã biết, còn bốn ý kia dựa trên card F47. Hai cách đếm và phần giao giữa các ý làm thứ tự có thể đổi sau khi đo. Báo cáo khi thử cần ghi cả `found`, alias và số upstream theo finding/key trên cùng cấu hình chuẩn mới.

| Hạng | Ý tưởng | Ứng viên và mức cứu ước mỗi lượt | USD tăng thêm, giá giữa | Lỗi ước/USD |
| ---: | --- | --- | ---: | ---: |
| 1 | Unit theo quan hệ giữa object | 8 G2 mang nhãn `relation` trong 5 bảng, 1 đến 2 mỗi lượt. Ước 0 đến 2, giữa 0,8 (50% × 8/5). 5 G6 cùng nhãn là phần tiềm năng khi dựng đủ fixture. | 0,10 đến 0,24, giữa 0,15 | 5,33 |
| 2 | Giá trị biên theo schema | 5 G2 thuộc K2/`validation_missing`, đúng 1 mỗi lượt. Ước 0 đến 1, giữa 0,5 (50%). 8 G2 còn lại thuộc K1 và cần xác minh trước khi tính vào ý này. | 0,15 đến 0,27, giữa 0,20 | 2,50 |
| 3 | Tự chạy vòng hai | Lượt chạy tiếp lịch sử có +8 key theo chuẩn báo và +1 key nếu yêu cầu đã qua Reviewer. Mốc lạc quan 8 để so chi phí, chưa có F47 cho phần mới. | 4,20 đến 4,60, giữa 4,35 | 1,84 với 8 key, 0,23 với 1 key |
| 4 | Kịch bản nhiều bước | 5 G6 `no_trigger` có nhãn `multi_step`, đúng 1 mỗi lượt. Ước 0 đến 1, giữa 0,5 (50%). Có thêm 5 G0 cần nguồn kỳ vọng. | 0,30 đến 0,75, giữa 0,45 | 1,11 |
| 5 | Rà unit `passed` | Có 1 cặp G7 `accepted_behavior` trong 5 lượt, chưa biết unit của cặp đó có `passed`. Với mẫu 30%, ước 0 đến 0,06 mỗi lượt nếu lấy mẫu đều và cặp đủ điều kiện, giữa 0,03 khi một nửa lượt rà trúng dẫn đến finding. | 0,40 đến 0,75, giữa 0,55 | 0,05 |

Cơ sở chi phí là khoảng 0,027 USD/session Tester và 0,109 USD/session Reviewer trong ba lượt hiệu chỉnh. Mô hình giá cho quan hệ là 2 đến 4 session Tester thêm và phần Reviewer. Giá trị biên là 3 đến 5 session thêm, cộng review và chuẩn bị dữ liệu. Kịch bản nhiều bước thêm thời gian Analyst, lần thử lại của Tester và review. Rà `passed` mẫu 30% tương ứng khoảng 29 unit trên 98 unit `passed` mỗi lượt hiệu chỉnh, với phần review và thử lại. Riêng vòng hai, 3,89 USD là chi thực đo để chạy tiếp và con số trong bảng dự trù thêm Manager cùng phần review còn thiếu. Các khoảng là chi phí vận hành mỗi lượt, chưa tính công triển khai. Nếu xếp vòng hai theo phần đã qua Reviewer, ý này xuống sau kịch bản nhiều bước.

**Ngưỡng chung để nhận.** Giữ cùng 6 area, cấu hình chuẩn 02/12 và ngân sách nền ở cặp đem so. Ghi riêng ngân sách tăng thêm của mỗi ý. Đạt khi tăng ít nhất 3 finding `fixed_upstream`, hoặc đạt ngưỡng khâu mục tiêu bên dưới và tổng `fixed_upstream` không giảm. Finding/key tăng tối đa 0,20, tổng USD mỗi `fixed_upstream` tăng tối đa 30%, holdout Vikunja không tụt. Với một lượt mỗi bên, chênh lệch chỉ dùng làm tín hiệu. Nhiễu lịch sử ±2,6 là theo bug key, nên theo dõi cả key lẫn finding. Khi có chấm mù, canh precision giảm tối đa 5 điểm phần trăm trên mẫu ghép cặp, ngưỡng đề xuất.

| Ý tưởng | Phép đo, chỉ số chính và ngưỡng riêng đề xuất | Rủi ro và chỉ số canh riêng |
| --- | --- | --- |
| Unit theo quan hệ | Chạy component Tester với đầu vào Analyst cố định, cùng điều kiện hai bên, thêm sinh unit ở nhánh thử. G2 `relation` giảm ít nhất 1 và ít nhất 1 card mục tiêu được kích hoạt ổn định theo G6. Ghi riêng số card được giữ để báo ở G8. | Quan hệ suy từ schema có thể không đủ để đặt kỳ vọng. Canh thêm tối đa 8 unit mỗi lượt thử, tỷ lệ `blocked` của các unit mới tối đa 20%, và G2 giảm không đổi thành tăng G7/G8 của cùng nhóm. |
| Giá trị biên theo schema | Đối chứng cùng K2 và cùng Scanner. Thêm các unit có ràng buộc schema kiểm chứng được. G2 của lát cắt K2 giảm ít nhất 1 và card tương ứng được kích hoạt ổn định theo G6. Ghi riêng số card được giữ để báo ở G8. | `specific_value` bao gồm giá trị nghiệp vụ. Dùng kiểm soát đơn vị công việc với tối đa 16 unit mới, tỷ lệ `blocked` tối đa 20%, ghi số unit trùng kế hoạch Scanner. |
| Tự chạy vòng hai | Tiếp từ cùng ledger vòng một. Đo USD tăng thêm trên finding `fixed_upstream` mới, kèm số key mới và kết quả Reviewer. Ngưỡng +3 finding, +2 key mới có `accepted`, USD tăng thêm mỗi finding mới tối đa 1,30 lần giá vốn vòng một. | Lặp việc cũ hoặc dồn finding sang trạng thái chờ review. F45 tăng 29 lên 49 finding với +3,89 USD, tương ứng 0,195 USD/finding mới và tỷ lệ 1,32 lên 1,63 (+0,32). Trong 20 finding mới, 16 mới chỉ `verified`. Nếu xét `accepted`, số lên 29 → 33 và key lên 22 → 23. Với giá vốn cặp gốc 0,148 USD, trần tăng thêm đề xuất là 0,192 USD/finding. Nếu tính theo toàn campaign, chi phí từ 0,148 lên 0,167 USD/finding (+13,0%). |
| Kịch bản nhiều bước | Ghép cặp đầu vào và ngân sách của lượt full vì đổi cả Analyst lẫn Tester. Chuyển ít nhất 1 card `multi_step` từ G6 sang kích hoạt ổn định và được báo ở G8. | Chi phí dựng trạng thái, reset và replay. Giữ nhiễu replay ≤2%, theo dõi ca đối chứng và phần G0 có nguồn kỳ vọng được xác nhận. |
| Rà unit `passed` | Lấy mẫu 30% trên cùng ledger, ghi mức đồng thuận của Reviewer và chạy lại các unit được mở. Đạt khi có ít nhất 1 card đã kích hoạt chuyển tới G8, với bằng chứng unit ban đầu là `passed` và kỳ vọng được kiểm độc lập. | Rà ngẫu nhiên có thể ít trúng, kể cả khi có test yếu. Mở lại tối đa 5/29 unit trong pha thử. Chỉ ghi lợi ích chính khi finding mới qua quy trình xác nhận. 7 cặp `noticed_not_reported` và 11 `blocked_by_doubt` ghi theo dõi thêm vì trạng thái `passed` của chúng chưa được xác định. |

## 6. Ý tưởng mới từ các khâu còn hở

1. **Kiểm tra trích dẫn trước khi gửi Verifier (G8).** Gắn nguồn vào kỳ vọng và kiểm trích dẫn tự động khi tạo finding. Khi trích dẫn lỗi, đưa về bước bổ sung bằng chứng để gửi lại. Có 15/16 lượt trả ở Verifier do trích dẫn, 9/15 trong đó có kiểm vi sai `fixed_upstream`. Hồi kiểm 15 trường hợp trên ledger, đặt ngưỡng giảm ít nhất 5 lần trả vì trích dẫn và cứu ít nhất 1 key đã bị rơi, với kỳ vọng có nguồn xác nhận và giữ nguyên điều kiện tái hiện. Rủi ro là nhầm việc trích dẫn hợp lệ với việc kỳ vọng được hỗ trợ.
2. **Chốt luật còn thiếu theo nhóm câu hỏi (G0 và G7 `blocked_by_doubt`).** Gom câu hỏi trùng, người có thẩm quyền xác nhận câu trả lời và phạm vi áp dụng, sau đó chạy lại đúng các unit bị ảnh hưởng. Tín hiệu là 20 G0, 11/22 G7 do nghi ngờ và 17/17 câu F46 phải chuyển lên người. Thử tối đa 3 câu hỏi đã gộp, đo số unit đi tiếp từ `inconclusive` và số card đến G8. Ngưỡng thử là ít nhất 1 câu trả lời có căn cứ làm thay đổi kết quả kiểm, giữ nguyên yêu cầu về bằng chứng tìm lỗi. Công người và thời gian chờ được ghi cùng chi phí phiên chạy.

Dữ liệu đủ điều kiện để chọn thứ tự thử. Xác nhận hiệu quả cần một cặp chạy trên cấu hình chuẩn mới, cùng phiên bản catalog công khai theo số đếm và kết quả chấm theo khâu mục tiêu.
