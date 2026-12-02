"""L0 cho F48: thao tác pipeline của UI (docs/features/F48-ui-pipeline.md mục 3)."""
import json

import pytest

from qadept.cli import cmd_init
from qadept.ledger.events import Ledger
from qadept.ui.ops import Ops


def _ops(tmp_path):
    cmd_init(tmp_path, "demo")
    led = Ledger(tmp_path / "ws" / "ledger.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    led.close()
    return Ops(tmp_path / "qadept.yaml")


def test_config_doc_va_luu_chi_khi_hop_le(tmp_path):
    o = _ops(tmp_path)
    c = o.config()
    assert c["format"] == "yaml" and c["summary"]["department"] == "demo" and c["error"] is None
    with pytest.raises(ValueError):
        o.save_config("department: x\n")              # thiếu workspace, spec, sandbox
    assert "department: demo" in (tmp_path / "qadept.yaml").read_text()
    o.save_config(c["text"].replace("hard_usd: 15", "hard_usd: 20"))
    assert o.config()["summary"]["hard_usd"] == 20 and (tmp_path / "qadept.yaml.bak").exists()


def test_inbox_va_chat_nhanh_khong_ton_token(tmp_path):
    o = _ops(tmp_path)
    assert o.inbox_add("kiểm lại bản 3.1")["id"] == "I001"
    assert [i["status"] for i in o.inbox()] == ["pending"]
    r = o.chat_send("tiến độ")
    assert r["role"] == "assistant" and "c1" in r["text"]
    msgs = o.chat()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    with pytest.raises(ValueError):
        o.chat_send("  ")


def test_run_kiem_dau_vao_va_khong_chay_chong(tmp_path, monkeypatch):
    o = _ops(tmp_path)
    with pytest.raises(ValueError):
        o.run({"mode": "new", "goal": " "})
    (tmp_path / "ws" / "ui").mkdir(parents=True, exist_ok=True)
    import os
    (tmp_path / "ws" / "ui" / "run.json").write_text(json.dumps({"pid": os.getpid(), "cmd": [], "log": ""}))
    with pytest.raises(ValueError):                    # tiến trình đang sống: không chạy chồng
        o.run({"mode": "resume"})
