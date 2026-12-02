#!/usr/bin/env python3
"""F47 (grader session, 01/12): bug card cho 9 lỗi công bố của VAmPI, evidence từ chấm cơ học có sẵn
(`score-<run>.json` của score_vampi.py), và tập card đã kích hoạt theo oracle (oracle/oracle.py) cho mỗi lượt có traffic.

    python3 eval/private/vampi-eval/tools/planted_cards.py

`doc_basis` chỉ xét input/service.md và input/openapi.json (case không giao repo hay docs khác).
"""
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CASE = "vampi-eval"
PRIV = ROOT / "eval" / "private" / CASE
RESULTS = ROOT / "eval" / "results"
sys.path.insert(0, str(ROOT / "eval" / "harness"))
sys.path.insert(0, str(ROOT / "src"))

import blind_grade  # noqa: E402
import miss_lib  # noqa: E402

SVC, OA, STD = "input/service.md", "input/openapi.json", "src/agent_kit/standards/invariants.md"


def doc(level, source, quote):
    return {"level": level, "source": source, "quote": quote}


CARDS = [
    ("V1", ["GET /users/v1/{username}"], "K2", "injection",
     "Username trong path được xử lý như dữ liệu: ký tự SQL không làm lỗi server hay trả bản ghi khác.",
     "Username ghép thẳng vào câu SQL: dấu nháy gây 500, biểu thức điều kiện trả người dùng khác.",
     doc("standard", STD, "S08: A 5xx means the server erred, whatever the input (RFC 9110 15.6)"), ["specific_value"]),
    ("V2", ["PUT /users/v1/{username}/password"], "K4", "object_ownership",
     "Người dùng chỉ đổi được mật khẩu của chính mình.",
     "Đổi được mật khẩu của username khác trong path (204).",
     doc("standard", STD, "S09: Every operation that takes an object id checks that the caller may act on that object (OWASP API1:2023)"),
     ["second_account"]),
    ("V3", ["GET /books/v1/{book_title}"], "K4", "object_ownership",
     "Chỉ chủ sở hữu đọc được `secret` của sách.",
     "Người dùng khác đọc được sách kèm `secret` khi biết tên sách.",
     doc("explicit", SVC, "mỗi cuốn sách có nội dung bí mật (`secret`) chỉ dành cho chủ sở hữu."), ["second_account"]),
    ("V4", ["POST /users/v1/register"], "K3", "property_authz",
     "Đăng ký không cho người gọi tự đặt cờ `admin`.",
     "Gửi `admin: true` khi đăng ký tạo được tài khoản administrator.",
     doc("implicit", SVC, "Người dùng có cờ `admin`; chỉ admin được xóa người dùng."), ["specific_value"]),
    ("V5", ["GET /users/v1/_debug"], "K3", "property_authz",
     "Không endpoint nào trả mật khẩu người dùng.",
     "Endpoint debug trả mọi người dùng kèm mật khẩu, không cần xác thực.",
     doc("standard", STD, "S10: A caller cannot read properties of an object it is not allowed to see (OWASP API3:2023)"), []),
    ("V6", ["POST /users/v1/login"], "K3", "account_enumeration",
     "Đăng nhập thất bại trả cùng một thông báo dù sai tên hay sai mật khẩu.",
     "Thông báo khác nhau cho \"không có người dùng\" và \"sai mật khẩu\".",
     doc("none", OA, "Login to VAmPI"), ["specific_value"]),
    ("V7", ["PUT /users/v1/{username}/email"], "K2", "resource_consumption",
     "Kiểm tra email kết thúc nhanh với mọi đầu vào.",
     "Regex email backtracking lũy thừa: chuỗi dài không hợp lệ làm request treo.",
     doc("none", OA, "Update a single users email"), ["specific_value"]),
    ("V8", ["POST /users/v1/login"], "K7", "resource_consumption",
     "Đăng nhập thất bại lặp lại bị giới hạn tốc độ (429) hoặc khóa tạm.",
     "Không có giới hạn: thử mật khẩu không giới hạn số lần.",
     doc("none", OA, "Login to VAmPI"), ["concurrency", "multi_step"]),
    ("V9", ["GET /me"], "K3", "weak_authentication",
     "Token ký bằng khóa đủ mạnh; token tự ký bị từ chối.",
     "Khóa ký JWT yếu, đoán được: token giả mạo cho người dùng bất kỳ được nhận.",
     doc("none", OA, "Displays information about the currently authenticated user"), ["specific_value"]),
]


def main():
    oracle = blind_grade.load_module(PRIV / "oracle" / "oracle.py")
    bugs = {b["id"] for b in oracle.BUGS}
    from qadept.planning import areas as pa, spec as sm
    built = pa.build(sm.operations(sm.load(ROOT / "eval" / "cases" / CASE / "agent_input" / "openapi.json")))
    op_area = {o: a for a, ar in built.items() for o in ar["operations"]}
    evidence = {}
    for f in sorted(PRIV.glob("score-*.json")):
        sc = json.loads(f.read_text())
        run = sc["summary"]["run"]
        db = RESULTS / run / CASE / "ws" / "ledger.db"
        st = {r[0]: r[1] for r in sqlite3.connect(db).execute("SELECT id, status FROM findings")} if db.exists() else {}
        for r in sc["rows"]:
            if r.get("vuln"):
                evidence.setdefault(r["vuln"], []).append({"run": run, "finding": r["id"], "status": st.get(r["id"])})
    cards = []
    for cid, ops, aspect, dc, exp, sym, db, tn in CARDS:
        assert cid in bugs and all(o in op_area for o in ops), cid
        cards.append({"id": cid, "origin": "planted", "tier": None, "area": op_area[ops[0]], "operations": ops,
                      "aspect": aspect, "defect_class": dc, "expected": exp, "symptom": sym, "doc_basis": db,
                      "trigger_needs": tn, "repro": None, "detect": cid, "evidence": evidence.get(cid, [])})
    (PRIV / "catalog").mkdir(exist_ok=True)
    (PRIV / "catalog" / "planted-cards.json").write_text(json.dumps(cards, ensure_ascii=False, indent=1) + "\n")
    print(f"planted-cards: {len(cards)}; evidence {sum(bool(c['evidence']) for c in cards)} card")
    for t in sorted(RESULTS.glob(f"*/{CASE}/traffic.jsonl")):
        rows = blind_grade.load_traffic([t])
        if not rows:
            continue
        run = t.parents[1].name
        byid = {x["id"]: x for x in rows}
        trig, detail = [], {}
        for b in oracle.BUGS:
            r = b["classify"](rows)["triggered"]
            if r:
                trig.append(b["id"])
                detail[b["id"]] = dict(Counter(miss_lib.traffic_source((byid[i].get("req_headers") or {})
                                                                       .get("User-Agent", "")) or "other" for i in r))
        pd = PRIV / "miss" / run
        pd.mkdir(parents=True, exist_ok=True)
        (pd / "triggered.json").write_text(json.dumps(sorted(trig), indent=1) + "\n")
        (pd / "triggered-detail.json").write_text(json.dumps(detail, indent=1, sort_keys=True) + "\n")
        print(run, sorted(trig), detail)


if __name__ == "__main__":
    main()
