"""F50: Scanner chạy nền song song với các session (docs/features/F50-scanner-background.md)."""
import json
import threading
import time
from pathlib import Path

from qadept.scan import BackgroundScan, run_scanner

from test_dispatcher import ok, setup
from test_f17_scanner import GROUPS


class FakeTool:
    """Tool container giả: `st-scan` chờ `gate`, `st-triage` ghi triage.json."""

    def __init__(self, out_dir, gate=None, fail=False):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.gate, self.fail, self.calls = gate, fail, []
        self.threads = set()

    def sh(self, cmd, timeout=600):
        self.calls.append(cmd)
        self.threads.add(threading.current_thread().name)
        if self.fail and cmd.startswith("kit st-scan"):
            raise RuntimeError("docker exec hỏng")
        if self.gate is not None and cmd.startswith("kit st-scan"):
            assert self.gate.wait(5)
        if cmd.startswith("kit st-triage"):
            (self.out_dir / "triage.json").write_text(json.dumps({"groups": GROUPS}))
        return 0, "ok\n"


class FakeVerifier:
    def __init__(self):
        self.calls = 0

    def drafts(self):
        return True

    def verify_drafts(self):
        self.calls += 1


def _wait(bg):
    for _ in range(200):
        if not bg.busy:
            return
        time.sleep(0.01)
    raise AssertionError("thread nền không xong")


def test_session_chay_khi_scanner_con_quet(tmp_path):
    led, be, d, _ = setup(tmp_path, [ok], task_units=4, max_parallel=2)
    gate = threading.Event()
    tool = FakeTool(tmp_path / "tool", gate)
    bg = BackgroundScan(led, tool, "c1", {"stateful_minutes": 0}, None, "d", api_url="http://bench-target:8000",
                        log=lambda m: None).start()
    d.cfg.background = bg
    d.verifier = FakeVerifier()
    d.step()
    assert len(be.calls) >= 1 and bg.busy                 # giao task trong khi Scanner còn quét
    assert d.verifier.calls == 0                          # Verifier chờ Scanner (reset môi trường)
    for _ in range(5):                                    # Tester xong hết mà Scanner chưa xong: chưa kết thúc
        assert not d.step()
    assert led.one("SELECT status FROM campaigns")["status"] == "running"
    gate.set()
    _wait(bg)
    assert "qadept-scanner" in tool.threads and "MainThread" not in tool.threads
    assert d.run(sleep=lambda s: None, max_steps=30)
    ev = led.one("SELECT payload FROM events WHERE kind = 'scan.completed'")
    p = json.loads(ev["payload"])
    assert p["groups"] == len(GROUPS) and p["findings"] >= 1 and p["triage_units"] >= 1 and "error" not in p
    assert led.one("SELECT COUNT(*) AS n FROM units WHERE origin = 'scanner'")["n"] >= 2
    assert d.verifier.calls >= 1                          # Scanner xong thì Verifier chạy
    assert led.one("SELECT status FROM campaigns")["status"] == "done"


def test_loi_thread_nen_khong_dung_campaign(tmp_path):
    led, be, d, _ = setup(tmp_path, [ok], task_units=4)
    tool = FakeTool(tmp_path / "tool", fail=True)
    bg = BackgroundScan(led, tool, "c1", {}, None, "d", log=lambda m: None).start()
    _wait(bg)
    d.cfg.background = bg
    assert d.run(sleep=lambda s: None, max_steps=30)
    p = json.loads(led.one("SELECT payload FROM events WHERE kind = 'scan.completed'")["payload"])
    assert "docker exec hỏng" in p["error"] and p["groups"] == 0
    assert led.one("SELECT status FROM campaigns")["status"] == "done"


def test_da_quet_thi_khong_quet_lai(tmp_path):
    led, be, d, _ = setup(tmp_path, [ok])
    tool = FakeTool(tmp_path / "tool")
    assert run_scanner(led, tool, "c1", {"stateful_minutes": 0}, None, "d", log=lambda m: None) is not None
    n = len(tool.calls)
    bg = BackgroundScan(led, tool, "c1", {}, None, "d", log=lambda m: None).start()
    assert not bg.pending and not bg.busy and len(tool.calls) == n
    assert bg.tick(led) is False


def test_chay_truoc_giu_thu_tu_cu(tmp_path):
    """`background: false`: run_scanner quét và nạp xong trong thread gọi, trước khi có session."""
    led, be, d, _ = setup(tmp_path, [ok])
    tool = FakeTool(tmp_path / "tool")
    s = run_scanner(led, tool, "c1", {}, None, "d", api_url="http://bench-target:8000", log=lambda m: None)
    assert s["findings"] >= 1 and tool.threads == {threading.current_thread().name}
    cmds = [c.split()[1] for c in tool.calls]
    assert cmds[0] == "surface" and cmds[-1] == "st-triage" and "st-scan" in cmds
    assert len(be.calls) == 0
