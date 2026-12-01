"""Grader: gọi nhanh một request lên stack grader. probe.py <port> <account> <METHOD> <path> [json-body]"""
import json
import sys
import urllib.request as u
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[5]
case = yaml.safe_load((ROOT / "eval/cases/vikunja-eval/case.yaml").read_text())
acc = {a["name"]: a["headers"] for a in case["accounts"]}
port, who, method, path = sys.argv[1:5]
body = sys.argv[5] if len(sys.argv) > 5 else None
h = {"Content-Type": "application/json", **(acc.get(who) or {})}
r = u.Request(f"http://127.0.0.1:{port}/api/v1{path}", method=method, data=body.encode() if body else None, headers=h)
try:
    with u.urlopen(r, timeout=30) as x:
        print(x.status, x.read().decode()[:3000])
except u.HTTPError as e:
    print(e.code, e.read().decode()[:1000])
