# F51. Stack Mealie thứ hai cho lượt đo song song

Trạng thái: xong · Mốc: 02/12/2026 · Kiến trúc liên quan `docs/arch/08-environment.md` mục 4, `docs/arch/10-observability-eval.md` mục 5 và F44

## 1. Mục tiêu

Lượt đo Mealie đang dùng `m2-mealie-multi-eval-sut-1`, proxy cổng `19027` và khóa F44 trong checkout chính. Thêm `mealie-multi-eval-b` để chạy một lượt độc lập ngay khi lượt đó đang chạy, với cùng điều kiện và dữ liệu chấm.

## 2. Thiết kế

- `extends: mealie-multi-eval` dùng lại cấu hình runtime, gồm tài khoản và cấu hình môi trường. Case B dùng liên kết tương đối tới `env/`, `agent_input/` và `source/` của case gốc. Trong worktree phụ, liên kết hai tài nguyên cục bộ bị Git bỏ qua (`source/`, `env/secret`) với checkout đã chuẩn bị fixture.
- ID `mealie-multi-eval-b` tạo project Compose, mạng, container, proxy, DB và khóa F44 riêng. Proxy nghe cổng `19127`. Hook init/reset nhận project và đường dẫn Compose của stack B. Các stack chấm lại của B có tên riêng và dùng cổng lệch thêm `100` theo mặc định.
- `grade_as: mealie-multi-eval` chọn pool, oracle và catalog dùng chung. Ledger, traffic, kết quả chấm và báo cáo giữ ID case thực thi. Báo cáo upstream và differential replay của B có thư mục con theo case để hai case dùng được cùng nhãn và ID lượt.
- Grader chạy trong worktree có thể lấy dữ liệu chấm riêng của case gốc từ checkout chính. Agent chỉ dùng input và source đã khai báo. Phần kiểm của F51 dùng dữ liệu giả để kiểm luồng grader.

## 3. Tiêu chí xong

1. Cả hai stack cùng lên. Container, mạng, cổng, DB và khóa F44 của B độc lập. ID container, thời điểm khởi động và số lần restart của stack gốc giữ nguyên trong lần kiểm.
2. `python3 -m pytest -q tests` đạt, gồm kiểm dùng chung dữ liệu chấm và ghi kết quả theo case thực thi.
3. Smoke của B đạt đủ các mục. Lượt giả `f51-l1-fake` chạy `organizer-tools`, `K3`, `--parallel 2` đến `campaign c01: done`. Scorecard tạo được từ lượt giả. Các lượt kiểm dùng 0 token và 0 USD.
4. Stack B vẫn chạy sau khi kiểm. Thay đổi nằm trong phạm vi F51 và được commit trên `research/mealie-stack-b`.

## 4. Thay đổi code

- `eval/cases/mealie-multi-eval-b/case.yaml` khai báo cấu hình kế thừa, dữ liệu chấm và cổng riêng.
- `eval/cases/mealie-multi-eval-b/agent_input` trỏ tới input của case gốc.
- `eval/cases/mealie-multi-eval-b/env` trỏ tới Compose, hook và fixture của case gốc.
- `eval/cases/mealie-multi-eval-b/source` trỏ tới source hiện có của case gốc.
- `eval/harness/env.py` nạp cấu hình kế thừa, đặt Compose cho hook và tra ID dữ liệu chấm.
- `eval/harness/upstream_check.py` dùng ledger và kết quả chấm mù của lượt B, ghi kết quả vào thư mục theo case và chọn cổng riêng.
- `eval/harness/bench_lib.py` đọc kết quả upstream theo case thực thi.
- `eval/harness/bench_score.py` tra pool theo `grade_as`.
- `eval/harness/scorecard.py` tra pool và khai báo oracle theo `grade_as`, lấy upstream và replay theo case thực thi.
- `eval/harness/diff_replay.py` dùng catalog chung và lưu replay theo case thực thi, với cổng riêng khi chạy Docker.
- `eval/harness/miss_attrib.py` chọn catalog và pool theo `grade_as`, lấy kết quả đúng worktree và giữ dữ liệu theo lượt dưới ID thực thi.
- `eval/harness/blind_grade.py` chọn oracle và danh sách lõi theo `grade_as`, ghi chi tiết của lượt dưới ID thực thi.
- `tests/test_f51_mealie_stack_b.py` kiểm chia sẻ tài nguyên, khóa riêng, đường dẫn chấm và kết quả theo case bằng dữ liệu mẫu.

## 5. Kiểm thử

Các lần kiểm ngày 02/12/2026 dùng 0 token và 0 USD. Các lệnh chạy dịch vụ chỉ nhắm case B.

| Lệnh hoặc script | Kết quả | Đánh giá |
| --- | --- | --- |
| `docker ps` và `docker inspect` trước khi dựng B | SUT gốc `Up (healthy)`, proxy cổng `19027`. Ghi nhận ID, `StartedAt` và `RestartCount` của SUT, DB và proxy gốc. | Đạt mốc đối chiếu cho tiêu chí 1 |
| Script chuẩn bị liên kết `source` và `env/secret` trong worktree | Lần đầu biến vòng lặp `path` ghi đè đường dẫn lệnh của zsh, nên `ln` thoát mã 127. Dừng trước khi tạo liên kết. | Chưa đạt tiêu chí 1 |
| Script chuẩn bị liên kết với biến `f51_asset` và `docker compose -p m2-mealie-multi-eval-b -f eval/cases/mealie-multi-eval-b/env/compose.yml config --format json` | Tìm thấy đủ tài nguyên dùng chung. Compose trả project và mạng dịch vụ riêng, image Mealie `v3.0.0`, Postgres `15` và bind khóa ký chỉ đọc. | Đạt phần cấu hình của tiêu chí 1 |
| `env.cmd_up(env.load_case("mealie-multi-eval-b"))` từ Python | Nạp `mealie_fixture`, thực hiện reset trên B và báo `healthy`. Mất 16,69 giây. B đã lên trước smoke nên smoke giữ stack chạy. | Đạt phần khởi động của tiêu chí 1 và 4 |
| `python3 eval/harness/smoke.py --case mealie-multi-eval-b` | 12/12 đạt, 418 dòng traffic, 22,87 giây. Proxy và OpenAPI trả 200. Container agent chỉ truy cập service qua proxy, source mount chỉ đọc. Kết quả tại `eval/results/smoke-013519/mealie-multi-eval-b/`. | Đạt phần smoke của tiêu chí 3 |
| `python3 -m pytest -q tests` | 239 bài đạt trong 7,35 giây theo pytest, 9,56 giây theo đồng hồ. Grader được kiểm qua dữ liệu giả và Docker được mô phỏng trong các bài thử chấm. | Đạt tiêu chí 2 |
| `python3 eval/harness/qadept_run.py --case mealie-multi-eval-b --run-id f51-l1-fake --areas organizer-tools --aspects K3 --new "F51 L1" --mode fake --parallel 2` | 6 unit, `campaign c01: done`, 2,88 giây. Báo cáo tại `eval/results/f51-l1-fake/mealie-multi-eval-b/ws/reports/c01.md`. | Đạt phần lượt giả của tiêu chí 3 |
| `python3 eval/harness/scorecard.py --case mealie-multi-eval-b --run f51-l1-fake` | Tạo `scorecard.md` và `scorecard.json` trong `eval/results/f51-l1-fake/mealie-multi-eval-b/`, 0,20 giây. Còn 20 ô chờ dữ liệu chấm hoặc điền tay. | Đạt phần scorecard của tiêu chí 3 |
| `python3 eval/harness/bench_score.py --case mealie-multi-eval-b --group fake=f51-l1-fake` | 0,16 giây. Pool có 3 mục lõi trong area được đo. Lượt giả có 0 finding được xác nhận upstream. | Đạt kiểm bổ sung cho dữ liệu chấm chung |
| `docker ps`, `docker inspect`, truy vấn `pg_database` trên B, `cmp -s` fixture và `test -f eval/results/.locks/mealie-multi-eval-b.lock` | Hai SUT `Up (healthy)`, giữ cổng `19027` và `19127` riêng. Hai stack có cùng ID image, mạng và volume khác nhau. DB B có `mealie` và `mealie_fixture`, fixture trùng từng byte với checkout chính. Khóa B tồn tại. ID, `StartedAt` và `RestartCount` của cả ba container gốc khớp ảnh chụp ban đầu. | Đạt tiêu chí 1 và phần giữ stack của tiêu chí 4 |
| Kiểm tệp kết quả bằng Python và mount bằng `docker inspect m2-mealie-multi-eval-b-proxy` | Scorecard đúng case và ID lượt, báo cáo campaign ghi `done`. Mount `/logs` trỏ tới `eval/results/` của worktree B. | Đạt đối chiếu kết quả và mount của tiêu chí 3, 4 |
| `git diff --check` và `git diff --cached --check` | Không có lỗi khoảng trắng. | Đạt rà soát thay đổi cho tiêu chí 4 |

## 6. Đánh giá theo phần

- Hạ tầng B đã chạy qua khởi tạo fixture, reset, smoke và lượt giả trong khi SUT gốc vẫn khỏe.
- Pool dùng chung đã chạy qua CLI thật. Đường dẫn oracle, catalog, upstream và replay được kiểm bằng dữ liệu mẫu. Xác nhận điểm chấm thực tế thuộc lượt chấm của session giữ đáp án.

## 7. Còn mở

- Session chính merge `research/mealie-stack-b` vào `develop` và chạy chấm thật với `--case mealie-multi-eval-b` khi có lượt cần chấm.
- Stack B đang ghi log qua bind mount `eval/results/` của worktree `stack-b`. Chạy lượt trên B từ worktree này trong khi giữ Docker stack hiện tại. Nếu chuyển điểm chạy sang checkout khác, dựng lại riêng B từ checkout mới sau khi B rảnh để bind mount trỏ vào thư mục kết quả tương ứng.
