"""Preflight: kiểm môi trường trước khi chạy, 0 token (docs/features/F30-analyze-handover.md mục 2.6).

    python3 -m qadept preflight --config qadept.json

Mỗi mục `ok`, `warn` hoặc `fail`; cuối cùng là mức chạy được (A analyze, B full có sandbox). Mã thoát 0 khi mức A
chạy được.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import sources as srcmod
from .planning import areas as areamod
from .planning import spec as specmod

AUTH_SETS = (("relay", ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN")), ("api key", ("ANTHROPIC_API_KEY",)),
             ("subscription", ("CLAUDE_CODE_OAUTH_TOKEN",)))
USD_PER_AREA = 0.3  # Analyst Sonnet, đo ở F13 (0,20 đến 0,33 USD mỗi area)


def _mb(n):
    return f"{n / 1e6:.1f} MB"


def check(cfg, out=print):
    res = []

    def add(level, name, msg):
        res.append((level, name))
        out(f"[{level:4}] {name}: {msg}")

    sb = cfg.get("sandbox", {})
    # Docker và image
    if not shutil.which("docker"):
        add("fail", "docker", "không có lệnh docker")
    else:
        r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True)
        if r.returncode:
            add("fail", "docker", "docker daemon không chạy (mở Docker Desktop hoặc dịch vụ docker)")
        else:
            add("ok", "docker", f"server {r.stdout.strip()}")
            img = sb.get("image", "")
            r = subprocess.run(["docker", "image", "inspect", img], capture_output=True, text=True)
            add("ok" if r.returncode == 0 else "fail", "image",
                f"{img} có sẵn" if r.returncode == 0 else f"chưa có {img}; build theo docs/RUNBOOK.md mục 1")
    # xác thực model
    vars_ = (cfg.get("auth") or {}).get("vars") or []
    have = [n for n in vars_ if os.environ.get(n)]
    sets = [name for name, need in AUTH_SETS if all(n in have for n in need)]
    if (cfg.get("auth") or {}).get("mode") != "env":
        add("warn", "auth", "auth.mode không phải env: session chỉ chạy được ở mode fake")
    elif sets:
        add("ok", "auth", f"có {', '.join(sets)} (chưa gọi model; lỗi xác thực sẽ tạm dừng campaign)")
    else:
        add("fail", "auth", "không có bộ biến nào: relay (ANTHROPIC_BASE_URL, ANTHROPIC_AUTH_TOKEN), "
                            "ANTHROPIC_API_KEY, hoặc CLAUDE_CODE_OAUTH_TOKEN; và tên biến phải có trong auth.vars")
    # F26: workspace ghi được, biến môi trường của target có, cấu hình mức và health
    ws = Path(cfg.get("workspace") or ".")
    try:
        ws.mkdir(parents=True, exist_ok=True)
        probe = ws / ".preflight-write"
        probe.write_text("x")
        probe.unlink()
        add("ok", "workspace", f"ghi được {ws}")
    except OSError as e:
        add("fail", "workspace", f"không ghi được {ws}: {e}")
    try:
        from .human.autonomy import levels
        lv = levels(cfg)
        add("ok", "autonomy", ", ".join(f"{k} {v}" for k, v in sorted(lv.items())))
    except ValueError as e:
        add("fail", "autonomy", str(e))
    hurl = (cfg.get("health") or {}).get("url")
    if hurl:
        from .env.health import http_probe
        ok, lat, note = http_probe(hurl, 5)()
        add("ok" if ok else "warn", "health", f"{hurl}: {note}, {lat:.2f} giây")
    # kit
    kit = Path(sb.get("kit_dir") or "")
    add("ok" if (kit / "bin" / "kit").exists() else "fail", "kit", str(kit))
    # spec và area
    n_areas = 0
    try:
        ops = specmod.operations(specmod.load(cfg["spec"]))
        built = areamod.build(ops)
        if cfg.get("area_sizing"):
            built = areamod.size(built)
        chosen = cfg.get("areas") or list(built)
        unknown = sorted(set(chosen) - set(built))
        n_areas = len([a for a in chosen if a in built])
        add("ok" if ops else "fail", "spec", f"{len(ops)} operation, {len(built)} area"
            + (f"; chọn {n_areas}" if cfg.get("areas") else ""))
        if unknown:
            add("fail", "areas", f"không có trong spec: {', '.join(unknown[:10])}")
        names = ", ".join(sorted(built)[:40])
        out(f"       area: {names}{' ...' if len(built) > 40 else ''}")
    except (OSError, ValueError, KeyError) as e:
        add("fail", "spec", f"không đọc được {cfg.get('spec')}: {e}")
    # input
    inp = Path(sb.get("input_dir") or "")
    if not inp.is_dir():
        add("fail", "input", f"không có thư mục {inp}")
    else:
        add("ok" if (inp / "service.md").exists() else "warn", "input",
            "có service.md" if (inp / "service.md").exists() else
            "thiếu service.md (mô tả service, vai trò, tài khoản): Analyst đoán kém hơn")
    # nguồn đọc
    srcs = dict((cfg.get("sources") or {}).get("repos") or {})
    docs = dict((cfg.get("sources") or {}).get("docs") or {})
    if sb.get("repo_dir"):
        srcs["repo_dir"] = sb["repo_dir"]
    if sb.get("docs_dir"):
        docs["docs_dir"] = sb["docs_dir"]
    if not srcs and not docs:
        add("warn", "sources", "không có repo hay docs: Analyst chỉ có spec")
    for kind, group in (("repo", srcs), ("docs", docs)):
        for name, path in group.items():
            p = Path(path)
            if not p.is_dir():
                add("fail", f"{kind}:{name}", f"không có thư mục {p}")
                continue
            files, size, htmls = srcmod.stats(p)
            msg = f"{files} file, {_mb(size)}"
            if kind == "docs" and htmls:
                add("warn", f"{kind}:{name}", f"{msg}; còn {htmls} file HTML, nên chạy `qadept prepare-docs`")
            else:
                add("ok" if files else "warn", f"{kind}:{name}", msg)
    # ước chi phí
    if n_areas:
        hard = (cfg.get("budget") or {}).get("hard_usd", 100.0)
        est = n_areas * USD_PER_AREA
        add("ok" if est <= hard else "warn", "budget",
            f"ước {est:.1f} USD cho {n_areas} area ở analyze mode; hard_usd {hard}"
            + ("" if est <= hard else ": campaign sẽ dừng khi chạm trần"))
    level_a = not any(lv == "fail" for lv, _ in res)
    if cfg.get("target"):
        level_c = check_target(cfg, out) and level_a
        out(f"=== mức chạy được: {'A (analyze)' if level_a else 'chưa đủ cho A'}"
            + (", C (full mode qua proxy, không reset)" if level_c else ""))
        return level_a, level_c
    # mức B: full mode cần service đang chạy, tài khoản, cách reset
    out("--- mức B (full mode, có sandbox)")
    b = []
    url = sb.get("base_url")
    if not url:
        b.append("chưa có sandbox.base_url (service đang chạy trong mạng docker)")
    accounts = inp / "accounts.json"
    try:
        acc = json.loads(accounts.read_text()) if accounts.exists() else []
    except ValueError:
        acc = []
    if len(acc) < 2:
        b.append("cần ít nhất 2 tài khoản test khác vai trò trong input/accounts.json")
    if not (cfg.get("environment") or {}).get("reset_cmd"):
        b.append("chưa có environment.reset_cmd (đưa dữ liệu về ban đầu)")
    if url and sb.get("network") in (None, "bridge"):
        b.append("sandbox.network phải là mạng docker chứa service (hoặc proxy)")
    for x in b:
        out(f"[todo] {x}")
    if not b:
        out("[ok  ] đủ cấu hình cho mức B; kiểm gọi được service bằng `kit doctor` trong lượt fake")
    out(f"=== mức chạy được: {'A (analyze)' if level_a else 'chưa đủ cho A'}"
        + (", B (full)" if level_a and not b else ""))
    return level_a, (level_a and not b)



def check_target(cfg, out=print, proxy_cls=None):
    """Mức C (F31): file tài khoản, biến môi trường, rồi bật proxy thật để thử gọi upstream và đăng nhập từng tài
    khoản từ trong mạng docker. Không gọi model; có gọi target (một GET và các lệnh đăng nhập)."""
    from .proxy.launch import ProxyError, TargetProxy, agent_accounts
    t = cfg["target"]
    out(f"--- mức C (full mode qua proxy, target {t['upstream']})")
    ok = True
    names = []
    if not t.get("accounts_file"):
        out("[warn] accounts: không có target.accounts_file: mọi request đi không xác thực")
    else:
        try:
            acc = agent_accounts(t["accounts_file"])
            names = [a["name"] for a in acc]
            orgs = {a.get("org") for a in acc if a.get("org")}
            roles = {a.get("role") for a in acc if a.get("role")}
            out(f"[ok  ] accounts: {len(acc)} tài khoản, {len(roles)} vai trò, {len(orgs)} Organization")
            if len(roles) < 2:
                out("[warn] accounts: cần ít nhất 2 vai trò để kiểm quyền (K3)")
            if len(orgs) < 2:
                out("[warn] accounts: cần tài khoản ở 2 Organization để kiểm cô lập dữ liệu (K4)")
        except (OSError, ValueError, ProxyError) as e:
            out(f"[fail] accounts: {e}")
            ok = False
        mode = oct(os.stat(t["accounts_file"]).st_mode & 0o777) if os.path.exists(t["accounts_file"]) else None
        if mode and mode not in ("0o600", "0o400"):
            out(f"[warn] accounts: quyền file {mode}; nên `chmod 600`")
    miss = [n for n in t.get("env") or [] if not os.environ.get(n)]
    if miss:
        out(f"[fail] env: thiếu biến cho proxy: {', '.join(miss)}")
        ok = False
    g = t.get("guard") or {}
    out(f"[ok  ] guard: write_scope {g.get('write_scope', 'own')}, {g.get('rate_per_sec', 5)} request/giây, "
        f"allow_ids {len(g.get('allow_ids') or [])}, block {len(g.get('block') or [])}")
    if not ok or not shutil.which("docker"):
        return False
    import tempfile
    ws = tempfile.mkdtemp(prefix="qa-preflight-")
    p = (proxy_cls or TargetProxy)(cfg, "qa-preflight", cfg["sandbox"]["image"], ws)
    try:
        p.start()
    except (ProxyError, OSError) as e:
        out(f"[fail] proxy: {e}")
        return False
    out(f"[ok  ] proxy: gọi được {p.base_url} từ container khác trong mạng campaign")
    try:
        st = p.check_upstream(t.get("health_path") or "/")
        if st is None or st == 502:
            out(f"[fail] upstream: không gọi được {t['upstream']} từ trong container (VPN, allowlist IP, DNS?)")
            ok = False
        else:
            out(f"[ok  ] upstream: GET {t.get('health_path') or '/'} trả {st} từ trong container")
        for n in names:
            r = p.auth_check(n)
            if r.get("ok"):
                out(f"[ok  ] login {n}: lấy được {', '.join(r.get('headers') or [])}")
            else:
                out(f"[fail] login {n}: {r.get('reason')}")
                ok = False
    finally:
        p.stop()
        shutil.rmtree(ws, ignore_errors=True)
    return ok
