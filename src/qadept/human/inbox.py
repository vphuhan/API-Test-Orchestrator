"""Inbox (docs/features/F23-inbox-autonomy.md): nơi người gửi yêu cầu cho department, xử lý lần lượt thành run (F45).

Trạng thái dựng từ event `inbox.added`, `inbox.taken` (không có bảng riêng)."""
import json


def add(led, text, by="human"):
    text = (text or "").strip()
    if not text:
        raise ValueError("yêu cầu rỗng")
    n = led.one("SELECT COUNT(*) AS n FROM events WHERE kind = 'inbox.added'")["n"]
    iid = f"I{n + 1:03d}"
    led.append("inbox.added", "inbox", {"id": iid, "text": text, "by": by})
    return iid


def items(led):
    taken = {r["ref"]: json.loads(r["payload"]) for r in led.query("SELECT ref, payload FROM events WHERE kind = 'inbox.taken'")}
    out = []
    for r in led.query("SELECT ref, ts, payload FROM events WHERE kind = 'inbox.added' ORDER BY seq"):
        p = json.loads(r["payload"])
        out.append({"id": p["id"], "text": p["text"], "by": p.get("by"), "ts": r["ts"],
                    "status": "taken" if p["id"] in taken else "pending", "run": (taken.get(p["id"]) or {}).get("run")})
    return out


def next_pending(led):
    return next((i for i in items(led) if i["status"] == "pending"), None)


def take(led, iid, run=None):
    led.append("inbox.taken", "inbox", {"id": iid, "run": run})
