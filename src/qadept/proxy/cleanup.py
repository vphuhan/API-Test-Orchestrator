"""Dọn object department đã tạo trên target không reset (phần dọn dẹp của F20, docs/features/F39-cleanup.md).

Đọc traffic của proxy: mỗi `POST <collection>` thành công mà spec có `DELETE <collection>/{tham số}` là một object
cần dọn; id lấy ở response (chuỗi trần, hoặc trường trùng tên tham số, `id`, `slug`). Bỏ object đã bị xóa thành công
về sau trong traffic. Xóa theo thứ tự ngược lúc tạo (con trước cha), bằng đúng tài khoản đã tạo, qua proxy (write
scope `own` vẫn áp). Không đọc `registry.jsonl` để chọn object: registry ghi mọi id trong response, kể cả id của
người dùng hay object cha không do department tạo.
"""
import json
import re
from pathlib import Path


def _body(e):
    b = e.get("resp_body")
    if isinstance(b, dict) and "$base64" in b:
        return None
    try:
        return json.loads(b) if isinstance(b, str) and b.strip() else None
    except ValueError:
        return None


def _id_from(body, param):
    if isinstance(body, (str, int)) and not isinstance(body, bool):
        return str(body)
    if not isinstance(body, dict):
        return None
    base = re.sub(r"_?(id|Id)$", "", param)
    for k in (param, base + "Id", base + "_id", "id", "slug", base):
        v = body.get(k)
        if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v):
            return str(v)
    return None


def plan(traffic_path, operations):
    """[{"path", "account", "created_ts", "op"}] theo thứ tự xóa. `operations`: ["METHOD /path", ...] của spec."""
    deletes = {}
    for op in operations:
        m, _, p = op.partition(" ")
        mm = re.fullmatch(r"(.+)/\{([^}]+)\}", p)
        if m.upper() == "DELETE" and mm:
            deletes[mm.group(1)] = mm.group(2)
    rows = []
    f = Path(traffic_path)
    if not f.exists():
        return []
    entries = []
    for line in f.read_text(errors="replace").splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    deleted = {e.get("target", "").split("?", 1)[0] for e in entries
               if (e.get("method") or "").upper() == "DELETE" and isinstance(e.get("status"), int)
               and (200 <= e["status"] < 300 or e["status"] == 404)}
    seen = set()
    for e in entries:
        if (e.get("method") or "").upper() != "POST" or not isinstance(e.get("status"), int):
            continue
        if not 200 <= e["status"] < 300:
            continue
        coll = (e.get("target") or "").split("?", 1)[0].rstrip("/")
        if coll not in deletes:
            continue
        oid = _id_from(_body(e), deletes[coll])
        if not oid:
            continue
        path = f"{coll}/{oid}"
        if path in deleted or path in seen:
            continue
        seen.add(path)
        rows.append({"path": path, "account": e.get("account"), "created_ts": e.get("ts"),
                     "op": f"DELETE {coll}/{{{deletes[coll]}}}"})
    return sorted(rows, key=lambda r: -(r["created_ts"] or 0))


def apply(rows, send):
    """`send(method, path, account) -> status`. Trả rows có thêm `status`."""
    out = []
    for r in rows:
        try:
            st = send("DELETE", r["path"], r["account"])
        except Exception as ex:  # noqa: BLE001
            st = f"lỗi: {ex}"
        out.append({**r, "status": st})
    return out
