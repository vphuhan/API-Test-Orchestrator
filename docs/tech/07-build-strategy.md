# Tech 07. Chiến lược build: walking skeleton rồi làm dày

## 1. Vì sao
Nếu build theo tầng (ledger, rồi planning, rồi Dispatcher...), phải tới gần cuối mới thấy cả department chạy trọn luồng, nên lỗi ghép nối lộ muộn. Walking skeleton làm ngược lại: dựng trước một bản tối thiểu chạy trọn luồng thật trên Mealie, sau đó mỗi lần làm dày một phần mà vẫn giữ trọn luồng chạy được.

## 2. W0: walking skeleton
**Phạm vi:**
- `qadept run --new` trên Mealie, giới hạn ở **một area** chọn bằng cấu hình.
- Skeleton unit chỉ gồm K3 (quyền) và K5 (vòng đời) cho area đó.
- Dispatcher tuần tự, mỗi lúc một session, có lease và attempt.
- Tester dùng prompt hiện có (rút từ playbook B5 đến B7), nhận `task.json`, ghi `task-result.json` bằng `kit unit set`.
- Verifier: chạy lại test của finding hai lần sau reset (lấy từ `postscan` hiện có).
- Reporter: một campaign report bằng Markdown.
- Ledger đầy đủ lược đồ ở `02-ledger-schema.md`. Bảng và event chưa dùng tới vẫn tạo sẵn.

**Không có trong W0:** Manager, Analyst, Reviewer, Scanner, song song, data zone, human queue, incremental, subscription.

**Xong khi:**
1. Một lệnh chạy hết campaign. Mọi unit của area có kết luận trong ledger. Report liệt kê finding.
2. Dừng giữa chừng (kill tiến trình) rồi `qadept run` lại thì chạy tiếp, không làm lại unit đã có kết luận.
3. L0 và L1 (session giả) đạt. Một lần L2 với Tester thật, chi phí dưới 5 USD.
4. `src/pipeline/pipeline.py` không còn được dùng trong đường chạy chính.

## 3. Các lần làm dày
Mỗi lần kết thúc bằng một lượt chạy trọn luồng trên Mealie và ghi kết quả vào tài liệu tính năng.

| Lần | Thêm gì | Kết thúc khi |
| --- | --- | --- |
| W1. Hiểu và kiểm | Analyst (area map, expectation, rule unit, basis), Reviewer theo lô, Verifier kiểm câu trích, mọi area và aspect K1 đến K7 | Một campaign 3 area có finding đi hết quality funnel; E1 |
| W2. Quét và rà | Scanner nạp kết quả thành kết luận và triage unit, rà traffic, chạy song song với Analyst | Không còn thời gian chết chờ quét; tín hiệu 5xx trong traffic đều có triage unit |
| W3. Song song và môi trường | Proxy trong `qadept`, object registry, data zone, circuit breaker, N session song song | Hai Tester song song không xung đột; E2, E3b |
| W4. Người và quản lý | Manager, inbox, human queue, autonomy level theo cấu hình, budget checkpoint, progress report | Campaign chạy từ yêu cầu "test kỹ X" tới report, có mục mức C và D đúng mặc định |
| W5. Bản mới | Baseline snapshot, diff, `stale`, regression suite chạy lại, retest | Hai chiều bản lỗi và bản vá trên Mealie (`arch/07` mục 6) |
| W6. Bàn giao | `qadept.yaml`, preflight đầy đủ, subscription, Superset (F23), diagnostic bundle | Dựng department cho Superset chỉ bằng file cấu hình |
| W7. Đo | Đóng băng, M1 đến M6 | Kết quả đo theo tiêu chí đã chốt |

## 4. Quy tắc trong lúc build
- **Trọn luồng luôn chạy được.** Không merge thay đổi làm hỏng lượt L1 của lần làm dày trước.
- **Tính năng nằm trong một lần làm dày.** Tính năng lớn chia nhỏ cho vừa.
- **Code giữ nguyên chỗ cũ khi chưa cần chuyển.** Ví dụ kit vẫn ở `src/agent_kit`. Chỉ chuyển code từ `eval/harness` sang `qadept` khi lần làm dày đó cần.
- **Mọi lượt L2 và L3 hỏi anh trước** (CLAUDE.md).

Danh sách tính năng theo từng lần làm dày nằm ở `notes/PLAN.md`.
