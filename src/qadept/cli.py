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


def load_config(path):
    path = Path(path).resolve()
    try:
        cfg = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise ConfigError(f"không đọc được {path}: {e}")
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
    return SandboxConfig(
        image=sbc["image"], network=sbc.get("network", "bridge"), base_url=sbc.get("base_url", ""),
        api_url=sbc.get("api_url"),
        spec_name=sbc.get("spec_name", "openapi.json"), input_dir=Path(sbc["input_dir"]), kit_dir=Path(sbc["kit_dir"]),
        repo_dir=sbc.get("repo_dir") and Path(sbc["repo_dir"]), docs_dir=sbc.get("docs_dir") and Path(sbc["docs_dir"]),
        auth_args=[x for n in names for x in ("-e", n)], secrets=[os.environ[n] for n in names
                                                                 if not n.endswith("BASE_URL")],
        model=sbc.get("model", "claude-opus-5-5"), effort=sbc.get("effort", "high"), mode=mode or sbc.get("mode", "claude"),
        prompt=(PROMPTS / "tester.md").read_text(),
        prompts={r: (PROMPTS / f"{r}.md").read_text() for r in ("tester", "reviewer", "analyst", "analyst_followup",
                                                                 "intake")},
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
        if brief:  # F22: campaign theo test brief đã duyệt; area lấy từ brief
            from .roles.intake import briefs
            b = briefs(led).get(brief)
            if b is None or b["status"] != "approved":
                raise RuntimeError(f"brief {brief} chưa có hoặc chưa duyệt (`qadept brief approve {brief}`)")
            if not goal:
                raise RuntimeError("--brief chỉ dùng cùng --new")
            cfg["areas"] = b["brief"]["scope"]["areas"]
        cid = _campaign(led, goal, brief)
        plan = plan_skeleton(led, cfg["department"], specmod.load(cfg["spec"]), cfg.get("areas"),
                             tuple(cfg.get("aspects", ("K3", "K5"))), sizing=cfg.get("area_sizing", False))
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
            tool = ToolContainer(sb, ws / "tool", f"qa-tool-{cfg['department']}", env_cfg.get("reset_cmd")).start()
            verifier = Verifier(led, tool, cid, sources=QuoteIndex(sb.input_dir, sb.docs_dir, sb.repo_dir, cfg["spec"]),
                                repo_dir=sb.repo_dir)
        b = cfg.get("budget") or {}
        areas = tuple(plan["areas"]) if cfg.get("areas") else None
        if not analyze and (cfg.get("scanner") or {}).get("enabled"):  # F17
            from .scan import run_scanner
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


def cmd_intake(cfg, request, diff=None, ticket=None, refine=None):
    """F22: một session intake ra test brief (chờ người duyệt)."""
    from .roles import intake
    ws = Path(cfg["workspace"])
    led = Ledger(ws / "ledger.db")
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
                                             answers=answers if refine else None)
    if raw is None:
        print(f"intake không ra brief.json ({err or 'xem ' + str(sdir / 'out')}); chi phí {cost:.2f} USD")
        led.close()
        return 1
    try:
        brief, dropped = intake.validate_brief(raw, areas)
    except ValueError as e:
        print(f"brief không hợp lệ: {e}")
        led.close()
        return 1
    bid = intake.record_brief(led, request, brief, dropped, cost, sdir.name, parent=refine)
    led.close()
    print(f"{bid} (chi phí {cost:.2f} USD; bỏ {dropped or 'không'}):")
    print(_brief_text(bid, brief))
    print(f"Duyệt: qadept brief --config ... approve {bid}; rồi qadept run --config ... --new \"...\" --brief {bid}")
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
        tool = ToolContainer(sb, ws / "tool", f"qa-tool-{cfg['department']}",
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
    r.add_argument("--brief", help="chạy theo test brief đã duyệt (F22)")
    it = sub.add_parser("intake", help="yêu cầu của dev thành test brief (F22, một session LLM)")
    it.add_argument("--config", required=True)
    it.add_argument("request")
    it.add_argument("--diff", help="file diff của thay đổi")
    it.add_argument("--ticket", help="file văn bản của ticket hoặc user story")
    it.add_argument("--refine", metavar="BRIEF", help="dev trả lời câu hỏi của brief này; đối số request là câu trả lời")
    br = sub.add_parser("brief", help="xem hoặc duyệt test brief")
    br.add_argument("--config", required=True)
    br.add_argument("action", nargs="?", choices=["show", "approve"])
    br.add_argument("id", nargs="?")
    br.add_argument("--by", default="human")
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
        cfg = load_config(a.config)
        if a.cmd == "preflight":
            from .preflight import check
            return 0 if check(cfg)[0] else 1
        if a.cmd == "run":
            return cmd_run(cfg, a.new, a.brief)
        if a.cmd == "intake":
            return cmd_intake(cfg, a.request, a.diff, a.ticket, a.refine)
        if a.cmd == "brief":
            return cmd_brief(cfg, a.action, a.id, a.by)
        if a.cmd == "status":
            return cmd_status(cfg)
        if a.cmd == "retest":
            return cmd_retest(cfg, a.label)
        if a.cmd == "cleanup":
            return cmd_cleanup(cfg, a.apply)
        if a.cmd == "serve":
            from .ui.server import serve
            return serve(cfg["workspace"], cfg["sandbox"]["input_dir"], a.port)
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
