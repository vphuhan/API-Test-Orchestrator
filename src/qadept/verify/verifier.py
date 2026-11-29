"""Verifier (docs/features/F09-verifier.md, docs/features/F14-verifier-checks.md, docs/arch/09-quality.md tầng 2).

Với mỗi finding `draft`:
1. Câu trích phải có nguyên văn trong nguồn (khi có `sources`); không có thì trả về, không chạy lại.
2. Vị trí code (`file:dòng`) được ghi nhận là có hay không (chỉ ghi, không trả về).
3. Chạy lại test hai lần, trước mỗi lần reset nếu môi trường hỗ trợ. Hai lần đều FAIL mới xét tiếp.
4. Status của bước FAIL phải nằm trong các status mà finding đã nêu (`observed`); khác thì "FAIL vì lý do khác".
Kết quả từng phép kiểm nằm ở trường `checks` của event. Test lấy từ ledger (`tests.spec`), không cần thư mục session.

`tool` cần: `sh(cmd) -> (rc, out)` chạy trong container có kit; `out_dir` là /work/out của container nhìn từ host;
`reset()` trả True, False, hoặc None khi không hỗ trợ (có thể không có thuộc tính này).
"""
import json
import re
from pathlib import Path

from . import checks as ck

ACTOR = "verifier"
RUNS = 2


def kit_name(test_name):
    """Tên ledger `<task>/<tên>` thành tên kit hợp lệ (chữ, số, . _ -)."""
    return re.sub(r"[^A-Za-z0-9._-]+", "__", test_name)[:80]


class Verifier:
    def __init__(self, ledger, tool, campaign, sources=None, repo_dir=None):
        """`sources`: `checks.QuoteIndex` để kiểm câu trích; None thì bỏ qua. `repo_dir`: để kiểm vị trí code."""
        self.led, self.tool, self.campaign = ledger, tool, campaign
        self.sources, self.repo_dir = sources, repo_dir

    def _append(self, kind, payload):
        self.led.append(kind, ACTOR, payload, campaign=self.campaign)

    def drafts(self):
        return self.led.query("SELECT * FROM findings WHERE status = 'draft' ORDER BY id")

    def _reset(self):
        fn = getattr(self.tool, "reset", None)
        return fn() if fn else None

    def _run(self, name, spec, kind="test"):
        sub, cmd = ("scenarios", "scenario") if kind == "scenario" else ("tests", "test")
        d = Path(self.tool.out_dir) / sub
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.json").write_text(json.dumps({**spec, "name": name}, ensure_ascii=False))
        rc, out = self.tool.sh(f"kit {cmd} run {name}")
        result = None
        f = d / "results.jsonl"
        if f.exists():
            for line in f.read_text(errors="replace").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("name") == name:
                    result = r
        return (result or {}).get("result") or "ERROR", result

    def verify_one(self, f):
        tests = json.loads(f["tests"] or "[]")
        detail = json.loads(f["detail"] or "{}") if f.get("detail") else {}
        checks = {}
        if self.sources is not None and detail.get("quote"):
            checks["quote"] = self.sources.find(detail["quote"], detail.get("expect_from"))
        checks["code"] = ck.code_ref(self.repo_dir, detail.get("code"))
        if checks.get("quote", {}).get("result") == "not_found":
            return self._return(f, "câu trích không có nguyên văn trong nguồn "
                                   f"(`{detail.get('expect_from')}`): không chạy lại", checks)
        row = None
        for t in tests:
            row = self.led.one("SELECT * FROM tests WHERE name = ? AND spec IS NOT NULL", (t,))
            if row:
                break
        if row is None:
            return self._return(f, "không có test chạy lại được trong ledger", checks)
        spec = json.loads(row["spec"])
        name = kit_name(row["name"])
        results, resets, statuses, rec = [], [], [], None
        for _ in range(RUNS):
            resets.append(self._reset())
            kind = "scenario" if isinstance(spec.get("steps"), list) else (row.get("kind") or "test")  # theo nội dung
            res, rec = self._run(name, spec, kind)
            st = ck.failure_status(rec) if res == "FAIL" else None
            results.append(res)
            statuses.append(st)
            self._append("test.run", {"name": row["name"], "result": res, "status": st})
        checks["rerun"] = {"result": "ok" if all(r == "FAIL" for r in results) else "unstable", "runs": results,
                           "reset": resets}
        if checks["rerun"]["result"] != "ok":
            return self._return(f, f"chạy lại {RUNS} lần cho {results} (reset: {resets}), không tái hiện ổn định",
                                checks)
        checks["status"] = ck.check_status(f.get("observed"), statuses)
        if checks["status"]["result"] == "mismatch":
            return self._return(f, f"FAIL vì lý do khác: finding nêu status {checks['status']['claimed']}, chạy lại "
                                   f"được {statuses} (test {row['name']})", checks)
        self._append("finding.verified", {"id": f["id"], "runs": results, "reset": resets, "checks": checks,
                                          "reason": _summary(checks), "test": row["name"],
                                          "rerun_record": compact_record(rec)})
        return "verified"

    def _return(self, f, reason, checks):
        self._append("finding.returned", {"id": f["id"], "reason": reason, "checks": checks})
        return "returned"

    def verify_drafts(self):
        out = {"verified": 0, "returned": 0}
        for f in self.drafts():
            out[self.verify_one(f)] += 1
        return out


def _summary(checks):
    """Một dòng cho cột note của finding: kết quả từng phép kiểm."""
    return "; ".join(f"{k}: {v.get('result')}" for k, v in checks.items())


def compact_record(rec, body=400):
    """Bản ghi kết quả của kit rút gọn làm bằng chứng cho Reviewer: bước, status, kiểm, đoạn đầu body."""
    if not isinstance(rec, dict):
        return None
    def cut(b):
        return b[:body] if isinstance(b, str) else b
    out = {k: rec.get(k) for k in ("result", "reason", "request", "account") if rec.get(k) is not None}
    if isinstance(rec.get("steps"), list):
        out["steps"] = [{k: (cut(s.get(k)) if k == "body" else s.get(k)) for k in
                         ("step", "method", "path", "status", "checks", "ok", "body")} for s in rec["steps"]
                        if isinstance(s, dict)]
    if isinstance(rec.get("response"), dict):
        r = rec["response"]
        out["response"] = {"status": r.get("status"), "body": cut(r.get("body"))}
        out["checks"] = rec.get("checks")
    return out
