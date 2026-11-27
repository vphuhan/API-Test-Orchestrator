"""Giai đoạn 2: tìm tiền đề của test (delta debugging, lõi ở isolation.py).

Với mỗi test của phát hiện: chạy riêng từ trạng thái reset và chạy trong chuỗi (đúng thứ tự agent đã chạy). Hai kết
quả giống nhau thì test tự chứa. Khác nhau thì thu gọn các test đứng trước về tập nhỏ nhất làm test ra lại kết quả
chuỗi; tập đó là tiền đề còn thiếu, đưa lại cho agent. Cần reset: không reset được thì không làm được bước này.
"""
import json
from pathlib import Path

from isolation import SCN, Budget, CapHit, Engine, no_response


class ShBackend:
    """Bọc Backend của pipeline thành Backend của Engine: chạy test bằng `kit test run` hoặc `kit scenario run`."""

    def __init__(self, be):
        self.be = be
        self.out = Path(be.out_dir)

    def warm_reset(self):
        return bool(self.be.reset(warm=True))

    def full_reset(self):
        self.be.reset(warm=False)

    def run_item(self, name, subst):
        scn = name.startswith(SCN)
        log = self.out / ("scenarios" if scn else "tests") / "results.jsonl"
        before = log.read_text().count("\n") if log.exists() else 0
        rc, _ = self.be.sh(f"kit {'scenario' if scn else 'test'} run {name[len(SCN):] if scn else name}", timeout=150)
        rows = [json.loads(x) for x in log.read_text().splitlines()[before:] if x.strip()] if log.exists() else []
        return rows[-1] if rows else None

    def send(self, row, subst):  # delta debugging không gửi lại request thô
        return None, ""


def test_order(out):
    """Tên test và kịch bản theo thứ tự chạy lần đầu (từ results.jsonl)."""
    names = []
    for sub, prefix in (("tests", ""), ("scenarios", SCN)):
        f = Path(out) / sub / "results.jsonl"
        for line in (f.read_text(errors="replace").splitlines() if f.exists() else []):
            try:
                n = prefix + json.loads(line)["name"]
            except (ValueError, KeyError):
                continue
            if n not in names:
                names.append(n)
    return names


def analyze(be, targets, budget=None):
    """Trả {tên: {"standalone": bool, "needs": [tên...] | None, "note": str}} cho các test trong `targets`."""
    items = test_order(be.out_dir)
    targets = [t for t in targets if t in items]
    if not targets:
        return {}
    eng = Engine(ShBackend(be), budget or Budget())
    iso, _ = eng.isolated_pass(items)
    chain = eng.chain(items)
    out = {}
    for t in targets:
        if iso[t] == chain[t]:
            out[t] = {"standalone": True, "needs": [], "note": "chạy riêng cho cùng kết quả với chạy trong chuỗi"}
            continue
        if no_response(iso[t]) or no_response(chain[t]):
            out[t] = {"standalone": False, "needs": None, "note": "không nhận được response, không thu gọn được"}
            continue
        prior = items[:items.index(t)]
        try:
            needs = eng.ddmin(prior, t, chain[t])
        except CapHit:
            out[t] = {"standalone": False, "needs": None, "note": "chạm trần số lần reset"}
            continue
        out[t] = {"standalone": False, "needs": needs,
                  "note": "không thu gọn được (không ra lại kết quả chuỗi)" if needs is None
                  else "cần các test này chạy trước"}
    return out
