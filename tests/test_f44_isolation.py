"""F44: cách ly lượt chạy (docs/features/F44-run-isolation.md)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval" / "harness"))

import env  # noqa: E402
from qadept.cli import _name_prefix  # noqa: E402


def test_case_lock_chan_luot_thu_hai(tmp_path, monkeypatch):
    monkeypatch.setattr(env, "RESULTS", tmp_path)
    c = {"id": "demo-case"}
    fh = env.case_lock(c, "run-a")
    with pytest.raises(env.CaseBusy) as e:
        env.case_lock(c, "run-b")
    assert "run-a" in str(e.value)
    env.case_lock({"id": "other-case"}, "run-c").close()  # case khác không bị chặn
    fh.close()
    env.case_lock(c, "run-b").close()  # nhả xong thì lấy lại được


def test_ten_tool_container_theo_workspace(tmp_path):
    a = _name_prefix({"workspace": str(tmp_path / "a")}) + "-tool"
    b = _name_prefix({"workspace": str(tmp_path / "b")}) + "-tool"
    assert a != b and a.startswith("qa-")
    src = (Path(__file__).resolve().parents[1] / "src" / "qadept" / "cli.py").read_text()
    assert "qa-tool-{cfg" not in src
