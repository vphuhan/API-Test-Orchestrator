import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval" / "harness"))

import bench_lib  # noqa: E402
import blind_grade  # noqa: E402
import diff_replay  # noqa: E402
import env  # noqa: E402
import miss_attrib  # noqa: E402
import scorecard  # noqa: E402
import upstream_check  # noqa: E402

ORIGINAL = "mealie-multi-eval"
STACK_B = "mealie-multi-eval-b"


def test_stack_b_shares_assets_and_has_its_own_runtime(tmp_path, monkeypatch):
    original, b = env.load_case(ORIGINAL), env.load_case(STACK_B)
    for name in ("env", "agent_input", "accounts", "spec"):
        assert b[name] == original[name]
    for path in ("env", "agent_input", "source"):
        assert (b["dir"] / path).resolve() == (original["dir"] / path).resolve()
    for name in ("id", "project", "edge_net", "proxy_name", "proxy_port"):
        assert b[name] != original[name]
    monkeypatch.setenv("BENCH_COMPOSE", "/other/compose.yml")
    hook_env = env.case_env(b)
    assert hook_env["BENCH_PROJECT"] == "m2-mealie-multi-eval-b"
    assert hook_env["BENCH_COMPOSE"] == str(b["dir"] / b["env"]["compose"])
    monkeypatch.setattr(env, "RESULTS", tmp_path)
    with env.case_lock(original, "run"), env.case_lock(b, "run"):
        assert {p.name for p in (tmp_path / ".locks").iterdir()} == {f"{cid}.lock" for cid in (ORIGINAL, STACK_B)}


def test_upstream_and_scorecard_use_stack_b_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(env, "RESULTS", tmp_path)
    monkeypatch.setattr(bench_lib, "RESULTS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["upstream_check.py", "--case", STACK_B, "--run", "sample",
                                     "--label", "x", "--image", "stand-in"])
    run_dir = tmp_path / "sample" / STACK_B
    monkeypatch.setattr(upstream_check, "load_findings", lambda path: [] if path == run_dir else None)
    calls = []

    def phase(case, image, suffix, port, items, times, out_dir, upgrade):
        calls.append((case["id"], suffix, port))
        return {}

    monkeypatch.setattr(upstream_check, "run_phase", phase)
    upstream_check.main()
    assert calls == [(STACK_B, "upstream", 19132), (STACK_B, "control", 19131)]
    original = tmp_path / "upstream-x" / "sample.json"
    original.write_text("[]")
    b = original.parent / STACK_B / original.name
    assert b.read_text() == "[]"
    assert scorecard._labelled("sample", ORIGINAL, "upstream") == ("x", original)
    assert scorecard._labelled("sample", STACK_B, "upstream") == ("x", b)
    assert scorecard.has_planted(STACK_B) is True


def test_replay_and_miss_share_catalog_and_use_local_stack_b_run(tmp_path, monkeypatch):
    main, worktree = tmp_path / "main", tmp_path / "worktree"
    catalog = main / "eval" / "private" / ORIGINAL / "catalog"
    catalog.mkdir(parents=True)
    card = {"id": "sample-card", "operations": ["GET /sample"]}
    (catalog / "sample-cards.json").write_text(json.dumps([card]))
    results = worktree / "eval" / "results"
    ws = results / "sample" / STACK_B / "ws"
    ws.mkdir(parents=True)
    monkeypatch.setattr(miss_attrib, "ROOT", worktree)
    monkeypatch.setattr(miss_attrib, "data_root", lambda: main)
    monkeypatch.delenv("MISS_DATA_ROOT", raising=False)
    monkeypatch.setattr(env, "RESULTS", results)
    monkeypatch.setattr(sys, "argv", ["diff_replay.py", "--case", STACK_B, "--run", "sample",
                                     "--label", "x", "--image", "stand-in", "--from-logs"])

    def load_items(path, cards, all_tests):
        assert path == ws
        assert cards == [card]
        return []

    monkeypatch.setattr(diff_replay, "load_items", load_items)
    diff_replay.main()
    replay = results / "diff-replay-x" / STACK_B / "sample.json"
    assert json.loads(replay.read_text())["run"] == "sample"
    monkeypatch.setattr(miss_attrib.ml, "load_run", lambda path: {} if path == ws else None)
    rows, replayed = miss_attrib.run_one(main, STACK_B, "sample", [], "x", None)
    assert not rows and replayed


def test_blind_grade_reads_shared_oracle_and_writes_stack_b(tmp_path, monkeypatch):
    monkeypatch.setattr(env, "main_checkout", lambda root: tmp_path)
    results = tmp_path / "results"
    run_dir = results / "sample" / STACK_B
    run_dir.mkdir(parents=True)
    monkeypatch.setattr(blind_grade, "RESULTS", results)
    monkeypatch.setattr(sys, "argv", ["blind_grade.py", "--case", STACK_B, "--run", "sample", "--mechanical-only"])
    private = tmp_path / "eval" / "private"
    paths = []

    def oracle(path):
        paths.append(path)
        return SimpleNamespace(BUGS=[])

    monkeypatch.setattr(blind_grade, "load_module", oracle)
    blind_grade.main()
    assert paths == [private / ORIGINAL / blind_grade.ORACLE[ORIGINAL]]
    assert json.loads((run_dir / "triggered-summary.json").read_text())["case"] == STACK_B
    assert (private / STACK_B / "blind" / "sample" / "triggered.json").exists()
