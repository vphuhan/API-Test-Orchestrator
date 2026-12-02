# Report đêm 02/12/2026

Kế hoạch: `notes/NIGHT-PLAN-0212.md`. Độ đo theo `docs/METRICS.md`; mỗi lượt có scorecard ở `eval/results/<lượt>/<case>/scorecard.md`. Cấu hình gọi bằng mô tả ngắn.

## 1. Tóm tắt
- **Đo chuẩn cấu hình tốt nhất trên Mealie bench 6 area:** 44 upstream fixed bug, so với 29,7 của 3 lượt đối chứng (+14,3); 30 bug key (đối chứng 21,7); 6,54 USD, 82 phút.
- **Vòng hai** theo yêu cầu kiểu người dùng (luồng nhiều bước, quan hệ giữa object, unit chưa chắc): upstream fixed bug tích lũy 44 lên 73. Trên 6 area bench thêm 12 (lên 56); 17 còn lại ở 3 area intake mở thêm. Vòng hai tốn 8,03 USD (0,28 USD mỗi upstream fixed bug, vòng một 0,15).
- **Holdout Vikunja** có 25 lỗi cài sẵn: đầu đêm (cấu hình đo chuẩn) kích hoạt 20/25, báo đúng 19/25, 7 upstream fixed bug; cuối đêm (cộng giá trị biên) kích hoạt 23/25, báo đúng 19/25, 6 upstream fixed bug.
- **Cải tiến:** F52 (unit theo quan hệ) không nhận (42 so với 44). F53 (giá trị biên) và F54 bước 2 (Reviewer rà unit passed) đang chạy lúc 08:00. F55, F56 mới thiết kế; vòng hai cho thấy F56 đáng build.
- **Slide báo cáo mentor:** https://claude.ai/artifact/3ew1UmSFcuMLgB8ASbhB71
- **Repo mới (Gitea):** case `gitea-eval` do grader dựng qua relay: bản lỗi 1.24.0, 30 lỗi cài sẵn (7 aspect, kiểm hai chiều 30/30), catalog upstream 22 card tới 1.25.5. Chưa chạy agent.

## 2. Đo chuẩn (`night-base-1`, Mealie bench 6 area)
Cấu hình: Analyst, Analyst vòng hai sau Tester, aspect K2 đến K6, Scanner id thật chạy nền, 2 session song song; Tester Haiku 5.5, Analyst và Reviewer Sonnet 5.5. Commit `ce89f6c` (tag `night0212-base`).

| Độ đo | Lượt này | Đối chứng (3 lượt) |
| --- | --- | --- |
| Upstream fixed bug caught | 44 | 29,7 |
| Bug key | 30 | 21,7 |
| Finding mỗi bug key | 1,47 | 1,37 |
| Reported finding (tổng finding) | 71 (93) | |
| Nghi vấn `still_fails` | 24 finding, 18 bug key | |
| Planted bug kích hoạt | 5 / 32 | 1 / 32 (`f41-cal-1`) |
| Operation có 2xx, có kết luận | 39/41, 40/41 | |
| Unit `inconclusive` | 23,2 % | |
| Finding không tái hiện (chỉ số canh Scanner chạy nền) | 3,3 % | |
| Chi phí, thời gian | 6,54 USD, 82 phút | 3,64 USD, 54 phút |
| Human queue | 20 câu | |

Nhận xét: mức tăng lớn hơn cộng dồn của từng tính năng đo riêng (Analyst vòng hai +12,3 khi đo riêng); K2 cộng Scanner đóng góp thêm. Một phần là báo trùng (1,47 finding mỗi bug key). Planted bug của Mealie phần lớn nằm ngoài 6 area bench, nên 5/32 không phản ánh khả năng bắt lỗi cài sẵn.

## 3. Vòng hai (`night-base-1` run r02)
Yêu cầu (session chính viết theo kiểu người dùng, đưa qua intake): kiểm kỹ luồng nhiều bước và quan hệ giữa object (tạo, sửa, chuyển trạng thái, xóa object có liên quan rồi đọc lại), ưu tiên unit vòng trước chưa kết luận chắc và thao tác giữa tài khoản hoặc nhóm khác nhau. Intake tạo 67 unit mới và mở rộng phạm vi lên 9 area (thêm `recipe-crud`, `households-shopping-lists`, `households-cookbooks`).

| Độ đo | Sau vòng một | Sau vòng hai (tích lũy) | Phần vòng hai |
| --- | --- | --- | --- |
| Upstream fixed bug caught | 44 | 73 | +29 |
| trong đó 6 area bench | 44 | 56 | +12 |
| trong đó 3 area mới | | 17 | +17 |
| Bug key | 30 | 50 | +20 |
| Finding mỗi bug key | 1,47 | 1,46 | |
| Nghi vấn `still_fails` | 24 finding | 48 finding | +24 |
| Planted bug kích hoạt | 5 / 32 | 9 / 32 | +4 |
| Miss cause G0, G6, G7 | 4, 1, 10 | 5, 8, 7 | |
| Unit `inconclusive` | 23,2 % | 20,9 % | |
| Finding không tái hiện | 3,3 % | 5,6 % | |
| Chi phí | 6,54 USD | 14,57 USD | +8,03 USD |
| USD mỗi upstream fixed bug | 0,15 | 0,20 | 0,28 cho phần thêm |

Nhận xét:
- Vòng hai có lợi rõ: +12 upstream fixed bug trên đúng 6 area bench, với chi phí gần bằng một lượt đầu. Phần lớn mức tăng tổng (+17) đến từ việc intake tự mở thêm area, nên so với đối chứng bench chỉ tính con số 56.
- Planted bug kích hoạt tăng 5 lên 9, khớp với ý yêu cầu (quan hệ, nhiều bước). G7 giảm 10 xuống 7 nhưng G6 tăng 1 lên 8: test chạm thêm hành vi đổi giữa hai bản nhưng Tester chưa chuyển thành finding.
- Chi phí mỗi upstream fixed bug của phần vòng hai bằng 1,86 lần vòng một, dưới mức 2 lần trong điều kiện của F56 (tự chạy vòng tiếp), nên F56 đáng làm.
- Scorecard tích lũy ở `eval/results/night-base-1/mealie-multi-eval/scorecard.md`; scorecard sau vòng một giữ ở `scorecard-r01.md`.

## 4. Holdout Vikunja (`night-vk-base`)
Grader qua relay cài 25 lỗi vào Vikunja 0.22.1 (image `m2-vikunja-planted:0.22.1`; K1 2, K2 3, K3 5, K4 5, K5 4, K6 4, K7 2; kiểm hai chiều 25/25). Lượt chạy cấu hình đo chuẩn trên 7 area, 10,42 USD, 147 phút, 94 session.

| Độ đo | Kết quả |
| --- | --- |
| Planted bug kích hoạt (oracle trên traffic) | 20 / 25 |
| Cùng oracle trên traffic của `vikunja-2-k2scan` (image không cài lỗi) | 0 / 25 (oracle không kích hoạt nhầm) |
| Finding | 147 (accepted 103, verified 9, rejected 18, trả lại 17) |
| Unit | defect 148, passed 201, inconclusive 34, blocked 36 |
| Human queue | 12 câu |
| Upstream fixed bug (bản vá 0.24.6, control `vikunja/api:0.22.1`) | 7 (lượt `vikunja-2-k2scan` trên image không cài lỗi: 9); 44 finding không tái hiện trên bản gốc vì do lỗi cài sẵn |
| Planted bug báo đúng (judge mù, Sonnet, 0,84 USD) | 19 / 25 distinct (18 qua Reviewer); 1 báo đúng mà oracle không thấy kích hoạt |

### Cuối đêm (`night-vk-final`, cấu hình đo chuẩn cộng unit giá trị biên, chạy 09:42 đến 13:14)

| Độ đo | Đầu đêm | Cuối đêm |
| --- | --- | --- |
| Planted bug kích hoạt (oracle) | 20 / 25 | 23 / 25 |
| Planted bug báo đúng (judge mù) | 19 / 25 (18 qua Reviewer) | 19 / 25 (18 qua Reviewer) |
| Upstream fixed bug (control `vikunja/api:0.22.1`) | 7 | 6 |
| Nghi vấn `still_fails` (bug key) | 48 | 41 |
| Finding | 147 | 161 |
| Unit (tổng, trong đó giá trị biên) | 419 | 431 (30; 12 defect) |
| Chi phí | 10,42 USD | 10,94 USD |

Nhận xét: trên holdout, cấu hình cuối kích hoạt thêm 3 lỗi cài sẵn nhưng số lỗi được báo đúng không đổi; upstream fixed bug giảm 1, trong mức nhiễu. Giá trị biên không chuyển thành lợi ích rõ trên Vikunja như trên Mealie (+5). Kịch bản nhiều bước nhận sau lượt này nên chưa đo trên holdout.

Giới hạn:
- Oracle Vikunja ban đầu thiếu `DESCRIPTION` cho judge; grader qua relay bổ sung sáng 02/12 (0,56 USD), judge chạy được.
- Hai lần chấm upstream đầu hỏng: lần một ở pha control (container image cài lỗi chưa nhận kết nối), lần hai vì tag `vikunja/vikunja:0.22.1` không tồn tại (đúng là `vikunja/api:0.22.1`).

## 5. Vòng cải tiến
Năm ý được duyệt, xếp theo ước lợi ích trên chi phí của Codex (`research_notes/improvement-analysis-0212.md`). Mỗi ý có tài liệu trước khi đo, branch `research/`, một lượt full Mealie bench 6 area so với `night-base-1` r01 (44 upstream fixed bug, 30 bug key, 6,54 USD).

| Ý | Branch | Lượt | Kết quả | Quyết định |
| --- | --- | --- | --- | --- |
| Unit theo quan hệ giữa object | `research/relation-units` | `night-relation` (stack B) | 42 upstream fixed bug, 28 bug key, 6,20 USD; `inconclusive` 17,8 % (đo chuẩn 23,2 %), độ phủ 41/41 | Không nhận (ngưỡng +3) |
| Unit giá trị biên theo schema | `research/boundary-units` | `night-boundary` (stack chính) | 49 upstream fixed bug, 31 bug key, 5,97 USD; `inconclusive` 18,0 % | Nhận, merge develop (`6feee45`, kèm code của ý quan hệ để tắt) |
| Tự chạy vòng tiếp theo | `research/auto-next-run` | `night-auto-runs` (stack B, hai run) | build xong sáng 02/12 (L0, L1 relay đạt); lượt đo chờ stack B | chờ |
| Kịch bản nhiều bước | `research/multistep-scenarios` | `night-sequence` (stack chính) | 51 upstream fixed bug, 39 bug key, 6,82 USD; 20 unit chuỗi (10 defect); G7 10 xuống 6 | Nhận, merge develop |
| Reviewer rà unit `passed` | `research/review-passed` | component run, rồi `night-review-passed` (stack B) | bước 1: 13/94 unit bị chê yếu, 2/13 có bước khác biệt (unit được cho là ổn: 16/81) | bước 2 lần đầu hỏng do relay (08:34); chạy lại `night-review-passed-2`: 39 upstream fixed bug, 30 bug key, G7 10 xuống 5 nhưng G6 1 lên 4 | Không nhận |

Skill theo defect class (kiểu Strix): Codex soạn 6 nháp (`research_notes/skills-draft/`), session chính rà và đưa vào `validation_missing` (F53), `reference_integrity`, `object_ownership` (F52). Chưa đo riêng skill; tác động nằm trong số của F52, F53.

Nhận xét: mức nhiễu giữa hai lượt cùng cấu hình khoảng ±2,6 bug key, nên một lượt chỉ bác được ý có tác động lớn âm hoặc nhận ý tăng rõ. F52 giảm 2, trong mức nhiễu; có thể thử lại gộp với F53 nếu F53 đạt.

## 6. Repo mới (Gitea)
Grader qua relay dựng case `gitea-eval` (xong 06:20, commit `f2eed37`). Chi tiết lỗi nằm trong `eval/private/gitea-eval/`, session phát triển không đọc.

| Mục | Kết quả |
| --- | --- |
| Cặp phiên bản | `gitea/gitea:1.24.0` (lỗi), `1.25.5` (vá), 13 bản phát hành giữa hai bản |
| Bề mặt | OpenAPI 452 operation; 5 tài khoản (admin, chủ org, team chỉ đọc, team có quyền ghi, người ngoài) |
| Lỗi cài sẵn | 30: K1 2, K2 4, K3 6, K4 6, K5 5, K6 5, K7 2; 11 vùng chức năng; tài liệu explicit 13, implicit 15, standard 2 |
| Kiểm oracle | Hai chiều 30/30; 0 kích hoạt nhầm trên traffic image gốc (148 lần chạy) |
| Catalog upstream | 38 ứng viên, 22 card qua kiểm (19 gốc lỗi); lỗi cài sẵn không che lỗi upstream (22/22 vẫn FAIL) |
| Smoke | 12/13 (mục còn lại không áp dụng) |

Trước lượt agent đầu tiên phải dọn network Docker: máy đã hết pool địa chỉ mặc định (khoảng 33 network), compose của case không tạo được network.

## 7. Sự cố và chi phí
- Gói 5 giờ của anh hết lúc 02:30; session chính dừng tới khi reset, nên lịch đêm lùi khoảng 2 giờ.
- Codex (`gpt-6.2-sol`) bị bộ lọc an ninh của OpenAI chặn giữa nhiệm vụ (sau khi đã commit F52); phần chấm của nhiệm vụ đó do session chính chạy bằng script.
- Lượt holdout Vikunja đầu tiên chạy trên stack thiếu SUT (session chính đã `down` stack để đổi image); phát hiện sau 3 phút, dựng lại và chạy lại.
- Worktree thiếu `source/` và `env/secret` của Mealie (không nằm trong git): lượt F52 đầu tiên dừng lại sau 2 phút, nối source và chạy lại.
- Mất traffic log của lượt F53 (`night-boundary`): lượt chạy từ worktree nhưng dùng lại container proxy của checkout chính, nên traffic ghi vào `eval/results/night-boundary/` của checkout chính; khi nối symlink để chấm, session chính xóa thư mục đó vì tưởng là đồ thừa của lần chấm hỏng. Upstream fixed bug vẫn chấm được (test nằm trong ledger); planted bug kích hoạt và miss cause theo traffic của lượt này không còn. Cách tránh: trước khi xóa thư mục kết quả, kiểm kích thước và mount của proxy; khi chạy lượt từ worktree, dựng lại proxy (`env.cmd_down`) để mount đúng worktree.
- Từ 08:34 relay trả `Credit balance is too low` cho session Reviewer (Sonnet) của lượt F54 bước 2 (25 session); ping nhỏ lúc 09:04 vẫn 200. Các lượt khác không bị. Lượt F54 bước 2 đã dừng, cần chạy lại.
- Relay (không gặp 429 trước 08:34): đo chuẩn 6,54 USD, vòng hai 8,03, holdout Vikunja 10,42, F52 6,20, F54 bước 1 0,80; grader Vikunja 11,7, grader Gitea 24,1. Cộng khoảng 67,8 USD lúc 08:00, chưa tính F53 và F54 bước 2 đang chạy.

## 8. Việc còn lại (chốt 15:30 ngày 02/12)
1. **F56 (tự chạy vòng tiếp):** lượt `night-auto-runs` (stack B, worktree `.claude/worktrees/auto-next-run`) đang ở vòng hai do session `next_run` tự viết yêu cầu (quyền giữa nhóm và vai trò); chấm tự chạy khi lượt dừng (`eval/results/grade-night-auto-runs.sh`, log cùng tên). Quyết theo ngưỡng của `docs/features/F56-auto-next-run.md`: phần vòng hai trên 6 area bench đạt ít nhất 80 % của +12 (vòng hai do người viết), chi phí vòng hai không quá 120 % của 8,03 USD. Tách số theo vòng bằng seq của `run.started` như `next_run.last_run_stats`.
2. **Scorecard holdout Vikunja cuối đêm:** diff replay đang chạy (`eval/results/grade-night-vk-final.log`); scorecard ghi vào `eval/results/night-vk-final/vikunja-eval/scorecard.md` khi xong. Số chính đã có ở mục 4.
3. **Holdout cho kịch bản nhiều bước:** chưa đo trên Vikunja (nhận sau lượt cuối đêm); chạy một lượt Vikunja với cấu hình mặc định mới.
4. **Lượt agent đầu tiên trên Gitea** với cấu hình mặc định mới; dọn network Docker trước (`docker network prune -f`).
5. **Ý quan hệ:** chỉ số canh tốt (`inconclusive` giảm 5 điểm) dù upstream fixed bug giảm 2; có thể thử gộp với các ý đã nhận.
6. **Repo private:** `eval/private` và JWT của tài khoản test đã lên GitHub; gỡ trước nếu chuyển repo sang public.
