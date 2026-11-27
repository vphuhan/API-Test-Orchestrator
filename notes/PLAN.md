# Kế hoạch và tiến độ

Kế hoạch dựng department API testing ảo theo `docs/arch/ARCHITECTURE.md` (nghiệp vụ) và `docs/tech/` (kỹ thuật). Build theo walking skeleton (`docs/tech/07-build-strategy.md`): W0 là bản tối thiểu chạy trọn luồng, W1 đến W7 là các lần làm dày.

Mỗi tính năng có một tài liệu ở `docs/features/` (quy ước ở `CLAUDE.md`). File này chỉ giữ trạng thái, tiêu chí xong và liên kết.

**Trạng thái:** chưa làm · thiết kế · build · kiểm · xong · chặn (ghi lý do).
**Token:** 0 (chỉ code và Docker) · nhỏ (dưới 5 USD, hỏi anh) · lớn (hỏi anh, kèm chi phí ước).

Cập nhật lần cuối: 27/11/2026.

## Mốc

| Mốc | Mục tiêu | Xong khi | Trạng thái |
| --- | --- | --- | --- |
| A | Kiến trúc nghiệp vụ và kỹ thuật | `docs/arch/` và `docs/tech/` được duyệt | chờ anh duyệt `docs/tech/` |
| P | Chuẩn bị: quét an toàn | F01, F02 xong | kiểm (F01 xong, F02 đang kiểm lại sau khi đổi mục đích) |
| W0 | Walking skeleton | Tiêu chí ở `tech/07` mục 2 | xong (27/11) |
| W1 | Hiểu và kiểm (Analyst, Reviewer, mọi aspect) | `tech/07` mục 3 | chưa làm |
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
| F12 | Area cho mọi operation; skeleton unit K1 đến K6 | 0 | chưa làm |
| F13 | Analyst: area map, expectation mã ổn định, rule unit, basis, xếp hạng luật | nhỏ | chưa làm |
| F14 | Verifier kiểm câu trích nguyên văn và tự chứa | 0 | chưa làm |
| F15 | Reviewer theo lô: phân loại, độ tin, gộp tinh | nhỏ | chưa làm |
| F16 | Chuyển case `superset-multi-eval` sang repo này; smoke 12/12 | 0 | chưa làm |
| E1 | Thí nghiệm task size và chi phí area (`arch/11`) | lớn (khoảng 35 USD) | chưa làm |

### W2. Quét và rà
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F17 | Scanner trong Dispatcher: nạp kết quả thành kết luận và triage unit, chạy song song với Analyst | 0 | chưa làm |
| F18 | Rà traffic tất định thành triage unit | 0 | chưa làm |

### W3. Song song và môi trường
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F19 | Proxy trong `qadept`: gắn session theo IP, rate limit, chặn system operation, object registry | 0 | chưa làm |
| F20 | Data zone, dọn dẹp, health, circuit breaker | 0 | chưa làm |
| F21 | N session song song | nhỏ | chưa làm |
| E2, E3b | Thí nghiệm model, knowledge, song song (`arch/11`) | lớn (khoảng 55 USD) | chưa làm |

### W4. Người và quản lý
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F22 | Manager: kế hoạch campaign, budget checkpoint, escalation | nhỏ | chưa làm |
| F23 | Inbox, human queue, autonomy level theo cấu hình, lệnh `queue` và `decide` | 0 | chưa làm |
| F24 | Progress report, coverage ledger, cost ledger | 0 | chưa làm |

### W5. Bản mới
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F25 | Baseline snapshot, diff, `stale`, regression suite chạy lại, retest, kiểm phiên bản khớp | nhỏ | chưa làm |

### W6. Bàn giao
| Mã | Tính năng | Token | Trạng thái |
| --- | --- | --- | --- |
| F26 | `qadept.yaml`, preflight đầy đủ, `qadept init` (`tech/05`) | 0 | chưa làm |
| F27 | Xác thực bằng subscription, phép thử mức lộ bí mật | nhỏ | chưa làm |
| F28 | Diagnostic bundle, hướng dẫn cho bên nhận | 0 | chưa làm |

### W7. Đo
| Mã | Việc | Token | Trạng thái |
| --- | --- | --- | --- |
| M1 đến M6 | Theo `arch/10` mục 5, chốt tiêu chí với anh trước | lớn | chưa làm |

## Việc tiếp theo
1. Commit W0.
2. W1 (`tech/07` mục 3). Ưu tiên đầu: F14 (Verifier kiểm lý do FAIL và tính tự chứa; lỗ hổng ở `docs/features/F09-verifier.md` mục 7), rồi F12, F13, F15, F16.
3. Prompt Tester: nhấn mạnh test tái hiện phải tự dựng object (`docs/features/F08-tester-prompt.md` mục 6).
4. F02: chạy lại L1 với dừng sớm.
5. Xác thực model: relay đang hết hạn mức (429) và không còn opus; lượt L2 của W0 dùng subscription của anh với Haiku.
