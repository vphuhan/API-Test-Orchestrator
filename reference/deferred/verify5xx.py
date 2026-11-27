"""`kit verify5xx [--minutes 3]`: xác minh mọi nhóm 5xx trong traffic của lượt rồi ghi thành phát hiện (v3.7, 23/11).

Vì sao: mode Triage quét rộng nên traffic có rất nhiều nhóm 5xx, nhưng các phiên điều tra chỉ nhận một phần nhóm
failure; phần còn lại nằm trong backlog, không bao giờ thành phát hiện. Ngược lại, báo mọi 5xx thô thì độ chính xác
thấp, vì một request làm service treo kéo theo hàng loạt 5xx dây chuyền không tái hiện được. Chỉ số quá trình nhắm
tới: số nhóm 5xx trong traffic / số nhóm được báo đã xác minh (Mealie t36-1: 76 nhóm, khoảng 11 được báo).

Cách làm (không phụ thuộc service):
- gom response 5xx (trừ 502/503/504: lỗi cổng hoặc dịch vụ phụ) theo (method, path template của spec, status,
  nguyên nhân rút gọn từ body);
- xếp nhóm theo số lần gặp, bỏ nhóm mà sổ phát hiện đã có cùng method + template;
- bỏ request gốc chậm hơn 30 giây (thường là thứ làm service treo; gửi lại sẽ treo tiếp);
- mỗi nhóm: chờ service khỏe tới 2 phút (GET gốc API trả < 500), gửi lại request đại diện 2 lần (chờ tới 60 giây); cả 2 lần 5xx thì ghi phát
  hiện `behavior`, oracle 5xx, `verified: true` (RFC 9110: 5xx là lỗi phía server). Không tái hiện thì bỏ qua.
"""
import hashlib
import json
import re
import time

from kitcore import OUT, base_url, session
from traffic import load

HOP = {"host", "content-length", "connection", "accept-encoding", "user-agent", "transfer-encoding"}
NUM = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\b\d+\b", re.I)
SKIP_STATUS = {502, 503, 504}


def _cause(body):
    t = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False) if body is not None else ""
    return NUM.sub("#", t)[:120]


SLOW_MS = 30000  # request gốc chậm hơn mức này thường là thứ làm service treo: không gửi lại


def _healthy(s, origin, wait=120):
    t_end = time.time() + wait
    while time.time() < t_end:
        try:
            if s.get(base_url().rstrip("/") + "/", timeout=5).status_code < 500:
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)
    return False


def run(a):
    from kitcore import load_spec
    from suite import Tpl
    import findings
    t_end = time.time() + float(a.minutes) * 60
    tpl = Tpl(load_spec())
    groups = {}
    for e in load():
        st = e.get("status")
        if not isinstance(st, int) or st < 500 or st in SKIP_STATUS or e.get("req_body_truncated"):
            continue
        if (e.get("elapsed_ms") or 0) > SLOW_MS:
            continue
        t, _ = tpl.match(e["target"])
        key = (e["method"], t or e["target"].split("?", 1)[0], st, _cause(e.get("resp_body")))
        groups.setdefault(key, []).append(e)
    have = set()
    for r in findings.load():
        ep = str(r.get("endpoint") or "")
        m = re.match(r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(\S+)", str(r.get("title") or "")) or \
            re.match(r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(\S+)", ep)
        if m:
            t, _ = tpl.match(m.group(2))
            have.add((m.group(1), t or m.group(2)))
    from urllib.parse import urlsplit
    u = urlsplit(base_url())
    origin = f"{u.scheme}://{u.netloc}"
    s = session("verify5xx")
    stat = {"nhóm": len(groups), "đã có": 0, "xác minh": 0, "không tái hiện": 0, "service không khỏe": 0, "chưa kịp": 0}
    seen_ep = set()
    if getattr(a, "fast_first", False):
        # v3.11: nhóm có request gốc nhanh trước (ít khả năng làm treo), rồi theo số lần gặp
        rows = sorted(groups.items(), key=lambda kv: (min((x.get("elapsed_ms") or 0) for x in kv[1]) > 2000, -len(kv[1])))
    else:
        rows = sorted(groups.items(), key=lambda kv: -len(kv[1]))
    hw, rt = float(getattr(a, "health_wait", 120) or 120), float(getattr(a, "replay_timeout", 60) or 60)
    with (OUT / "findings.jsonl").open("a") as fh:
        for (method, t, st, cause), es in rows:
            if (method, t) in have:
                stat["đã có"] += 1
                continue
            if time.time() > t_end:
                stat["chưa kịp"] += 1
                continue
            if not _healthy(s, origin, wait=max(5, min(hw, t_end - time.time()))):
                stat["service không khỏe"] += 1
                continue
            e = es[0]
            hdrs = {k: v for k, v in (e.get("req_headers") or {}).items() if k.lower() not in HOP}
            body = e.get("req_body")
            data = body.encode() if isinstance(body, str) and not body.startswith("base64:") else None
            got = []
            for _ in range(2):
                try:
                    r = s.request(method, origin + e["target"], headers=hdrs, data=data, timeout=rt,
                                  allow_redirects=False)
                    got.append((r.status_code, r.text[:300]))
                except Exception as ex:  # noqa: BLE001
                    got.append((None, str(ex)[:120]))
            if not all(isinstance(c, int) and c >= 500 and c not in SKIP_STATUS for c, _ in got):
                stat["không tái hiện"] += 1
                continue
            stat["xác minh"] += 1
            aid = "V" + hashlib.sha1(f"{method}|{t}|{st}|{cause}".encode()).hexdigest()[:6]
            extra = len({(x["method"], x["target"]) for x in es}) - 1
            rec = {"id": aid, "title": f"{method} {t} trả {got[-1][0]} (tái hiện 2/2 khi gửi lại)"
                   + (f", cùng nguyên nhân ở {extra} request khác" if extra else ""),
                   "kind": "behavior", "oracle": "5xx", "severity": "medium",
                   "source": "SOURCED: RFC 9110 mục 15.6: 5xx nghĩa là server lỗi; kit verify5xx gửi lại 2 lần đều 5xx",
                   "endpoint": f"{method} {t}", "request": json.dumps({"method": method, "path": e["target"],
                                                                         "body": body}, ensure_ascii=False)[:300],
                   "observed": f"{got[-1][0]}: {got[-1][1]}"[:300], "verified": True,
                   "source_component": "kit-verify5xx", "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
            if (method, t) not in seen_ep:
                seen_ep.add((method, t))
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("verify5xx: " + ", ".join(f"{k} {v}" for k, v in stat.items()))
