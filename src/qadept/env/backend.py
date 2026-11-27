"""Interface Backend: ranh giới giữa qadept và nơi chạy (docs/tech/03-contracts.md mục 5).

W0 chỉ cần chạy session. Các phương thức khác (preflight, health, zone, cleanup, tool, reset) thêm khi tính năng cần.
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Protocol


@dataclass
class SessionSpec:
    session_id: str
    role: str
    task_dir: Path
    out_dir: Path
    budget: dict = field(default_factory=dict)   # {"usd": ..., "minutes": ...}
    model: Optional[str] = None


@dataclass
class SessionResult:
    exit_code: Optional[int]
    cost_usd: float = 0.0
    turns: Optional[int] = None
    limited_until: Optional[str] = None
    error: Optional[str] = None        # lỗi của API model (429, 401...), không phải lỗi của role


class SessionHandle(Protocol):
    def poll(self) -> bool:
        """True khi session đã kết thúc."""

    def kill(self) -> None:
        """Dừng session (hết lease)."""

    def result(self) -> SessionResult:
        """Kết quả sau khi poll() là True, hoặc sau kill()."""


class Backend(Protocol):
    def run_session(self, spec: SessionSpec) -> SessionHandle:
        """Bắt đầu một session, không chờ nó xong."""
