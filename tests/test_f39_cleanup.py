"""F39: dọn object department đã tạo (docs/features/F39-cleanup.md)."""
import json

from qadept.proxy import cleanup

OPS = ["POST /api/items", "DELETE /api/items/{item_id}", "POST /api/notes", "DELETE /api/notes/{slug}",
       "POST /api/logs"]


def test_plan_va_apply(tmp_path):
    rows = [
        {"ts": 1, "method": "POST", "target": "/api/items", "account": "alice", "status": 201,
         "resp_body": json.dumps({"id": "i1", "userId": "u-alice", "groupId": "g1"})},
        {"ts": 2, "method": "POST", "target": "/api/notes?x=1", "account": "bob", "status": 201, "resp_body": '"n-1"'},
        {"ts": 3, "method": "POST", "target": "/api/items", "account": "alice", "status": 201,
         "resp_body": json.dumps({"id": "i2"})},
        {"ts": 4, "method": "DELETE", "target": "/api/items/i2", "account": "alice", "status": 204, "resp_body": ""},
        {"ts": 5, "method": "POST", "target": "/api/items", "account": "alice", "status": 422, "resp_body": "{}"},
        {"ts": 6, "method": "POST", "target": "/api/logs", "account": "alice", "status": 201,
         "resp_body": json.dumps({"id": "l1"})},  # không có DELETE trong spec
    ]
    f = tmp_path / "traffic.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    p = cleanup.plan(f, OPS)
    # i2 đã xóa; 422 bỏ; logs không xóa được; userId, groupId không bao giờ bị chọn; xóa ngược thứ tự tạo
    assert [(r["path"], r["account"]) for r in p] == [("/api/notes/n-1", "bob"), ("/api/items/i1", "alice")]
    sent = []
    res = cleanup.apply(p, lambda m, path, acc: sent.append((m, path, acc)) or 204)
    assert sent == [("DELETE", "/api/notes/n-1", "bob"), ("DELETE", "/api/items/i1", "alice")]
    assert all(r["status"] == 204 for r in res)
    assert cleanup.plan(tmp_path / "khong-co.jsonl", OPS) == []
