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


PROBES = 5


def _status(url, path, acc):
    try:
        return session("doctor", account_headers(acc["name"])).get(url + path, timeout=10).status_code
    except Exception as e:  # noqa: BLE001
        return f"lỗi {type(e).__name__}"


def _ok(v):
    return isinstance(v, int) and v < 300


def _pick_probe(url, candidates, accs):
    """Thử các ứng viên; chọn cái có nhiều tài khoản đọc được (2xx) nhất, hòa thì theo thứ tự ưu tiên. Trả (path,
    {tài khoản: status}, {tài khoản: có đọc được ở ứng viên nào không})."""
    table = []
    for path in candidates:
        table.append((path, {a["name"]: _status(url, path, a) for a in accs}))
        if accs and all(_ok(v) for v in table[-1][1].values()):
            break  # mọi tài khoản đọc được: đủ
    if not table:
        return "/", {}, {}
    best = max(table, key=lambda t: (sum(_ok(v) for v in t[1].values()), -table.index(t)))
    any_ok = {a["name"]: any(_ok(t[1].get(a["name"])) for t in table) for a in accs}
    return best[0], best[1], any_ok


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
        accs = accounts()
        hinted = [o for o in ops if PROBE_HINT.search(o)]
        cands = hinted[:3] + [o for o in ops if o not in hinted][:PROBES]  # path "người dùng hiện tại", rồi path ngắn khác
        probe, statuses, any_ok = _pick_probe(url, cands, accs)
        if probe != ops[0]:
            lines.append(f"- GET {ops[0]} không tài khoản nào đọc được (service có thể không nhận cách xác thực này ở "
                         f"path đó); dò bằng GET {probe}")
        for acc in accs:
            st = statuses.get(acc["name"])
            role = f" ({acc['role']})" if acc.get("role") else ""
            lines.append(f"- tài khoản {acc['name']}{role}: {st} ở GET {probe}")
            # 401: không xác thực được. 403 ở chỗ này nhưng đọc được chỗ khác: bị cấm theo vai trò, không phải mất đăng nhập
            if st == 401 or (st == 403 and not any_ok.get(acc["name"])):
                bad.append(f"tài khoản {acc['name']} bị {st}: có thể mất đăng nhập, xem _harness-events.log")
            elif st == 403:
                lines.append(f"  (tài khoản {acc['name']} bị cấm ở operation dò nhưng đọc được operation khác: quyền theo vai trò)")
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
