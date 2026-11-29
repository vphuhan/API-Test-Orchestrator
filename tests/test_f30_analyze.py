"""F30: analyze mode, nhiều nguồn, prepare-docs, preflight, analysis report (docs/features/F30-analyze-handover.md)."""
import json

import pytest

from qadept import cli, preflight, sources
from qadept.dispatch import DispatchConfig, Dispatcher
from qadept.ledger import Ledger
from qadept.planning import plan_skeleton
from qadept.report.analysis import analysis_report
from qadept.roles import analyst as an
from qadept.sessions import runner

from test_dispatcher import SPEC, Clock, FakeBackend, Handle
from test_f13_analyst import _write_out
from test_w0_parts import sandbox, spec as session_spec


def _ledger(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    plan_skeleton(led, "d", SPEC)
    return led


def _multi_roots(tmp_path):
    (tmp_path / "in").mkdir(exist_ok=True)
    (tmp_path / "in" / "service.md").write_text("# Service\n")
    (tmp_path / "core" / "src").mkdir(parents=True)
    (tmp_path / "core" / "src" / "items.py").write_text("def archive(item):\n    if item.owner != user: raise Forbidden()\n")
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "rules.md").write_text("# Rules\n\nAn archived item cannot be edited by anyone.\n")
    return {"input": str(tmp_path / "in"), "repo": {"core": str(tmp_path / "core")},
            "docs": {"wiki": str(tmp_path / "wiki")}}


def test_kiem_nguyen_van_nhieu_goc(tmp_path):
    led = _ledger(tmp_path)
    roots = _multi_roots(tmp_path)
    tid = an.make_analyst_tasks(led, "c1", {"usd": 1, "minutes": 5})[0]
    led.append("task.leased", "d", {"id": tid, "lease_until": "x"}, attempt=1)
    task = an.build_analyst_task(led, tid)
    exps = [{"quote": "An archived item cannot be edited by anyone.", "source": "docs/wiki/rules.md:3", "kind": "docs"},
            {"quote": "if item.owner != user: raise Forbidden()", "source": "repo/core/src/items.py:2", "kind": "tests"},
            {"quote": "An archived item cannot be edited by anyone.", "source": "docs/other/rules.md:3", "kind": "docs"},
            {"quote": "An archived item cannot be edited by anyone.", "source": "docs/wiki/../wiki/rules.md:3",
             "kind": "docs"},
            {"quote": "An archived item cannot be edited by anyone.", "source": "docs/wiki/../../wiki/rules.md:3",
             "kind": "docs"},
            {"quote": "An archived item cannot be edited by anyone.", "source": "docs/rules.md:3", "kind": "docs"}]
    units = [{"subject": "PATCH /api/items/{id}", "aspect": "K7", "expectation": 0, "hypothesis": "sửa item đã archive",
              "risk": "high"}]
    _write_out(tmp_path / "out", exps, units)
    r = an.ingest_analyst(led, task, tmp_path / "out", roots, "d", tmp_path / "maps")
    # giữ: wiki đúng, repo đúng, path đi vòng nhưng vẫn trong gốc; bỏ: tên nguồn lạ, thoát khỏi gốc, thiếu tên nguồn
    assert r["ok"] and r["expectations"] == 3 and r["dropped_expectations"] == 3, r
    ex = led.one("SELECT * FROM expectations WHERE source_path = 'docs/wiki/rules.md'")
    assert ex and ex["source_line"] == 3


def test_analyze_mode_chi_analyst_va_ket_thuc(tmp_path):
    led = _ledger(tmp_path)
    roots = _multi_roots(tmp_path)

    def analyst(s):
        assert s.role == "analyst"
        _write_out(s.out_dir, [{"quote": "An archived item cannot be edited by anyone.",
                                "source": "docs/wiki/rules.md:3", "kind": "docs"}],
                   [{"subject": "PATCH /api/items/{id}", "aspect": "K7", "expectation": 0, "hypothesis": "h",
                     "risk": "high"}])
        return Handle(cost=0.25)

    be = FakeBackend([analyst])
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws", analyze_only=True, review=True,
                                           analyst_roots=roots, department="d"), clock=Clock())
    assert d.run(sleep=lambda s: None, max_steps=20)
    assert [c.role for c in be.calls] == ["analyst"]
    assert led.one("SELECT status FROM campaigns WHERE id = 'c1'")["status"] == "done"
    assert led.one("SELECT COUNT(*) AS n FROM tasks WHERE role != 'analyst'")["n"] == 0
    # unit giữ ready cho campaign full sau
    assert {u["status"] for u in led.query("SELECT status FROM units")} == {"ready"}
    rep = analysis_report(led, "c1")
    assert "Xếp hạng area" in rep and "| 1 | items |" in rep and "docs/wiki/rules.md:3" in rep
    assert "Chi phí: 0.25 USD" in rep


def test_analyze_mode_analyst_loi_het_luot(tmp_path):
    led = _ledger(tmp_path)

    def broken(s):
        return Handle(cost=0.1)  # không ghi output: ingest lỗi, task failed

    be = FakeBackend([broken])
    d = Dispatcher(led, be, DispatchConfig(campaign="c1", workspace=tmp_path / "ws", analyze_only=True,
                                           analyst_roots={}, department="d", max_attempts=2), clock=Clock())
    assert d.run(sleep=lambda s: None, max_steps=30)
    assert len(be.calls) == 2
    assert led.one("SELECT status FROM campaigns WHERE id = 'c1'")["status"] == "done"
    assert "chưa map được 1: items" in analysis_report(led, "c1")


def test_mount_nhieu_nguon_chi_doc(tmp_path):
    sb = sandbox(tmp_path, extra_mounts=[(tmp_path / "core", "/work/repo/core"), (tmp_path / "wiki", "/work/docs/wiki")])
    _, args = runner.build_command(sb, session_spec(tmp_path))
    assert any(a.endswith(":/work/repo/core:ro") for a in args)
    assert any(a.endswith(":/work/docs/wiki:ro") for a in args)


def _cfg(tmp_path, **kw):
    f = tmp_path / "qadept.json"
    base = {"department": "d", "mode": "analyze", "workspace": "ws", "spec": "in/s.json",
            "sources": {"repos": {"core": "core"}, "docs": {"wiki": "wiki"}},
            "sandbox": {"image": "i", "input_dir": "in", "kit_dir": "kit"}}
    base.update(kw)
    f.write_text(json.dumps(base))
    return f


def test_cau_hinh_analyze(tmp_path):
    cfg = cli.load_config(_cfg(tmp_path))  # không cần network, base_url
    assert cfg["sources"]["repos"]["core"] == str(tmp_path / "core")
    assert cli.source_mounts(cfg) == [(str(tmp_path / "core"), "/work/repo/core"),
                                      (str(tmp_path / "wiki"), "/work/docs/wiki")]
    with pytest.raises(cli.ConfigError):
        cli.load_config(_cfg(tmp_path, mode="full"))  # full cần network, base_url
    with pytest.raises(cli.ConfigError):
        cli.load_config(_cfg(tmp_path, mode="x"))
    with pytest.raises(cli.ConfigError):
        cli.load_config(_cfg(tmp_path, sources={"repos": {"a/b": "core"}}))


def test_prepare_docs(tmp_path):
    src = tmp_path / "export"
    (src / "space" / "img").mkdir(parents=True)
    (src / "space" / "page.html").write_text(
        "<html><head><title>T</title><style>.x{}</style></head><body><nav>Menu</nav><h2>Quy tắc</h2>"
        "<p>Voucher hết hạn&nbsp;không được dùng.</p><script>alert(1)</script>"
        "<table><tr><td>A</td><td>B</td></tr></table></body></html>")
    (src / "space" / "notes.md").write_text("# n\n")
    (src / "space" / "notes.html").write_text("<p>bản HTML của notes</p>")  # có bản .md gốc: bỏ HTML
    (src / "space" / "img" / "a.png").write_bytes(b"\x89PNG")
    (src / ".git").mkdir()
    (src / ".git" / "x.txt").write_text("x")
    n = sources.prepare_docs(src, tmp_path / "out")
    assert n == {"html": 1, "html_has_md": 1, "text": 1, "skipped": 1}
    t = (tmp_path / "out" / "space" / "page.md").read_text()
    assert "## Quy tắc" in t and "Voucher hết hạn không được dùng." in t
    assert "alert" not in t and "Menu" not in t and ".x{}" not in t and "| A" in t
    assert (tmp_path / "out" / "space" / "notes.md").read_text() == "# n\n" and not (tmp_path / "out" / ".git").exists()
    with pytest.raises(ValueError):
        sources.prepare_docs(src, src / "sub")


def test_preflight_xac_thuc_va_spec(tmp_path, monkeypatch):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "s.json").write_text(json.dumps(SPEC))
    (tmp_path / "kit" / "bin").mkdir(parents=True)
    (tmp_path / "kit" / "bin" / "kit").write_text("")
    (tmp_path / "core").mkdir()
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "p.html").write_text("<p>x</p>")
    vars_ = ["ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"]
    cfg = cli.load_config(_cfg(tmp_path, auth={"mode": "env", "vars": vars_}, budget={"hard_usd": 5}))
    for v in vars_:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(preflight.shutil, "which", lambda _: None)  # không phụ thuộc docker của máy chạy test
    lines = []
    ok_a, _ = preflight.check(cfg, out=lines.append)
    text = "\n".join(lines)
    assert not ok_a and "[fail] auth" in text and "[fail] docker" in text
    assert "6 operation, 1 area" in text and "ước 0.3 USD cho 1 area" in text
    assert "[warn] docs:wiki" in text and "prepare-docs" in text and "[warn] input" in text
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://relay")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "t")
    lines.clear()
    preflight.check(cfg, out=lines.append)
    assert "[ok  ] auth: có relay" in "\n".join(lines)


SPEC2 = {"openapi": "3.0.0", "security": [{"b": []}], "paths": {
    "/api/items": {"get": {"tags": ["Items"]}}, "/api/items/{id}": {"patch": {"tags": ["Items"]}},
    "/api/tags": {"get": {"tags": ["Tags"]}}, "/api/tags/{id}": {"patch": {"tags": ["Tags"]}}}}


def test_campaign_full_sau_analyze_chi_lam_area_da_chon(tmp_path):
    from test_dispatcher import conclude
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "analyze"})
    plan_skeleton(led, "d", SPEC2)  # analyze mọi area
    led.append("campaign.ended", "system", {"id": "c1", "status": "done"})
    led.append("campaign.created", "system", {"id": "c2", "goal": "full trên tags"})
    plan = plan_skeleton(led, "d", SPEC2, ["tags"])

    def tester(s):
        conclude(s)
        return Handle()

    be = FakeBackend([tester])
    d = Dispatcher(led, be, DispatchConfig(campaign="c2", workspace=tmp_path / "ws", areas=tuple(plan["areas"]),
                                           department="d"), clock=Clock())
    assert d.run(sleep=lambda s: None, max_steps=20)
    areas = {u["area"]: u["status"] for u in led.query("SELECT area, status FROM units")}
    assert led.one("SELECT status FROM campaigns WHERE id = 'c2'")["status"] == "done"
    assert areas["tags"] == "passed" and areas["items"] == "ready"  # area không chọn: không đụng tới
