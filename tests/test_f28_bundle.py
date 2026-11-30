"""L0 cho F28: diagnostic bundle lọc bí mật (docs/features/F28-bundle.md mục 3)."""
import json
import sqlite3
import zipfile

from qadept.report.bundle import build, scrub_obj, scrub_text

from test_f24_progress import _setup

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhbGljZSJ9.c2lnbmF0dXJlLXZhbHVl"


def test_scrub_text_va_obj():
    t = scrub_text(f"Authorization: Bearer {JWT} key sk-abcdefghijklmnopqrstu và SECRETVALUE123", ["SECRETVALUE123"])
    assert JWT not in t and "sk-abc" not in t and "SECRETVALUE123" not in t
    o = scrub_obj({"password": "p@ss", "headers": {"Authorization": "Basic xyz"}, "name": "alice", "n": [JWT]}, [])
    assert o["password"] == "<redacted>" and o["headers"]["Authorization"] == "<redacted>" and o["name"] == "alice"
    assert o["n"] == ["<redacted-jwt>"]


def test_bundle_du_file_va_khong_lot_bi_mat(tmp_path, monkeypatch):
    led = _setup(tmp_path)
    led.append("finding.drafted", "ingest", {"id": "F9", "title": f"lộ token {JWT}", "units": [], "tests": [],
                                             "observed": "MYRELAYTOKEN-123456"})
    led.close()
    (tmp_path / "l.db").rename(tmp_path / "ledger.db")
    (tmp_path / "sessions" / "s1").mkdir(parents=True)
    (tmp_path / "sessions" / "s1" / "agent-events.jsonl").write_text(json.dumps({"text": f"Bearer {JWT}"}) + "\n")
    (tmp_path.parent / "traffic.jsonl").write_text(json.dumps({"req_headers": {"Authorization": f"Bearer {JWT}"},
                                                               "status": 200}) + "\n")
    monkeypatch.setenv("QA_RELAY_TOKEN_T", "MYRELAYTOKEN-123456")
    cfg = {"workspace": str(tmp_path), "auth": {"vars": ["QA_RELAY_TOKEN_T"]}, "sandbox": {"kit_dir": str(tmp_path)},
           "spec": str(tmp_path / "none.json")}
    p, m = build(cfg, tmp_path / "b.zip")
    z = zipfile.ZipFile(p)
    names = set(z.namelist())
    assert {"config.json", "versions.json", "preflight.txt", "ledger.db", "sessions/s1/agent-events.jsonl",
            "traffic.jsonl", "MANIFEST.json"} <= names
    for n in names - {"ledger.db"}:
        t = z.read(n).decode(errors="replace")
        assert JWT not in t and "MYRELAYTOKEN-123456" not in t, n
    db = tmp_path / "x.db"
    db.write_bytes(z.read("ledger.db"))
    c = sqlite3.connect(db)
    assert all(JWT not in x and "MYRELAYTOKEN" not in x for (x,) in c.execute("SELECT payload FROM events"))
    assert all(JWT not in (x or "") for (x,) in c.execute("SELECT title FROM findings"))
