"""Công tắc tắt các phần của kit được rút ra từ lỗi đã biết của tập tune (review overfit 20/11).

`KIT_DEV_DERIVED=off` (variant đặt qua `kit_env`) dùng cho cấu hình đối chứng B0: so B (bật) với B0 (tắt) trên tập
eval cho biết các phần này có chuyển giao sang case chưa dùng để chỉnh hay không. Bảng đối chiếu phần nào rút từ
case nào nằm ở `bench/DEV_DERIVED.md` (ngoài kit, vì kit được mount vào container agent).

Phần bị tắt:
- `kit st-triage`: nhóm AZ01 từ ma trận quyền.
- `kit invariants`: I1, I4, I5, I6 và phần trường kiểu nội dung khai báo của I2. Giữ phần header Content-Type khác
  body của I2, I3, I7, I8.
- catalog: mọi idea có `dev_derived: true`.
"""
import os

DEV_INVARIANTS = ("I1", "I4", "I5", "I6")  # cộng phần design của I2


def dev_derived_on():
    return os.environ.get("KIT_DEV_DERIVED", "on").strip().lower() not in ("off", "0", "false", "no")
