"""F38: API của UI (docs/features/F38-ui.md)."""
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from qadept.human import raise_decisions
from qadept.roles import intake
from qadept.ui import api
from qadept.ui.server import make_handler

from test_f23_queue import _ledger as q_ledger
from test_f33_report import _ledger33


def test_api_campaign_va_finding(tmp_path):
    led = _ledger33(tmp_path)
    cs = api.campaigns(led)
    assert cs[0]["id"] == "c1" and cs[0]["logic"] == 1
    c = api.campaign(led, "c1")
    assert set(c["sections"]) == {"logic", "robustness", "other"}
    f = c["findings"]["t1.a1.F001"]
    assert f["kind"] == "robustness" and f["steps"] and f["script"].startswith("#!/usr/bin/env bash")
    json.dumps(c, default=str)  # trả được JSON


def test_api_decide_va_approve(tmp_path):
    led = q_ledger(tmp_path)
    raise_decisions(led, "c1")
    with pytest.raises(ValueError):
        api.decide(led, tmp_path, {"id": "Q001", "answer": " "})
    assert api.decide(led, tmp_path, {"id": "Q001", "answer": "chỉ owner"})["reopened"] > 0
    b, d = intake.validate_brief({"scope": {"areas": ["items"]}, "intent": "x"}, {"items": {"operations": []}})
    intake.record_brief(led, "r", b, d)
    assert api.approve_brief(led, {"id": "B001"})["status"] == "approved"
    assert api.briefs(led)[0]["status"] == "approved"


def test_server_tra_json_va_trang(tmp_path):
    led = q_ledger(tmp_path)
    raise_decisions(led, "c1")
    led.close()
    (tmp_path / "l.db").rename(tmp_path / "ledger.db")
    for x in ("l.db-wal", "l.db-shm"):
        if (tmp_path / x).exists():
            (tmp_path / x).rename(tmp_path / x.replace("l.db", "ledger.db"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(tmp_path, tmp_path))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        q = json.loads(urllib.request.urlopen(base + "/api/queue").read())
        assert q[0]["id"] == "Q001"
        assert b"<title>qadept</title>" in urllib.request.urlopen(base + "/").read()
        assert b"<title>qadept</title>" in urllib.request.urlopen(base + "/../../etc/passwd").read()  # không thoát static
        req = urllib.request.Request(base + "/api/decide", data=b'{"id": "Q001"}', method="POST",
                                     headers={"Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 400
    finally:
        httpd.shutdown()
