"""F11: cấu hình và khóa của `qadept run` (docs/features/F11-qadept-run.md)."""
import json
import os
import subprocess
import sys

import pytest

from qadept import cli


def test_cau_hinh_thieu_truong(tmp_path):
    f = tmp_path / "qadept.json"
    f.write_text(json.dumps({"department": "d", "workspace": "ws", "sandbox": {"image": "x"}}))
    with pytest.raises(cli.ConfigError) as e:
        cli.load_config(f)
    assert "spec" in str(e.value) and "sandbox.network" in str(e.value)


def test_duong_dan_tinh_tu_file_cau_hinh(tmp_path):
    f = tmp_path / "sub" / "qadept.json"
    f.parent.mkdir()
    f.write_text(json.dumps({"department": "d", "workspace": "ws", "spec": "in/s.json",
                             "sandbox": {"image": "i", "network": "n", "base_url": "u", "input_dir": "in",
                                         "kit_dir": "/abs/kit"}}))
    cfg = cli.load_config(f)
    assert cfg["workspace"] == str(tmp_path / "sub" / "ws") and cfg["sandbox"]["kit_dir"] == "/abs/kit"


def test_khoa_workspace(tmp_path):
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        (tmp_path / "run.lock").write_text(str(p.pid))
        with pytest.raises(RuntimeError):
            cli.acquire_lock(tmp_path)                 # tiến trình giữ khóa còn sống
    finally:
        p.kill()
        p.wait()
    lock = cli.acquire_lock(tmp_path)                  # tiến trình đã chết: nhận khóa
    assert lock.read_text() == str(os.getpid())
    cli.release_lock(lock)
    assert not lock.exists()


def test_auth_env_chi_truyen_ten(tmp_path, monkeypatch):
    monkeypatch.setenv("QA_TEST_TOKEN", "bi-mat-0123456789")
    cfg = {"sandbox": {"image": "i", "network": "n", "base_url": "u", "input_dir": str(tmp_path),
                       "kit_dir": str(tmp_path)}, "auth": {"mode": "env", "vars": ["QA_TEST_TOKEN", "QA_KHONG_CO"]}}
    sb = cli.sandbox_from(cfg)
    assert sb.auth_args == ["-e", "QA_TEST_TOKEN"] and sb.secrets == ["bi-mat-0123456789"]
    assert "Tester" in sb.prompt
    cfg["auth"]["vars"] = ["QA_KHONG_CO"]
    with pytest.raises(cli.ConfigError):
        cli.sandbox_from(cfg)
