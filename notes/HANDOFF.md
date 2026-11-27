# Handoff: mode2-explore

Đọc `README.md`, `docs/DESIGN.md`, `notes/REVIEW.md` trước. Người dùng là anh, em là Claude; trao đổi tiếng Việt, xưng anh/em, giải thích thuật ngữ, hỏi theo nhóm, không dùng em dash. Tài liệu dự án giọng trang trọng.

## Trạng thái (27/11/2026)
- Source Mealie v3.0.0 đã có ở `eval/cases/mealie-multi-eval/source` (32 bản vá áp sạch). Chưa kiểm trực tiếp với image.
- Kit (`src/agent_kit`), pipeline skeleton (`src/pipeline`, 1 test với Backend giả) đã viết. Chưa chạy với agent thật.
- Quyết định đã chốt: `notes/DECISIONS.md`. Còn mở: `notes/REVIEW.md` mục A (4, 5), C, D.

## Kiến trúc department API testing ảo (27/11, đang làm)
- Kế hoạch 13 bước (0 đến 12), mỗi bước một tài liệu trong `docs/arch/`, 4 điểm duyệt. Bản kế hoạch: `~/.claude/plans/pasted-content-id-acb4-l-n-k-graceful-pearl-of-dd8930ce-66ed-4f1a-b0c0-ae889da98c74.md`.
- Đã xong bước 0 đến 2 (`00-prior-art.md`, `01-requirements.md`, `02-baseline.md`). Anh đã trả lời 5 câu (ghi ở `01-requirements.md` mục 6): hai cách xác thực (relay, subscription), luôn có sandbox, nhiều repo cộng wiki, chưa cho chạy code, case thứ hai là Superset.
- Đã xong bước 3 và 4 (`03-organization.md`: 9 vai trò, điều phối ngoài sinh session, một department cho một repo; `04-human-in-the-loop.md`: 4 autonomy level A đến D, 21 loại quyết định). Anh đã duyệt 2 và chốt luồng xuyên service nằm ngoài bản đầu.
- Đã xong bước 5 đến 10 (`05-work-and-state.md` đến `10-observability-eval.md`). Chờ duyệt 3.
- Finding quan trọng ở bước 8: service treo ở t1 đến t3 là do `kit st-scan` gọi `POST /api/admin/backups/{tên}/restore` khoảng 30 giây đầu lượt. Chưa kiểm xác nhận bằng lượt quét loại trừ restore.
- Anh đã duyệt 3. Đã xong bước 11 (`11-experiments.md`: E0, E3a 0 token; E1, E2, E3b tốn token, khoảng 90 USD) và bước 12 (`ARCHITECTURE.md`, có thứ tự dựng 13 việc). Chờ duyệt cuối.
- Lượt t1 đến t3 đã chạy (0,64, 0,17, 1,03 USD). Đã sửa `src/pipeline/pipeline.py`: parser `_results`, postscan sau review trả về, báo cáo có mục chưa chấp nhận, reset sau quét sẵn. Chưa commit.

## Build (từ 27/11)
- Quy ước ở `CLAUDE.md`: term tiếng Anh theo `docs/GLOSSARY.md`; mỗi tính năng một file ở `docs/features/`; tiến độ ở `notes/PLAN.md`.
- Kiến trúc kỹ thuật ở `docs/tech/` (00 đến 07), chờ anh duyệt. Build theo walking skeleton: W0 rồi W1 đến W7.
- F01 xong. F02 đã đổi mục đích (số worker của Scanner và giới hạn tốc độ của proxy). Luật mới qua L0, chưa chạy lại L1. Phát hiện: Mealie sập ở 16 luồng.
- **W0 xong (27/11).** `python3 -m qadept run` chạy trọn campaign. L1 với fake tester, dừng rồi chạy tiếp đều đạt. L2 với Tester Haiku qua subscription của anh trên `organizer-tags` (`eval/results/w0-l2c`): 8/8 unit có kết luận, 6 finding, 6/6 verified sau khi sửa hai lỗi của Verifier. Có 2 finding (F002, F003) verified vì sai lý do: test gọi id bịa. Đây là việc đầu của W1 (F14).
- 50/50 test L0. Commit đầu `88dc97d`; phần W0 sau đó chưa commit.
- Xác thực: relay đang 429 và không còn opus. Token subscription nằm trong Keychain `claude-subscription-token`, chỉ dùng khi anh cho phép từng lượt.

## Việc tiếp theo (theo thứ tự)
1. Chạy thử một lượt thật nhỏ: `python3 eval/harness/run.py --case mealie-multi-eval --run-id t1 --minutes 20 --max-usd 3` (tốn token, hỏi anh trước). Kiểm: định dạng đầu ra `kit test run` mà `Pipeline._results` đang đoán, agent chạy được `kit`, giai đoạn 2 và review chạy đúng.
2. Session chấm mù cho finding, nhãn "thấy được qua code", `kit routes`, luật thiết kế do agent đề xuất, `kit done` kiểm test chạy lại được (đã có).
3. Điều kiện không kit (`--no-kit`) chưa có hợp đồng đầu ra để chấm: cần quyết định.
4. Đo A/B/C.

Đã kiểm (27/11, 0 token, `eval/harness/smoke.py`): 12/12 gồm cô lập (agent chỉ thấy proxy, repo chỉ đọc, không thấy private/env/bản vá), `/openapi.json` qua proxy, traffic ghi đúng vào `eval/results`, `kit doctor`, `kit surface`, `kit done`, `claude` có trong container. Project dùng tiền tố `m2-` và cổng proxy 19027 nên chạy song song được với stack của repo cũ.

## Cần biết trước khi làm
- Đọc theo thứ tự: `README.md`, `notes/DECISIONS.md` (mọi quyết định đã chốt), `docs/DESIGN.md` (đầu vào, điều kiện A/B/C, cách đo, delta debugging), `notes/REVIEW.md` (việc mở), `src/pipeline/README.md`.
- Repo cũ (`/path/to/API Test Orchestrator`) chỉ đọc, đang có stack Mealie của nó chạy (cổng 18027). Project này dùng tiền tố `m2-` và cổng 19027 để không đụng.
- `git`: đã `git init` và stage, chưa có commit nào. Chưa chạy lượt agent thật nào.
- Xác thực model: relay (`ATO_RELAY_BASE_URL`, token trong Keychain `claude-relay`) qua `eval/harness/claude_local.py`; không dùng subscription.
- Chưa kiểm: định dạng đầu ra `kit test run` (giai đoạn 2 đang đoán), proxy với `/openapi.json` đã qua smoke test, source khớp image mới suy ra từ 32 bản vá áp sạch.
- Ba điểm anh nhấn mạnh: delta debugging thuộc pipeline (agent không có reset); luật thiết kế do agent đề xuất, người duyệt; review là session LLM độc lập.

## Quy tắc
- Tiết kiệm token: chỉ chạy test nhỏ; lượt đo lớn phải hỏi anh.
- Không tự chạy Codex, judge hay `codex exec` khi anh chưa bảo; session chấm gọi qua relay của module.
- Chạy benchmark phải log chi tiết agent.
- Session chấm mù: không đọc kết quả lượt hay số đo.
- Báo về một đầu mối là session chính.
