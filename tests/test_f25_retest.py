"""F25 phần 1: retest finding cũ (docs/features/F25-retest.md)."""
import json

from qadept.verify.retest import latest_retest, retest

from test_f32_report import _ledger


class Tool:
    """Tool container giả: kết quả theo tên test."""
    def __init__(self, out_dir, results):
        self.out_dir, self.results = out_dir, results

    def sh(self, cmd, timeout=600):
        name = cmd.split()[-1]
        sub = "scenarios" if " scenario " in cmd else "tests"
        res = self.results[name].pop(0) if len(self.results[name]) > 1 else self.results[name][0]
        with (self.out_dir / sub / "results.jsonl").open("a") as fh:
            fh.write(json.dumps({"name": name, "result": res}) + "\n")
        return 0, ""

    def reset(self):
        return True


def test_retest_phan_loai(tmp_path):
    led = _ledger(tmp_path)  # F001 (scenario t1/sc), F002 (test t1/one), cả hai verified
    tool = Tool(tmp_path / "out", {"t1__sc-retest": ["PASS"], "t1__one-retest": ["FAIL", "PASS"]})
    (tmp_path / "out").mkdir()
    out = retest(led, tool, "c1", label="v2")
    assert out == {"fixed": 1, "still_fails": 0, "unstable": 1, "no_test": 0}
    assert latest_retest(led, "t1.a1.F001")["result"] == "fixed" and latest_retest(led, "t1.a1.F001")["label"] == "v2"
    assert led.one("SELECT status FROM findings WHERE id = 't1.a1.F001'")["status"] == "verified"  # người quyết đóng
