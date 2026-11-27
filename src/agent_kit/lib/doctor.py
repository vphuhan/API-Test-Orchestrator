"""`kit doctor`: một lần kiểm chỉ đọc, trả lời "service này có đáng để kiểm tiếp không" (v4, 25/11; theo mục Doctor
của create-verification-skill trong pstack).

Kiểm: có base URL và spec; service trả lời; mỗi tài khoản trong accounts.json đọc được một operation cần xác thực;
không xác thực thì bị chặn (để biết test `deny` theo xác thực có ý nghĩa); sự kiện harness gần nhất; thời gian còn lại.
Ghi /work/out/doctor.md. Mã thoát 1 khi service không trả lời hoặc có tài khoản bị 401/403 (mất đăng nhập).
"""
import re
import sys

from kitcore import OUT, accounts, account_headers, base_url, load_spec, remaining_minutes, session

PROBE_HINT = re.compile(r"(^|/)(me|self|user|users|profile|account|current)(/|$)", re.I)


def probe_ops(spec):
    """GET không có tham số path, ưu tiên path giống 'thông tin người dùng hiện tại', rồi path ngắn nhất."""
    ops = [p for p, item in (spec.get("paths") or {}).items() if "get" in (item or {}) and "{" not in p]
    ops.sort(key=lambda p: (not PROBE_HINT.search(p), len(p), p))
    return ops


def run(_a=None):
    lines, bad = [], []
    url = base_url()
    if not url:
        print("thiếu base URL (API_URL hoặc BASE_URL)")
        sys.exit(1)
    try:
        spec = load_spec()
    except SystemExit as e:
        print(str(e))
        sys.exit(1)
    ops = probe_ops(spec)
    lines.append(f"- base URL: {url}; spec: {len(spec.get('paths') or {})} path")
    s = session("doctor")
    try:
        r = s.get(url + (ops[0] if ops else "/"), timeout=10)
        lines.append(f"- service trả lời: {r.status_code} ở GET {ops[0] if ops else '/'} (không xác thực)")
        anon = r.status_code
    except Exception as e:  # noqa: BLE001
        lines.append(f"- service KHÔNG trả lời: {type(e).__name__}: {str(e)[:120]}")
        bad.append("service không trả lời")
        anon = None
    if anon is not None and ops:
        if anon in (401, 403):
            lines.append("- không xác thực bị chặn: test `deny` theo xác thực có ý nghĩa")
        elif anon < 300:
            lines.append("- không xác thực vẫn 2xx ở operation dò: operation này công khai hoặc xác thực hỏng")
        for acc in accounts():
            try:
                rr = session("doctor", account_headers(acc["name"])).get(url + ops[0], timeout=10)
                st = rr.status_code
            except Exception as e:  # noqa: BLE001
                st = f"lỗi {type(e).__name__}"
            role = f" ({acc['role']})" if acc.get("role") else ""
            lines.append(f"- tài khoản {acc['name']}{role}: {st} ở GET {ops[0]}")
            if st in (401, 403):
                bad.append(f"tài khoản {acc['name']} bị {st}: có thể mất đăng nhập, xem _harness-events.log")
    ev = OUT / "_harness-events.log"
    if ev.exists() and ev.read_text(errors="replace").strip():
        lines.append("- sự kiện harness gần nhất: " + ev.read_text(errors="replace").strip().splitlines()[-1][:200])
    m = remaining_minutes()
    if m is not None:
        lines.append(f"- còn {m:.1f} phút")
    verdict = "KHÔNG ỔN: " + "; ".join(bad) if bad else "ỔN: kiểm tiếp được"
    text = "# Doctor\n\n" + verdict + "\n\n" + "\n".join(lines) + "\n"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "doctor.md").write_text(text)
    print(text)
    if bad:
        sys.exit(1)
