"""Retest finding cũ trên bản hiện tại của service (F25 phần 1, docs/features/F25-retest.md; arch/07 mục 3.1).

Mỗi finding accepted hoặc verified có test: chạy lại `runs` lần (reset trước mỗi lần nếu môi trường hỗ trợ). Cả hai PASS
là `fixed` (lỗi đã được sửa, cũng là bằng chứng lỗi thật: test FAIL trên bản cũ, PASS trên bản mới); cả hai FAIL là
`still_fails`; khác nhau là `unstable`. Ghi event `finding.retested`; không đổi trạng thái finding (người quyết đóng).
"""
import json

from .verifier import Verifier, kit_name

ACTOR = "retest"


def retest(led, tool, campaign=None, runs=2, statuses=("accepted", "verified"), label=None):
    v = Verifier(led, tool, campaign)
    out = {"fixed": 0, "still_fails": 0, "unstable": 0, "no_test": 0}
    q = "SELECT * FROM findings WHERE status IN (%s) ORDER BY id" % ",".join("?" * len(statuses))
    for f in led.query(q, tuple(statuses)):
        row = None
        for t in json.loads(f["tests"] or "[]"):
            row = led.one("SELECT * FROM tests WHERE name = ? AND spec IS NOT NULL", (t,))
            if row:
                break
        if row is None:
            out["no_test"] += 1
            continue
        spec = json.loads(row["spec"])
        kind = "scenario" if isinstance(spec.get("steps"), list) else (row.get("kind") or "test")
        results = []
        for _ in range(runs):
            v._reset()
            res, _rec = v._run(kit_name(row["name"]) + "-retest", spec, kind)
            results.append(res)
        cls = ("fixed" if all(r == "PASS" for r in results) else "still_fails" if all(r == "FAIL" for r in results)
               else "unstable")
        out[cls] += 1
        led.append("finding.retested", ACTOR, {"id": f["id"], "result": cls, "runs": results, "test": row["name"],
                                               "label": label}, campaign=campaign)
    return out


def latest_retest(led, fid):
    r = led.one("SELECT payload FROM events WHERE kind = 'finding.retested' AND ref = ? ORDER BY seq DESC LIMIT 1",
                (fid,))
    return json.loads(r["payload"]) if r else None
