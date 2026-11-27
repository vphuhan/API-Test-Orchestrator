"""CLI của qadept (docs/tech/05-cli-config.md, docs/features/F11-qadept-run.md).

    python3 -m qadept run --config qadept.json --new "mục tiêu"     # campaign mới
    python3 -m qadept run --config qadept.json                       # chạy tiếp campaign đang dở
    python3 -m qadept status --config qadept.json
    python3 -m qadept report --config qadept.json

Cấu hình W0 là JSON (tập con của qadept.yaml). Đường dẫn tương đối tính từ thư mục của file cấu hình.
"""
import argparse
import json
import os
import signal
import sys
from pathlib import Path

from .dispatch import DispatchConfig, Dispatcher
from .env.docker_tool import ToolContainer
from .ledger import Ledger
from .planning import plan_skeleton
from .planning import spec as specmod
from .report import write_report
from .sessions.runner import DockerSessionBackend, SandboxConfig
from .verify.verifier import Verifier

PROMPTS = Path(__file__).resolve().parent / "roles" / "prompts"
REQUIRED = ("department", "workspace", "spec", "sandbox")
SANDBOX_REQUIRED = ("image", "network", "base_url", "input_dir", "kit_dir")


class ConfigError(ValueError):
    pass


def load_config(path):
    path = Path(path).resolve()
    try:
        cfg = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise ConfigError(f"không đọc được {path}: {e}")
    miss = [k for k in REQUIRED if k not in cfg] + [f"sandbox.{k}" for k in SANDBOX_REQUIRED
                                                   if k not in cfg.get("sandbox", {})]
    if miss:
        raise ConfigError(f"{path.name} thiếu: {', '.join(miss)}")
    base = path.parent

    def p(v):
        return None if v is None else str((base / v).resolve()) if not os.path.isabs(v) else v

    cfg["workspace"], cfg["spec"] = p(cfg["workspace"]), p(cfg["spec"])
    for k in ("input_dir", "kit_dir", "repo_dir", "docs_dir"):
        if cfg["sandbox"].get(k):
            cfg["sandbox"][k] = p(cfg["sandbox"][k])
    return cfg


# ---- khóa workspace
def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, ValueError):
        return False
    except PermissionError:
        return True


def acquire_lock(workspace):
    f = Path(workspace) / "run.lock"
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists():
        try:
            pid = int(f.read_text().strip())
        except ValueError:
            pid = 0
        if pid and pid != os.getpid() and _alive(pid):
            raise RuntimeError(f"workspace đang được tiến trình {pid} chạy (xóa {f} nếu chắc chắn nó đã dừng)")
    f.write_text(str(os.getpid()))
    return f


def release_lock(lock):
    try:
        if lock.read_text().strip() == str(os.getpid()):
            lock.unlink()
    except OSError:
        pass


# ---- dựng các phần
def sandbox_from(cfg, mode=None):
    sbc = dict(cfg["sandbox"])
    auth = cfg.get("auth") or {"mode": "none"}
    names = [n for n in auth.get("vars", []) if os.environ.get(n)] if auth.get("mode") == "env" else []
    if auth.get("mode") == "env" and not names:
        raise ConfigError(f"auth.mode=env nhưng không có biến nào trong {auth.get('vars')} được đặt")
    return SandboxConfig(
        image=sbc["image"], network=sbc["network"], base_url=sbc["base_url"], api_url=sbc.get("api_url"),
        spec_name=sbc.get("spec_name", "openapi.json"), input_dir=Path(sbc["input_dir"]), kit_dir=Path(sbc["kit_dir"]),
        repo_dir=sbc.get("repo_dir") and Path(sbc["repo_dir"]), docs_dir=sbc.get("docs_dir") and Path(sbc["docs_dir"]),
        auth_args=[x for n in names for x in ("-e", n)], secrets=[os.environ[n] for n in names
                                                                 if not n.endswith("BASE_URL")],
        model=sbc.get("model", "claude-opus-5-5"), effort=sbc.get("effort", "high"), mode=mode or sbc.get("mode", "claude"),
        prompt=(PROMPTS / "tester.md").read_text(), extra_env=sbc.get("extra_env") or {})


def _campaign(led, goal):
    if goal:
        n = led.one("SELECT COUNT(*) AS n FROM campaigns")["n"]
        running = led.one("SELECT id FROM campaigns WHERE status IN ('running', 'paused')")
        if running:
            raise RuntimeError(f"campaign {running['id']} đang dở; chạy `run` không có --new để chạy tiếp")
        cid = f"c{n + 1:02d}"
        led.append("campaign.created", "cli", {"id": cid, "goal": goal})
        return cid
    row = led.one("SELECT id, status FROM campaigns WHERE status IN ('running', 'paused') ORDER BY started DESC")
    if row is None:
        raise RuntimeError("không có campaign đang dở; dùng --new \"<mục tiêu>\"")
    if row["status"] == "paused":
        led.append("campaign.resumed", "cli", {"id": row["id"]})
    return row["id"]


def cmd_run(cfg, goal):
    ws = Path(cfg["workspace"])
    lock = acquire_lock(ws)
    led = Ledger(ws / "ledger.db")
    tool = None
    d = None

    def stop(signum, _frame):
        raise KeyboardInterrupt(f"tín hiệu {signum}")

    signal.signal(signal.SIGTERM, stop)
    try:
        cid = _campaign(led, goal)
        plan = plan_skeleton(led, cfg["department"], specmod.load(cfg["spec"]), cfg.get("areas"),
                             tuple(cfg.get("aspects", ("K3", "K5"))))
        print(f"campaign {cid}: {plan['new_units']} unit mới, area {plan['areas']}", flush=True)
        sb = sandbox_from(cfg)
        env_cfg = cfg.get("environment") or {}
        tool = ToolContainer(sb, ws / "tool", f"qa-tool-{cfg['department']}", env_cfg.get("reset_cmd")).start()
        b = cfg.get("budget") or {}
        d = Dispatcher(led, DockerSessionBackend(sb),
                       DispatchConfig(campaign=cid, workspace=ws, task_units=b.get("task_units", 8),
                                      task_budget=b.get("task", {"usd": 2.0, "minutes": 20}),
                                      hard_usd=b.get("hard_usd", 100.0), model=sb.model,
                                      poll_seconds=b.get("poll_seconds", 5)),
                       verifier=Verifier(led, tool, cid))
        done = d.run()
        rep = write_report(led, cid, ws / "reports" / f"{cid}.md")
        st = led.one("SELECT status FROM campaigns WHERE id = ?", (cid,))["status"]
        if st == "paused":
            print(f"campaign {cid} tạm dừng: {d._pause}; chạy lại `qadept run` khi model sẵn sàng", flush=True)
            return 3
        print(f"campaign {cid}: {led.one('SELECT status FROM campaigns WHERE id = ?', (cid,))['status']}; "
              f"report {rep}", flush=True)
        return 0 if done else 1
    except KeyboardInterrupt as e:
        print(f"dừng: {e}; chạy lại `qadept run` để tiếp tục", flush=True)
        if d:
            for r in d.running.values():
                r["handle"].kill()
        return 130
    finally:
        if tool:
            tool.stop()
        led.close()
        release_lock(lock)


def cmd_status(cfg):
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    for c in led.query("SELECT id, status, goal FROM campaigns ORDER BY id"):
        print(f"{c['id']} [{c['status']}] {c['goal']}")
    for r in led.query("SELECT status, COUNT(*) AS n FROM units GROUP BY status ORDER BY status"):
        print(f"  unit {r['status']}: {r['n']}")
    s = led.one("SELECT COUNT(*) AS n, COALESCE(SUM(cost_usd), 0) AS usd FROM sessions")
    print(f"  session: {s['n']}, chi phí {s['usd']:.2f} USD")
    led.close()
    return 0


def cmd_report(cfg, campaign=None):
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    cid = campaign or led.one("SELECT id FROM campaigns ORDER BY started DESC")["id"]
    print(write_report(led, cid, Path(cfg["workspace"]) / "reports" / f"{cid}.md"))
    led.close()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="qadept")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="chạy campaign (mới với --new, không thì chạy tiếp)")
    r.add_argument("--config", required=True)
    r.add_argument("--new", metavar="MỤC_TIÊU")
    s = sub.add_parser("status")
    s.add_argument("--config", required=True)
    rp = sub.add_parser("report")
    rp.add_argument("--config", required=True)
    rp.add_argument("--campaign")
    a = ap.parse_args(argv)
    try:
        cfg = load_config(a.config)
        if a.cmd == "run":
            return cmd_run(cfg, a.new)
        if a.cmd == "status":
            return cmd_status(cfg)
        return cmd_report(cfg, a.campaign)
    except (ConfigError, RuntimeError) as e:
        print(f"lỗi: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
