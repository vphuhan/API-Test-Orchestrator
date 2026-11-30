"""Phần dùng chung cho Scanner và rà traffic: task `scanner`, operation theo template, tài khoản."""
import json
import re
from urllib.parse import urlsplit
from ..ledger.ids import last_task_seq

ROLE = "scanner"
TRIAGE_PRIORITY = 4  # F34: trên skeleton (0), dưới rule unit có nguồn (từ 5)
WRITES = {"POST", "PUT", "PATCH", "DELETE"}
RFC_5XX = ("The 5xx (Server Error) class of status code indicates that the server is aware that it has erred or is "
           "incapable of performing the requested method.")


def scanner_task(led, campaign, unit_ids, actor="scanner"):
    """Task `scanner` chứa các unit Scanner tự kết luận; tạo và đánh dấu xong ngay (không giao cho session)."""
    n = last_task_seq(led)
    tid = f"t{n + 1:04d}"
    led.append("task.created", actor, {"id": tid, "campaign": campaign, "role": ROLE, "units": list(unit_ids),
                                       "budget": {}}, campaign=campaign)
    return tid


def finish_task(led, campaign, tid, summary, actor="scanner"):
    led.append("task.completed", actor, {"id": tid, "summary": summary}, attempt=0, campaign=campaign)


class OpMatcher:
    """Đổi path thật (`/api/items/42?x=1`) thành operation của spec (`GET /api/items/{id}`)."""

    def __init__(self, operations, base_path=""):
        self.base = (base_path or "").rstrip("/")
        self.rx = []
        for op in operations:
            method, _, path = op.partition(" ")
            parts = re.split(r"(\{[^}]+\})", path)
            pat = "".join("[^/]+" if p.startswith("{") else re.escape(p) for p in parts)
            self.rx.append((method.upper(), re.compile(f"^{pat}/?$"), path.count("{"), op))

    def match(self, method, target):
        path = urlsplit(target).path if "://" in target else target.split("?", 1)[0]
        if self.base and path.startswith(self.base + "/"):
            path = path[len(self.base):]
        hits = [(n, op) for m, rx, n, op in self.rx if m == method.upper() and rx.match(path)]
        return min(hits)[1] if hits else None  # ít tham số nhất: path cố định thắng path có {id}


def area_of_ops(led, areas=None):
    """{operation: area} cho các area của campaign."""
    out = {}
    for a in led.query("SELECT id, operations FROM areas"):
        if areas is None or a["id"] in areas:
            for op in json.loads(a["operations"] or "[]"):
                out[op] = a["id"]
    return out


def account_by_header(accounts, headers):
    """Tên tài khoản có header xác thực trùng với request (traffic của proxy eval chỉ có header)."""
    hs = {k.lower(): v for k, v in (headers or {}).items()}
    for a in accounts or []:
        ah = {k.lower(): v for k, v in (a.get("headers") or {}).items()}
        if ah and all(hs.get(k) == v for k, v in ah.items()):
            return a["name"]
    return None


def load_accounts(input_dir):
    from pathlib import Path
    f = Path(input_dir) / "accounts.json"
    if not f.exists():
        return []
    d = json.loads(f.read_text())
    return d.get("accounts", []) if isinstance(d, dict) else d
