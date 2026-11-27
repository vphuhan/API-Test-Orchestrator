"""Tiện ích chung của agent kit: đường dẫn, thời gian còn lại, tài khoản, HTTP client có User-Agent riêng.

Kit chạy trong container agent (Python /opt/tools có requests, pyyaml). Mọi đường dẫn đọc từ biến môi
trường để test được trên máy host.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

OUT = Path(os.environ.get("KIT_OUT", "/work/out"))
INPUT = Path(os.environ.get("KIT_INPUT", "/work/input"))
BENCH_DIR = Path(os.environ.get("KIT_BENCH", "/bench"))
TRAFFIC = Path(os.environ.get("KIT_TRAFFIC", "/traffic/traffic.jsonl"))
VERSION = "0.1"


def ua(tool):
    return f"bench-kit/{tool} kit/{VERSION}"


def remaining_minutes():
    """Phút còn lại: hạn sớm hơn giữa hạn cả lượt (/bench/deadline) và hạn của stage hiện tại (pipeline)."""
    ends = []
    for f in (BENCH_DIR / "deadline", Path(os.environ.get("KIT_STAGE_DEADLINE", "/tmp/stage-deadline"))):
        try:
            ends.append(float(f.read_text().strip()))
        except (OSError, ValueError):
            pass
    return max(0.0, (min(ends) - time.time()) / 60) if ends else None


def footer():
    m = remaining_minutes()
    ev = OUT / "_harness-events.log"
    extra = ""
    if ev.exists() and ev.stat().st_size:
        extra = f" | harness có sự kiện mới, xem {ev}"
    if m is not None:
        print(f"[còn {m:.1f} phút{extra}]", file=sys.stderr)
    elif extra:
        print(f"[{extra.strip(' |')}]", file=sys.stderr)


def base_url():
    return os.environ.get("API_URL") or os.environ.get("BASE_URL", "").rstrip("/")


def spec_path():
    name = os.environ.get("SPEC_NAME")
    if name and (INPUT / name).exists():
        return INPUT / name
    for p in sorted(INPUT.iterdir()):
        if p.suffix in (".json", ".yaml", ".yml") and p.name not in ("accounts.json", "design-rules.json"):
            return p
    raise SystemExit("không tìm thấy spec trong " + str(INPUT))


def load_spec(path=None):
    import yaml
    p = Path(path) if path else spec_path()
    text = p.read_text()
    return json.loads(text) if p.suffix == ".json" else yaml.safe_load(text)


# Thao tác toàn hệ thống (docs/arch/08-environment.md mục 2): sao lưu, khôi phục, nhập, đổi cấu hình... Một lời gọi
# có thể làm service treo hoặc ghi đè dữ liệu của mọi người (E0: POST .../restore làm Mealie treo khoảng 4 phút).
# Lọc theo method là không đủ vì các hành động này thường là POST. Đây chỉ là gợi ý từ tên; dự án bổ sung mẫu riêng
# trong /work/input/system-ops.txt (mỗi dòng một regex, khớp với "METHOD /path") hoặc biến KIT_SYSTEM_OPS.
SYSTEM_OP_RE = re.compile(r"backup|restore|/import|migrat|/reset|/seed|purge|maintenance|/settings|/config|"
                          r"/debug|/flush|/wipe|/shutdown|/reindex|/rebuild", re.I)


def _system_patterns():
    pats = []
    f = INPUT / "system-ops.txt"
    if f.exists():
        pats += [ln.strip() for ln in f.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    if os.environ.get("KIT_SYSTEM_OPS"):
        pats.append(os.environ["KIT_SYSTEM_OPS"])
    return [re.compile(p, re.I) for p in pats]


def system_op(method, path):
    """True khi thao tác ghi có thể ảnh hưởng toàn hệ thống. Thao tác đọc (GET, HEAD, OPTIONS) không bao giờ tính."""
    m = method.upper()
    if m in ("GET", "HEAD", "OPTIONS"):
        return False
    return bool(SYSTEM_OP_RE.search(path)) or any(p.search(f"{m} {path}") for p in _system_patterns())


def accounts():
    """Danh sách tài khoản harness sinh từ case.yaml: [{name, headers:{...}}]."""
    f = INPUT / "accounts.json"
    if f.exists():
        return json.loads(f.read_text())
    return []


def peer_groups():
    """Nhóm tài khoản cùng vai trò (trường `role` trong accounts.json), mỗi nhóm ≥2 tài khoản: các peer dùng cho
    kiểm BOLA (object của người này không được lộ cho người kia)."""
    by = {}
    for a in accounts():
        if a.get("role"):
            by.setdefault(a["role"], []).append(a["name"])
    return {r: names for r, names in by.items() if len(names) >= 2}


def account_headers(name):
    if not name or name == "none":
        return {}
    for a in accounts():
        if a["name"] == name:
            return dict(a["headers"])
    raise SystemExit(f"không có tài khoản '{name}' trong accounts.json (có: {[a['name'] for a in accounts()]})")


def parse_headers(items):
    out = {}
    for h in items or []:
        k, _, v = h.partition(":")
        out[k.strip()] = v.strip()
    return out


class _NoCookies:
    """Chính sách cookie chặn mọi cookie: request của kit chỉ mang đúng header được chỉ định (ví dụ 'không xác
    thực' phải thật sự không có cookie phiên do server trả về ở response trước)."""

    def set_ok(self, cookie, request):
        return False

    def return_ok(self, cookie, request):
        return False

    def domain_return_ok(self, domain, request):
        return False

    def path_return_ok(self, path, request):
        return False

    netscape = True
    rfc2965 = hide_cookie2 = False


def session(tool, headers=None):
    import requests
    s = requests.Session()
    s.cookies.set_policy(_NoCookies())
    s.headers["User-Agent"] = ua(tool)
    s.headers.update(headers or {})
    return s


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
