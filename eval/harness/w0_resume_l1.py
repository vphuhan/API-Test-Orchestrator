#!/usr/bin/env python3
"""L1 của F11 (docs/features/F11-qadept-run.md), 0 token: `qadept run` qua CLI với fake tester, `kill -9` khi task thứ
hai đang chạy, rồi chạy tiếp. Kiểm: campaign xong, unit đã có kết luận không bị làm lại.

    python3 eval/harness/w0_resume_l1.py --case mealie-multi-eval
"""
import argparse
import json
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import env  # noqa: E402

AREAS = "organizer-tags,organizer-categories"


def q(db, sql):
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        rows = [dict(r) for r in con.execute(sql).fetchall()]
        con.close()
        return rows
    except sqlite3.Error:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    a = ap.parse_args()
    c = env.load_case(a.case)
    run_id = "w0-l1-cli-" + time.strftime("%H%M%S")
    db = env.RESULTS / run_id / a.case / "ws" / "ledger.db"
    base = [sys.executable, str(HERE / "qadept_run.py"), "--case", a.case, "--run-id", run_id, "--areas", AREAS,
            "--mode", "fake", "--fake-delay", "2", "--keep-up"]
    out = {"run_id": run_id}
    p = subprocess.Popen(base + ["--new", "W0 L1: dừng rồi chạy tiếp"])
    t0 = time.time()
    while time.time() - t0 < 300:
        tasks = {t["id"]: t for t in q(db, "SELECT id, status, attempt FROM tasks")}
        if tasks.get("t0001", {}).get("status") == "done" and tasks.get("t0002", {}).get("status") == "in_progress":
            break
        if p.poll() is not None:
            break
        time.sleep(1)
    out["before_kill"] = {"tasks": q(db, "SELECT id, status, attempt FROM tasks"),
                          "units": q(db, "SELECT status, COUNT(*) n FROM units GROUP BY status")}
    p.send_signal(signal.SIGKILL)
    p.wait()
    out["container_after_kill"] = subprocess.run(["docker", "ps", "--filter", "name=qa-s0002", "--format", "{{.Names}}"],
                                                 capture_output=True, text=True).stdout.strip()
    rc = subprocess.run(base).returncode
    out["resume_rc"] = rc
    out["after"] = {"campaign": q(db, "SELECT id, status FROM campaigns"),
                    "tasks": q(db, "SELECT id, status, attempt FROM tasks ORDER BY id"),
                    "sessions": q(db, "SELECT id, task, exit_code FROM sessions ORDER BY id"),
                    "units": q(db, "SELECT status, COUNT(*) n FROM units GROUP BY status"),
                    "concluded_twice": q(db, "SELECT ref, COUNT(*) n FROM events WHERE kind = 'unit.concluded' "
                                             "GROUP BY ref HAVING n > 1")}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (env.RESULTS / run_id / a.case / "resume-check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    env.cmd_down(c)


if __name__ == "__main__":
    main()
