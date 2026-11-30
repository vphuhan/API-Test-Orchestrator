# Báo cáo các lượt chạy đêm 29/11 sang 30/11/2026

Phạm vi: 12 lượt campaign có gọi model và 4 lượt intake, chạy từ 00:42 đến 08:21 (giờ VN), cộng 1 lượt 0 token (`f17-l1`). Mọi lượt đi qua relay, không dùng subscription, không dùng judge LLM. Số liệu lấy từ ledger của từng lượt (`eval/results/<run>/<case>/ws/ledger.db`) và từ kết quả kiểm trên bản vá (`eval/results/upstream-v3.31.0/`, `eval/results/upstream-vampi-fixed/`). Nhật ký theo giờ ở `notes/NIGHT-3011.md`.

## 1. Tóm tắt
- **Cấu hình hiện tại (F33 đến F35, đã vào `main`) ổn định.** Hai lượt cùng 3 area trên Mealie đều có 12 finding được Mealie v3.31.0 sửa (lỗi thật chứng minh được), lỗi logic 8 và 9. Trên 4 area khác: 12/16 finding đã được sửa, so với 7/17 của lượt cũ cùng area trước F35.
- **Scanner (F17) chưa cho thêm lỗi thật.** Hai lượt có Scanner: 13 và 9 lỗi thật, so với 12 và 12 không có Scanner. Tester kết luận 12/13 triage unit của Scanner không phải lỗi. Giữ mặc định tắt.
- **Skill theo aspect (F36) không tốt hơn.** Bản dài: 6 lỗi thật. Bản ngắn: 15 và 10. Không skill: 12 và 12. VAmPI không phân biệt được các cấu hình (2 đến 3 trên 9 lỗi công bố). Không merge.
- **Dao động giữa hai lượt cùng cấu hình khoảng 5 lỗi thật.** Mọi so sánh một lượt mỗi bên chỉ là tín hiệu.
- **Chi phí:** tổng chi phí session ghi trong ledger là 20,53 USD (12 lượt 20,19 USD, intake 0,34 USD), trong đó `f35-l2` (2,11 USD) chạy trước giờ bắt đầu kế hoạch đêm. Phần trong kế hoạch là 18,42 USD; nhật ký đêm ước khoảng 23 USD. Phần chênh không có trong ledger (có thể là lần chạy VAmPI đầu hỏng vì Docker hết mạng); em chưa đối chiếu được với relay.

## 2. Cách đọc số
- **Đã xác minh:** finding `accepted` (Reviewer chấp nhận) cộng `verified` (finding thẳng của Scanner, không qua Reviewer).
- **Lỗi logic, 5xx:** theo F33 (`kind.py`): bước hỏng trả 5xx là 5xx, còn lại là lỗi logic.
- **Lỗi thật:** test của finding FAIL trên bản cũ và PASS trên bản vá. Mealie: v3.0.0 so với v3.31.0. VAmPI: `vulnerable=1` so với `vulnerable=0` (với VAmPI, kết quả `drift`, bản vá chặn bằng 404, cũng tính là đã sửa). Finding còn FAIL trên cả hai bản giữ nhãn nghi vấn (DECISIONS 30/11), không phải báo nhầm chắc chắn.
- **Lỗi cài sẵn kích hoạt:** `blind_grade.py --mechanical-only`, đếm trên traffic (0 token). Mealie có 32 lỗi cài sẵn, 11 lỗi chính.

## 3. Bảng các lượt
### 3.1. Mealie, 3 area (`households-shopping-lists`, `recipe-comments`, `households-cookbooks`)
| Lượt | Cấu hình | USD | Session | Unit | Đã xác minh | Logic | 5xx | Lỗi thật (logic) | Cài sẵn kích hoạt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `w1-l2c-rework` (28/11, đối chứng cũ) | Trước F33 đến F35 | 2,08 | 23 | 59 | 30 | 5 | 25 | 11 (1) | - |
| `f35-l2` | F35, tuần tự (56 phút) | 2,11 | 23 | 109 | 24 | 8 | 16 | **12 (5)** | 2 (2 chính) |
| `f35-l2-rep` | Lặp `f35-l2`, song song 2 | 2,06 | 25 | 112 | 25 | 9 | 16 | **12 (6)** | 2 (2 chính) |
| `f17-l1` | Scanner, session giả | 0 | 7 | 45 | 4 | 0 | 4 | 1 (0) | 1 (1 chính) |
| `f17-l2` | F35 + Scanner + rà traffic | 2,10 | 25 | 118 | 28 | 4 | 24 | 13 (2) | 2 (2 chính) |
| `f17-l2-rep` | Lặp `f17-l2`, song song 3 | 1,95 | 26 | 127 | 21 | 7 | 14 | 9 (4) | 2 (2 chính) |
| `f36-mealie-skill` | F35 + skill dài | 2,03 | 22 | 101 | 22 | 7 | 15 | 6 (2) | 2 (2 chính) |
| `f36-mealie-short` | F35 + skill ngắn | 2,19 | 25 | 111 | 28 | 14 | 14 | 15 (9) | 1 (1 chính) |
| `f36-mealie-short-rep` | Lặp skill ngắn | 2,08 | 23 | 111 | 20 | 6 | 14 | 10 (3) | 2 (2 chính) |

### 3.2. Mealie, 4 area khác (`organizer-categories`, `households-mealplans`, `recipes-foods`, `households-webhooks`)
| Lượt | Cấu hình | USD | Session | Unit | Đã xác minh | Logic | 5xx | Lỗi thật (logic) | Cài sẵn kích hoạt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `w1-l2e` (28/11, đối chứng cũ) | Trước F33 đến F35 | 1,81 | 21 | 78 | 17 | 10 | 7 | 7 (7) | - |
| `f35-l2e-areas` | F35, song song 2 | 2,01 | 26 | 126 | 16 | 14 | 2 | **12 (12)** | 1 (1 chính) |

### 3.3. VAmPI (bench lỗi bảo mật công bố, 9 lỗi; bản vá `vulnerable=0`)
| Lượt | Cấu hình | USD | Session | Unit | Đã xác minh | Logic | 5xx | Lỗi thật (logic) | Lỗi công bố tìm được |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `f36-vampi-base` | F35 | 0,76 | 13 | 55 | 14 | 10 | 4 | 7 (7) | 2/9 (V3, V5) |
| `f36-vampi-base-rep` | Lặp | 0,75 | 12 | 48 | 13 | 11 | 2 | 6 (6) | 3/9 (V1, V3, V5) |
| `f36-vampi-skill` | F35 + skill dài | 0,69 | 13 | 53 | 13 | 10 | 3 | 7 (7) | 2/9 (V1, V3) |

### 3.4. Superset (case giữ lại, chỉ ghi số, không tune)
| Lượt | Cấu hình | USD | Session | Unit | Đã xác minh | Logic | 5xx | Cài sẵn kích hoạt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `f35-superset` | F35, song song 2 | 1,46 | 21 | 110 | 12 | 12 | 0 | 2/10 |

Superset chưa có bản vá đối chứng nên không có cột lỗi thật.

### 3.5. Intake (F22, Mealie)
| Lượt | Yêu cầu | USD | Kết quả |
| --- | --- | --- | --- |
| B001 | Sửa phân quyền comment | 0,11 | Đúng 1 area, 9 luật, 4 câu hỏi đúng chỗ mơ hồ |
| B002 | Cookbook lọc theo tag, category | 0,09 | 5 area (hơi rộng), agent tự xin diff |
| B003 | Fix bug thêm recipe vào list household khác | 0,07 | 2 area, có luật "không ghi gì khi bị từ chối" |
| B004 | Refine B001 với 4 câu trả lời của dev | 0,07 | Luật cập nhật đúng, 0 câu hỏi còn lại |

## 4. Kết quả theo câu hỏi
### 4.1. F35 có giữ được kết quả không
Có. Trên 3 area: 12 và 12 lỗi thật ở hai lượt, lỗi logic thật 5 và 6. Lượt cũ trước F35 có nhiều finding hơn (30) nhưng phần lớn là 5xx (25), chỉ 11 lỗi thật và 1 lỗi logic thật. Trên 4 area khác: tỷ lệ finding là lỗi thật lên 75% (12/16) so với 41% (7/17). Chạy song song 2 session không làm giảm kết quả (`f35-l2-rep` song song, `f35-l2` tuần tự).

### 4.2. Scanner có đáng bật không
Chưa. Phần Scanner làm được:
- Mỗi lượt có 3 đến 4 finding 5xx thẳng, Verifier xác minh cả, không tốn token. Trên bản vá, 1/4 finding Scanner ở `f17-l1` và 1/4 ở `f17-l2-rep` đã được sửa; còn lại (`perPage` âm, slug không có) vẫn trả 500 trên v3.31.0.
- Rà traffic (F18) bắt được 1 nhóm 5xx mà Tester bỏ sót ở `f35-l2`; trong lượt có Scanner thì 0 nhóm mới.

Phần không giúp:
- Triage unit gần như toàn báo nhầm (12/13 kết luận `passed`), vì spec Mealie lỏng.
- Lỗi logic 4 và 7, so với 8 và 9 khi không có Scanner; đã kiểm, Scanner không lấy ngân sách Tester, nên chênh lệch nằm trong dao động.
- Schemathesis chỉ chạm 1/9 operation có lỗi của `f35-l2`: đúng hướng là department tìm lỗi tool quét bỏ sót, nhưng phần Scanner bổ sung nhỏ.

### 4.3. Skill theo aspect có giúp không
Không thấy. Mealie: skill dài 6 lỗi thật (logic 2), kém rõ; skill ngắn 15 và 10, trung bình 12,5, ngang 12 của không skill. VAmPI: mọi cấu hình 2 đến 3 lỗi công bố, 6 đến 7 finding là lỗi thật, không phân biệt được. Research và skill giữ ở branch `feature/F36-aspect-skills`, `research/F36-short-skills`.

### 4.4. Dao động
Hai lượt cùng cấu hình: lỗi thật 12 và 12 (F35), 15 và 10 (skill ngắn), 13 và 9 (Scanner). Lỗi logic dao động mạnh hơn (14 và 6 ở skill ngắn). Muốn đo hiệu ứng nhỏ hơn 5 lỗi thật cần nhiều lượt mỗi bên hoặc bench có nhiều lỗi logic hơn.

### 4.5. Lỗi cài sẵn
Mọi lượt Mealie chỉ kích hoạt 1 đến 2 trong 32 lỗi cài sẵn, Superset 2/10. Lý do chính là 3 area được chọn chứa ít lỗi cài sẵn; số này không đo độ phủ của department.

## 5. Chi phí theo role (12 lượt và intake)
| Role | USD | Ghi chú |
| --- | --- | --- |
| Analyst (Sonnet) | 8,93 | Khoảng 0,3 USD mỗi area |
| Tester (Haiku) | 5,30 | 15 đến 20 session mỗi lượt Mealie |
| Reviewer (Sonnet) | 5,95 | |
| Intake (Sonnet) | 0,34 | 4 lượt |

Tổng: 20,53 USD. Tester rẻ nhất dù nhiều session nhất; hai role Sonnet chiếm khoảng 72% chi phí.

## 6. Việc nên làm tiếp
1. Bench phân biệt tốt hơn cho lỗi logic (nhiều lỗi quyền và chủ sở hữu có bản vá), trước khi đo thêm prompt hay skill.
2. Phân loại 12 đến 16 finding còn FAIL trên cả hai bản Mealie mỗi lượt (nghi vấn), nếu anh muốn biết tỷ lệ báo nhầm.
3. Chạy một campaign thật theo test brief (F22) trên Mealie: phần này mới kiểm ở L0.
