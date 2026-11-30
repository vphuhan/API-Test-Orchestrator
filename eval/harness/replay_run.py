#!/usr/bin/env python3
"""Component run của bench v2 (docs/features/F41-bench-v2.md mục 2.3): chép ledger của một lượt tham chiếu, cắt về một
bước, để chạy lại riêng phần sau bước đó. Lượt gốc không bị sửa.

Bước 1, chuẩn bị (0 token, không đụng Docker):
    python3 eval/harness/replay_run.py --case mealie-multi-eval --from-run f35-l2 --stage tester --label f35-l2-rt1
Bước 2, chạy tiếp campaign đã cắt (tốn token nếu --mode claude; cùng tham số cấu hình với lượt gốc, không có --new):
    python3 eval/harness/qadept_run.py --case mealie-multi-eval --run-id f35-l2-rt1 --areas ... [cờ khác]
Lệnh bước 2 được in ra, lấy cờ từ `qadept.json` của lượt gốc.

Stage:
- `tester`: giữ campaign, area, area map, expectation, unit, task và session của Analyst; bỏ mọi việc của Tester,
  Scanner, Verifier, Reviewer. Unit về trạng thái sau Analyst (`ready`), không có test, finding.
- `run` (F45): chép nguyên ledger của lượt đã xong; chạy tiếp với `--request` để thêm một run vào campaign.
- `followup`: giữ mọi event trước task Reviewer đầu tiên (hoặc rà traffic, hoặc lúc campaign kết thúc), tức vòng một
  đã xong; chạy tiếp với `--analyst-followup` để đo riêng phần F40.
"""
import argparse
import json
import shutil
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qadept.ledger import Ledger  # noqa: E402

RESULTS = ROOT / "eval" / "results"
KEEP_ROLES_TESTER = {"analyst"}
TESTER_KEEP_KINDS = {"campaign.created", "campaign.resumed", "area.created", "area.mapped", "expectation.added", "unit.created"}
FOLLOWUP_CUT_ROLES = {"reviewer", "analyst_followup"}


def _rows(conn):
    conn.row_factory = sqlite3.Row
    return [dict(r, payload=json.loads(r["payload"])) for r in conn.execute("SELECT * FROM events ORDER BY seq")]


def keep_tester(rows):
    """Seq giữ lại cho stage `tester`."""
    task_role = {r["payload"]["id"]: r["payload"]["role"] for r in rows if r["kind"] == "task.created"}
    keep_tasks = {t for t, role in task_role.items() if role in KEEP_ROLES_TESTER}
    sess_task = {r["payload"]["id"]: r["payload"]["task"] for r in rows if r["kind"] == "session.started"}
    kept = []
    for r in rows:
        k, p = r["kind"], r["payload"]
        if k in TESTER_KEEP_KINDS:
            ok = True
        elif k == "unit.status":
            ok = r["actor"] in ("planning", "ingest") and p.get("status") in ("new", "ready", "waiting")
        elif k.startswith("task."):
            ok = p["id"] in keep_tasks
        elif k == "session.started":
            ok = p["task"] in keep_tasks
        elif k == "session.ended":
            ok = sess_task.get(p["id"]) in keep_tasks
        else:
            ok = False
        if ok:
            kept.append(r["seq"])
    return kept


def keep_followup(rows):
    """Seq giữ lại cho stage `followup`: mọi event trước task Reviewer hoặc follow-up đầu tiên, hoặc rà traffic.
    Không có các mốc đó thì cắt ở lần campaign kết thúc cuối. Bỏ mọi `campaign.ended` (lượt gốc có thể đã dừng rồi
    chạy tiếp), để campaign đã cắt còn chạy được."""
    cut = None
    for r in rows:
        k, p = r["kind"], r["payload"]
        if (k == "task.created" and p.get("role") in FOLLOWUP_CUT_ROLES) or k in ("traffic.reviewed", "area.followed_up"):
            cut = r["seq"]
            break
    if cut is None:
        ends = [r["seq"] for r in rows if r["kind"] == "campaign.ended"]
        cut = ends[-1] if ends else None
    return [r["seq"] for r in rows if (cut is None or r["seq"] < cut) and r["kind"] != "campaign.ended"]


def prepare(case, from_run, stage, label):
    src_run = RESULTS / from_run / case
    dst_run = RESULTS / label / case
    if dst_run.exists():
        raise SystemExit(f"{dst_run} đã có; chọn nhãn khác")
    cfg = json.loads((src_run / "qadept.json").read_text())
    src_ws = src_run / cfg.get("workspace", "ws")
    dst_ws = dst_run / cfg.get("workspace", "ws")
    dst_ws.mkdir(parents=True)
    # Chép bằng backup API để lấy cả phần còn trong WAL.
    s = sqlite3.connect(f"file:{src_ws / 'ledger.db'}?mode=ro", uri=True)
    d = sqlite3.connect(dst_ws / "ledger.db")
    s.backup(d)
    s.close()
    rows = _rows(d)
    kept = set(r["seq"] for r in rows) if stage == "run" else set(
        keep_tester(rows) if stage == "tester" else keep_followup(rows))  # F45 `run`: giữ nguyên cả ledger
    d.execute("CREATE TEMP TABLE keep(seq INTEGER PRIMARY KEY)")
    d.executemany("INSERT INTO keep VALUES (?)", [(x,) for x in kept])
    d.execute("DELETE FROM events WHERE seq NOT IN (SELECT seq FROM keep)")
    # Đường dẫn tuyệt đối trong payload (area map) trỏ về workspace mới.
    for r in rows:
        if r["seq"] in kept and r["kind"] == "area.mapped":
            p = r["payload"]
            p["map_path"] = p["map_path"].replace(str(src_ws.resolve()), str(dst_ws.resolve()))
            d.execute("UPDATE events SET payload = ? WHERE seq = ?", (json.dumps(p, ensure_ascii=False), r["seq"]))
    d.commit()
    d.close()
    if (src_ws / "area-maps").exists():
        shutil.copytree(src_ws / "area-maps", dst_ws / "area-maps")
    if stage in ("followup", "run"):
        for sub in ("sessions", "tool"):
            if (src_ws / sub).exists():
                shutil.copytree(src_ws / sub, dst_ws / sub, symlinks=True)
    led = Ledger(dst_ws / "ledger.db")
    led.rebuild()
    summary = {
        "from": from_run, "stage": stage, "events_kept": len(kept), "events_total": len(rows),
        "units": {r["status"]: r["n"] for r in led.query("SELECT status, COUNT(*) n FROM units GROUP BY status")},
        "tasks": {r["role"]: r["n"] for r in led.query("SELECT role, COUNT(*) n FROM tasks GROUP BY role")},
        "findings": led.one("SELECT COUNT(*) n FROM findings")["n"],
        "tests": led.one("SELECT COUNT(*) n FROM tests")["n"],
        "campaign": led.one("SELECT id, status FROM campaigns ORDER BY started DESC LIMIT 1"),
    }
    led.close()
    (dst_run / "replay.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    return summary, cfg


def resume_command(case, label, cfg, stage):
    """Lệnh qadept_run.py để chạy tiếp, lấy cờ từ cấu hình của lượt gốc."""
    sb = cfg.get("sandbox", {})
    budget = cfg.get("budget", {})
    rm = cfg.get("role_models", {})
    args = [f"--case {case}", f"--run-id {label}", f"--areas {','.join(cfg.get('areas') or [])}",
            f"--aspects {','.join(cfg.get('aspects') or [])}", f"--model {sb.get('model', '')}"]
    if rm.get("reviewer"):
        args.append(f"--review-model {rm['reviewer']}")
    if cfg.get("analyst"):
        args.append("--analyst")
        if rm.get("analyst"):
            args.append(f"--analyst-model {rm['analyst']}")
    if cfg.get("reopen_returned"):
        args.append("--rework")
    if cfg.get("area_sizing"):
        args.append("--sizing")
    if budget.get("max_parallel", 1) != 1:
        args.append(f"--parallel {budget['max_parallel']}")
    if not cfg.get("traffic_review", {}).get("enabled", True):
        args.append("--no-traffic-review")
    if stage == "followup":
        args.append("--analyst-followup")
    if stage == "run":
        args.append('--request "<yêu cầu của run mới>"')
    if cfg.get("standards"):
        args.append("--standards")
    return "python3 eval/harness/qadept_run.py " + " ".join(args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--from-run", required=True)
    ap.add_argument("--stage", required=True, choices=["tester", "followup", "run"])
    ap.add_argument("--label", required=True)
    a = ap.parse_args()
    summary, cfg = prepare(a.case, a.from_run, a.stage, a.label)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("Chạy tiếp (tốn token với --mode claude; thêm --mode fake cho L1):")
    print("  " + resume_command(a.case, a.label, cfg, a.stage))


if __name__ == "__main__":
    main()
