# mode2-explore

Dự án con nghiên cứu **Mode 2 (Explore)** của agent kiểm thử API. Tách khỏi repo `API Test Orchestrator` (repo đó giữ nguyên, chỉ đọc). Làm lại sạch ngày 27/11/2026: không mang theo Mode 1 (Scoped, ticket), prompt và variant cũ.

**Câu hỏi:** khi agent được đọc cả repo của dự án (source, tests, docs, migration), nó tìm thêm được bao nhiêu lỗi so với chỉ đọc tài liệu và gọi API?

**Mọi thứ liên quan đánh giá nằm trong `eval/`** (case, đáp án, harness chấm và chạy).

| Thư mục | Nội dung |
| --- | --- |
| `eval/cases/mealie-multi-eval/` | Case Mealie v3.0.0, 32 lỗi có sẵn trên nền. `env/` dựng bản lỗi (`compose.yml`) và bản vá (`compose.fixed.yml`). `agent_input/` chỉ có `service.md`. Không đưa spec sẵn: agent tự gọi `/openapi.json` của service. `source/` là repo agent sẽ đọc (Mealie v3.0.0, đã lấy bằng `tools/fetch_source.sh`) |
| `eval/private/mealie-multi-eval/` | Đáp án: nhãn 32 lỗi, bản vá, kiểm hai chiều. Agent và phía chỉnh agent không đọc |
| `eval/harness/` | Chạy và chấm. Chạy: `run.py` (một lượt, cờ `--no-source`, `--no-kit`, `--dry-run`), `env.py` (dựng service, proxy, reset), `backend_docker.py` (Backend của pipeline), `smoke.py` (kiểm môi trường, 0 token), `proxy.py`, `claude_local.py`. Chấm: `diff_score.py`, `isolate.py`, `reset_check.py`, `run_report.py`, `process_metrics.py`, `testware.py`. `legacy/` chỉ để tham khảo |
| `src/agent_kit/` | Agent Mode 2. Prompt kiểu pstack: `router.md` (mục lục, luật bắt buộc), `worker.md` (luật cho phiên con), `playbooks/explore.md` (8 bước), `principles/` (6 nguyên tắc lá). Mã: `lib/` (lõi tất định, `findings.py` sổ phát hiện, `done.py` cổng kết thúc), `bin/kit` |
| `src/pipeline/` | Điều phối 5 giai đoạn quanh agent (quét sẵn, agent + cổng, quét sau, review độc lập, báo cáo). Chỉ gọi `Backend`, chưa có Backend thật |
| `reference/` | Tư liệu cũ giữ để thiết kế: `v4/` (router, worker, playbook discovery/triage, nguyên tắc, kỹ thuật), `deferred/` (verify5xx, spec-correct, enrich, chờ sổ phát hiện mới) |
| `docs/` | Tài liệu dự án: `DESIGN.md`, `GLOSSARY.md`, `arch/`, `features/`, `tech/` |
| `notes/` | Ghi chép trong quá trình build: `DECISIONS.md`, `HANDOFF.md`, `REVIEW.md`, `PLAN.md` |

Chưa chạy lượt nào. Test cũ đã bỏ hết; mới kiểm được cú pháp và import của harness và kit.
