# Kế hoạch và tiến độ

Kế hoạch dựng department API testing ảo theo `docs/arch/ARCHITECTURE.md` (nghiệp vụ) và `docs/tech/` (kỹ thuật). Build theo walking skeleton (`docs/tech/07-build-strategy.md`): W0 là bản tối thiểu chạy trọn luồng, W1 đến W7 là các lần làm dày.

Mỗi tính năng có một tài liệu ở `docs/features/` (quy ước ở `CLAUDE.md`). File này chỉ giữ trạng thái, tiêu chí xong và liên kết.

**Trạng thái:** chưa làm · thiết kế · build · kiểm · xong · chặn (ghi lý do).
**Token:** 0 (chỉ code và Docker) · nhỏ (dưới 5 USD, hỏi anh) · lớn (hỏi anh, kèm chi phí ước).

Cập nhật lần cuối: 30/11/2026 (branch `feature/F40-analyst-followup`).

## Mốc

| Mốc | Mục tiêu | Xong khi | Trạng thái |
| --- | --- | --- | --- |
| A | Kiến trúc nghiệp vụ và kỹ thuật | `docs/arch/` và `docs/tech/` được duyệt | chờ anh duyệt `docs/tech/` |
| P | Chuẩn bị: quét an toàn | F01, F02 xong | kiểm (F01 xong, F02 đang kiểm lại sau khi đổi mục đích) |
| W0 | Walking skeleton | Tiêu chí ở `tech/07` mục 2 | xong (27/11) |
| W1 | Hiểu và kiểm (Analyst, Reviewer, mọi aspect) | `tech/07` mục 3 | kiểm (F12, F14, F15, F16 xong; F13 kiểm; E1 chưa; tiêu chí "campaign 3 area đi hết quality funnel" đạt ở `w1-l2c`) |
| W2 | Quét và rà | `tech/07` mục 3 | chưa làm |
| W3 | Song song và môi trường | `tech/07` mục 3 | chưa làm |
| W4 | Người và quản lý | `tech/07` mục 3 | chưa làm |
| W5 | Bản mới (kiểm thử tăng dần) | `tech/07` mục 3 | chưa làm |
| W6 | Bàn giao | `tech/07` mục 3 | chưa làm |
| W7 | Đo | `tech/07` mục 3 | chưa làm |

## Tính năng

### P. Chuẩn bị
| Mã | Tính năng | Tiêu chí xong (tóm tắt) | Token | Trạng thái | Tài liệu |
| --- | --- | --- | --- | --- | --- |
| F01 | Phân loại system operation trong kit (`st-scan`, `lifecycle`) | Quét trên Mealie không chậm, không 502, `lifecycle` chạy xong | 0 | xong | `docs/features/F01-system-ops.md` |
| F02 | `kit load-probe`: số worker của Scanner và giới hạn tốc độ của proxy | Ra số worker theo điểm bão hòa; `st-scan` dùng số đó khi không truyền `--workers` | 0 | kiểm | `docs/features/F02-load-probe.md` |

### W0. Walking skeleton
| Mã | Tính năng | Tiêu chí xong (tóm tắt) | Token | Trạng thái | Tài liệu |
| --- | --- | --- | --- | --- | --- |
| F03 | Ledger: SQLite, event, bảng trạng thái, `rebuild` (`tech/02`) | L0: rebuild cho cùng kết quả; event của attempt cũ không cập nhật unit | 0 | xong | `docs/features/F03-ledger.md` |
| F04 | Area và skeleton unit tối thiểu: một area theo cấu hình, K3 và K5, mã ổn định | L0: mã ổn định qua hai lần chạy; không tên riêng của case trong code | 0 | xong | `docs/features/F04-skeleton-units.md` |
| F05 | Hợp đồng task (`tech/03`): `task.json`, `task-result.json`, schema, `kit unit set`, `kit done --task` | L0: ingest từ chối file sai schema; cổng chặn khi còn unit chưa kết luận | 0 | xong | `docs/features/F05-task-contract.md` |
| F06 | Session runner (`tech/04`) với relay, và session giả cho L1 | L1: session giả chạy trong container, kết quả nạp vào ledger | 0 | xong | `docs/features/F06-session-runner.md` |
| F07 | Dispatcher tuần tự: queue, lease, attempt, budget theo task | L0 với `FakeBackend`: hết lease giao lại; kết quả attempt cũ không ghi đè | 0 | xong | `docs/features/F07-dispatcher.md` |
| F08 | Prompt Tester (từ playbook B5 đến B7) | L2: một task khoảng 8 unit trên Mealie, mọi unit có kết luận, dưới 3 USD | nhỏ | xong | `docs/features/F08-tester-prompt.md` |
| F09 | Verifier tối thiểu: chạy lại test của finding hai lần sau reset | L1: finding tái hiện được giữ, không tái hiện được bị trả về | 0 | xong | `docs/features/F09-verifier.md` |
| F10 | Reporter tối thiểu: campaign report Markdown | Report liệt kê unit theo trạng thái và finding | 0 | xong | `docs/features/F10-reporter.md` |
| F11 | `qadept run` trọn luồng, chạy tiếp sau khi dừng | Tiêu chí W0 ở `tech/07` mục 2 | nhỏ | xong | `docs/features/F11-qadept-run.md` |

### W1. Hiểu và kiểm
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F12 | Area cho mọi operation; skeleton unit K1 đến K6 | 0 | xong (`docs/features/F12-areas-aspects.md`) |
| F13 | Analyst: area map, expectation mã ổn định, rule unit, basis, xếp hạng luật | nhỏ | kiểm (xếp hạng luật ở F34; basis của unit tính lúc snapshot ở F25 phần 2; `docs/features/F13-analyst.md`) |
| F14 | Verifier kiểm lý do FAIL, câu trích nguyên văn, vị trí code; cổng nhận scenario | 0 | xong (`docs/features/F14-verifier-checks.md`) |
| F15 | Reviewer theo lô: phân loại, độ tin, gộp tinh | nhỏ | xong (`docs/features/F15-reviewer.md`) |
| F16 | Chuyển case `superset-multi-eval` sang repo này; smoke 12/12 | 0 | xong (`docs/features/F16-superset-case.md`) |
| E1 | Thí nghiệm task size và chi phí area (`arch/11`) | lớn (khoảng 35 USD) | chưa làm |
| F40 | Follow-up analysis: Analyst vòng hai sau khi Tester xong area | nhỏ | kiểm, đạt trên bench v2 (component run 2 lượt: 24, 30 bug key so với 21,7; +5,3, khoảng tin 90% [1,7; 9,0]; chi phí +65%); đề xuất bật mặc định, chờ anh duyệt; `docs/features/F40-analyst-followup.md` |
| F29 | Ranh giới area theo quan hệ resource; unit xuyên area (không chặn W1, cần trước khi sang hệ thống đích) | 0 rồi nhỏ | kiểm (phần 1 gộp theo đồ thị, hệ thống đích access cạnh bị cắt 52 xuống 34; phần 2 `analyst_cross` L0, L1 đạt, chưa L2; LLM rà cách chia chưa làm; `docs/features/F29-cross-area.md`) |

### W2. Quét và rà
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F17 | Scanner: st-scan theo area, 5xx thành finding thẳng (không LLM), phần cần phán đoán thành triage unit | 0 | kiểm (L1 `f17-l1`; `docs/features/F17-scanner.md`) |
| F18 | Rà traffic tất định thành triage unit | 0 | xong, mặc định bật (`docs/features/F18-traffic-review.md`) |

### W3. Song song và môi trường
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F19 | Proxy trong `qadept`: gắn session theo IP, rate limit, chặn system operation, object registry | 0 | kiểm (phần còn thiếu sau F31: gắn session qua DNS ngược, giới hạn theo session; `docs/features/F19-proxy-sessions.md`) |
| F20 | Data zone, dọn dẹp, health, circuit breaker | 0 | kiểm (circuit breaker nối Dispatcher, L0 và L1 VAmPI; data zone dựa vào F31, F39; `docs/features/F20-env-health.md`) |
| F21 | N session song song | nhỏ | kiểm (L0, lượt thật N=2: 25 phút so với 56; `docs/features/F21-parallel.md`) |
| F31 | Proxy cho target thật: tài khoản ngoài tầm agent, làm mới token, write scope `own`, chặn system operation, giới hạn tốc độ (một phần F19, làm sớm cho bàn giao) | 0 | kiểm (L0, L1 đạt; L2 Mealie qua proxy đạt, 9 finding verified; chưa chạy trên hệ thống đích; `docs/features/F31-target-proxy.md`) |
| F35 | Prompt Tester và Analyst hướng vào lỗi tool quét bỏ sót  | nhỏ | xong (L2 `f35-l2`: lỗi logic 3 lên 8, 12/24 đã được upstream sửa; `docs/features/F35-logic-focus.md`) |
| F34 | Rule unit: bỏ trần 12 (thành 40), xếp hạng theo nguồn, Dispatcher chạy theo hạng; Analyst không sinh K2 khi cấu hình không có | 0 | kiểm (L0; đo chung với F35; `docs/features/F34-rule-unit-ranking.md`) |
| F33 | Report đưa lỗi logic lên đầu, gom 5xx theo nhóm và độ khó với tool quét | 0 | kiểm (`docs/features/F33-report-logic-first.md`) |
| F32 | Campaign report dễ đọc: bước tái hiện từ scenario và lần chạy lại, bản HTML tự chứa, Markdown dạng bug ticket có lệnh curl | 0 | kiểm (L0 đạt, sinh lại 3 lượt cũ; `docs/features/F32-report-html.md`) |
| E2, E3b | Thí nghiệm model, knowledge, song song (`arch/11`) | lớn (khoảng 55 USD) | chưa làm |

### W4. Người và quản lý
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F22 | Manager: kế hoạch campaign, budget checkpoint, escalation | nhỏ | intake kiểm (`docs/features/F22-intake.md`); budget checkpoint, soft cap mức C, Manager ở mốc 50%/75% kiểm L0 (`docs/features/F22-budget-checkpoint.md`); Manager chưa L2 |
| F23 | Inbox, human queue, autonomy level theo cấu hình, lệnh `queue` và `decide` | 0 | kiểm: human queue (`docs/features/F23-human-queue.md`); inbox, `run --from-inbox`, autonomy A đến D theo cấu hình (`docs/features/F23-inbox-autonomy.md`, L0) |
| F24 | Progress report, coverage ledger, cost ledger | 0 | kiểm (L0, chạy trên ledger `f41-cal-1`; `qadept progress`, `qadept coverage`, mục 10 của report; checkpoint tự động ở F22; `docs/features/F24-progress-coverage-cost.md`) |
| F36 | Skill theo aspect K3 đến K8 cho Tester, có nguồn (research ở `research_notes/aspects/`) | nhỏ | kiểm, không đạt (bản dài kém hơn, bản ngắn ngang); không merge, branch `feature/F36-aspect-skills`, `research/F36-short-skills` |
| F39 | Dọn object department đã tạo trên target (`qadept cleanup`) | 0 | kiểm L0, dry-run (`docs/features/F39-cleanup.md`) |
| F38 | UI web tối thiểu (`qadept serve`): campaign, finding, unit, human queue, test brief | 0 | kiểm (`docs/features/F38-ui.md`) |
| F48 | UI cho cả pipeline: trợ lý (intake), chạy campaign, inbox, thiết lập môi trường và preflight, tiến độ và chi phí, theme tối | 0 | kiểm (trình duyệt và L0; `docs/features/F48-ui-pipeline.md`) |
| F46 | Clarification: Tester ghi câu hỏi khi expectation mơ hồ, Analyst trả lời theo lô có nguồn trích, phần còn lại lên human queue (F23) | 0 rồi nhỏ | kiểm, L2 không đạt (`f46-c-clarify`: 17/17 câu lên người vì docs không nêu luật quyền; giữ tắt; `docs/features/F46-clarification.md`) |
| F37 | `kit cross-account`, `kit mass-assign` cho K3, K4, K6 | 0 | kiểm (`docs/features/F37-authz-tools.md`) |
| F49 | K2 giao lại cho agent theo luật, Scanner chạy cùng campaign (chỉ cấu hình) | nhỏ | kiểm: `vikunja-2-k2scan` (5,43 USD) bắt 7/15 lỗi catalog so với 5/15 của `vikunja-1`, gốc lỗi catalog 5 so với 2, lỗi thật 9 so với 2 (Scanner 4 ngoài catalog); precision chấm mù 98% (lượt 1 100%), 28 gốc lỗi khác nhau so với 21; đạt cả bốn ngưỡng; K2 cho agent chưa thêm, chờ sửa K2 và lặp trên Mealie (`docs/features/F49-k2-scanner-together.md`) |
| F50 | Scanner chạy nền song song với các session; Verifier chờ Scanner | 0 | xong (lượt thật `night-base-1`: finding không tái hiện 3,3 %; `docs/features/F50-scanner-background.md`) |
| F51 | Stack Mealie thứ hai (`mealie-multi-eval-b`, cổng 19127) để chạy hai lượt song song | 0 | xong (merge develop 02/12) |
| F52 | Unit theo quan hệ giữa object (K6/K4: không tồn tại, khác phạm vi, đã xóa) | nhỏ | không nhận: `night-relation` 42 upstream fixed bug so với 44; code có trong develop qua merge F53, mặc định tắt ( `docs/features/F52-relation-units.md`) |
| F53 | Unit giá trị biên theo schema (K2) | nhỏ | nhận: `night-boundary` 49 upstream fixed bug so với 44, merge develop 02/12 (kèm code F52, mặc định tắt; `docs/features/F53-boundary-units.md`) |
| F54 | Reviewer rà mẫu unit `passed` (bật `review_passed_sample`) | nhỏ | không nhận: bước 2 `night-review-passed-2` 39 upstream fixed bug so với 44 (G7 giảm 5, G6 tăng 3) (branch `research/review-passed`; `docs/features/F54-review-passed.md`) |
| F55 | Kịch bản nhiều bước cho lỗi chuyển trạng thái | vừa | đo: code xong trên `research/multistep-scenarios` (L0 252/252), lượt `night-sequence` đang chạy (`docs/features/F55-multistep-scenarios.md`) |
| F56 | Tự chạy vòng tiếp theo trong campaign (Manager viết yêu cầu) | vừa | đo: code xong trên `research/auto-next-run` (L0 253/253, L1 relay đạt), lượt `night-auto-runs` chờ stack B (`docs/features/F56-auto-next-run.md`) |

**Nháp cho F22 (anh nêu 29/11, chưa thiết kế):** test plan theo yêu cầu người dùng, thay cho plan do code lập.
- Hiện tại: code sinh unit theo khuôn, Dispatcher lấy việc theo role rồi id; `priority` từ risk của Analyst chỉ có tác dụng trong area; budget chỉ có trần mỗi task và trần campaign.
- Muốn: một bước LLM đọc yêu cầu (ví dụ "test kỹ thanh toán trước release"), danh sách area, risk của Analyst, ticket Jira gần đây; viết test plan gồm area nào, thứ tự, budget mỗi area, aspect cần dồn, phần bỏ qua kèm lý do.
- Người duyệt plan trước khi tốn token (mức C); Dispatcher xếp việc và chia budget theo plan (ghi `areas.risk`, `areas.budget_share`, đã có cột).
- Bản nhẹ có thể làm sớm: `--goal` đưa vào task Analyst, một session Planner cuối analyze mode viết `test-plan.md`.

### W5. Bản mới
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F25 | Baseline snapshot, diff, `stale`, regression suite chạy lại, retest, kiểm phiên bản khớp | nhỏ | kiểm: phần 1 `qadept retest` (`docs/features/F25-retest.md`); phần 2 `qadept snapshot`, `qadept diff --apply` với basis của unit (`docs/features/F25-incremental.md`, L0 và dữ liệu thật); còn hồi quy tự động sau diff |

### W6. Bàn giao
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F26 | `qadept.yaml`, preflight đầy đủ, `qadept init` (`tech/05`) | 0 | kiểm (YAML cùng schema JSON, `qadept init`, preflight workspace, autonomy, health; `docs/features/F26-config-init.md`) |
| F27 | Xác thực bằng subscription, phép thử mức lộ bí mật | nhỏ | kiểm (`secret_exposure.py`: token model nhìn thấy trong container, bí mật tài khoản target không, output lọc sạch; subscription cùng cơ chế; `docs/features/F27-secret-exposure.md`) |
| F28 | Diagnostic bundle, hướng dẫn cho bên nhận | 0 | kiểm (`qadept bundle`, lọc bí mật, chạy trên `f41-cal-1`; `docs/features/F28-bundle.md`; RUNBOOK từ F30) |
| F30 | Analyze mode, nhiều nguồn, `preflight`, `prepare-docs`, analysis report, RUNBOOK (bản rút gọn của W6 cho bàn giao 30/11) | nhỏ | kiểm (`docs/features/F30-analyze-handover.md`) |

### W7. Đo
| Mã | Việc | Token | Trạng thái |
| --- | --- | --- | --- |
| M1 đến M6 | Theo `arch/10` mục 5 (tiêu chí đề xuất dùng tạm, chờ anh duyệt) | lớn | M5 Superset đo 01/12: độ chính xác 12/12, 4 gốc lỗi thật, ngang lượt cũ (phần so với Schemathesis chưa đo); M2 VAmPI (0 token): Scanner một mình kích hoạt 3/9 lỗi công bố, báo đúng 0; department kích hoạt 5 đến 6, báo đúng 2 đến 3, không lỗi nào chỉ Scanner bắt được, đạt tiêu chí M2 trên VAmPI; M1, M3, M4, M6 chưa làm |
| F41 | Bench v2: bug pool, chấm theo bug key, 6 area chưa vắt kiệt chọn theo bản vá upstream, component run; hiệu chỉnh khoảng 20 USD | 0 rồi nhỏ | build (pool, chấm, xếp hạng area, cắt ledger xong; L1 replay `tester`, `followup` đạt; 6 area đã duyệt; hiệu chỉnh bước 1 xong (10,93 USD; trung bình 21,7 bug key, core 43%, nhiễu ±2,6 hơi trên ngưỡng 2); `docs/features/F41-bench-v2.md`) |
| F42 | Scanner dùng id thật (id lấy từ GET cho tham số path và trường id trong body, `enum` cho fuzzing) và pha stateful riêng mỗi area | 0 | kiểm (L2 bench: 21 bug key so với 21,7, không thêm lỗi thật; giữ tắt; `docs/features/F42-scanner-real-ids.md`) |
| F43 | Standard invariant: danh mục kỳ vọng chung có nguồn chuẩn (RFC 9110, RFC 5789, OWASP API 2023, RESTler), dùng làm nguồn expectation | 0 rồi nhỏ | kiểm (2 lượt component trên bench: +1,3 bug key, khoảng tin chứa 0, chưa kết luận; giữ tắt; `docs/features/F43-standard-invariants.md`) |
| F44 | Cách ly lượt chạy: tên tool container theo workspace, khóa theo case trong harness | 0 | kiểm (L0 đạt, thử chạy chồng bị chặn; `docs/features/F44-run-isolation.md`) |
| F45 | Nhiều run trong một campaign: `run --request` theo yêu cầu tùy ý của người dùng, run brief, campaign summary, Analyst, Tester, Reviewer nhận lịch sử theo phạm vi | nhỏ | kiểm, L2 đạt (run 2: 30 bug key tích lũy so với hợp 2 lượt độc lập 26 đến 27; `docs/features/F45-continuation.md`) |
| F47 | Miss analysis: bug card, detection funnel G0 đến G8, miss cause theo aspect, loại lỗi, mức tài liệu; differential replay; đo tác động theo khâu cho từng tính năng | 0 (catalog lỗi upstream chưa ai tìm ra: nhỏ, hỏi anh) | build (branch `feature/F47-miss-analysis`; `docs/features/F47-miss-analysis.md`) |

## Việc tiếp theo (01/12 sáng, sau đêm làm việc; chi tiết `notes/REPORT-0112.md`)
1. **Anh duyệt:** bật F40 mặc định (đạt trên bench, +65% chi phí); tiêu chí M1 đến M6 (đang dùng tạm bản đề xuất của `arch/10`); merge `develop` vào `main`.
2. **Đo tiếp (tốn token):** L2 của F29 phần 2 (`cross_area`, nhắm lỗi quan hệ và chuỗi nhiều bước, hiện bắt 54% và 0%) và Manager (F22); lượt thứ ba của F43 nếu muốn kết luận; E1 (task size); M1, M3, M4, M6.
3. **Cải tiến theo chẩn đoán F47:** lỗi giá trị cụ thể (49%) cần K2 có luật từ Analyst, không phải thêm quét (F42 không thêm lỗi); lỗi quyền theo vai trò không có trong docs cần người trả lời human queue (G0, G7 `blocked_by_doubt`).
4. **F41:** gộp bug key theo chữ ký replay để bỏ nhiễu do lệch aspect.
5. **Môi trường đo:** dừng các stack của repo cũ trước lượt đo dài (đã gây hết bộ nhớ một lần).

## Việc để sau (anh duyệt 30/11)
- F41: bản vá đối chứng cho Superset (một bản phát hành sau) để case giữ lại có lỗi thật.
- F40: Analyst vòng một bỏ 4 đến 8 unit mỗi lượt vì unit không expectation trùng mã (operation, aspect); Reviewer chưa gộp finding vòng hai với vòng một cùng bug key.
- F41: bug key theo (operation, aspect) có thể gộp hai lỗi khác nhau trên cùng operation, hoặc tách một gốc lỗi dùng chung handler.
- F42: Scanner chỉ dùng id của tài khoản đầu; dùng id thuộc scope khác để Scanner thử K4.
- F43: tìm nguồn trích được cho phân trang, lọc, sắp xếp (JSON:API, Google AIP-158), rồi thêm rule.
- Tester yếu ở K7: lỗi K7 trong area đã test có được gọi tới nhưng chưa lượt nào kích hoạt (số đếm từ phiên chấm, không ghi tên lỗi).
- F44: các script harness khác dùng SUT (`f31_l2.py`, `upstream_check.py`, `smoke.py`) chưa lấy khóa theo case.
- F36: thử lại skill theo kiểu Strix (`usestrix/strix`, `strix/skills/vulnerabilities/`): skill nhỏ theo defect class của F47 (ví dụ `object_ownership`), chỉ nạp khi unit thuộc đúng defect class, thay cho một skill dài cho cả aspect. Ghi chép chi tiết, ánh xạ defect class sang skill Strix và thiết kế đề xuất: `research_notes/strix/README.md`; 11 skill gốc chép ở `research_notes/strix/skills/`. Đo khi có bench phân biệt tốt hơn (Mealie dao động khoảng 5 lỗi thật giữa hai lượt cùng cấu hình).
- Từ Strix, cân nhắc thêm: kết quả `not_applicable` có lý do và kết luận từ đọc code phải nêu control ở đâu (`skills/analysis/counterevidence.md`); coverage tách phần agent tự khai và phần máy ghi; draft finding trích mã traffic của proxy; ca đối chứng không kích hoạt lỗi cạnh ca nghi lỗi (skill `hurl`); Tester gửi lại request đã bắt và sửa một trường (`repeat_request`).
