"""Ranh giới giữa pipeline và nơi chạy. Pipeline không biết Docker, Claude Code hay mạng; chỉ gọi Backend.

Eval cắm một Backend dựng bằng Docker (proxy, container agent, reset service). Sản phẩm cắm Backend của nền tảng.
Test offline cắm Backend giả.
"""
from pathlib import Path
from typing import Optional, Protocol, Tuple


class Backend(Protocol):
    out_dir: Path  # thư mục /work/out nhìn từ phía pipeline

    def sh(self, cmd: str, timeout: int = 600) -> Tuple[int, str]:
        """Chạy lệnh trong sandbox của agent (có `kit`). Trả (mã thoát, đầu ra gộp)."""

    def agent(self, prompt: str, minutes: float, resume: bool = False, model: Optional[str] = None,
              fresh: bool = False) -> int:
        """Chạy một phiên agent với `prompt`. `resume`: nối tiếp phiên trước. `fresh`: context sạch (phiên review).
        Trả mã thoát."""

    def reset(self, warm: bool = True) -> bool:
        """Đưa service về trạng thái ban đầu. False nếu thất bại."""
