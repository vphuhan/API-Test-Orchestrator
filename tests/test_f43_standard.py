"""F43: standard invariant làm nguồn expectation (docs/features/F43-standard-invariants.md)."""
import re
import sys
from pathlib import Path

from qadept.roles import analyst as an
from qadept.roles.reviewer import ceiling
from qadept.verify import checks as ck

from test_f13_analyst import _ledger, _roots, _write_out

KIT = Path(__file__).resolve().parents[1] / "src" / "agent_kit"
S01 = "the client does not request, and does not expect, any state change on the origin server"


def test_moi_cau_trich_trong_danh_muc_khop_nguon():
    cat = (KIT / "standards" / "invariants.md").read_text()
    secs = re.split(r"\n## ", cat)[1:]
    n = 0
    for sec in secs:
        m, q = re.search(r"\*\*Source:\*\* `([^`]+)`", sec), re.search(r"\*\*Quote:\*\* (.+)", sec)
        if not (m and q):
            continue
        text = ck.normalize((KIT / "standards" / "sources" / m.group(1)).read_text())
        for part in q.group(1).split('" ... "'):
            assert ck.normalize(part.strip().strip('"').replace('\\"', '"')) in text, (sec[:4], part[:60])
        n += 1
    assert n == 16


def test_quote_index_nhom_standard():
    idx = ck.QuoteIndex(None, None, None)
    assert idx.find(S01, "standard")["result"] == "found"
    assert idx.find("a GET must never be logged by the server", "standard")["result"] == "not_found"


def test_ceiling_standard_toi_da_medium():
    assert ceiling({"quote": {"result": "found"}}, "standard") == "medium"
    assert ceiling({"quote": {"result": "found"}}, "docs") == "high"


def test_analyst_nhan_standard_va_xep_hang(tmp_path):
    led = _ledger(tmp_path)
    tid = an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tid, an.ASPECTS)
    exps = [{"quote": S01, "source": "kit/standards/sources/rfc9110.txt:3816", "kind": "standard"},
            {"quote": S01, "source": "kit/standards/sources/rfc9110.txt:3816", "kind": "docs"},  # kind sai
            {"quote": "You are a Tester", "source": "kit/worker.md:1", "kind": "standard"},  # ngoài standards/sources
            {"quote": S01, "source": "kit/standards/sources/../../worker.md:1", "kind": "standard"}]
    units = [{"subject": "PATCH /api/items/{id}", "aspect": "K5", "expectation": 0, "hypothesis": "h", "risk": "low"}]
    out = tmp_path / "out"
    _write_out(out, exps, units)
    r = an.ingest_analyst(led, task, out, _roots(tmp_path), "d", tmp_path / "maps")
    assert r["ok"] and r["expectations"] == 1 and r["dropped_expectations"] == 3, r
    u = led.one("SELECT priority FROM units WHERE origin = 'analyst'")
    assert an.rank(None, "high") < an.rank("standard", "low") + 2 and u["priority"] == an.rank("standard", "low")
    assert an.rank(None, "low") < an.rank("standard", "low") < an.rank("spec", "low")


def test_co_standards_render_prompt_va_kit(tmp_path):
    """F43 mục 2.5: cờ `standards` (mặc định tắt) bỏ phần F43 khỏi prompt và kit; không còn marker."""
    from pathlib import Path
    from qadept.flags import flags_of, render, render_kit
    root = Path(__file__).resolve().parents[1]
    assert flags_of({})["standards"] is False and flags_of({})["runs"] is False
    for f in ("analyst", "tester", "reviewer"):
        t = (root / "src" / "qadept" / "roles" / "prompts" / f"{f}.md").read_text()
        off, on = render(t, {"standards": False}), render(t, {"standards": True})
        assert "<!--" not in off and "<!--" not in on
        assert "standard invariant" not in off and "standard invariant" in on
    kit_off = render_kit(root / "src" / "agent_kit", tmp_path / "off", {"standards": False})
    kit_on = render_kit(root / "src" / "agent_kit", tmp_path / "on", {"standards": True})
    assert not (kit_off / "standards").exists() and (kit_on / "standards" / "invariants.md").exists()
    p_off = (kit_off / "principles" / "code-is-not-the-oracle.md").read_text()
    assert "HTTP semantics, the spec, or common sense" in p_off and "<!--" not in p_off
    assert "/kit/standards/invariants.md" in (kit_on / "principles" / "code-is-not-the-oracle.md").read_text()
