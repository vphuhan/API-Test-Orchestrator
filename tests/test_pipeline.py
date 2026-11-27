import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "pipeline"))
from pipeline import Config, Pipeline  # noqa: E402


class Fake:
    def __init__(self, out):
        self.out_dir = Path(out)
        self.gate = [1, 0]
        self.calls = []

    def sh(self, cmd, timeout=600):
        self.calls.append(("sh", cmd))
        if cmd == "kit done":
            rc = self.gate.pop(0) if self.gate else 0
            return rc, "CHƯA XONG:\n- B2 chưa xong" if rc else "XONG"
        if cmd.startswith("kit test run"):
            return 0, "PASS t1\nFAIL t2\n"
        return 0, ""

    def agent(self, prompt, minutes, resume=False, model=None, fresh=False):
        self.calls.append(("agent", "fresh" if fresh else ("resume" if resume else "new")))
        if fresh:
            fs = [json.loads(x)["id"] for x in (self.out_dir / "findings.jsonl").read_text().splitlines()]
            (self.out_dir / "review.json").write_text(json.dumps([{"id": i, "verdict": "accept", "reason": "ok"} for i in fs]))
        else:
            (self.out_dir / "findings.jsonl").write_text(json.dumps(
                {"id": "F001", "title": "x", "expect_from": "docs", "quote": "q", "test": "t2"}) + "\n")
        return 0

    def reset(self, warm=True):
        self.calls.append(("reset", warm))
        return True


def test_flow():
    with tempfile.TemporaryDirectory() as d:
        be = Fake(d)
        r = Pipeline(Config(prescan=["kit surface"]), be).run()
        assert r["agent_gate"] and r["review_gate"]
        agent = [c[1] for c in be.calls if c[0] == "agent"]
        assert agent == ["new", "resume", "fresh"]  # gate chưa đạt vòng 1, nối tiếp, rồi review sạch
        assert "F001" in (Path(d) / "report.md").read_text()
        assert json.loads((Path(d) / "postscan.json").read_text())["unstable"] == []
        assert sum(1 for c in be.calls if c[0] == "reset") == 3  # 1 sau quét sẵn + 2 của quét sau


class FakeService(Fake):
    """Dịch vụ giả: `create` tạo trạng thái; `bug` chỉ FAIL (tái hiện lỗi) khi `create` đã chạy trước. Reset xóa trạng thái."""

    def __init__(self, out):
        super().__init__(out)
        self.state = set()
        (self.out_dir / "tests").mkdir(parents=True, exist_ok=True)
        self.log = self.out_dir / "tests" / "results.jsonl"
        self.log.write_text("".join(json.dumps({"name": n, "result": "PASS", "response": {"status": 200}}) + "\n"
                                    for n in ("noise", "create", "bug")))

    def reset(self, warm=True):
        self.calls.append(("reset", warm))
        self.state.clear()
        return True

    def sh(self, cmd, timeout=600):
        if cmd.startswith("kit test run ") and cmd.split()[-1] != "--all":
            n = cmd.split()[-1]
            bad = n == "bug" and "create" in self.state
            if n != "bug":
                self.state.add(n)
            rec = {"name": n, "result": "FAIL" if bad else "PASS", "response": {"status": 500 if bad else 200},
                   "checks": [{"expect": "status < 500", "ok": not bad}]}
            with self.log.open("a") as fh:
                fh.write(json.dumps(rec) + "\n")
            return 0, ""
        return super().sh(cmd, timeout)


def test_minimize_finds_prerequisite():
    import minimize
    with tempfile.TemporaryDirectory() as d:
        be = FakeService(d)
        res = minimize.analyze(be, ["bug"])
        assert res["bug"]["standalone"] is False
        assert res["bug"]["needs"] == ["create"]  # `noise` bị loại, chỉ còn `create`
