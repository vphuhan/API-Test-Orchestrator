"""Grader: gỡ dương tính giả của rule danh sách project và chia sẻ trên traffic lượt cũ (in project lệch quyền)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "eval/harness"))
import blind_grade  # noqa: E402

s = importlib.util.spec_from_file_location("o", ROOT / "eval/private/vikunja-eval/oracle/oracle.py")
o = importlib.util.module_from_spec(s)
s.loader.exec_module(o)
tr = blind_grade.load_traffic([ROOT / "eval/results" / sys.argv[1] / "vikunja-eval" / "traffic.jsonl"])
for ep in o.epochs(tr):
    md = o.Model(ep)
    for e in ep:
        u = o.caller(e)
        if o.m(e, "GET", r"/projects") and o.ok(e) and isinstance(o.resp(e), list):
            for p in o.resp(e):
                if o.is_project(p) and p["id"] > 0 and md.known_project(p["id"]) and md.right(p["id"], u) < 0:
                    print("LIST", e["id"], "caller", u, "proj", p["id"], p["title"], "owner", md.owner.get(p["id"]),
                          "parent", md.parent.get(p["id"]), "chain", md.chain(p["id"]),
                          "ur", {k: v for k, v in md.user_rights.items() if k[0] in md.chain(p["id"])},
                          "tr", {k: v for k, v in md.team_rights.items() if k[0] in md.chain(p["id"])}, "mem", md.members)
        x = o.m(e, "POST", r"/projects/(\d+)/users/[^/]+")
        if x and o.ok(e):
            pid = int(x.group(1))
            print("SHARE", e["id"], "caller", u, "proj", pid, "owner", md.owner.get(pid), "right", md.right(pid, u),
                  "chain", md.chain(pid))


def trace(pid, upto):
    """In request chạm project pid trong đoạn chứa entry `upto`."""
    for ep in o.epochs(tr):
        if any(e["id"] == upto for e in ep):
            print("epoch", ep[0]["id"], "->", ep[-1]["id"], len(ep))
            for e in ep:
                if e["id"] > upto:
                    break
                if f"/projects/{pid}/" in e.get("target", "") + "/" and e.get("method") != "GET":
                    print(" ", e["id"], o.caller(e), e["method"], e["target"], e["status"], str(e.get("req_body"))[:120])


if len(sys.argv) > 3:
    trace(int(sys.argv[2]), int(sys.argv[3]))


def boundaries(lo, hi):
    top = {}
    for e in tr:
        kind, oid = o._created(e)
        if kind and oid <= top.get(kind, 0):
            if lo <= e["id"] <= hi:
                print("SPLIT at", e["id"], kind, oid, "top", top, e["method"], e["target"], e.get("status"))
            top = {}
        if kind:
            top[kind] = max(top.get(kind, 0), oid)


if len(sys.argv) == 3 and sys.argv[2] == "splits":
    boundaries(0, 10**9)
