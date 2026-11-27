# agent_kit (Mode 2: Explore)

Agent đọc repo của dự án, tìm chỗ có thể sai, chứng minh qua API. Kit mount vào container tại `/kit`.

| Thành phần | Nội dung |
| --- | --- |
| `router.md` | Mục lục: đầu vào, luật bắt buộc (todo.md, decisions.tsv, cổng `kit done`), nguyên tắc, tự chủ |
| `worker.md` | Luật chung cho phiên con (subagent) |
| `playbooks/explore.md` | 8 bước: hồ sơ service, bản đồ repo, rút kỳ vọng, giả thuyết, thử, quét tất định, ghi phát hiện, cổng |
| `principles/` | 6 nguyên tắc lá, mỗi file một ý (có `code-is-not-the-oracle`) |
| `lib/`, `bin/kit` | Công cụ tất định: surface, model, build, probes, lifecycle, authz-matrix, st-scan, st-triage, suite, scenario, test, replay, doctor, invariants (oracle 2 lớp), finding, done |

Prompt viết bằng tiếng Anh; lời in của lệnh kit còn tiếng Việt. Tư liệu v4 cũ ở `reference/`.
