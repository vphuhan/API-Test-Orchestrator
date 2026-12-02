# F44. Cách ly lượt chạy: tên tool container theo workspace, khóa theo case

Trạng thái: build · Mốc: W3 · Kiến trúc liên quan: `docs/tech/` (tiến trình), `docs/features/F21-parallel.md`

## 1. Mục tiêu
Sự cố 30/11 (`docs/features/F42-scanner-real-ids.md` mục 5): `f42-l1` và `f42-l1b` chạy chồng lên `f40-l2-rep` trên `mealie-multi-eval`.
- Tool container đặt tên `qa-tool-<department>` (`src/qadept/cli.py`). Lượt sau `docker rm -f` container của lượt trước. Verifier của `f40-l2-rep` chạy vào container của lượt khác: 92/92 lần chạy lại `ERROR`, 46/46 finding `returned`.
- Cùng một case dùng chung SUT, DB và proxy (một file log traffic). Lượt sau chuyển log của proxy sang thư mục của nó rồi tắt log khi xong; DB bị hai lượt cùng ghi.

## 2. Thiết kế
- **Tên tool container theo workspace:** `<tiền tố workspace>-tool`, dùng `_name_prefix(cfg)` đã có (hash đường dẫn workspace, F21 dùng cho session container). Hai campaign khác workspace không xóa container của nhau.
- **Khóa theo case trong harness:** `env.case_lock(c, run_id)` lấy `flock` không chờ trên `eval/results/.locks/<case>.lock`, ghi run id, pid, giờ bắt đầu vào file. Đã có người giữ thì dừng ngay với thông báo tên lượt đang giữ. Khóa tự nhả khi tiến trình kết thúc, kể cả khi bị kill. `qadept_run.py` lấy khóa trước khi bật env và giữ tới khi xong.
- Không khóa trong `qadept` (sản phẩm): trên target thật, proxy F31 và write scope `own` đã tách dữ liệu; nhiều department trên một target là trường hợp hợp lệ. Khóa chỉ cho case eval, nơi SUT, DB và log traffic là chung.

## 3. Tiêu chí xong
1. L0: `case_lock` lần hai trong khi lần một còn giữ thì báo lỗi có tên lượt giữ; nhả xong thì lấy lại được.
2. L0: tên tool container khác nhau cho hai workspace khác nhau, không còn chuỗi `qa-tool-{department}`.
3. Thử thật (0 token): chạy `qadept_run.py` lần hai trong khi lần một đang chạy, lần hai dừng ngay, lần một không bị ảnh hưởng.
4. Test cũ đạt.

## 4. Thay đổi code
- `src/qadept/cli.py`: tool container của `run` và `retest` đặt tên `_name_prefix(cfg) + "-tool"` thay cho `qa-tool-<department>`.
- `eval/harness/env.py`: `case_lock(c, run_id)` (flock không chờ trên `eval/results/.locks/<case>.lock`), lỗi `CaseBusy` có tên lượt đang giữ.
- `eval/harness/qadept_run.py`: lấy khóa ngay sau khi nạp case, giữ tới khi tiến trình kết thúc.
- `tests/test_f44_isolation.py` (mới, 2 test).

## 5. Kiểm thử
- **30/11, L0** (0 token): `python3 -m pytest -q tests` 156/156 đạt (2 test mới: khóa chặn lượt thứ hai cùng case, không chặn case khác, nhả xong lấy lại được; tên tool container khác nhau theo workspace). **Tiêu chí 1, 2, 4 đạt.**
- **30/11, thử thật** (0 token): trong khi `f42-l1c` đang chạy, gọi `qadept_run.py --run-id f44-lock-probe` trên cùng case: dừng sau 0,15 giây với thông báo "case mealie-multi-eval đang có lượt khác chạy (run f42-l1c, pid 28469, ...)", không tạo thư mục kết quả, không đụng env. **Tiêu chí 3 đạt** (phần lượt một không bị ảnh hưởng: xem `f42-l1c` ở F42 mục 5).

## 6. Đánh giá theo phần
- **Tên tool container:** chắc; cùng cơ chế với session container của F21.
- **Khóa theo case:** chặn được ở `qadept_run.py`, là điểm vào của mọi lượt L1, L2 hiện nay. Script harness khác chưa lấy khóa (mục 7).

## 7. Còn mở
- Các script harness khác cũng dùng SUT (`f31_l2.py`, `upstream_check.py`, `smoke.py`) chưa lấy khóa.
