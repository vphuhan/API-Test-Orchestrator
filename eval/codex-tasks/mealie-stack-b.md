# Nhiệm vụ Codex: stack Mealie thứ hai để chạy hai lượt cùng lúc, 02/12/2026

Làm trong worktree hiện tại (branch `research/mealie-stack-b`, tách từ `develop`). Được sửa `eval/harness/`,
`eval/cases/`, `tests/`, và viết tài liệu `docs/features/F51-mealie-stack-b.md` theo `docs/features/TEMPLATE.md`.
Commit trên branch này (message mở đầu `F51: `, kết thúc bằng dòng `Co-Authored-By: Codex <noreply@openai.com>`);
không push, không merge, không đổi branch khác. Không đọc `eval/private/`. Tiếng Việt trong docs, không em dash.

QUAN TRỌNG: đang có một lượt đo thật chạy trên stack `m2-mealie-multi-eval-*` (proxy cổng 19027, khóa
`eval/results/.locks/mealie-multi-eval.lock` ở checkout chính). TUYỆT ĐỐI không dừng, khởi động lại, reset hay gọi
`env/reset.sh` của stack đó; không chạy `qadept_run.py` với `--case mealie-multi-eval`. Chỉ đụng tới stack mới.

Mục tiêu: case `mealie-multi-eval-b` chạy song song với `mealie-multi-eval`, cùng image, cùng DB template và fixture,
cùng tài khoản và cùng `agent_input`, nhưng project compose, network, container, proxy, cổng (đề xuất 19127) và khóa
F44 riêng. Kết quả của lượt trên case `-b` phải chấm được như case gốc: `upstream_check.py`, `bench_score.py`,
`scorecard.py`, `diff_replay.py`, `miss_attrib.py` và `blind_grade.py` dùng chung dữ liệu chấm của `mealie-multi-eval`
(pool ở `eval/bench/mealie-multi-eval/`, oracle và catalog ở `eval/private/mealie-multi-eval/`): thêm cơ chế khai báo
trong `case.yaml` (ví dụ `grade_as: mealie-multi-eval`) và cho các script trên dùng nó khi tìm dữ liệu chấm, không
chép đáp án. Tránh nhân đôi `source/` (dùng đường dẫn tới source của case gốc nếu harness cho phép).

Các bước:
1. Đọc `eval/harness/env.py`, `qadept_run.py`, `smoke.py`, `backend_docker.py`, `reset_case.py`,
   `eval/cases/mealie-multi-eval/` để biết chỗ nào phụ thuộc id case, project, cổng, tên container.
2. Viết tài liệu F51 trước (mục tiêu, thiết kế, tiêu chí xong), rồi làm.
3. Kiểm 0 token: `python3 -m pytest -q tests` đạt; `python3 eval/harness/smoke.py --case mealie-multi-eval-b` đạt
   như case gốc; một lượt giả `python3 eval/harness/qadept_run.py --case mealie-multi-eval-b --run-id f51-l1-fake
   --areas organizer-tools --aspects K3 --new "F51 L1" --mode fake --parallel 2` chạy xong (`campaign c01: done`),
   và `scorecard.py --case mealie-multi-eval-b --run f51-l1-fake` chạy được. Trong lúc kiểm, xác nhận stack gốc vẫn
   chạy (`docker ps` thấy `m2-mealie-multi-eval-sut-1` Up) và không bị đụng.
4. Ghi mọi lần kiểm vào mục "Kiểm thử" của F51 (lệnh, kết quả, đạt hay không). Để stack `-b` chạy sau khi xong.
5. Kết thúc: in danh sách commit, kết quả kiểm, và việc session chính cần làm để merge.
