#!/usr/bin/env python3
"""Grader (02/12/2026): chạy miss_attrib cho vikunja-eval trong một base riêng ở eval/private, không ghi vào eval/results.

    python3 eval/private/vikunja-eval/tools/miss_sandbox.py [--run vikunja-1 --run vikunja-2-k2scan] [--with-planted]

Chép ledger, traffic và diff replay của lượt vào eval/private/vikunja-eval/miss-sandbox/ (cấu trúc như repo), chép catalog
card upstream (thêm card lỗi cài sẵn nếu --with-planted), rồi chạy miss_attrib với MISS_DATA_ROOT trỏ vào đó.
Lượt cũ chạy trên image gốc nên mặc định không đưa card lỗi cài sẵn vào.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CASE = "vikunja-eval"
SB = ROOT / "eval/private" / CASE / "miss-sandbox"
ap = argparse.ArgumentParser()
ap.add_argument("--run", action="append", default=[])
ap.add_argument("--replay-label", default="vk-0.24.6")
ap.add_argument("--with-planted", action="store_true")
a = ap.parse_args()
runs = a.run or ["vikunja-1", "vikunja-2-k2scan"]
for r in runs:
    src = ROOT / "eval/results" / r / CASE
    dst = SB / "eval/results" / r / CASE
    (dst / "ws").mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "ws" / "ledger.db", dst / "ws" / "ledger.db")
    shutil.copy2(src / "traffic.jsonl", dst / "traffic.jsonl")
    rp = ROOT / "eval/results" / f"diff-replay-{a.replay_label}" / f"{r}.json"
    if rp.exists():
        (SB / "eval/results" / f"diff-replay-{a.replay_label}").mkdir(parents=True, exist_ok=True)
        shutil.copy2(rp, SB / "eval/results" / f"diff-replay-{a.replay_label}" / f"{r}.json")
cat = SB / "eval/private" / CASE / "catalog"
if cat.exists():
    shutil.rmtree(cat)
cat.mkdir(parents=True)
shutil.copy2(ROOT / "eval/private" / CASE / "catalog" / "upstream-cards.json", cat)
if a.with_planted and (ROOT / "eval/private" / CASE / "catalog" / "planted-cards.json").exists():
    shutil.copy2(ROOT / "eval/private" / CASE / "catalog" / "planted-cards.json", cat)
cmd = [sys.executable, str(ROOT / "eval/harness/miss_attrib.py"), "attrib", "--case", CASE, "--replay-label", a.replay_label]
for r in runs:
    cmd += ["--run", r]
sys.exit(subprocess.run(cmd, env={**os.environ, "MISS_DATA_ROOT": str(SB)}).returncode)
