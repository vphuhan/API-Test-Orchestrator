"""Verifier tối thiểu của W0 (docs/features/F09-verifier.md, docs/arch/09-quality.md tầng 2).

Chạy lại test của mỗi finding `draft` hai lần, trước mỗi lần reset nếu môi trường hỗ trợ. Hai lần đều FAIL thì
`finding.verified`, ngược lại `finding.returned`. Test lấy từ ledger (`tests.spec`), không cần thư mục session.

`tool` cần: `sh(cmd) -> (rc, out)` chạy trong container có kit; `out_dir` là /work/out của container nhìn từ host;
`reset()` trả True, False, hoặc None khi không hỗ trợ (có thể không có thuộc tính này).
"""
import json
import re
from pathlib import Path

ACTOR = "verifier"
RUNS = 2


def kit_name(test_name):
    """Tên ledger `<task>/<tên>` thành tên kit hợp lệ (chữ, số, . _ -)."""
    return re.sub(r"[^A-Za-z0-9._-]+", "__", test_name)[:80]


class Verifier:
    def __init__(self, ledger, tool, campaign):
        self.led, self.tool, self.campaign = ledger, tool, campaign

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
                    result = r.get("result")
        return result or "ERROR", out

    def verify_one(self, f):
        tests = json.loads(f["tests"] or "[]")
        row = None
        for t in tests:
            row = self.led.one("SELECT * FROM tests WHERE name = ? AND spec IS NOT NULL", (t,))
            if row:
                break
        if row is None:
            self._append("finding.returned", {"id": f["id"], "reason": "không có test chạy lại được trong ledger"})
            return "returned"
        spec = json.loads(row["spec"])
        name = kit_name(row["name"])
        results, resets = [], []
        for _ in range(RUNS):
            resets.append(self._reset())
            res, _ = self._run(name, spec, row.get("kind") or "test")
            results.append(res)
            self._append("test.run", {"name": row["name"], "result": res})
        if all(r == "FAIL" for r in results):
            self._append("finding.verified", {"id": f["id"], "runs": results, "reset": resets})
            return "verified"
        self._append("finding.returned", {"id": f["id"], "reason": f"chạy lại {RUNS} lần cho {results} "
                                                                f"(reset: {resets}), không tái hiện ổn định"})
        return "returned"

    def verify_drafts(self):
        out = {"verified": 0, "returned": 0}
        for f in self.drafts():
            out[self.verify_one(f)] += 1
        return out
