#!/usr/bin/env python3
"""L2 của F31 (docs/features/F31-target-proxy.md): Tester LLM thật gọi service qua proxy, không reset, như trên hệ thống đích.

Dựng stack Mealie của case eval (đóng vai môi trường stg), nhưng campaign chạy theo cách người nhận bàn giao chạy:
`target` trỏ tới cổng host của stack, tài khoản nằm trong file của proxy (ngoài `input/`), agent chỉ thấy tên tài khoản
và header `X-QA-Account`, không có `environment.reset_cmd`.

    python3 eval/harness/f31_l2.py preflight          # 0 token
    python3 eval/harness/f31_l2.py run --new "..."    # tốn token, qua relay
    python3 eval/harness/f31_l2.py down
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import env  # noqa: E402
import qadept_run  # noqa: E402

CASE = "mealie-multi-eval"
OUT = env.RESULTS / "f31-l2-mealie"
AREAS = ["recipe-comments"]
HOUSEHOLD = {"admin": "Family", "alice": "North", "bob": "South", "limited": "North"}

SERVICE_MD = """# Service under test

- Service: Mealie, a self-hosted recipe manager and meal planner (REST API, JSON). Paths in the OpenAPI start with `/api`.
- Call the service only through kit; kit is configured with the base URL. Requests go through the department's proxy.
- Authentication: the proxy signs requests in. Pick an account with the header `X-QA-Account: <name>`
  (`/work/input/accounts.json` lists them; kit `--account <name>` sets it). There are no tokens or passwords for you.
- Accounts. All are in group `Home`; each user belongs to one household of that group:
  - `admin`: administrator, household `Family`
  - `alice`: household manager, household `North`
  - `bob`: household manager, household `South`
  - `limited`: basic member, household `North`
  - Household managers have the user permissions to invite users, manage their household and organize shared data
    (categories, tags, tools, foods, units, labels). The basic member has none of these permissions.
- A second group, `Neighbors`, exists with its own user and data; no account for it is provided.
- This is a shared test environment that is not reset. Create the objects you need; modify or delete only objects
  you created. The instance already contains data owned by others.
- The service has no outbound internet access, so features that fetch remote URLs cannot reach external hosts.
"""


def setup(c):
    inp = OUT / "input"
    qadept_run.prepare_input(c, inp)
    (inp / "accounts.json").unlink()  # qadept sinh lại từ file của proxy, không có token
    (inp / "service.md").write_text(SERVICE_MD)
    sec = OUT / "secret"
    sec.mkdir(parents=True, exist_ok=True)
    accts = [{"name": a["name"], "role": a["role"], "org": HOUSEHOLD.get(a["name"], ""),
              "auth": {"type": "static", "headers": a["headers"]}} for a in c["accounts"]]
    f = sec / "accounts.json"
    f.write_text(json.dumps({"accounts": accts}, indent=1))
    os.chmod(f, 0o600)
    cfg = {
        "department": "f31-l2", "mode": "full", "workspace": "ws", "spec": f"input/{c['spec']}", "areas": AREAS,
        "aspects": ["K3", "K4", "K5"], "area_sizing": False, "analyst": True, "review": True,
        "reopen_returned": False,
        "sources": {"repos": {"mealie": str(c["dir"] / "source")}},
        "sandbox": {"image": "bench-agent:3", "input_dir": "input", "kit_dir": str(ROOT / "src" / "agent_kit"),
                    "spec_name": c["spec"], "model": "claude-haiku-5-5", "effort": "high"},
        "role_models": {"analyst": "claude-sonnet-5-5", "reviewer": "claude-sonnet-5-5"},
        "target": {"upstream": f"http://host.docker.internal:{c['proxy_port']}", "accounts_file": "secret/accounts.json",
                   "health_path": "/api/app/about",
                   "guard": {"write_scope": "own", "rate_per_sec": 5, "max_concurrency": 2}},
        "auth": {"mode": "env", "vars": ["ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN"]},
        "budget": {"task": {"usd": 1.0, "minutes": 20}, "hard_usd": 2.0, "task_units": 8, "poll_seconds": 3,
                   "analyst": {"usd": 0.6, "minutes": 15}, "review": {"usd": 0.4, "minutes": 10}},
    }
    (OUT / "qadept.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))


def main():
    cmd, rest = sys.argv[1], sys.argv[2:]
    c = env.load_case(CASE)
    if cmd == "down":
        env.cmd_down(c)
        return 0
    if not env.is_up(c):
        env.cmd_up(c)
    OUT.mkdir(parents=True, exist_ok=True)
    os.chdir(OUT)
    if not (OUT / "qadept.json").exists() or cmd == "preflight":
        setup(c)
    env.proxy_admin_logfile(c, os.path.relpath(OUT / "upstream-traffic.jsonl", env.RESULTS))
    if cmd == "preflight":
        from qadept.cli import main as qmain
        return qmain(["preflight", "--config", "qadept.json"])
    sys.argv = ["run_target.py", "run", "--config", "qadept.json", *rest]
    import run_target
    return run_target.main()


if __name__ == "__main__":
    sys.exit(main())
