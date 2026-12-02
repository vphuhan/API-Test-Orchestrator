"""CLI của qadept (docs/tech/05-cli-config.md, docs/features/F11-qadept-run.md).

    python3 -m qadept run --config qadept.json --new "mục tiêu"     # campaign mới
    python3 -m qadept run --config qadept.json                       # chạy tiếp campaign đang dở
    python3 -m qadept status --config qadept.json
    python3 -m qadept report --config qadept.json
    python3 -m qadept preflight --config qadept.json                 # kiểm môi trường, 0 token (F30)
    python3 -m qadept prepare-docs <thư mục xuất> <thư mục đích>     # HTML thành văn bản cho Analyst (F30)

`mode`: `full` (mặc định) hoặc `analyze` (chỉ Analyst, không gọi service; F30).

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
from .planning.relations import DEFAULT_MAX_PER_AREA
from .planning.boundaries import DEFAULT_MAX_PER_AREA as BOUNDARY_MAX
from .report import write_report
from .report.analysis import write_analysis_report
from .report.html import write_html_report
from .roles.analyst import allowed_aspects
from .sessions.runner import DockerSessionBackend, SandboxConfig
from .verify.checks import QuoteIndex
from .verify.verifier import Verifier

PROMPTS = Path(__file__).resolve().parent / "roles" / "prompts"
REQUIRED = ("department", "workspace", "spec", "sandbox")
SANDBOX_REQUIRED = ("image", "network", "base_url", "input_dir", "kit_dir")
ANALYZE_SANDBOX_REQUIRED = ("image", "input_dir", "kit_dir")
MODES = ("full", "analyze")


class ConfigError(ValueError):
    pass


def relation_limit(cfg):
    relation = cfg.get("relation_units", {})
    if not isinstance(relation, dict) or not isinstance(relation.get("enabled", False), bool):
        raise ConfigError("relation_units phải là mapping và enabled phải là true hoặc false")
    limit = relation.get("max_per_area", DEFAULT_MAX_PER_AREA)
    if type(limit) is not int or limit <= 0:
        raise ConfigError("relation_units.max_per_area phải là số nguyên dương")
    return limit if relation.get("enabled") else 0


def boundary_limit(cfg):
    b = cfg.get("boundary_units", {})
    if not isinstance(b, dict) or not isinstance(b.get("enabled", False), bool):
        raise ConfigError("boundary_units phải là mapping và enabled phải là true hoặc false")
    limit = b.get("max_per_area", BOUNDARY_MAX)
    if type(limit) is not int or limit <= 0:
        raise ConfigError("boundary_units.max_per_area phải là số nguyên dương")
    return limit if b.get("enabled") else 0


def load_config(path):
    path = Path(path).resolve()
    try:
        if path.suffix in (".yaml", ".yml"):  # F26: qadept.yaml cùng schema với qadept.json
            import yaml
            cfg = yaml.safe_load(path.read_text()) or {}
        else:
            cfg = json.loads(path.read_text())
    except Exception as e:  # noqa: BLE001  OSError, JSON hoặc YAML sai
        raise ConfigError(f"không đọc được {path}: {e}")
    if not isinstance(cfg, dict):
        raise ConfigError(f"{path.name} phải là một mapping")
    relation_limit(cfg)
    boundary_limit(cfg)
    mode = cfg.setdefault("mode", "full")
    if mode not in MODES:
        raise ConfigError(f"mode phải là một trong {MODES}, không phải {mode!r}")
    # analyze mode không gọi service; có `target` (F31) thì qadept tự đặt network và base_url theo proxy
    need = ANALYZE_SANDBOX_REQUIRED if mode == "analyze" or cfg.get("target") else SANDBOX_REQUIRED
    miss = [k for k in REQUIRED if k not in cfg] + [f"sandbox.{k}" for k in need if k not in cfg.get("sandbox", {})]
    if miss:
        raise ConfigError(f"{path.name} thiếu: {', '.join(miss)}")
    base = path.parent

    def p(v):
        return None if v is None else str((base / v).resolve()) if not os.path.isabs(v) else v

    cfg["workspace"], cfg["spec"] = p(cfg["workspace"]), p(cfg["spec"])
    for k in ("input_dir", "kit_dir", "repo_dir", "docs_dir"):
        if cfg["sandbox"].get(k):
            cfg["sandbox"][k] = p(cfg["sandbox"][k])
    srcs = cfg.get("sources") or {}
    for kind in ("repos", "docs"):
        group = srcs.get(kind) or {}
        if not isinstance(group, dict):
            raise ConfigError(f"sources.{kind} phải là {{tên: thư mục}}")
        for name in group:
            if not name or "/" in name or name.startswith("."):
                raise ConfigError(f"sources.{kind}: tên không hợp lệ {name!r}")
        srcs[kind] = {k: p(v) for k, v in group.items()}
    if srcs.get("repos") and cfg["sandbox"].get("repo_dir"):
        raise ConfigError("dùng sources.repos hoặc sandbox.repo_dir, không dùng cả hai")
    if srcs.get("docs") and cfg["sandbox"].get("docs_dir"):
        raise ConfigError("dùng sources.docs hoặc sandbox.docs_dir, không dùng cả hai")
    cfg["sources"] = srcs
    tr = cfg.get("traffic_review") or {}
    if tr.get("path"):
        tr["path"] = p(tr["path"])
    t = cfg.get("target")
    if t is not None:
        if not isinstance(t, dict) or not str(t.get("upstream", "")).startswith(("http://", "https://")):
            raise ConfigError("target.upstream phải là URL http(s)")
        if t.get("accounts_file"):
            t["accounts_file"] = p(os.path.expanduser(t["accounts_file"]))
        if (cfg.get("environment") or {}).get("reset_cmd"):
            raise ConfigError("target là môi trường không reset: bỏ environment.reset_cmd")
        ws = (t.get("guard") or {}).get("write_scope", "own")
        if ws not in ("own", "any"):
            raise ConfigError("target.guard.write_scope phải là own hoặc any")
    return cfg


INIT_TEMPLATE = """# qadept.yaml (F26): cấu hình một department. Cùng schema với qadept.json; xem docs/RUNBOOK.md.
department: {name}
mode: analyze                 # analyze (chỉ Analyst, không gọi service) hoặc full
workspace: ws
spec: input/openapi.json      # chép spec của service vào đây
aspects: [K3, K4, K5, K6]
analyst: true
review: true
sources:
  repos: {{{name}: ../repo}}  # repo của service, chỉ đọc
  docs: {{}}                  # docs chung, ví dụ {{wiki: ../wiki}}
sandbox:
  image: bench-agent:3
  input_dir: input
  kit_dir: {kit_dir}
  spec_name: openapi.json
  model: claude-haiku-5-5
  effort: high
role_models: {{analyst: claude-sonnet-5-5, reviewer: claude-sonnet-5-5}}
auth:
  mode: env
  vars: [ANTHROPIC_BASE_URL, ANTHROPIC_AUTH_TOKEN]
budget:
  task: {{usd: 1.0, minutes: 20}}
  hard_usd: 15
  soft_usd: 10                # F22: chạm thì báo người, chỉ làm tiếp unit rủi ro cao
  task_units: 8
  max_parallel: 2
  analyst: {{usd: 2.0, minutes: 15}}
autonomy: {{question: C, budget: C}}   # F23: A tự quyết, B có báo, C đề xuất, D chặn chờ người
# Full mode trên môi trường thật (F31): bỏ ghi chú và điền
# target:
#   upstream: https://<gateway của môi trường test>
#   accounts_file: ~/.qadept/{name}/accounts.json
#   env: [TEN_BIEN_MAT_KHAU]
#   guard: {{write_scope: own, rate_per_sec: 3, max_concurrency: 2}}
# health: {{url: http://127.0.0.1:<cổng proxy>/, interval_seconds: 15}}   # F20
"""


def cmd_init(directory, name):
    """F26: tạo qadept.yaml mẫu, thư mục input và workspace. Không ghi đè file đã có."""
    d = Path(directory).resolve()
    d.mkdir(parents=True, exist_ok=True)
    cfg = d / "qadept.yaml"
    if cfg.exists():
        print(f"đã có {cfg}, không ghi đè")
        return 1
    kit = Path(__file__).resolve().parent.parent / "agent_kit"
    cfg.write_text(INIT_TEMPLATE.format(name=name, kit_dir=os.path.relpath(kit, d)))
    for sub in ("input", "ws"):
        (d / sub).mkdir(exist_ok=True)
    print(f"đã tạo {cfg}, {d / 'input'}, {d / 'ws'}")
    print("tiếp: chép spec vào input/, sửa sources, rồi `qadept preflight --config qadept.yaml`")
    return 0


def source_mounts(cfg):
    """F30: mỗi nguồn trong `sources` mount chỉ đọc ở /work/repo/<tên> hoặc /work/docs/<tên>."""
    srcs = cfg.get("sources") or {}
    return ([(v, f"/work/repo/{k}") for k, v in (srcs.get("repos") or {}).items()]
            + [(v, f"/work/docs/{k}") for k, v in (srcs.get("docs") or {}).items()])


def analyst_roots(cfg, sb):
    srcs = cfg.get("sources") or {}
    roots = {"input": str(sb.input_dir)}
    roots["repo"] = dict(srcs["repos"]) if srcs.get("repos") else (str(sb.repo_dir) if sb.repo_dir else None)
    roots["docs"] = dict(srcs["docs"]) if srcs.get("docs") else (str(sb.docs_dir) if sb.docs_dir else None)
    return {k: v for k, v in roots.items() if v}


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
def _name_prefix(cfg):
    """Tiền tố tên container theo workspace: hai campaign khác workspace chạy cùng lúc không xóa nhầm container."""
    import hashlib
    return "qa-" + hashlib.sha1(str(Path(cfg.get("workspace") or ".").resolve()).encode()).hexdigest()[:6]


def sandbox_from(cfg, mode=None):
    sbc = dict(cfg["sandbox"])
    auth = cfg.get("auth") or {"mode": "none"}
    names = [n for n in auth.get("vars", []) if os.environ.get(n)] if auth.get("mode") == "env" else []
    if auth.get("mode") == "env" and not names:
        raise ConfigError(f"auth.mode=env nhưng không có biến nào trong {auth.get('vars')} được đặt")
    from .flags import flags_of, render, render_kit
    fl = flags_of(cfg)
    import tempfile
    kit_root = Path(cfg["workspace"]) if cfg.get("workspace") else Path(tempfile.mkdtemp(prefix="qadept-kit-"))
    kit_dir = render_kit(sbc["kit_dir"], kit_root / ".kit", fl)  # F43: kit theo cờ của lượt
    return SandboxConfig(
        image=sbc["image"], network=sbc.get("network", "bridge"), base_url=sbc.get("base_url", ""),
        api_url=sbc.get("api_url"),
        spec_name=sbc.get("spec_name", "openapi.json"), input_dir=Path(sbc["input_dir"]), kit_dir=kit_dir,
        repo_dir=sbc.get("repo_dir") and Path(sbc["repo_dir"]), docs_dir=sbc.get("docs_dir") and Path(sbc["docs_dir"]),
        auth_args=[x for n in names for x in ("-e", n)], secrets=[os.environ[n] for n in names
                                                                 if not n.endswith("BASE_URL")],
        model=sbc.get("model", "claude-opus-5-5"), effort=sbc.get("effort", "high"), mode=mode or sbc.get("mode", "claude"),
        prompt=render((PROMPTS / "tester.md").read_text(), fl),
        prompts={r: render((PROMPTS / f"{r}.md").read_text(), fl) for r in ("tester", "reviewer", "analyst", "analyst_followup", "analyst_clarify", "analyst_cross", "manager",
                                                                 "intake", "next_run")},
        extra_env=sbc.get("extra_env") or {}, name_prefix=_name_prefix(cfg), extra_mounts=source_mounts(cfg))


def _campaign(led, goal, brief=None):
    if goal:
        n = led.one("SELECT COUNT(*) AS n FROM campaigns")["n"]
        running = led.one("SELECT id FROM campaigns WHERE status IN ('running', 'paused')")
        if running:
            raise RuntimeError(f"campaign {running['id']} đang dở; chạy `run` không có --new để chạy tiếp")
        cid = f"c{n + 1:02d}"
        led.append("campaign.created", "cli", {"id": cid, "goal": goal, **({"brief": brief} if brief else {})})
        return cid
    row = led.one("SELECT id, status FROM campaigns WHERE status IN ('running', 'paused') ORDER BY started DESC")
    if row is None:
        raise RuntimeError("không có campaign đang dở; dùng --new \"<mục tiêu>\"")
    if row["status"] == "paused":
        led.append("campaign.resumed", "cli", {"id": row["id"]})
    return row["id"]


def _requeue(led, campaign, reopen, run_id):
    """F45: unit trong `reopen` (hoặc unit của finding trong `reopen`) về ready, kèm lý do."""
    for r in reopen:
        uids = [r["id"]] if led.one("SELECT 1 AS x FROM units WHERE id = ?", (r["id"],)) else json.loads(
            (led.one("SELECT units FROM findings WHERE id = ?", (r["id"],)) or {}).get("units") or "[]")
        for uid in uids:
            u = led.one("SELECT status FROM units WHERE id = ?", (uid,))
            if u and u["status"] not in ("ready", "in_progress"):
                led.append("unit.requeued", "cli", {"id": uid, "reason": r.get("reason") or "run brief",
                                                    "run": run_id, "source": r["id"]}, campaign=campaign)


def cmd_run(cfg, goal, brief=None):
    ws = Path(cfg["workspace"])
    lock = acquire_lock(ws)
    led = Ledger(ws / "ledger.db")
    tool = None
    proxy = None
    d = None

    def stop(signum, _frame):
        raise KeyboardInterrupt(f"tín hiệu {signum}")

    signal.signal(signal.SIGTERM, stop)
    try:
        from . import runs as runmod
        if brief:  # F22: campaign theo test brief đã duyệt; area lấy từ brief
            from .roles.intake import briefs
            b = briefs(led).get(brief)
            if b is None or b["status"] != "approved":
                raise RuntimeError(f"brief {brief} chưa có hoặc chưa duyệt (`qadept brief approve {brief}`)")
            is_run = b["brief"].get("kind") == "run"
            if is_run == bool(goal):
                raise RuntimeError("run brief (F45) dùng không có --new; test brief của campaign mới dùng cùng --new")
            cfg["areas"] = b["brief"]["scope"]["areas"]
        if brief and not goal:  # F45: run mới trong campaign gần nhất
            row = led.one("SELECT id FROM campaigns ORDER BY started DESC")
            if row is None:
                raise RuntimeError("chưa có campaign; dùng --new")
            cid = row["id"]
            rid = runmod.start_run(led, cid, b["request"], brief)
            _requeue(led, cid, b["brief"].get("reopen") or [], rid)
            print(f"campaign {cid}: run {rid} ({b['request']})", flush=True)
        else:
            cid = _campaign(led, goal, brief)
            if not goal and runmod.multi(led, cid):  # chạy tiếp run đang dở: phạm vi theo run brief
                from .roles.intake import briefs as _briefs
                rb = _briefs(led).get(runmod.current(led, cid).get("brief") or "")
                if rb:
                    cfg["areas"] = rb["brief"]["scope"]["areas"]
        cfg["_multi_run"] = runmod.multi(led, cid)
        plan = plan_skeleton(led, cfg["department"], specmod.load(cfg["spec"]), cfg.get("areas"),
                             tuple(cfg.get("aspects", ("K3", "K5"))), sizing=cfg.get("area_sizing", False),
                             relation_limit=relation_limit(cfg), boundary_limit=boundary_limit(cfg))
        print(f"campaign {cid}: {plan['new_units']} unit mới, area {plan['areas']}", flush=True)
        if cfg.get("target") and cfg["mode"] == "full":
            from .proxy.launch import TargetProxy, write_agent_accounts
            t = cfg["target"]
            if t.get("accounts_file"):
                write_agent_accounts(cfg["sandbox"]["input_dir"], t["accounts_file"])
            proxy = TargetProxy(cfg, _name_prefix(cfg), cfg["sandbox"]["image"], ws).start()
            cfg["sandbox"].update(network=proxy.net, base_url=proxy.base_url,
                                  api_url=proxy.base_url + (t.get("base_path") or ""))
            print(f"proxy {proxy.name}: {t['upstream']} (write_scope "
                  f"{(t.get('guard') or {}).get('write_scope', 'own')})", flush=True)
        sb = sandbox_from(cfg)
        analyze = cfg["mode"] == "analyze"
        env_cfg = cfg.get("environment") or {}
        verifier = None
        if not analyze:  # analyze mode không gọi service: không cần tool container và Verifier
            tool = ToolContainer(sb, ws / "tool", _name_prefix(cfg) + "-tool", env_cfg.get("reset_cmd")).start()
            verifier = Verifier(led, tool, cid, sources=QuoteIndex(sb.input_dir, sb.docs_dir, sb.repo_dir, cfg["spec"]),
                                repo_dir=sb.repo_dir)
        b = cfg.get("budget") or {}
        areas = tuple(plan["areas"]) if cfg.get("areas") else None
        background = None
        if not analyze and (cfg.get("scanner") or {}).get("enabled"):  # F17
            from .scan import BackgroundScan, run_scanner
            if cfg["scanner"].get("background", True):  # F50: quét song song với các session
                background = BackgroundScan(led, tool, cid, cfg["scanner"], areas, cfg["department"],
                                            api_url=sb.api_url or "", input_dir=sb.input_dir,
                                            log=lambda m: print(m, flush=True)).start()
            else:
                run_scanner(led, tool, cid, cfg["scanner"], areas, cfg["department"], api_url=sb.api_url or "",
                            input_dir=sb.input_dir, log=lambda m: print(m, flush=True))
        end_hook = None
        tr = cfg.get("traffic_review") or {}
        if not analyze and tr.get("enabled", True):  # F18, mặc định bật (0 token)
            from .scan import review_traffic
            from .scan.common import load_accounts
            tpath = tr.get("path") or str(ws / "proxy" / "log" / "traffic.jsonl")

            def end_hook(led_, cid_):
                n = review_traffic(led_, cid_, cfg["department"], tpath, areas, load_accounts(sb.input_dir),
                                   (cfg.get("target") or {}).get("base_path") or "", int(tr.get("max_units", 10)))
                print(f"rà traffic: {n or 0} triage unit mới", flush=True)
                return n
        breaker = None
        hc = cfg.get("health") or {}
        if hc.get("url"):  # F20: circuit breaker, URL phải gọi được từ máy chạy qadept
            from .env.health import CircuitBreaker, http_probe
            breaker = CircuitBreaker(http_probe(hc["url"], float(hc.get("timeout", 5))),
                                     interval=float(hc.get("interval_seconds", 15)),
                                     fail_threshold=int(hc.get("fail_threshold", 3)),
                                     base_retry=float(hc.get("retry_seconds", 30)),
                                     max_open=float(hc.get("max_open_minutes", 30)) * 60,
                                     on_event=lambda k, p: led.append(k, "envops", p, ref=cid, campaign=cid))
        d = Dispatcher(led, DockerSessionBackend(sb),
                       DispatchConfig(campaign=cid, workspace=ws, task_units=b.get("task_units", 8),
                                      task_budget=b.get("task", {"usd": 2.0, "minutes": 20}),
                                      hard_usd=b.get("hard_usd", 100.0), model=sb.model,
                                      poll_seconds=b.get("poll_seconds", 5), review=cfg.get("review", True) and not analyze,
                                      role_models=cfg.get("role_models") or {},
                                      reopen_returned=cfg.get("reopen_returned", False),
                                      analyst=cfg.get("analyst", False) or analyze, analyze_only=analyze,
                                      areas=tuple(plan["areas"]) if cfg.get("areas") else None,
                                      department=cfg["department"],
                                      analyst_budget=b.get("analyst", {"usd": 2.0, "minutes": 15}),
                                      analyst_roots=analyst_roots(cfg, sb),
                                      analyst_aspects=allowed_aspects(cfg.get("aspects")), end_hook=end_hook,
                                      analyst_followup=bool(cfg.get("analyst_followup")),
                                      cross_area=bool(cfg.get("cross_area")),
                                      manager=bool(cfg.get("manager")),
                                      clarify=bool(cfg.get("clarify")),
                                      health=breaker,
                                      background=background,
                                      soft_usd=b.get("soft_usd"),
                                      checkpoint_hook=_checkpoint_report,
                                      autonomy=_autonomy_levels(cfg),
                                      clarify_batch_min=int(cfg.get("clarify_batch_min", 6)),
                                      max_parallel=int(b.get("max_parallel", 1)),
                                      review_budget=b.get("review", {"usd": 1.0, "minutes": 10}),
                                      mounts=tuple((str(h), t) for h, t in ((sb.input_dir, "/work/input"),
                                                                            (sb.repo_dir, "/work/repo"),
                                                                            (sb.docs_dir, "/work/docs")) if h)),
                       verifier=verifier)
        done = d.run()
        if proxy and (cfg.get("target") or {}).get("cleanup"):  # F39: dọn object department tạo, khi proxy còn chạy
            from .proxy import cleanup as _cu
            rows = _cu.plan(ws / "proxy" / "log" / "traffic.jsonl",
                            [o.subject for o in specmod.operations(specmod.load(cfg["spec"]))])
            if rows:
                ok, _ = _cleanup_via(proxy, cfg, ws, rows)
                print(f"dọn dẹp: {ok}/{len(rows)} object đã xóa hoặc không còn", flush=True)
        if not analyze and cfg.get("clarify") and \
                led.one("SELECT status FROM campaigns WHERE id = ?", (cid,))["status"] != "paused":
            # F46: câu chưa kịp trả lời lên người; campaign tạm dừng thì giữ mở để chạy tiếp
            from .roles.clarify import close_open
            close_open(led, cid)
        if not analyze:  # F23: câu hỏi cho người từ unit chưa kết luận được vì thiếu kỳ vọng
            from .human import raise_decisions
            qs = raise_decisions(led, cid)
            if qs:
                print(f"human queue: {len(qs)} câu hỏi mới ({', '.join(qs)}); xem `qadept queue`", flush=True)
        rep = (write_analysis_report(led, cid, ws / "reports" / f"{cid}-analysis.md") if analyze
               else write_report(led, cid, ws / "reports" / f"{cid}.md"))
        if not analyze:
            write_html_report(led, cid, ws / "reports" / f"{cid}.html")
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
        if proxy:
            proxy.stop()
        led.close()
        release_lock(lock)


def cmd_summary(cfg, campaign=None):
    """F45: campaign summary (0 token): in bản cho người, ghi reports/<campaign>-summary.{md,json}."""
    from .report.summary import campaign_summary, format_summary
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    row = led.one("SELECT id FROM campaigns WHERE id = ?", (campaign,)) if campaign else led.one(
        "SELECT id FROM campaigns ORDER BY started DESC")
    if row is None:
        print("chưa có campaign")
        led.close()
        return 1
    s = campaign_summary(led, row["id"])
    led.close()
    d = Path(cfg["workspace"]) / "reports"
    d.mkdir(parents=True, exist_ok=True)
    text = format_summary(s)
    (d / f"{row['id']}-summary.md").write_text(text + "\n")
    (d / f"{row['id']}-summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1))
    print(text)
    return 0


def _autonomy_levels(cfg):
    from .human import autonomy
    return autonomy.levels(cfg)


def cmd_inbox(cfg, text=None, by="human"):
    """F23: thêm yêu cầu vào inbox, hoặc liệt kê."""
    from .human import inbox
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    if text:
        print(inbox.add(led, text, by))
    else:
        for i in inbox.items(led):
            print(f"{i['id']} [{i['status']}{' ' + i['run'] if i['run'] else ''}] {i['text']}")
    led.close()
    return 0


def _checkpoint_report(led, campaign, pct):
    """F22: progress report (F24) ở mỗi budget checkpoint."""
    from .report.progress import write_progress
    p = write_progress(led, campaign, Path(led.path).parent, label=f"checkpoint {pct:.0%}")
    print(f"budget checkpoint {pct:.0%}: {p}", flush=True)


def cmd_progress(cfg, campaign=None, label=None):
    """F24: progress report (độ phủ, finding mới từ lần báo trước, chi phí, sự cố, câu hỏi mới), 0 token."""
    from .report.progress import write_progress
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    row = led.one("SELECT id FROM campaigns WHERE id = ?", (campaign,)) if campaign else led.one(
        "SELECT id FROM campaigns ORDER BY started DESC")
    if row is None:
        print("chưa có campaign")
        led.close()
        return 1
    p = write_progress(led, row["id"], cfg["workspace"], label=label)
    led.close()
    print(p.read_text())
    print(p)
    return 0


def cmd_coverage(cfg, campaign=None, as_json=False):
    """F24: coverage ledger và cost ledger, 0 token, không ghi event."""
    from .report.coverage import coverage, default_traffic, format_coverage
    from .report.cost import cost, format_cost
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    row = led.one("SELECT id FROM campaigns WHERE id = ?", (campaign,)) if campaign else led.one(
        "SELECT id FROM campaigns ORDER BY started DESC")
    cid = row["id"] if row else None
    cv, cs = coverage(led, cid, default_traffic(cfg["workspace"])), cost(led, cid)
    led.close()
    if as_json:
        print(json.dumps({"coverage": cv, "cost": cs}, ensure_ascii=False, indent=1))
    else:
        print(format_coverage(cv) + "\n\n" + format_cost(cs))
    return 0


def _inc_inputs(cfg):
    sb = sandbox_from(cfg)
    return specmod.load(cfg["spec"]), analyst_roots(cfg, sb)


def cmd_snapshot(cfg, version=None):
    """F25: baseline snapshot (spec theo operation, file code, docs, câu trích, basis từng unit), 0 token."""
    from . import incremental as inc
    ws = Path(cfg["workspace"])
    led = Ledger(ws / "ledger.db")
    spec, roots = _inc_inputs(cfg)
    snap = inc.take(led, spec, roots, ws, version)
    c = led.one("SELECT id FROM campaigns ORDER BY started DESC")
    sid, p = inc.save(led, snap, ws, c and c["id"])
    led.close()
    print(f"{sid}: {len(snap['spec_ops'])} operation, {len(snap['repo'])} file code, {len(snap['docs'])} file docs, "
          f"{len(snap['units'])} unit có basis -> {p}")
    return 0


def cmd_diff(cfg, against=None, do_apply=False, version=None):
    """F25: so bản hiện tại với snapshot (mặc định gần nhất); `--apply` đánh dấu stale, dropped và chụp mới."""
    from . import incremental as inc
    ws = Path(cfg["workspace"])
    led = Ledger(ws / "ledger.db")
    sid, old = inc.load(ws, against)
    if old is None:
        print("chưa có snapshot; chạy `qadept snapshot` trước")
        led.close()
        return 1
    spec, roots = _inc_inputs(cfg)
    new = inc.take(led, spec, roots, ws, version)
    d = inc.diff(old, new)
    aff = inc.impact(old, d, new)
    print(f"So với {sid}:")
    print(inc.format_diff(d, aff))
    if do_apply:
        c = led.one("SELECT id FROM campaigns ORDER BY started DESC")
        n = inc.apply(led, aff, c and c["id"])
        if d["ops"]["added"]:
            from .planning import plan_skeleton
            r = plan_skeleton(led, cfg["department"], spec, area_ids=None, aspects=tuple(cfg.get("aspects") or ("K3", "K5")),
                              sizing=cfg.get("area_sizing", False), relation_limit=relation_limit(cfg), boundary_limit=boundary_limit(cfg))
            print(f"skeleton cho operation mới: {r['new_units']} unit")
        sid2, _ = inc.save(led, inc.take(led, spec, roots, ws, version), ws, c and c["id"])
        print(f"đã ghi: stale {n['stale']} (về ready cho run sau), dropped {n['dropped']}; snapshot mới {sid2}")
    led.close()
    return 0


def cmd_bundle(cfg, out=None, no_traffic=False):
    """F28: diagnostic bundle đã lọc bí mật, một file zip."""
    from .report.bundle import build
    p, m = build(cfg, out, include_traffic=not no_traffic)
    print(f"{p}: {len(m['files'])} file" + (f"; bỏ qua: {'; '.join(m['skipped'][:5])}" if m["skipped"] else ""))
    return 0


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
    rdir = Path(cfg["workspace"]) / "reports"
    if cfg.get("mode") == "analyze":
        print(write_analysis_report(led, cid, rdir / f"{cid}-analysis.md"))
    else:
        print(write_report(led, cid, rdir / f"{cid}.md"))
        print(write_html_report(led, cid, rdir / f"{cid}.html"))
    led.close()
    return 0


def _spec_areas(cfg):
    from .planning import areas as pa
    built = pa.build(specmod.operations(specmod.load(cfg["spec"])))
    return pa.size(built) if cfg.get("area_sizing") else built



def run_request(cfg, request):
    """F45: intake ra run brief cho campaign gần nhất; brief được duyệt thì chạy run mới."""
    rc = cmd_intake(cfg, request, run=True)
    if rc != 0:
        return rc
    from .roles.intake import briefs
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    last = max(briefs(led).values(), key=lambda b: b["id"])
    led.close()
    if last["status"] != "approved":
        return 0
    return cmd_run(cfg, None, last["id"])


def auto_next_request(cfg):
    """F56: cổng 0 token rồi một session viết yêu cầu vòng sau. Trả yêu cầu hoặc None."""
    from .roles import next_run as nr
    st = nr.settings(cfg)
    if not st.get("enabled"):
        return None
    ws = Path(cfg["workspace"])
    led = Ledger(ws / "ledger.db")
    row = led.one("SELECT id, status FROM campaigns ORDER BY started DESC")
    if row is None or row["status"] != "done":
        led.close()
        print(f"auto_runs: dừng (campaign {row and row['status']})", flush=True)
        return None
    stats = nr.last_run_stats(led, row["id"])
    go, why = nr.decide(stats, st, (cfg.get("budget") or {}).get("hard_usd", 100.0))
    print(f"auto_runs: {'chạy tiếp' if go else 'dừng'}: {why}", flush=True)
    if not go:
        led.close()
        return None
    from .report.summary import campaign_summary
    summary = campaign_summary(led, row["id"])
    led.close()
    cfg["_multi_run"] = True
    sb = sandbox_from(cfg)
    sb.network = "bridge"  # không gọi service
    model = (cfg.get("role_models") or {}).get("analyst") or sb.model
    req, cost, sdir, err = nr.write_request(DockerSessionBackend, sb, ws, summary, stats, model,
                                            (cfg.get("budget") or {}).get("next_run"))
    if not req:
        print(f"auto_runs: session không ra request.json hợp lệ ({err or sdir}); chi phí {cost:.2f} USD", flush=True)
        return None
    print(f"auto_runs: yêu cầu vòng sau ({cost:.2f} USD): {req}", flush=True)
    return req

def cmd_intake(cfg, request, diff=None, ticket=None, refine=None, run=False):
    """F22: một session intake ra test brief (chờ người duyệt). `run` (F45): run brief cho campaign gần nhất."""
    from .roles import intake
    ws = Path(cfg["workspace"])
    led = Ledger(ws / "ledger.db")
    history = known = None
    if run:
        from .report.summary import campaign_summary
        row = led.one("SELECT id FROM campaigns ORDER BY started DESC")
        if row is None:
            print("chưa có campaign; dùng `qadept run --new` trước")
            led.close()
            return 1
        history = campaign_summary(led, row["id"])
        known = {r["id"] for r in led.query("SELECT id FROM units")} | {r["id"] for r in led.query("SELECT id FROM findings")}
        cfg["_multi_run"] = True
    files = {}
    for name, path in (("diff.txt", diff), ("ticket.txt", ticket)):
        if path:
            files[name] = Path(path).read_text(errors="replace")
    areas = {aid: {"name": a.get("name", aid), "operations": a["operations"]} for aid, a in _spec_areas(cfg).items()}
    sb = sandbox_from(cfg)
    sb.network = "bridge"  # intake không gọi service
    model = (cfg.get("role_models") or {}).get("analyst") or sb.model
    budget = (cfg.get("budget") or {}).get("intake") or {"usd": 1.0, "minutes": 10}
    print(f"intake: {len(areas)} area, model {model}", flush=True)
    previous = None
    if refine:  # F22: dev trả lời câu hỏi của brief trước; `request` là câu trả lời
        b = intake.briefs(led).get(refine)
        if b is None:
            print(f"không có brief {refine}")
            led.close()
            return 1
        previous, answers, request = b["brief"], request, b["request"]
    raw, cost, sdir, err = intake.run_intake(DockerSessionBackend, sb, ws, request, areas, ws / "area-maps", files,
                                             model, budget, previous=previous,
                                             answers=answers if refine else None, history=history)
    if raw is None:
        print(f"intake không ra brief.json ({err or 'xem ' + str(sdir / 'out')}); chi phí {cost:.2f} USD")
        led.close()
        return 1
    try:
        brief, dropped = intake.validate_brief(raw, areas, known)
    except ValueError as e:
        print(f"brief không hợp lệ: {e}")
        led.close()
        return 1
    bid = intake.record_brief(led, request, brief, dropped, cost, sdir.name, parent=refine)
    led.close()
    print(f"{bid} (chi phí {cost:.2f} USD; bỏ {dropped or 'không'}):")
    print(_brief_text(bid, brief))
    if run and cfg.get("run_brief_auto_approve"):  # F45: người chạy tay tự duyệt run brief (cấu hình)
        led = Ledger(ws / "ledger.db")
        intake.approve(led, bid, by="auto")
        led.close()
        print(f"{bid}: tự duyệt (run_brief_auto_approve)")
        return 0
    print(f"Duyệt: qadept brief --config ... approve {bid}; rồi qadept run --config ... "
          + (f"--brief {bid}" if run else f"--new \"...\" --brief {bid}"))
    return 0


def _brief_text(bid, b):
    L = [f"[{bid}] {b['intent']}", f"  area: {', '.join(b['scope']['areas'])}"]
    if b["scope"]["operations"]:
        L.append(f"  operation: {', '.join(b['scope']['operations'])}")
    L += [f"  luật: {r['text']} ({r['source']})" for r in b["rules"]]
    L += [f"  không kiểm: {x}" for x in b["out_of_scope"]]
    L += [f"  hỏi dev: {x}" for x in b["questions"]]
    if b.get("accounts"):
        L.append(f"  tài khoản: {', '.join(b['accounts'])}")
    return "\n".join(L)


def cmd_brief(cfg, action=None, bid=None, by="human"):
    from .roles import intake
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    try:
        bs = intake.briefs(led)
        if action == "approve":
            intake.approve(led, bid, by)
            print(f"{bid}: đã duyệt")
        elif action == "show":
            b = bs.get(bid)
            if not b:
                print(f"không có brief {bid}")
                return 1
            print(f"{b['status']} · yêu cầu: {b['request']}")
            print(_brief_text(bid, b["brief"]))
        else:
            for k, b in bs.items():
                print(f"[{k}] {b['status']} · {b['brief']['intent'][:100]} · area {', '.join(b['brief']['scope']['areas'])}")
            if not bs:
                print("chưa có brief; tạo bằng `qadept intake`")
    except ValueError as e:
        print(f"lỗi: {e}")
        return 1
    finally:
        led.close()
    return 0


def cmd_retest(cfg, label=None):
    """F25 phần 1: chạy lại test của finding cũ trên bản hiện tại của service (0 token)."""
    from .verify.retest import retest
    ws = Path(cfg["workspace"])
    led = Ledger(ws / "ledger.db")
    proxy = None
    tool = None
    try:
        if cfg.get("target"):
            from .proxy.launch import TargetProxy
            proxy = TargetProxy(cfg, _name_prefix(cfg), cfg["sandbox"]["image"], ws).start()
            t = cfg["target"]
            cfg["sandbox"].update(network=proxy.net, base_url=proxy.base_url,
                                  api_url=proxy.base_url + (t.get("base_path") or ""))
        sb = sandbox_from(cfg)
        tool = ToolContainer(sb, ws / "tool", _name_prefix(cfg) + "-tool",
                             (cfg.get("environment") or {}).get("reset_cmd")).start()
        row = led.one("SELECT id FROM campaigns ORDER BY started DESC")
        out = retest(led, tool, row and row["id"], label=label)
        print(f"retest: đã sửa {out['fixed']}, còn lỗi {out['still_fails']}, không ổn định {out['unstable']}, "
              f"không có test {out['no_test']}")
        return 0
    finally:
        if tool:
            tool.stop()
        if proxy:
            proxy.stop()
        led.close()


def _cleanup_via(proxy, cfg, ws, rows):
    """Xóa `rows` qua proxy đang chạy; ghi cleanup.jsonl. Trả (số xóa được hoặc không còn, kết quả)."""
    import subprocess
    from .proxy import cleanup
    from .proxy.launch import PORT

    def send(method, path, account):
        r = subprocess.run(["docker", "exec", proxy.name, "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-m",
                            "30", "-X", method, "-H", f"X-QA-Account: {account}",
                            f"http://localhost:{PORT}{(cfg['target'].get('base_path') or '')}{path}"],
                           capture_output=True, text=True)
        return int(r.stdout) if r.stdout.strip().isdigit() else r.stderr.strip()[-120:]
    res = cleanup.apply(rows, send)
    with (ws / "proxy" / "log" / "cleanup.jsonl").open("a") as fh:
        for r in res:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = sum(1 for r in res if isinstance(r["status"], int) and (200 <= r["status"] < 300 or r["status"] == 404))
    return ok, res


def cmd_cleanup(cfg, do_apply=False):
    """F39: dọn object department đã tạo trên target (mặc định chỉ liệt kê)."""
    from .proxy import cleanup
    from .proxy.launch import TargetProxy
    ws = Path(cfg["workspace"])
    traffic = ws / "proxy" / "log" / "traffic.jsonl"
    ops = [o.subject for o in specmod.operations(specmod.load(cfg["spec"]))]
    rows = cleanup.plan(traffic, ops)
    print(f"{len(rows)} object do department tạo còn chưa xóa (theo {traffic}):")
    for r in rows:
        print(f"  {r['account'] or '-'}  DELETE {r['path']}")
    if not do_apply or not rows:
        if rows:
            print("Chạy lại với --apply để xóa (qua proxy, đúng tài khoản đã tạo).")
        return 0
    if not cfg.get("target"):
        print("không có target trong cấu hình")
        return 1
    p = TargetProxy(cfg, _name_prefix(cfg) + "-cleanup", cfg["sandbox"]["image"], ws).start()
    try:
        ok, res = _cleanup_via(p, cfg, ws, rows)
    finally:
        p.stop()
    print(f"đã xóa hoặc không còn: {ok}/{len(res)}; chi tiết {ws / 'proxy' / 'log' / 'cleanup.jsonl'}")
    for r in res:
        if not (isinstance(r["status"], int) and (200 <= r["status"] < 300 or r["status"] == 404)):
            print(f"  không xóa được: DELETE {r['path']} -> {r['status']}")
    return 0


def cmd_queue(cfg, refresh=False, show_all=False):
    """F23: decision trong human queue."""
    from .human import open_decisions, raise_decisions
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    if refresh:
        row = led.one("SELECT id FROM campaigns ORDER BY started DESC")
        new = raise_decisions(led, row and row["id"])
        print(f"{len(new)} decision mới")
    rows = open_decisions(led, show_all)
    for d in rows:
        print(f"[{d['id']}] {d['status']} · {d['aspect']} {d['resource']} · {len(d['units'])} unit")
        print("  " + d["question"].replace("\n", "\n  "))
        if d["resolution"]:
            print(f"  -> trả lời ({d['actor']}): {d['resolution']}")
    if not rows:
        print("không có decision" + ("" if show_all else " đang mở"))
    led.close()
    return 0


def cmd_decide(cfg, did, text, by):
    from .human import answer
    led = Ledger(Path(cfg["workspace"]) / "ledger.db")
    try:
        n = answer(led, did, text, cfg["sandbox"]["input_dir"], by=by)
    except ValueError as e:
        print(f"lỗi: {e}")
        return 1
    finally:
        led.close()
    print(f"{did}: đã ghi vào {cfg['sandbox']['input_dir']}/decisions.md; {n} unit về ready. "
          f"Chạy `qadept run --new \"...\"` để Tester kiểm lại theo câu trả lời.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="qadept")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="chạy campaign (mới với --new, không thì chạy tiếp)")
    r.add_argument("--config", required=True)
    r.add_argument("--new", metavar="MỤC_TIÊU")
    r.add_argument("--brief", help="chạy theo test brief đã duyệt (F22); không có --new: run brief (F45)")
    r.add_argument("--request", help="F45: yêu cầu cho run mới của campaign gần nhất (intake ra run brief)")
    r.add_argument("--from-inbox", action="store_true", help="F23: lấy yêu cầu cũ nhất trong inbox làm --request")
    it = sub.add_parser("intake", help="yêu cầu của dev thành test brief (F22, một session LLM)")
    it.add_argument("--config", required=True)
    it.add_argument("request")
    it.add_argument("--diff", help="file diff của thay đổi")
    it.add_argument("--ticket", help="file văn bản của ticket hoặc user story")
    it.add_argument("--refine", metavar="BRIEF", help="dev trả lời câu hỏi của brief này; đối số request là câu trả lời")
    it.add_argument("--run", action="store_true", help="F45: run brief cho run mới của campaign gần nhất")
    sm = sub.add_parser("summary", help="F45: tóm tắt campaign (0 token)")
    sm.add_argument("--config", required=True)
    sm.add_argument("--campaign")
    br = sub.add_parser("brief", help="xem hoặc duyệt test brief")
    br.add_argument("--config", required=True)
    br.add_argument("action", nargs="?", choices=["show", "approve"])
    br.add_argument("id", nargs="?")
    br.add_argument("--by", default="human")
    pg = sub.add_parser("progress", help="F24: progress report, 0 token")
    pg.add_argument("--config", required=True)
    pg.add_argument("--campaign")
    pg.add_argument("--label")
    cv = sub.add_parser("coverage", help="F24: coverage ledger và cost ledger, 0 token")
    cv.add_argument("--config", required=True)
    cv.add_argument("--campaign")
    cv.add_argument("--json", action="store_true")
    sn = sub.add_parser("snapshot", help="F25: baseline snapshot, 0 token")
    sn.add_argument("--config", required=True)
    sn.add_argument("--version", help="phiên bản service quan sát được")
    df = sub.add_parser("diff", help="F25: so với snapshot, đánh dấu stale khi --apply, 0 token")
    df.add_argument("--config", required=True)
    df.add_argument("--against", help="mã snapshot, mặc định gần nhất")
    df.add_argument("--apply", action="store_true")
    df.add_argument("--version")
    ib = sub.add_parser("inbox", help="F23: gửi yêu cầu cho department, hoặc xem inbox")
    ib.add_argument("--config", required=True)
    ib.add_argument("text", nargs="?")
    ib.add_argument("--by", default="human")
    ini = sub.add_parser("init", help="F26: tạo qadept.yaml mẫu và thư mục")
    ini.add_argument("--dir", default=".")
    ini.add_argument("--name", required=True, help="tên department")
    bd = sub.add_parser("bundle", help="F28: diagnostic bundle đã lọc bí mật để gửi về")
    bd.add_argument("--config", required=True)
    bd.add_argument("--out")
    bd.add_argument("--no-traffic", action="store_true")
    s = sub.add_parser("status")
    s.add_argument("--config", required=True)
    rp = sub.add_parser("report")
    rp.add_argument("--config", required=True)
    rp.add_argument("--campaign")
    pf = sub.add_parser("preflight", help="kiểm môi trường và cấu hình, 0 token")
    pf.add_argument("--config", required=True)
    q = sub.add_parser("queue", help="câu hỏi chờ người (human queue, F23)")
    q.add_argument("--config", required=True)
    q.add_argument("--refresh", action="store_true", help="gom unit chưa kết luận được thành câu hỏi mới")
    q.add_argument("--all", action="store_true", help="hiện cả câu đã trả lời")
    dc = sub.add_parser("decide", help="trả lời một câu hỏi trong human queue")
    dc.add_argument("--config", required=True)
    dc.add_argument("id")
    dc.add_argument("answer")
    dc.add_argument("--by", default="human", help="tên người trả lời")
    rt = sub.add_parser("retest", help="chạy lại test của finding cũ trên bản hiện tại (F25, 0 token)")
    rt.add_argument("--config", required=True)
    rt.add_argument("--label", help="nhãn bản đang chạy, ví dụ v1.2.3")
    cu = sub.add_parser("cleanup", help="dọn object department đã tạo trên target (F39); mặc định chỉ liệt kê")
    cu.add_argument("--config", required=True)
    cu.add_argument("--apply", action="store_true")
    sv = sub.add_parser("serve", help="UI web trên 127.0.0.1 (F38)")
    sv.add_argument("--config", required=True)
    sv.add_argument("--port", type=int, default=8780)
    pd = sub.add_parser("prepare-docs", help="chuyển tài liệu xuất (HTML) thành văn bản cho Analyst")
    pd.add_argument("src")
    pd.add_argument("dest")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "prepare-docs":
            from .sources import prepare_docs
            n = prepare_docs(a.src, a.dest)
            print(f"{a.dest}: html {n['html']}, văn bản {n['text']}, html đã có bản .md {n['html_has_md']}, "
                  f"bỏ qua {n['skipped']}")
            return 0
        if a.cmd == "init":
            return cmd_init(a.dir, a.name)
        cfg = load_config(a.config)
        if a.cmd == "preflight":
            from .preflight import check
            return 0 if check(cfg)[0] else 1
        if a.cmd == "run":
            if getattr(a, "from_inbox", False):  # F23: lấy yêu cầu cũ nhất trong inbox làm request
                from .human import inbox
                led = Ledger(Path(cfg["workspace"]) / "ledger.db")
                item = inbox.next_pending(led)
                if item:
                    inbox.take(led, item["id"])
                led.close()
                if not item:
                    print("inbox trống")
                    return 0
                print(f"inbox {item['id']}: {item['text']}")
                a.request = item["text"]
            if a.request:  # F45: intake ra run brief; tự duyệt theo cấu hình thì chạy luôn
                if a.new or a.brief:
                    raise RuntimeError("--request không dùng cùng --new hoặc --brief")
                rc = run_request(cfg, a.request)
            else:
                rc = cmd_run(cfg, a.new, a.brief)
            while rc == 0:  # F56: tự chạy vòng tiếp khi bật auto_runs
                req = auto_next_request(cfg)
                if not req:
                    break
                rc = run_request(cfg, req)
            return rc
        if a.cmd == "summary":
            return cmd_summary(cfg, a.campaign)
        if a.cmd == "intake":
            return cmd_intake(cfg, a.request, a.diff, a.ticket, a.refine, run=a.run)
        if a.cmd == "brief":
            return cmd_brief(cfg, a.action, a.id, a.by)
        if a.cmd == "progress":
            return cmd_progress(cfg, a.campaign, a.label)
        if a.cmd == "coverage":
            return cmd_coverage(cfg, a.campaign, a.json)
        if a.cmd == "snapshot":
            return cmd_snapshot(cfg, a.version)
        if a.cmd == "diff":
            return cmd_diff(cfg, a.against, a.apply, a.version)
        if a.cmd == "inbox":
            return cmd_inbox(cfg, a.text, a.by)
        if a.cmd == "bundle":
            return cmd_bundle(cfg, a.out, a.no_traffic)
        if a.cmd == "status":
            return cmd_status(cfg)
        if a.cmd == "retest":
            return cmd_retest(cfg, a.label)
        if a.cmd == "cleanup":
            return cmd_cleanup(cfg, a.apply)
        if a.cmd == "serve":
            from .ui.server import serve
            return serve(cfg["workspace"], cfg["sandbox"]["input_dir"], a.port, cfg_path=a.config)
        if a.cmd == "queue":
            return cmd_queue(cfg, a.refresh, a.all)
        if a.cmd == "decide":
            return cmd_decide(cfg, a.id, a.answer, a.by)
        return cmd_report(cfg, a.campaign)
    except (ConfigError, RuntimeError, ValueError) as e:
        print(f"lỗi: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
