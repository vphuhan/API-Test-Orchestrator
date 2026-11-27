"""`kit authz-matrix`: gọi mọi operation GET của spec bằng **id có thật** với từng tài khoản và khi **không xác thực**.

Đây là phần cơ học của test idea ma trận quyền (AZ-01) và thiếu xác thực (AZ-05): agent không phải tự viết script
cho hàng trăm operation. Tham số path được điền bằng id thật lấy từ `values.json` (`ids_by_collection`) theo đúng
collection chứa tham số đó; operation có tham số bắt buộc khác không điền được thì bỏ qua và ghi lại.

Kết quả: /work/out/authz-matrix.json (mọi ô operation × tài khoản) và tóm tắt in ra:
- 5xx (lỗi giao thức, báo được nếu tái hiện);
- operation có security mà gọi không xác thực vẫn 2xx;
- operation mà các tài khoản nhận quyết định khác nhau (đối chiếu với quyền mô tả trong service.md trước khi kết luận).
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from kitcore import OUT, accounts, base_url, load_spec, session, write_json
from surface import Resolver, iter_ops

PARAM_RE = re.compile(r"\{([^}]+)\}")


def _ids():
    f = OUT / "values.json"
    if not f.exists():
        raise SystemExit("chưa có values.json, chạy `kit surface` trước")
    return {k.rstrip("/"): v for k, v in (json.loads(f.read_text()).get("ids_by_collection") or {}).items()}


def concrete_path(path, ids):
    """Điền {param} bằng id thật: collection của tham số là phần path trước nó. Trả None nếu không điền được."""
    out = ""
    pos = 0
    for m in PARAM_RE.finditer(path):
        prefix = out + path[pos:m.start()]
        coll = prefix.rstrip("/")
        cands = ids.get(coll) or ids.get(PARAM_RE.sub("{}", coll))
        if not cands:
            return None
        out = prefix + str(cands[0])
        pos = m.end()
    return out + path[pos:]


def query_defaults(op, common, R):
    q = {}
    for prm in list(common) + list(op.get("parameters", []) or []):
        prm = R.deref(prm)
        if prm.get("in") != "query" or not prm.get("required"):
            continue
        sch = R.deref(prm.get("schema", prm))
        val = prm.get("example", sch.get("example", sch.get("default", (sch.get("enum") or [None])[0])))
        if val is None:
            return None
        q[prm["name"]] = val
    return q


def run(a):
    spec = load_spec()
    R = Resolver(spec)
    ids = _ids()
    methods = {m.strip().upper() for m in (a.methods or "GET").split(",")}
    if methods - {"GET", "HEAD", "OPTIONS"}:
        raise SystemExit("authz-matrix chỉ gửi method đọc (GET/HEAD/OPTIONS); thử ghi dùng `kit test` trên object tự tạo")
    targets, skipped = [], []
    for m, path, op, common in iter_ops(spec):
        if m not in methods:
            continue
        cp = concrete_path(path, ids)
        q = query_defaults(op, common, R)
        if cp is None or q is None:
            skipped.append(f"{m} {path}")
            continue
        targets.append((m, path, cp, q, bool(op.get("security", spec.get("security")))))
    accts = [(x["name"], x["headers"]) for x in accounts()] + [("(không xác thực)", {})]
    if a.accounts:
        keep = {s.strip() for s in a.accounts.split(",")}
        accts = [x for x in accts if x[0] in keep or (x[0] == "(không xác thực)" and "none" in keep)]
    deadline = time.time() + float(a.minutes) * 60
    base = base_url().rstrip("/")
    sessions = {n: session("authz-matrix", h) for n, h in accts}
    from http.cookiejar import DefaultCookiePolicy
    for s_ in sessions.values():
        # Không lưu cookie server trả về (ví dụ csrftoken): mỗi ô của ma trận chỉ mang đúng header của tài khoản đó,
        # nhất là cột "không xác thực" (lượt v2-b5-b ngày 19/11: cookie lọt vào request không xác thực).
        s_.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
    rows = []

    def call(m, path, cp, q, sec, name):
        if time.time() > deadline:
            return None
        try:
            r = sessions[name].request(m, base + cp, params=q, timeout=20, allow_redirects=False)
            return {"op": f"{m} {path}", "url": cp, "account": name, "status": r.status_code, "len": len(r.content),
                    "secured": sec, "body": r.text[:200] if r.status_code >= 500 else ""}
        except Exception as e:  # noqa: BLE001
            return {"op": f"{m} {path}", "url": cp, "account": name, "status": None, "error": str(e)[:120], "secured": sec}

    with ThreadPoolExecutor(max_workers=int(a.workers)) as ex:
        # Cột không xác thực cho mọi operation trước (rẻ, hay lộ 5xx và thiếu kiểm xác thực), rồi mới tới từng tài
        # khoản; hết giờ giữa chừng thì vẫn có đủ cột này (lượt 19/11: AWX chỉ kịp 434/1230 request theo thứ tự operation).
        order = sorted(accts, key=lambda x: x[0] != "(không xác thực)")
        futs = [ex.submit(call, *t, n) for n, _ in order for t in targets]
        for f in as_completed(futs):
            r = f.result()
            if r:
                rows.append(r)
    write_json(OUT / "authz-matrix.json", {"rows": rows, "skipped": skipped, "accounts": [n for n, _ in accts]})
    by = {}
    for r in rows:
        by.setdefault(r["op"], {})[r["account"]] = r["status"]
    n_ops = len(by)
    print(f"authz-matrix: {n_ops} operation × {len(accts)} tài khoản = {len(rows)} request; bỏ qua {len(skipped)} operation "
          f"không điền được tham số (xem authz-matrix.json){' ; HẾT GIỜ, chưa gửi hết' if len(rows) < len(targets) * len(accts) else ''}")
    for n, _ in accts:
        st = [r["status"] for r in rows if r["account"] == n]
        cnt = {k: sum(1 for s in st if s and s // 100 == k) for k in (2, 4, 5)}
        print(f"  {n}: 2xx {cnt[2]}, 4xx {cnt[4]}, 5xx {cnt[5]}, lỗi kết nối {sum(1 for s in st if s is None)}")
    five = [r for r in rows if (r["status"] or 0) >= 500]
    if five:
        print(f"5xx ({len(five)}), lỗi giao thức, gọi lại để xác minh rồi ghi sổ:")
        for r in sorted(five, key=lambda r: r["op"])[:30]:
            print(f"  {r['status']} {r['op']} [{r['account']}] {r['url']} {r['body'][:100]!r}")
    noauth = [op for op, s in by.items() if (s.get("(không xác thực)") or 0) // 100 == 2 and
              any(r["secured"] for r in rows if r["op"] == op)]
    if noauth:
        print(f"Operation có security nhưng không xác thực vẫn 2xx ({len(noauth)}): " + "; ".join(sorted(noauth)[:20]))
    diff = [(op, s) for op, s in by.items() if len({(v or 0) // 100 for k, v in s.items() if k != "(không xác thực)"}) > 1]
    if diff:
        print(f"Quyết định khác nhau giữa các tài khoản ({len(diff)} operation), đối chiếu quyền trong service.md:")
        for op, s in sorted(diff)[:40]:
            print(f"  {op}: " + ", ".join(f"{k}={v}" for k, v in s.items()))
