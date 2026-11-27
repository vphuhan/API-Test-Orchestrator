"""`kit replay <id...>`: phát lại request trong traffic (theo id) hai lần, so status với lần gốc.

STABLE: cả hai lần cùng status với lần gốc; FLAKY: status thay đổi; ERROR: không gửi được. Request ghi
(POST/PUT/PATCH/DELETE) có thể tạo dữ liệu mới hoặc thất bại vì trạng thái đã đổi; khi đó tự dựng lại tiền đề
rồi gửi request tối thiểu thay vì phát lại nguyên văn.
"""
import json

from kitcore import base_url, session, write_json, OUT
from traffic import load

HOP = {"host", "content-length", "connection", "accept-encoding", "user-agent", "transfer-encoding"}


def run(args):
    rows = {e["id"]: e for e in load()}
    base = base_url()
    # traffic lưu path gồm cả base path; base_url có thể đã chứa base path -> dùng gốc scheme://host:port
    from urllib.parse import urlsplit
    u = urlsplit(base)
    origin = f"{u.scheme}://{u.netloc}"
    s = session("replay")
    results = []
    for rid in args.ids:
        e = rows.get(int(rid))
        if not e:
            results.append({"id": rid, "verdict": "ERROR", "reason": "không có trong traffic"})
            continue
        hdrs = {k: v for k, v in (e.get("req_headers") or {}).items() if k.lower() not in HOP}
        body = e.get("req_body")
        data = body.encode() if isinstance(body, str) and not body.startswith("base64:") else None
        sts = []
        for _ in range(2):
            try:
                r = s.request(e["method"], origin + e["target"], headers=hdrs, data=data, timeout=30)
                sts.append(r.status_code)
                last = r.text[:300]
            except Exception as ex:  # noqa: BLE001
                sts.append(f"ERR {type(ex).__name__}")
                last = str(ex)[:200]
        verdict = "STABLE" if all(x == e.get("status") for x in sts) else "FLAKY" if any(x == e.get("status") for x in sts) else "CHANGED"
        results.append({"id": rid, "method": e["method"], "target": e["target"][:200], "original": e.get("status"),
                        "replays": sts, "verdict": verdict, "last_body": last})
        print(f"{rid} {e['method']} {e['target'][:120]}: gốc {e.get('status')} -> {sts} => {verdict}")
    write_json(OUT / "replay-last.json", results)
