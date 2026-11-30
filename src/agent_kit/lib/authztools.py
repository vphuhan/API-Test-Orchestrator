"""Công cụ tất định hỗ trợ skill K3, K4, K6 (docs/features/F37-authz-tools.md). Không kết luận thay agent: in bằng
chứng (status, body, giá trị đọc lại) để agent so với kỳ vọng có nguồn.

    kit cross-account --request 'GET /api/items/42' --owner alice [--others bob,none] [--read 'GET /api/items/42']
    kit mass-assign --create 'POST /api/items {"name": "t1-x"}' [--account alice] [--read 'GET /api/items/{id}']
        [--fields owner,role] [--id-field id] [--read-account admin]

`cross-account`: gửi request bằng tài khoản chủ rồi bằng từng tài khoản khác (`none` là không xác thực). Với request
ghi, `--read` (do chủ gọi) được chạy trước và sau mỗi lần gọi của người khác để thấy dữ liệu có đổi dù response báo
từ chối. Kết quả ở /work/out/cross-account/<thời điểm>.json.

`mass-assign`: tạo object bình thường, lấy các trường có trong response mà không có trong body gửi đi (trường do
server quản lý: id chủ sở hữu, vai trò, cờ...), rồi tạo lại với từng trường đó mang giá trị khác và đọc lại. Trường
nào đọc lại đúng giá trị đã gửi là server nhận trường đáng ra không cho client đặt.
"""
import copy
import json
import time

from kitcore import OUT, account_headers, base_url, session, write_json
from kittest import parse_request

SAFE_SKIP = {"created_at", "createdAt", "updated_at", "updatedAt", "date_added", "dateAdded"}


def _send(method, path, body, account):
    s = session("authz", account_headers(account))
    t0 = time.time()
    try:
        r = s.request(method, base_url() + path, json=body if body is not None else None, timeout=30)
    except Exception as e:  # noqa: BLE001
        return {"account": account, "error": str(e)[:200]}
    try:
        js = r.json()
    except ValueError:
        js = None
    return {"account": account, "status": r.status_code, "len": len(r.content), "json": js,
            "text": r.text[:300], "ms": round((time.time() - t0) * 1000)}


def _short(res):
    if "error" in res:
        return f"lỗi gửi: {res['error']}"
    return f"{res['status']} ({res['len']} byte) {res['text'][:120]!r}"


def cross_account(a):
    method, path, body = parse_request(a.request)
    others = [x.strip() for x in (a.others or "").split(",") if x.strip()]
    if not others:
        from kitcore import accounts
        others = [x["name"] for x in accounts() if x["name"] != a.owner] + ["none"]
    read = parse_request(a.read) if a.read else None
    out = {"request": a.request, "owner": a.owner, "rows": []}
    own = _send(method, path, body, a.owner)
    out["owner_result"] = {k: own.get(k) for k in ("status", "len", "text")}
    print(f"chủ {a.owner}: {_short(own)}")
    for acc in others:
        before = _send(*read, a.owner) if read else None
        res = _send(method, path, body, acc)
        after = _send(*read, a.owner) if read else None
        row = {"account": acc, "status": res.get("status"), "len": res.get("len"), "text": res.get("text"),
               "same_body_as_owner": res.get("json") is not None and res.get("json") == own.get("json")}
        if read:
            row["owner_view_changed"] = (before or {}).get("json") != (after or {}).get("json")
            row["owner_view_after"] = (after or {}).get("text")
        out["rows"].append(row)
        extra = ""
        if row["same_body_as_owner"]:
            extra += " · body giống hệt của chủ"
        if read and row["owner_view_changed"]:
            extra += " · DỮ LIỆU CỦA CHỦ ĐÃ ĐỔI sau request này"
        print(f"{acc}: {_short(res)}{extra}")
    f = OUT / "cross-account" / f"{time.strftime('%H%M%S')}.json"
    write_json(f, out)
    print(f"(chi tiết: {f}). Đối chiếu với kỳ vọng có nguồn trước khi kết luận: 2xx của người khác chỉ là lỗi khi "
          f"nguồn nói họ không được phép; 403 hay 404 đều có thể đúng.")


def _mutate(v):
    if isinstance(v, bool):
        return not v
    if isinstance(v, int):
        return v + 7919
    if isinstance(v, float):
        return v + 7.5
    if isinstance(v, str):
        return v + "-x" if v else "x"
    return None  # object, list, null: không đoán được giá trị khác hợp lệ


def mass_assign(a):
    method, path, body = parse_request(a.create)
    if not isinstance(body, dict):
        raise SystemExit("--create cần body JSON object")
    base = _send(method, path, body, a.account)
    if "error" in base or not (200 <= base["status"] < 300) or not isinstance(base.get("json"), dict):
        raise SystemExit(f"tạo bình thường không thành công: {_short(base)}")
    resp = base["json"]
    fields = [f.strip() for f in a.fields.split(",")] if a.fields else [
        k for k in resp if k not in body and k not in SAFE_SKIP and k != a.id_field]
    out = {"create": a.create, "account": a.account, "candidates": fields, "rows": []}
    print(f"tạo bình thường: {base['status']}; trường server quản lý (có trong response, không có trong body): {fields}")
    for i, f in enumerate(fields):
        v = _mutate(resp.get(f))
        if v is None and a.fields:  # trường nêu rõ mà response không có giá trị: thử cờ True
            v = True
        if v is None:
            out["rows"].append({"field": f, "skipped": "không có giá trị thay thế (object, list hoặc null)"})
            print(f"{f}: bỏ qua (không đoán được giá trị khác hợp lệ)")
            continue
        b = copy.deepcopy(body)
        for k, val in list(b.items()):  # tránh trùng tên khi tạo lại
            if isinstance(val, str) and k in ("name", "title", "username", "email", "book_title", "slug"):
                b[k] = f"{val}-ma{i}" if k != "email" else val.replace("@", f"+ma{i}@")
        b[f] = v
        r = _send(method, path, b, a.account)
        got = r.get("json").get(f) if isinstance(r.get("json"), dict) else None
        if a.read:
            ctx = {**b, **(r.get("json") if isinstance(r.get("json"), dict) else {})}
            ctx.setdefault("id", ctx.get(a.id_field))
            rq = a.read
            for k, val in ctx.items():
                rq = rq.replace("{" + k + "}", str(val))
            rm, rp, _ = parse_request(rq)
            rr = _send(rm, rp, None, a.read_account or a.account)
            js = rr.get("json")
            if isinstance(js, dict) and isinstance(js.get("data"), dict):
                js = js["data"]  # nhiều API bọc kết quả trong `data`
            got = js.get(f) if isinstance(js, dict) else got
        accepted = got == v
        out["rows"].append({"field": f, "sent": v, "status": r.get("status"), "read_back": got, "accepted": accepted})
        print(f"{f}: gửi {v!r} -> {r.get('status')}, đọc lại {got!r}" + ("  << server NHẬN giá trị client đặt" if
                                                                          accepted else ""))
    f = OUT / "mass-assign" / f"{time.strftime('%H%M%S')}.json"
    write_json(f, out)
    print(f"(chi tiết: {f}). Trường được nhận chỉ là lỗi khi nguồn nói client không được đặt nó (chủ sở hữu, vai trò, "
          f"cờ quyền, số dư...); dọn object đã tạo nếu cần.")
