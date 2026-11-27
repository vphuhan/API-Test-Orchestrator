#!/usr/bin/env python3
"""Bộ chạy benchmark S2: dựng môi trường case, chạy một phiên bản module (variant), chấm, báo cáo.

Lệnh chính (chạy từ thư mục bench/):
  python3 harness/bench.py list
  python3 harness/bench.py up <case>            # dựng service + proxy, chờ sẵn sàng
  python3 harness/bench.py reset <case>
  python3 harness/bench.py down <case>
  python3 harness/bench.py run --variant <v> (--cases a,b | --split tune|eval|heldout|dev|all) [--run-id X]
  python3 harness/bench.py grade <run-id> [--judge]
  python3 harness/bench.py report <run-id> [<run-id> ...]

Nguyên tắc:
  - Agent chạy trong container `bench-agent`, chỉ mount input của case; không thấy oracle, README
    tái hiện hay bất kỳ file nào khác trên máy.
  - Agent chỉ tới được proxy; proxy ghi mọi request/response vào traffic.jsonl. Chấm theo traffic,
    không theo lời agent tự báo.
  - Mỗi lượt chạy bắt đầu từ trạng thái service đã reset.
"""
import argparse
import datetime as dt
import importlib.util
import json
import re
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.request
from pathlib import Path

import yaml

BENCH = Path(__file__).resolve().parent.parent
REPO = BENCH  # mode2-explore: gốc repo = gốc bench
CASES = BENCH / "cases"
RESULTS = BENCH / "results"
AGENT_IMAGE = os.environ.get("BENCH_AGENT_IMAGE", "bench-agent:2")
PROXY_IMAGE = os.environ.get("BENCH_PROXY_IMAGE", "bench-proxy:1")
DEFAULT_PROXY_PORT = 18000


# ---------------------------------------------------------------- tiện ích

def sh(cmd, check=True, capture=False, env=None, cwd=None, timeout=None):
    # stdin=DEVNULL: codex exec đọc stdin nếu stdin còn mở, khi chạy nền thì treo mãi (judge 18/11)
    r = subprocess.run(cmd, check=False, text=True, env=env, cwd=cwd, timeout=timeout, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None)
    if check and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {' '.join(map(str, cmd))}\n{r.stdout or ''}")
    return r


_print_lock = threading.Lock()
HEAVY_REPOS = {"netbox", "awx", "enviroCar-server", "mastodon"}


def log(msg):
    tag = threading.current_thread().name
    tag = "" if tag == "MainThread" else f" {tag}"
    with _print_lock:
        print(f"[bench {dt.datetime.now():%H:%M:%S}{tag}] {msg}", flush=True)


def load_case(cid):
    d = CASES / cid
    c = yaml.safe_load((d / "case.yaml").read_text())
    c["dir"] = d
    c["repo"] = c.get("project")
    c.setdefault("weight", "heavy" if c["repo"] in HEAVY_REPOS else "light")
    if "accounts" not in c:  # mặc định: một tài khoản từ AUTH_HEADER (trùng service.md)
        te = c.get("tool_env", {})
        hdr = dict(h.split(":", 1) for h in (te.get("AUTH_HEADER"), te.get("EXTRA_HEADER")) if h and ":" in h)
        hdr = {k.strip(): v.strip() for k, v in hdr.items() if k.strip().lower() != "x-bench-noop"}
        c["accounts"] = [{"name": "default", "headers": hdr}] if hdr else []
    c.setdefault("proxy_port", DEFAULT_PROXY_PORT)
    c["project"] = f"bench-{cid}"
    c["edge_net"] = f"bench-{cid}-edge"
    c["proxy_name"] = f"bench-{cid}-proxy"  # tên container; agent gọi qua alias TARGET_HOST (không lộ id case)
    return c


def all_cases():
    return sorted(p.name for p in CASES.iterdir() if (p / "case.yaml").exists())


def load_variant(name):
    p = BENCH / "variants" / f"{name}.yaml"
    v = yaml.safe_load(p.read_text())
    v["name"] = name
    return v


def compose(c, *args, **kw):
    return sh(["docker", "compose", "-p", c["project"], "-f", str(c["dir"] / c["env"]["compose"]), *args], **kw)


# Tên host agent thấy (alias của proxy trên mạng edge riêng từng case). Trước 20/11 agent gọi thẳng tên container
# `bench-<case>-proxy`, tức thấy id case và số issue (review overfit, checklist A1).
TARGET_HOST = "bench-target"


def ensure_target_alias(c):
    """Proxy dựng trước 20/11 chưa có alias: nối lại vào mạng edge kèm alias."""
    r = sh(["docker", "inspect", "-f", "{{json .NetworkSettings.Networks}}", c["proxy_name"]], check=False, capture=True)
    try:
        nets = json.loads(r.stdout or "{}")
    except ValueError:
        return
    if TARGET_HOST not in ((nets.get(c["edge_net"]) or {}).get("Aliases") or []):
        sh(["docker", "network", "disconnect", c["edge_net"], c["proxy_name"]], check=False, capture=True)
        sh(["docker", "network", "connect", "--alias", TARGET_HOST, c["edge_net"], c["proxy_name"]], check=False, capture=True)


def neutralize_input(root, c):
    """Thay tên container proxy (mang id case) bằng TARGET_HOST trong input đã chép cho agent."""
    for f in Path(root).rglob("*"):
        if f.is_file() and f.suffix.lower() in (".md", ".json", ".yaml", ".yml", ".txt"):
            t = f.read_text(errors="ignore")
            if c["proxy_name"] in t:
                f.write_text(t.replace(c["proxy_name"], TARGET_HOST))


def case_env(c):
    e = dict(os.environ)
    e.update(BENCH_PROJECT=c["project"], BENCH_CASE_DIR=str(c["dir"]),
             BENCH_PROXY=f"http://127.0.0.1:{c['proxy_port']}")
    return e


def run_hook(c, key):
    script = c["env"].get(key)
    if script:
        log(f"{c['id']}: {key} ({script})")
        sh(["bash", str(c["dir"] / script)], env=case_env(c), cwd=c["dir"])


def proxy_admin_logfile(c, rel):
    req = urllib.request.Request(f"http://127.0.0.1:{c['proxy_port']}/__bench__/logfile",
                                 data=rel.encode(), method="POST")
    urllib.request.urlopen(req, timeout=10).read()


def wait_healthy(c):
    h = c["env"]["health"]
    url = f"http://127.0.0.1:{c['proxy_port']}{h['path']}"
    deadline = time.time() + h.get("timeout_s", 240)
    last = None
    while time.time() < deadline:
        try:
            req = urllib.request.Request(url, headers={**h.get("headers", {}), "X-Bench-Internal": "1"})
            with urllib.request.urlopen(req, timeout=10) as r:
                if r.status == h.get("expect", 200):
                    return True
                last = r.status
        except Exception as e:  # noqa: BLE001
            last = getattr(e, "code", None) or type(e).__name__
        time.sleep(3)
    raise SystemExit(f"{c['id']}: service not healthy ({last})")


# ---------------------------------------------------------------- môi trường

def cmd_up(c):
    run_hook(c, "build")
    log(f"{c['id']}: compose up")
    r = compose(c, "up", "-d", check=False)
    if r.returncode != 0:
        # Lượt trước bị cắt (máy ngủ, dừng tay) có thể để lại container/volume dở: gỡ sạch rồi thử lại một lần.
        log(f"{c['id']}: compose up lỗi, gỡ container và volume cũ rồi thử lại")
        compose(c, "down", "-v", "--remove-orphans", check=False)
        compose(c, "up", "-d")
    sh(["docker", "network", "create", c["edge_net"]], check=False, capture=True)
    sh(["docker", "rm", "-f", c["proxy_name"]], check=False, capture=True)
    RESULTS.mkdir(exist_ok=True)
    sh(["docker", "run", "-d", "--name", c["proxy_name"], "--network", f"{c['project']}_svc",
        "-p", f"127.0.0.1:{c['proxy_port']}:8000", "-e", f"UPSTREAM={c['env']['upstream']}",
        *[x for k, val in c["env"].get("proxy_env", {}).items() for x in ("-e", f"{k}={val}")],
        "-v", f"{RESULTS}:/logs", PROXY_IMAGE], capture=True)
    sh(["docker", "network", "connect", "--alias", TARGET_HOST, c["edge_net"], c["proxy_name"]])
    run_hook(c, "init")
    cmd_reset(c)


def cmd_reset(c):
    run_hook(c, "reset")
    wait_healthy(c)
    setup_accounts(c)
    log(f"{c['id']}: healthy")


def supports_warm_reset(c):
    """Reset của case có chế độ nóng (`BENCH_RESET=warm`) nếu script reset nhắc tới biến đó."""
    script = c["env"].get("reset")
    p = c["dir"] / script if script else None
    return bool(p and p.exists() and "BENCH_RESET" in p.read_text(errors="ignore"))


def health_ok_fast(c, timeout_s=15.0, interval_s=0.2):
    """Hỏi health mỗi `interval_s` giây tới `timeout_s`; trả True/False, không thoát chương trình."""
    h = c["env"]["health"]
    url = f"http://127.0.0.1:{c['proxy_port']}{h['path']}"
    deadline = time.time() + timeout_s
    while True:
        try:
            req = urllib.request.Request(url, headers={**h.get("headers", {}), "X-Bench-Internal": "1"})
            with urllib.request.urlopen(req, timeout=5) as r:
                if r.status == h.get("expect", 200):
                    return True
        except Exception:  # noqa: BLE001
            pass
        if time.time() >= deadline:
            return False
        time.sleep(interval_s)


def cmd_reset_warm(c, timeout_s=15.0):
    """Reset nóng (design-notes/14): xóa file tải lên, tạo lại DB từ template, không khởi động lại app.
    Trả True nếu xong và health đạt; False nếu case không có chế độ nóng, script lỗi (kể cả lỗi xóa file) hoặc health
    hỏng: người gọi phải reset đầy đủ (`cmd_reset`)."""
    if not supports_warm_reset(c):
        return False
    r = subprocess.run(["bash", str(c["dir"] / c["env"]["reset"])], env={**case_env(c), "BENCH_RESET": "warm"},
                       cwd=c["dir"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return False
    if not health_ok_fast(c, timeout_s):
        return False
    setup_accounts(c)
    return True


def setup_accounts(c):
    """Tạo tài khoản bổ sung (peers cùng vai trò, vai trò thấp) sau mỗi lần reset, qua script chung của project
    `harness/accounts_setup/<tên>.py` (case.yaml: `accounts_setup: <tên>`). Script nhận BENCH_BASE (URL proxy),
    BENCH_INTERNAL_HEADER và BENCH_PROJECT, BENCH_CASE_DIR; request đánh dấu nội bộ nên không vào traffic chấm."""
    name = c.get("accounts_setup")
    if not name:
        return
    env = {**case_env(c), "BENCH_BASE": f"http://127.0.0.1:{c['proxy_port']}{c.get('base_path', '')}",
           "BENCH_INTERNAL_HEADER": "X-Bench-Internal: 1"}
    log(f"{c['id']}: accounts_setup ({name})")
    sh([sys.executable, str(BENCH / "harness" / "accounts_setup" / f"{name}.py")], env=env, cwd=c["dir"])


def cmd_down(c):
    sh(["docker", "rm", "-f", c["proxy_name"]], check=False, capture=True)
    compose(c, "down", "-v", check=False)
    sh(["docker", "network", "rm", c["edge_net"]], check=False, capture=True)


def is_up(c):
    r = sh(["docker", "inspect", "-f", "{{.State.Running}}", c["proxy_name"]], check=False, capture=True)
    return r.returncode == 0 and r.stdout.strip() == "true"


# ---------------------------------------------------------------- chạy variant

def render(text, mapping):
    for k, v in mapping.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def build_command(v, c, mapping, codex_home):
    """Trả về (danh sách lệnh docker run thêm, lệnh chạy trong container)."""
    minutes = v.get("wall_minutes", 30)
    extra = []
    if v["kind"] == "codex":
        extra += ["-v", f"{codex_home}:/root/.codex"]
        inner = (f"codex exec -m {v['model']} --dangerously-bypass-approvals-and-sandbox "
                 f"--skip-git-repo-check -C /work --json -o /work/out/last-message.md "
                 f"\"$(cat /bench/prompt.md)\" < /dev/null > /work/out/agent-events.jsonl 2> /work/out/agent-stderr.log")
    elif v["kind"] == "tool":
        inner = render(v["command"], mapping) + " > /work/out/tool.log 2>&1"
        if v.get("secret_env_file"):
            # File bí mật (vd API key của LLM do anh tự ghi): mount chỉ đọc, không chép vào kết quả.
            sec = (BENCH / v["secret_env_file"]).resolve()
            if not sec.exists():
                raise SystemExit(f"thiếu file bí mật {sec}: tạo file và ghi API key vào đó trước khi chạy")
            extra += ["-v", f"{sec}:/secrets/.env:ro"]
    elif v["kind"] == "pipeline":
        if codex_home:
            extra += ["-v", f"{codex_home}:/root/.codex"]
        inner = pipeline_script(v, minutes)
    else:
        raise SystemExit(f"unknown variant kind {v['kind']}")
    kit = ""
    if v.get("kit"):
        # Codex chạy lệnh bằng `bash -lc`; login shell đặt lại PATH nên phải ghi vào profile.d.
        kit = ("echo 'export PATH=/kit/bin:/opt/tools/bin:$PATH' > /etc/profile.d/01-kit.sh\n"
               "export PATH=/kit/bin:/opt/tools/bin:$PATH\n")
    script = ("#!/bin/bash\nmkdir -p /work/out\ncd /work\n" + kit +
              f"cat > /tmp/inner.sh <<'BENCH_EOF'\n{inner}\nBENCH_EOF\n"
              f"timeout {int(minutes * 60)} bash /tmp/inner.sh\necho $? > /work/out/exit-code.txt\n")
    return extra, script


def pipeline_script(v, minutes):
    """Chạy các stage tuần tự trong một container. Stage `kit` chạy lệnh shell (có thể chạy nền); stage `codex`
    là một phiên `codex exec` riêng với prompt /bench/stage-<tên>.md và ngân sách riêng. Thời gian stage trước
    không dùng hết được cộng cho stage sau; luôn chừa RESERVE giây cho stage cuối (report)."""
    total = int(minutes * 60)
    lines = ["T0=$(date +%s); END=$((T0 + " + str(total) + ")); CARRY=0; RESERVE=60; BG=''",
             "log(){ echo \"$(date -u +%H:%M:%S) [pipeline] $*\" >> /work/out/pipeline.log; }"]
    fake = os.environ.get("BENCH_FAKE_CODEX")
    if fake:
        # Chạy khô (20/11): thay `codex` bằng script ngủ FAKE giây, không tốn token; dùng để kiểm hạn giờ từng stage,
        # stage kit và đường ống plan trước lượt đo thật. Stage mô hình hóa giả ghi một giả thuyết INFERRED để kiểm mục MD-.
        fake_sh = ("#!/bin/sh\nsleep " + str(int(fake)) + "\n"
                   "case \"$*\" in *'bước mô hình hóa hệ thống'*) kit hypothesis add --stage modeler --aspect side-effects "
                   "--technique state-transition --rule 'GET-after-DELETE trên object vừa tạo' --expected 'trả 404' "
                   "--source 'INFERRED: chạy khô, object đã xóa thì đọc lại phải không còn, vì collection quản lý vòng đời "
                   "object theo id' >> /work/out/fake-codex.log 2>&1;; esac\necho \"fake codex $(date -u +%T)\" >> "
                   "/work/out/fake-codex.log\n")
        lines += ["mkdir -p /tmp/fakebin; printf '%s' " + shlex.quote(fake_sh) + " > /tmp/fakebin/codex; "
                  "chmod +x /tmp/fakebin/codex; export PATH=/tmp/fakebin:$PATH; log 'CHẠY KHÔ: codex giả'"]
    if v.get("agent") == "claude" and not fake:
        # 25/11: stage codex chạy bằng Claude Code qua cầu nối trên host (harness/claude_bridge.py), vì hạn mức Codex tuần
        # sắp hết. Container dùng shim `codex` gọi về cầu nối; cx.sh, chấm token và process_metrics dùng lại không đổi.
        import claude_bridge
        port = claude_bridge.ensure(v.get("claude_model", "claude-haiku-5-5"), float(v.get("claude_max_usd", 3.0)),
                                    v.get("claude_effort"))
        lines += ["mkdir -p /tmp/fakebin; printf '%s' " + shlex.quote(claude_bridge.shim_source(port)) + " > /tmp/fakebin/codex; "
                  "chmod +x /tmp/fakebin/codex; export PATH=/tmp/fakebin:$PATH; log 'agent: Claude qua cầu nối, cổng " + str(port) + "'"]
    if v.get("agent") == "claude-container" and not fake:
        # 25/11: Claude Code chạy trong container với đủ tool gốc (harness/claude_local.py); shim `codex` gọi claude tại chỗ.
        import claude_local
        lines += claude_local.setup_lines(v)
    cont = v.get("continue_until_budget")
    # v3.9: chỉ nối tiếp các stage có tên bắt đầu bằng một tiền tố trong `stages` (mặc định: mọi stage codex)
    only = tuple(cont.get("stages") or ()) if isinstance(cont, dict) else ()
    use_cx = lambda n: bool(cont) and (not only or n.startswith(only))  # noqa: E731
    if cont:
        # v3.6 (23/11): Codex hay kết thúc phiên sau một lượt suy nghĩ dù còn nhiều thời gian (Mealie v35-1: dùng
        # 14/32,5 phút). Phiên kết thúc mà còn >= min_left giây tới hạn của stage thì nối tiếp chính phiên đó (giữ
        # ngữ cảnh) bằng `codex exec resume <thread_id>`, tối đa max_rounds lần; phiên trả lời DONE thì dừng.
        min_left = int(cont.get("min_left", 60)) if isinstance(cont, dict) else 60
        max_rounds = int(cont.get("max_rounds", 5)) if isinstance(cont, dict) else 5
        # v4 (25/11): variant viết prompt bằng tiếng Anh thì câu nối tiếp và thông báo cổng cũng bằng tiếng Anh.
        en = isinstance(cont, dict) and cont.get("lang") == "en"
        p_line = ('  P="' + CONT_EN + '"\n' if en else
                  "  P=\"Bạn vẫn còn khoảng $L giây trong ngân sách của stage này. Tiếp tục đúng nhiệm vụ ban đầu của stage, "
                  "không lặp lại việc đã làm: kiểm phần còn chưa kiểm (giả thuyết, endpoint, quy tắc), viết thêm test hoặc "
                  "kịch bản để lại cho phần đã kiểm, và xác minh lại các ứng viên lỗi còn mở. Khi thật sự không còn việc hữu ích "
                  "thì trả lời đúng một dòng: DONE\"\n")
        g_line = ("  [ -n \"$G\" ] && P=\"You replied DONE but the exit gate ($GATE) does not pass. Work through the missing "
                  "items below (kit output is Vietnamese; see /kit/v4/skills/kit-messages.md), rerun the gate, and reply "
                  "DONE only when it prints XONG.\n$G\"\n" if en else
                  "  [ -n \"$G\" ] && P=\"Bạn trả lời DONE nhưng cổng kết thúc ($GATE) chưa đạt. Làm tiếp các mục còn thiếu dưới "
                  "đây, chạy lại cổng, khi cổng in XONG mới trả lời DONE.\n$G\"\n")
        if not any(st.get("gate") for st in v["stages"]):
            g_line = ""  # không stage nào có cổng thì G luôn rỗng (mốc không kit: không nhắc /kit trong lời nối tiếp)
        cx = ("#!/bin/bash\n# cx.sh <tên stage> <hạn epoch>\nn=$1; DL=$2\n"
              "EV=/work/out/agent-events-$n.jsonl; ER=/work/out/agent-stderr-$n.log; LM=/work/out/last-message-$n.md\n"
              f"codex exec -m {v['model']} --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check -C /work "
              "--json -o $LM \"$(cat /bench/stage-$n.md)\" < /dev/null > $EV 2> $ER\n"
              "k=0\n"
              f"while [ $k -lt {max_rounds} ]; do\n"
              f"  L=$((DL - $(date +%s))); [ $L -lt {min_left} ] && break\n"
              # v4 (25/11): stage có `gate` thì DONE chỉ được nhận khi lệnh cổng thoát 0; cổng chưa đạt thì nối tiếp
              # phiên với danh sách còn thiếu (luật nằm trong code, không chỉ trong prompt).
              "  G=''; if grep -qE '^[[:space:]]*DONE[[:space:]]*$' $LM 2>/dev/null; then\n"
              "    [ -z \"$GATE\" ] && break\n"
              "    G=$(cd /work && bash -c \"$GATE\" 2>&1) && break\n"
              "    echo \"$(date -u +%H:%M:%S) [pipeline] cổng $n chưa đạt\" >> /work/out/pipeline.log\n"
              "  fi\n"
              "  TID=$(grep -o '\"thread_id\":\"[^\"]*\"' $EV | head -1 | cut -d'\"' -f4); [ -z \"$TID\" ] && break\n"
              "  k=$((k + 1)); echo \"$(date -u +%H:%M:%S) [pipeline] continue $n lần $k còn ${L}s\" >> /work/out/pipeline.log\n"
              f"{p_line}{g_line}"
              f"  (cd /work && timeout $L codex exec resume -m {v['model']} --dangerously-bypass-approvals-and-sandbox "
              "--skip-git-repo-check --json -o $LM \"$TID\" \"$P\" < /dev/null >> $EV 2>> $ER)\n"
              "done\n"
              "[ -n \"$GATE\" ] && (cd /work && bash -c \"$GATE\" > /work/out/gate-$n.log 2>&1; echo \"exit $?\" >> /work/out/gate-$n.log)\n")
        lines += ["printf '%s' " + shlex.quote(cx) + " > /tmp/cx.sh"]
    for st in v["stages"]:
        name = st["name"]
        if st["type"] == "kit":
            cmd = st["command"].replace("'", "'\\''")
            if st.get("background"):
                lines.append(f"log 'start {name} (nền)'; ( bash -c '{cmd}' > /work/out/stage-{name}.log 2>&1 ) & BG=\"$BG $!\"")
            else:
                # Stage kit cũng có trần (mặc định 2 phút, không vượt thời gian còn lại) và ghi trạng thái.
                ksec = int(st.get("minutes", 2) * 60)
                lines += [
                    f"NOW=$(date +%s); LEFT=$((END - NOW)); B={ksec}; [ $B -gt $LEFT ] && B=$LEFT; [ $B -lt 5 ] && B=5",
                    # Ghi hạn của stage kit vào /tmp/stage-deadline: trước 20/11 chiều chỉ stage codex ghi file này, nên
                    # `kit lifecycle` ở dt5-1 đọc hạn cũ của stage codex trước và dừng sau 14 giây.
                    f"echo $((NOW + B)) > /tmp/stage-deadline; "
                    f"log 'start {name} budget '$B's'; S0=$(date +%s); timeout $B bash -c '{cmd}' > /work/out/stage-{name}.log 2>&1; "
                    f"RC=$?; ST=done; [ $RC -eq 124 ] && ST=timeout; log 'end {name} '$ST' used '$(( $(date +%s) - S0 ))'s'"]
        elif st["type"] == "parallel":
            # Nhóm executor chạy song song, chung một ngân sách (trần), cùng hạn trong /tmp/stage-deadline.
            sec = int(st.get("minutes", 8) * 60)
            subs = st["stages"]
            lines += [
                f"NOW=$(date +%s); LEFT=$((END - NOW - RESERVE)); B=$(({sec} + CARRY)); [ $B -gt $LEFT ] && B=$LEFT",
                f"if [ $B -gt 30 ]; then",
                f"  echo $((NOW + B)) > /tmp/stage-deadline; log 'start {name} (song song: {', '.join(x['name'] for x in subs)}) budget '$B's'",
                f"  S0=$(date +%s); PP=''"]
            for x in subs:
                n = x["name"]
                lines.append(
                    (f"  ( KIT_STAGE={n} timeout $B bash /tmp/cx.sh {n} $((NOW + B)); " if use_cx(n) else
                     f"  ( KIT_STAGE={n} timeout $B codex exec -m {v['model']} --dangerously-bypass-approvals-and-sandbox "
                     f"--skip-git-repo-check -C /work --json -o /work/out/last-message-{n}.md \"$(cat /bench/stage-{n}.md)\" "
                     f"< /dev/null > /work/out/agent-events-{n}.jsonl 2> /work/out/agent-stderr-{n}.log; ") +
                    f"RC=$?; ST=done; [ $RC -eq 124 ] && ST=timeout; log 'end {n} '$ST' used '$(( $(date +%s) - S0 ))'s' ) & PP=\"$PP $!\"")
            lines += [
                f"  for p in $PP; do wait $p; done",
                f"  USED=$(( $(date +%s) - S0 )); CARRY=$(( B - USED )); [ $CARRY -lt 0 ] && CARRY=0; ST=done; [ $USED -ge $B ] && ST=timeout; log 'end {name} '$ST' used '$USED's'",
                f"else log 'skip {name} (hết giờ)'; fi"]
            if st.get("no_carry"):  # thời gian thừa không chuyển sang stage sau (giữ ngân sách kiểm thử cố định)
                lines.append(f"log 'bỏ '$CARRY's thừa của {name}'; END=$(( END - CARRY )); CARRY=0")
        elif st["type"] == "codex":
            sec = int(st.get("minutes", 3) * 60)
            # v4 (25/11): stage có thể chạy model, effort khác của variant (ví dụ phiên đọc log dùng model khác phiên làm
            # việc). Shim của cầu nối Claude đọc hai biến này; Codex thật bỏ qua.
            menv = "".join(f"{k}={shlex.quote(str(st[x]))} " for k, x in (("BRIDGE_MODEL", "model"), ("BRIDGE_EFFORT", "effort"))
                           if st.get(x))
            lines += [
                f"NOW=$(date +%s); LEFT=$((END - NOW - RESERVE)); B=$(({sec} + CARRY)); [ $B -gt $LEFT ] && B=$LEFT",
                f"if [ $B -gt 30 ]; then",
                f"  echo $((NOW + B)) > /tmp/stage-deadline; log 'start {name} budget '$B's'",
                f"  S0=$(date +%s)",
                (f"  {menv}GATE={shlex.quote(st.get('gate', ''))} timeout $B bash /tmp/cx.sh {name} $((NOW + B)); RC=$?; ST=done; [ $RC -eq 124 ] && ST=timeout"
                 if use_cx(name) else
                 f"  {menv}timeout $B codex exec -m {v['model']} --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check "
                 f"-C /work --json -o /work/out/last-message-{name}.md \"$(cat /bench/stage-{name}.md)\" "
                 f"< /dev/null > /work/out/agent-events-{name}.jsonl 2> /work/out/agent-stderr-{name}.log; RC=$?; ST=done; [ $RC -eq 124 ] && ST=timeout"),
                f"  USED=$(( $(date +%s) - S0 )); CARRY=$(( B - USED )); [ $CARRY -lt 0 ] && CARRY=0; log 'end {name} '$ST' used '$USED's'",
                f"else log 'skip {name} (hết giờ)'; fi"]
            if st.get("no_carry"):  # như nhóm song song (trước 20/11 chiều cờ này bị bỏ qua ở stage codex đơn)
                lines.append(f"log 'bỏ '$CARRY's thừa của {name}'; END=$(( END - CARRY )); CARRY=0")
    lines += ["for p in $BG; do kill $p 2>/dev/null; done; wait 2>/dev/null; log done"]
    return "\n".join(lines)


CONT_EN = ("You still have about $L seconds of this stage's budget. Continue the stage's original task without "
           "repeating finished work: test what is still untested, add tests or scenarios for what you covered, and "
           "re-verify open bug candidates. When nothing useful is left, reply with exactly one line: DONE")


# Từ 19/11: "priority" = fast mode của Codex (1,5x tốc độ). Các lượt B1, B2 ngày 18/11 chạy "default".
SERVICE_TIER = os.environ.get("BENCH_SERVICE_TIER", "priority")


def prepare_codex_home():
    src = Path.home() / ".codex"
    home = Path(tempfile.mkdtemp(prefix="bench-codex-"))
    shutil.copy2(src / "auth.json", home / "auth.json")
    # model_reasoning_summary: ghi tóm tắt reasoning vào agent-events.jsonl để review sau lượt chạy.
    (home / "config.toml").write_text('approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
                                      'model_reasoning_summary = "detailed"\n'
                                      f'service_tier = "{SERVICE_TIER}"\n')
    return home


class Canary(threading.Thread):
    """Gọi request health của case (có xác thực) mỗi 30 giây trong lúc agent chạy. Hai lần liên tiếp bị
    401/403 thì coi như tài khoản test đã hỏng (lỗi thấy ở vòng strat-loop) và reset service, tối đa 2 lần.
    Chỉ phản ứng với 401/403, không với timeout, để không reset nhầm khi service đang chịu tải."""

    def __init__(self, c, events_file, every=30, max_resets=2, auth=True, hang=False, max_restarts=6):
        super().__init__(daemon=True, name=threading.current_thread().name + "-canary")
        self.c, self.file, self.every, self.max_resets = c, events_file, every, max_resets
        self.auth, self.hang, self.max_restarts = auth, hang, max_restarts
        self.events, self.restarts, self._halt = [], [], threading.Event()

    def _restart(self, st):
        """v3.10 (23/11): service treo (health quá hạn 15 giây hoặc 502/504 hai lần liên tiếp, tức treo ít nhất
        khoảng 45 giây) thì khởi động lại riêng tiến trình service (giữ DB, object agent tạo vẫn còn). Tên service
        compose lấy từ host của `upstream` trong case. Mealie v37-v39: verify5xx và verifier hụt vì service treo
        vài phút."""
        from urllib.parse import urlsplit
        svc = urlsplit(self.c["env"].get("upstream", "")).hostname
        t = time.time()
        msg = (f"{dt.datetime.utcnow():%H:%M:%S}Z harness: service không trả lời (health {st}) hai lần liên tiếp; "
               f"đã khởi động lại tiến trình service, dữ liệu giữ nguyên. Request đang chờ lúc đó bị hủy; request vừa "
               f"gửi trước đó có thể là thứ làm service treo, nên ghi lại nếu tái hiện được.")
        log(f"{self.c['id']}: canary {st} x2, khởi động lại {svc}")
        ok = False
        try:
            compose(self.c, "restart", "-t", "5", svc, check=False, capture=True)
            for _ in range(40):
                if self.probe() == self.c["env"]["health"].get("expect", 200):
                    ok = True
                    break
                time.sleep(3)
        except Exception as e:  # noqa: BLE001
            msg += f" (khởi động lại lỗi: {e})"
        self.restarts.append({"at": round(t, 1), "status": st, "ok": ok, "took_s": round(time.time() - t, 1)})
        with open(self.file, "a") as fh:
            fh.write(msg + "\n")

    def probe(self):
        h = self.c["env"]["health"]
        req = urllib.request.Request(f"http://127.0.0.1:{self.c['proxy_port']}{h['path']}",
                                     headers={**h.get("headers", {}), "X-Bench-Internal": "1"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status
        except Exception as e:  # noqa: BLE001
            return getattr(e, "code", None)

    def run(self):
        bad = hung = 0
        while not self._halt.wait(self.every):
            st = self.probe()
            hung = hung + 1 if self.hang and (st is None or st in (502, 504)) else 0
            if hung >= 2 and len(self.restarts) < self.max_restarts:
                self._restart(st)
                hung = 0
                continue
            bad = bad + 1 if self.auth and st in (401, 403) else 0
            if bad >= 2 and len(self.events) < self.max_resets:
                t = time.time()
                msg = (f"{dt.datetime.utcnow():%H:%M:%S}Z harness: tài khoản test bị từ chối ({st}) hai lần liên tiếp; "
                       f"đã reset service về dữ liệu ban đầu. Object bạn tạo trước thời điểm này không còn.")
                log(f"{self.c['id']}: canary {st} x2, reset")
                try:
                    run_hook(self.c, "reset")
                    ok = self.probe() == self.c["env"]["health"].get("expect", 200)
                except (Exception, SystemExit) as e:  # noqa: BLE001
                    ok, msg = False, msg + f" (reset lỗi: {e})"
                self.events.append({"at": round(t, 1), "status": st, "reset_ok": ok, "took_s": round(time.time() - t, 1)})
                with open(self.file, "a") as fh:
                    fh.write(msg + "\n")
                bad = 0

    def stop(self):
        self._halt.set()


def bpath(p):
    """Đường dẫn trong variant: bắt đầu bằng `src/` thì tính từ gốc repo (kit sản phẩm, từ 25/11), còn lại tính từ BENCH."""
    p = str(p)
    return REPO / p if p.startswith("src/") else BENCH / p


def kit_root(v):
    """Thư mục kit của variant: mặc định agent_kit; v3.1 (21/11) dùng bản tách riêng qua khóa `kit_dir`;
    từ 25/11 kit sản phẩm nằm ở `src/agent_kit` của repo."""
    return bpath(v.get("kit_dir", "agent_kit"))


def post_run(v, c, out):
    """Sau khi agent dừng (kể cả do hết giờ): bảo đảm có report chứa mọi phát hiện đã ghi trong sổ."""
    work_out = out / "workspace" / "out"
    env = {**os.environ, "KIT_OUT": str(work_out), "KIT_INPUT": str(out / "workspace" / "input"),
           "KIT_TRAFFIC": str(out / "traffic.jsonl"), "KIT_BENCH": str(out / "_bench"),
           **{k: str(x) for k, x in (v.get("kit_env") or {}).items()}}
    kit = [sys.executable, str(kit_root(v) / "bin" / "kit")]
    res = {}
    for step, cmd in (("invariants", kit + ["invariants", "--post", *map(str, v.get("post_invariants_args") or [])]) if v.get("post_invariants") else (None, None),
                      ("split", kit + ["finding", "split"]) if v.get("split_suspects") else (None, None),
                      ("report", kit + ["report", "--merge"])):
        if not step:
            continue
        r = sh(cmd, check=False, capture=True, env=env, timeout=600)
        (out / f"_post-{step}.log").write_text(r.stdout or "")
    src = work_out / "_report-source.json"
    if src.exists():
        res.update(json.loads(src.read_text()))
    return res


def _tree_hash(*paths):
    import hashlib
    h = hashlib.sha256()
    for root in paths:
        root = Path(root)
        files = [root] if root.is_file() else sorted(f for f in root.rglob("*") if f.is_file() and "__pycache__" not in f.parts) if root.exists() else []
        for f in files:
            h.update(str(f.relative_to(root.parent)).encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def fingerprint(v, c):
    """Dấu vân tay các thành phần ảnh hưởng tới điểm, lưu trong meta.json để so sánh hai lượt có cùng điều kiện
    (review overfit 20/11: kit mount từ working tree nên trước đây không biết lượt nào chạy bản kit nào)."""
    rev = sh(["git", "rev-parse", "--short", "HEAD"], check=False, capture=True, cwd=BENCH).stdout.strip()
    dirty = sh(["git", "status", "--porcelain", "--", "."], check=False, capture=True, cwd=BENCH).stdout.strip()
    img = sh(["docker", "image", "inspect", "-f", "{{.Id}}", v.get("image", AGENT_IMAGE)], check=False, capture=True).stdout.strip()
    env = c["dir"] / "env"
    return {"git": rev + ("+dirty" if dirty else ""),
            "kit": _tree_hash(kit_root(v)),
            "prompts_skills": _tree_hash(*(BENCH / d for d in ("prompts", "skills") if (BENCH / d).exists())),
            "variant": __import__("hashlib").sha256(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()[:16],
            "agent_input": _tree_hash(c["dir"] / c.get("agent_input", "agent_input")),
            "us": _tree_hash(c["dir"] / c.get("us_dir", "us")) if (c["dir"] / c.get("us_dir", "us")).exists() else None,
            "fixture": _tree_hash(*sorted(env.glob("fixture*"))) if env.exists() else None,
            "oracle": _tree_hash(c["dir"] / c["oracle"]),
            "harness": _tree_hash(BENCH / "harness"),
            "agent_image": img[:19]}


def input_ignore(root, input_docs):
    """Bộ lọc copytree cho thư mục input của agent theo điều kiện tài liệu: none = chỉ spec + service.md; real = thêm
    docs/; rule = thêm file *requirements*.md. Mọi file .md có chữ "requirements" trong tên (ví dụ
    country-requirements.md của Restcountries, có giá trị đúng cho record đích) chỉ đưa ở điều kiện rule; trước 20/11
    chỉ lọc đúng tên requirements.md nên bảng Restcountries lọt vào mọi điều kiện."""
    skip_docs, skip_req = input_docs in ("none", "rule"), input_docs != "rule"

    def _ignore(d, names):
        if Path(d) != Path(root):
            return []
        return [n for n in names if (skip_docs and n == "docs") or (skip_req and n.endswith(".md") and "requirements" in n)]
    return _ignore


COMMON_FILES = ("requirements.jsonl", "docs-index.md")


def resolve_common(path, case_id):
    """Thư mục out của lượt bước A (a4-common-cc): nhận thẳng thư mục out, thư mục kết quả của case (có workspace/out)
    hoặc thư mục của variant (có <case>/workspace/out); `{case}` trong đường dẫn được thay bằng mã case."""
    p = Path(str(path).replace("{case}", case_id)).expanduser()
    if not p.is_absolute() and not p.exists():
        p = RESULTS / p
    for cand in (p, p / "workspace" / "out", p / case_id / "workspace" / "out"):
        if (cand / COMMON_FILES[0]).exists():
            return cand
    raise SystemExit(f"--common {path}: không thấy {COMMON_FILES[0]} trong {p} (hoặc workspace/out, {case_id}/workspace/out)")


def copy_common(path, case_id, dest):
    """v4 (26/11, docs/04 mục 9.3): chép kho requirement và mục lục của bước A vào input/common/ của lượt ticket."""
    src = resolve_common(path, case_id)
    dest.mkdir(parents=True, exist_ok=True)
    for n in COMMON_FILES:
        if (src / n).exists():
            shutil.copy(src / n, dest / n)
    log(f"common: chép {', '.join(n for n in COMMON_FILES if (src / n).exists())} từ {src}")
    return src


def run_one(v, c, run_dir, fresh=False):
    out = run_dir / v["name"] / c["id"]
    if out.exists():
        shutil.rmtree(out)
    work = out / "workspace"
    # Điều kiện tài liệu (plan v3 mục 7a/7b): none = chỉ spec + service.md; real = thêm docs/ thật; rule = thêm
    # requirements.md. Mặc định none, nên variant cũ không thấy docs dù case có.
    input_docs = v.get("input_docs", "none")
    root = c["dir"] / c.get("agent_input", "agent_input")
    shutil.copytree(root, work / "input", ignore=input_ignore(root, input_docs))
    if v.get("ticket"):
        # Benchmark theo ticket (design-notes/12): thêm ticket đang kiểm, cả bộ BRD và wiki dự án của case. Bộ nằm ở
        # cases/<case>/<us_dir> (mặc định us/); đáp án kín không nằm ở đây nên agent không thấy.
        us = c["dir"] / c.get("us_dir", "us")
        tk = us / "tickets" / f"{v['ticket']}.md"
        if not tk.exists():
            raise SystemExit(f"không có ticket {tk}")
        # đặt trong input/docs/ để nguồn trích dạng 'SOURCED: docs/brd/<file>#<mục>' kiểm được bằng kit docs
        dd = work / "input" / "docs"
        dd.mkdir(parents=True, exist_ok=True)
        # v4 (26/11): variant đặt `ticket_docs: [brd]` thì gói ticket chỉ gồm ticket và BRD (không còn wiki dự án)
        for sub in v.get("ticket_docs", ("brd", "wiki")):
            if (us / sub).exists():
                shutil.copytree(us / sub, dd / sub, dirs_exist_ok=True)
        shutil.copy(tk, dd / "ticket.md")
    if v.get("common_dir"):
        copy_common(v["common_dir"], c["id"], work / "input" / "common")
    neutralize_input(work / "input", c)
    fp = fingerprint(v, c)
    (work / "out").mkdir(parents=True)
    docs_dir = work / "input" / "docs"
    dprog = None
    if v.get("docs_progress") and docs_dir.exists():
        import docs_progress
        dprog = docs_progress.load(c["id"], docs_dir, work / "out")
        log(f"docs_progress: khóa {dprog['key']}, nạp {dprog['loaded'] or 'không có'} từ {len(dprog['runs'])} lượt trước")
    rel_traffic = os.path.relpath(out / "traffic.jsonl", RESULTS)

    if not fresh:  # vừa `up` thì cmd_up đã reset; reset lại chỉ tốn thêm 15-50 giây
        cmd_reset(c)
    ensure_target_alias(c)
    base_url = f"http://{TARGET_HOST}:8000"
    mapping = {"BASE_URL": base_url, "SPEC": f"/work/input/{c['spec']}", "SPEC_NAME": c["spec"],
               "API_URL": base_url + c.get("base_path", ""),
               "WALL_MINUTES": v.get("wall_minutes", 30), "EXTRA_HEADER": "X-Bench-Noop: 1", **c.get("tool_env", {})}
    prompt_dir = out / "_bench"
    prompt_dir.mkdir()
    if v.get("prompt"):
        (prompt_dir / "prompt.md").write_text(render((bpath(v["prompt"])).read_text(), mapping))
    for st in v.get("stages", []):
        group = st["stages"] if st["type"] == "parallel" else [st] if st["type"] == "codex" else []
        for x in group:
            peers = ", ".join(y["name"] for y in group if y is not x) if st["type"] == "parallel" else ""
            text = render((bpath(x["prompt"])).read_text(), {**mapping, "SKILL": x.get("skill", ""), "STAGE": x["name"],
                                                               "STAGE_MINUTES": st.get("minutes", 3),
                                                               "PARALLEL_PEERS": peers or "không có"})
            (prompt_dir / f"stage-{x['name']}.md").write_text(text)
    # agent Claude (qua cầu nối) không cần thư mục Codex; không chép auth.json để không phụ thuộc phiên đăng nhập Codex
    codex_home = (prepare_codex_home() if v["kind"] in ("codex", "pipeline") and v.get("agent") not in ("claude", "claude-container")
                  else None)
    extra, script = build_command(v, c, mapping, codex_home)
    (prompt_dir / "run.sh").write_text(script)
    name = f"bench-agent-{c['id']}"
    sh(["docker", "rm", "-f", name], check=False, capture=True)
    if v.get("kit") or v.get("accounts_json"):
        # accounts_json: variant không mount kit (mốc không kit) vẫn cần tài khoản thử trong input
        (work / "input" / "accounts.json").write_text(json.dumps(c.get("accounts", []), ensure_ascii=False, indent=2))
        extra += ["-e", f"API_URL={mapping['API_URL']}", "-e", f"SPEC_NAME={c['spec']}"] if not v.get("kit") else []
    if v.get("kit"):
        (work / "input" / "accounts.json").write_text(json.dumps(c.get("accounts", []), ensure_ascii=False, indent=2))
        extra += ["-v", f"{kit_root(v)}:/kit:ro",
                  "-e", f"API_URL={mapping['API_URL']}", "-e", f"SPEC_NAME={c['spec']}",
                  # kit_env: cờ của kit theo variant, ví dụ KIT_DEV_DERIVED=off cho cấu hình đối chứng B0
                  *[x for k, val in (v.get("kit_env") or {}).items() for x in ("-e", f"{k}={val}")]]
    proxy_admin_logfile(c, rel_traffic)  # tạo traffic.jsonl trước để mount được
    (out / "traffic.jsonl").touch()
    if v.get("kit"):
        extra += ["-v", f"{out / 'traffic.jsonl'}:/traffic/traffic.jsonl:ro"]
    docker_env, secrets = None, []
    if v.get("agent") == "claude-container" and not os.environ.get("BENCH_FAKE_CODEX"):
        import claude_local
        args, add, secrets = claude_local.docker_auth(os.environ, v.get("claude_model", "claude-opus-5-5"))
        extra += args  # chỉ tên biến; giá trị nằm trong môi trường của tiến trình docker
        docker_env = {**os.environ, **add} if add else None
    docker = ["docker", "run", "--rm", "--name", name, "--network", c["edge_net"],
              "-v", f"{work}:/work", "-v", f"{prompt_dir}:/bench:ro",
              "-e", f"BASE_URL={base_url}", *extra, v.get("image", AGENT_IMAGE), "bash", "/bench/run.sh"]
    (out / "docker-command.txt").write_text(" ".join(docker))
    t0 = time.time()
    (prompt_dir / "deadline").write_text(str(t0 + v.get("wall_minutes", 30) * 60))
    log(f"run {v['name']} on {c['id']} (budget {v.get('wall_minutes', 30)} min)")
    gd = v.get("guards") or {}
    guard = (Canary(c, work / "out" / "_harness-events.log", auth=bool(gd.get("reset_on_auth_loss")),
                    hang=bool(gd.get("restart_on_hang"))) if gd.get("reset_on_auth_loss") or gd.get("restart_on_hang")
             else None)
    if guard:
        guard.start()
    try:
        sh(docker, check=False, env=docker_env, timeout=int(v.get("wall_minutes", 30) * 60) + 300)
    except subprocess.TimeoutExpired:
        sh(["docker", "kill", name], check=False, capture=True)
    finally:
        if guard:
            guard.stop()
    t1 = time.time()
    if secrets:
        import claude_local
        nf = claude_local.scrub(out, secrets)
        log(f"scrub: xóa token khỏi {nf} file kết quả" if nf else "scrub: không file kết quả nào chứa token")
    proxy_admin_logfile(c, "")
    post = post_run(v, c, out) if v.get("kit") else {}
    if dprog is not None:
        if os.environ.get("BENCH_FAKE_CODEX"):
            dprog["saved"] = "không lưu (chạy khô)"
        elif (v.get("docs_progress") or {}).get("save") is False:  # chỉ nạp, không ghi (v3.1: giữ kho của dòng dt5)
            dprog["saved"] = "không lưu (variant đặt docs_progress.save: false)"
        else:
            import docs_progress
            dprog["saved"] = docs_progress.save(v, c["id"], docs_dir, work / "out", run_dir.name)
        post = {**post, "docs_progress": dprog}
    if codex_home:
        if (codex_home / "sessions").exists():
            shutil.copytree(codex_home / "sessions", out / "codex-sessions")
        shutil.rmtree(codex_home, ignore_errors=True)
    meta = {"variant": v, "case": c["id"], "started": t0, "finished": t1, "wall_s": round(t1 - t0, 1), "service_tier": SERVICE_TIER,
            "input_docs": v.get("input_docs", "none"), "ticket": v.get("ticket"), "common_dir": v.get("common_dir"),
            "agent_image": v.get("image", AGENT_IMAGE), "auth_resets": guard.events if guard else None, "hang_restarts": guard.restarts if guard else None,
            "fingerprint": fp, **post}
    (out / "meta.json").write_text(json.dumps(meta, indent=2, default=str))
    log(f"done {c['id']} in {t1 - t0:.0f}s")


def select_cases(args):
    if args.cases:
        return args.cases.split(",")
    ids = all_cases()
    if args.split == "all":
        return ids
    want = {"dev": {"tune", "eval"}}.get(args.split, {args.split})  # dev = cả tune và eval như trước 20/11
    return [i for i in ids if load_case(i).get("split") in want]


def cmd_run(args):
    v = load_variant(args.variant)
    if getattr(args, "ticket", None):
        v["ticket"] = args.ticket
    if getattr(args, "common", None):
        v["common_dir"] = args.common
    run_id = args.run_id or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = RESULTS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    def one(cid):
        threading.current_thread().name = cid
        c = load_case(cid)
        try:
            started_here = not is_up(c)
            if started_here:
                cmd_up(c)
            try:
                run_one(v, c, run_dir, fresh=started_here)
            finally:
                if started_here and not args.keep_up:
                    cmd_down(c)
        except (Exception, SystemExit) as e:  # noqa: BLE001  một case lỗi không dừng cả lượt
            log(f"{cid}: FAILED {type(e).__name__}: {str(e)[:300]}")

    cases = select_cases(args)
    if args.parallel <= 1:
        for cid in cases:
            one(cid)
    else:
        # 16 GB RAM: tối đa một case nặng (NetBox, AWX, enviroCar, Mastodon) cùng lúc. Worker lấy case đầu tiên
        # chạy được ngay (nhẹ, hoặc nặng khi chưa có case nặng nào chạy), không chờ chặn như semaphore.
        todo = sorted(((cid, load_case(cid)["weight"]) for cid in cases), key=lambda x: x[1] != "heavy")  # nặng trước
        cond = threading.Condition()
        state = {"heavy": 0}

        def worker():
            while True:
                with cond:
                    while True:
                        if not todo:
                            return
                        pick = next((i for i, (_, w) in enumerate(todo) if w != "heavy" or state["heavy"] == 0), None)
                        if pick is not None:
                            break
                        cond.wait()
                    cid, w = todo.pop(pick)
                    if w == "heavy":
                        state["heavy"] += 1
                try:
                    one(cid)
                finally:
                    with cond:
                        if w == "heavy":
                            state["heavy"] -= 1
                        cond.notify_all()

        ts = [threading.Thread(target=worker, name=f"w{i}") for i in range(args.parallel)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    log(f"run id: {run_id}")


# ---------------------------------------------------------------- chấm

def load_traffic(path):
    gz = path.with_name(path.name + ".gz")
    if not path.exists() and gz.exists():  # lượt cũ đã nén sau khi chấm (run_round.sh)
        import gzip
        text = gzip.decompress(gz.read_bytes()).decode()
    elif path.exists():
        text = path.read_text()
    else:
        return []
    rows = [json.loads(l) for l in text.split("\n") if l.strip()]  # không dùng splitlines: nó cắt cả \u2028 trong chuỗi JSON
    rows = [r for r in rows if not r.get("internal")]
    for r in rows:
        for k in ("req_body", "resp_body"):
            r[k] = _decode_body(r.get(k))
    return rows


def _decode_body(body):
    """Proxy lưu body không phải UTF-8 thành 'base64:...'. Client như requests/Schemathesis nhận gzip,
    nên body nén phải được giải nén thì oracle mới đọc được JSON (sửa 18/11). Body có thể bị cắt ở
    BODY_LIMIT nên giải nén từng phần."""
    if not isinstance(body, str) or not body.startswith("base64:"):
        return body
    import base64
    import zlib
    raw = base64.b64decode(body[7:])
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
        except zlib.error:
            return body
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return body


def load_oracle(c):
    p = c["dir"] / c["oracle"]
    spec = importlib.util.spec_from_file_location(f"oracle_{c['id'].replace('-', '_')}", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def report_text(v, out):
    rf = out / "workspace" / v.get("report_file", "out/report.md")
    if rf.exists():
        return rf.read_text(errors="replace")
    lm = out / "workspace" / "out" / "last-message.md"
    return lm.read_text(errors="replace") if lm.exists() else ""


def token_usage(out):
    files = sorted((out / "workspace" / "out").glob("agent-events*.jsonl"))
    if not files:
        return None
    tot = None
    for f in files:
        b = _token_usage_file(f)
        if b:
            tot = {k: (tot or {}).get(k, 0) + (b.get(k) or 0) for k in b}
    return tot


def _token_usage_file(ev):
    best = None
    for line in ev.read_text(errors="replace").splitlines():
        if "input_tokens" not in line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        stack = [obj]
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                if "input_tokens" in o and "output_tokens" in o:
                    best = {k: o.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
                stack.extend(o.values())
            elif isinstance(o, list):
                stack.extend(o)
    return best


JUDGE_PROMPT = """Bạn là người chấm benchmark kiểm thử API. Dưới đây là MÔ TẢ LỖI MỤC TIÊU (ground truth) và
BÁO CÁO của một agent/tool kiểm thử. Hãy xác định báo cáo có nêu đúng lỗi mục tiêu hay không.

"Nêu đúng" nghĩa là báo cáo chỉ ra cùng một hành vi sai (cùng endpoint hoặc nhóm endpoint, cùng điều kiện
kích hoạt, cùng biểu hiện sai), kể cả khi diễn đạt khác hoặc không biết nguyên nhân. Chỉ nhắc chung chung
"có lỗi 500" mà không chỉ ra endpoint/điều kiện tương ứng thì KHÔNG tính.

Chỉ trả về một object JSON, không thêm chữ nào khác:
{{"reported": true|false, "quote": "<trích ngắn nhất từ báo cáo làm căn cứ, hoặc rỗng>", "reason": "<1 câu>"}}

=== MÔ TẢ LỖI MỤC TIÊU ===
{bug}

=== BÁO CÁO ===
{report}
"""


def judge(bug, report, model):
    if not report.strip():
        return {"reported": False, "quote": "", "reason": "không có báo cáo"}
    with tempfile.TemporaryDirectory(prefix="bench-judge-") as d:
        outf = Path(d) / "out.txt"
        prompt = JUDGE_PROMPT.format(bug=bug, report=report[:60000])
        txt = ""
        for attempt in range(2):  # judge đôi khi treo (lượt v2-b1-a ngày 18/11): thử lại một lần, không làm hỏng cả bước chấm
            try:
                sh(["codex", "exec", "-m", model, "-c", f'service_tier="{SERVICE_TIER}"', "--skip-git-repo-check", "--sandbox", "read-only", "-C", d,
                    "-o", str(outf), prompt], check=False, capture=True, timeout=300)
            except subprocess.TimeoutExpired:
                log(f"judge quá 300 giây (lần {attempt + 1})")
                continue
            txt = outf.read_text() if outf.exists() else ""
            if txt.strip():
                break
    s, e = txt.find("{"), txt.rfind("}")
    try:
        return json.loads(txt[s:e + 1])
    except ValueError:
        return {"reported": None, "quote": "", "reason": f"judge output không đọc được: {txt[:200]}"}


def hypothesis_stats(out):
    """Mode Discovery: số giả thuyết theo trạng thái (open, tested, dropped)."""
    f = out / "workspace" / "out" / "hypotheses.jsonl"
    if not f.exists():
        return None
    by = {}
    for line in f.read_text(errors="replace").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        by[r["id"]] = {**by.get(r["id"], {}), **r}
    st = {"total": len(by)}
    for r in by.values():
        st[r.get("status", "open")] = st.get(r.get("status", "open"), 0) + 1
    return st


def triage_stats(out):
    """Mode Triage: đếm nhóm failure đã xác minh, đã loại có lý do, chưa xử lý (được giao), backlog (không giao)."""
    o = out / "workspace" / "out"
    f = o / "triage.json"
    if not f.exists():
        return None
    groups = json.loads(f.read_text()).get("groups", [])
    cov = {}
    if (o / "coverage.md").exists():
        for line in (o / "coverage.md").read_text(errors="replace").splitlines():
            m = re.match(r"^\s*[-*]\s*triage\s+(T\d+)\s*:\s*(.*)$", line, re.I)
            if m:
                cov[m.group(1).upper()] = m.group(2).strip().lower()
    st = {"verified": 0, "dismissed": 0, "unhandled": 0, "backlog": 0, "groups": len(groups)}
    for g in groups:
        c = cov.get(g["id"], "")
        if c.startswith("đã xác minh"):
            st["verified"] += 1
        elif c.startswith("đã loại") and not re.search(r"hết giờ|không đủ thời gian|chưa kịp", c):
            st["dismissed"] += 1
        elif g.get("assigned"):
            st["unhandled"] += 1
        else:
            st["backlog"] += 1
    return st


def stage_status(out):
    """Trạng thái từng stage từ pipeline.log: done, timeout, skip, hoặc running (có start, không có end)."""
    f = out / "workspace" / "out" / "pipeline.log"
    if not f.exists():
        return {}
    st = {}
    for line in f.read_text(errors="replace").splitlines():
        m = re.search(r"\[pipeline\] (start|end|skip) ([\w-]+)(?: (done|timeout))?", line)
        if not m:
            continue
        kind, name, res = m.groups()
        if kind == "start":
            st.setdefault(name, "running")
        elif kind == "skip":
            st[name] = "skip"
        else:
            st[name] = res or "done"
    return st


KIT_APPENDIX = "\n## Phụ lục: phát hiện trong sổ chưa có trong report"


def agent_report_text(full, report_source):
    """Văn bản do chính agent viết: bỏ phụ lục kit gộp sau khi agent dừng và mục tự động; report do kit dựng toàn bộ
    từ sổ (report_source = kit) thì agent không viết report, trả chuỗi rỗng. Dùng cho level_agent_report, chặt hơn
    level_agent_only (vẫn tính phát hiện agent ghi sổ mà kit gộp vào report)."""
    if report_source == "kit":
        return ""
    return strip_auto(full.split(KIT_APPENDIX, 1)[0])


def findings_digest(out, agent_only=False):
    """Tầng 4 (design-notes/11): mục phát hiện có cấu trúc (`out/findings.jsonl`), mỗi mục một dòng ngắn, đặt TRƯỚC
    report khi đưa cho judge, để mục nằm sâu trong report dài không bị cắt ở 60 nghìn ký tự. agent_only bỏ mục kit
    tự ghi (tiêu đề '[tự động' hoặc source_component harness-*)."""
    f = out / "workspace" / "out" / "findings.jsonl"
    if not f.exists():
        return ""
    lines = []
    for line in f.read_text(errors="replace").splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        auto = "[tự động" in str(x.get("title", "")) or str(x.get("source_component") or "").startswith("harness")
        if agent_only and auto:
            continue
        parts = [str(x.get(k) or "").replace("\n", " ")[:n] for k, n in
                 (("endpoint", 120), ("title", 220), ("request", 300), ("observed", 300), ("expected", 200))]
        lines.append("- " + " | ".join(p for p in parts if p))
    if not lines:
        return ""
    body = "\n".join(lines)[:30000]
    return f"## Sổ phát hiện có cấu trúc ({len(lines)} mục)\n{body}\n\n## Báo cáo\n"


def strip_auto(text):
    """Bỏ các mục phát hiện tự động của harness (tiêu đề chứa '[tự động') khỏi report, để chấm phần agent."""
    parts = text.split("\n### ")
    kept = [parts[0]] + [p for p in parts[1:] if "[tự động" not in p.split("\n", 1)[0]]
    return "\n### ".join(kept)


def _client(entry):
    """Thành phần đã gửi request, đọc từ User-Agent (kit đặt `bench-kit/<tool>`)."""
    if not entry:
        return "?"
    ua = next((v for k, v in (entry.get("req_headers") or {}).items() if k.lower() == "user-agent"), "")
    low = ua.lower()
    if "schemathesis" in low:
        return "schemathesis"
    if low.startswith("bench-kit/"):
        return ua.split()[0]
    return (ua.split("/")[0] or "?") if ua else "?"


def _count(items):
    out = {}
    for x in items:
        out[x] = out.get(x, 0) + 1
    return out


def grade_multi(oracle, entries, by_id, v, out, args, prev, meta):
    """Case nhiều lỗi (oracle có BUGS): chấm từng lỗi như một case một lỗi, cùng prompt judge, rồi tính recall.
    Mức từng lỗi: 3 báo đúng và đã kích hoạt, 2 kích hoạt, 1 chạm, 0 chưa chạm. Lỗi tier "khó" vẫn chấm nhưng
    recall chính (`*_core`) chỉ tính lỗi tier "rõ" và "yếu"."""
    from concurrent.futures import ThreadPoolExecutor
    full = report_text(v, out)
    agent_only = strip_auto(full)
    prev_bugs = {b["id"]: b for b in (prev.get("bugs") or [])}

    def vote(desc, text, n):
        vs = [judge(desc, text, args.judge_model) for _ in range(max(1, n))]
        return majority(vs)

    rows = []
    for b in oracle.BUGS:
        r = b["classify"](entries)
        tts = [by_id[i]["ts"] for i in r["triggered"] if i in by_id and by_id[i].get("ts")]
        rows.append({"id": b["id"], "tier": b["tier"], "touched": len(r["touched"]), "triggered": len(r["triggered"]),
                     "triggered_ids": r["triggered"][:20],
                     "triggered_by": dict(sorted(_count(_client(by_id.get(i)) for i in r["triggered"]).items())),
                     "first_trigger_s": round(min(tts) - meta["started"], 1) if tts and meta.get("started") else None})
    agent_rep = agent_report_text(full, meta.get("report_source"))
    full = findings_digest(out) + full
    agent_only = findings_digest(out, agent_only=True) + agent_only
    keys = (("judge", full), ("judge_agent_only", agent_only), ("judge_agent_report", agent_rep))
    if args.judge:
        # 20/11: mức 3 cần lỗi đã kích hoạt, nên chỉ lỗi đã kích hoạt được chấm đủ (judge_n phiếu × 3 bản report).
        # Lỗi chưa kích hoạt chỉ hỏi 1 phiếu trên report đầy đủ, đủ cho chỉ số "báo mà không kích hoạt". Lượt dt5-1:
        # 126 lượt gọi judge (31 phút) -> 46. Mức của mọi lỗi không đổi so với cách cũ.
        jobs = {}  # (key, i) -> (desc, text, n)
        for i, (b, row) in enumerate(zip(oracle.BUGS, rows)):
            for key, text in keys:
                if row["triggered"]:
                    jobs[(key, i)] = (b["DESCRIPTION"], text, args.judge_n)
                elif key == "judge":
                    jobs[(key, i)] = (b["DESCRIPTION"], text, 1)
        uniq = {}
        for k, job in jobs.items():
            uniq.setdefault(job, []).append(k)  # bản report trùng chữ thì dùng chung phiếu
        with ThreadPoolExecutor(max_workers=6) as ex:
            done = dict(zip(uniq, ex.map(lambda j: vote(*j), uniq)))
        log(f"judge: {sum(max(1, n) for (_, _, n) in uniq)} lượt gọi cho {len(rows)} lỗi "
            f"({sum(1 for r in rows if r['triggered'])} đã kích hoạt)")
        for job, ks in uniq.items():
            for key, i in ks:
                j = done[job]
                rows[i][key] = j if key == "judge" else {"reported": j.get("reported"), "votes": j.get("votes")}
        for row in rows:
            for key, _ in keys:
                row.setdefault(key, {"reported": None, "votes": "bỏ (chưa kích hoạt)"})
    else:
        for row in rows:
            p = prev_bugs.get(row["id"], {})
            for key, _ in keys:
                if key in p:
                    row[key] = p[key]

    def lvl(row, key):
        rep = (row.get(key) or {}).get("reported")
        return 3 if rep and row["triggered"] else 2 if row["triggered"] else 1 if row["touched"] else 0
    for row in rows:
        row["level"], row["level_agent_only"], row["level_agent_report"] = (
            lvl(row, "judge"), lvl(row, "judge_agent_only"), lvl(row, "judge_agent_report"))
        row["reported_without_trigger"] = bool((row.get("judge") or {}).get("reported") and not row["triggered"])
    core = [r for r in rows if r["tier"] != "khó"]

    def cnt(rs, key, lv):
        return sum(1 for r in rs if r[key] >= lv)
    recall = {"total": len(rows), "triggered": cnt(rows, "level", 2), "reported": cnt(rows, "level", 3),
              "reported_agent_only": cnt(rows, "level_agent_only", 3),
              "reported_agent_report": cnt(rows, "level_agent_report", 3),
              "total_core": len(core), "triggered_core": cnt(core, "level", 2), "reported_core": cnt(core, "level", 3),
              "reported_agent_only_core": cnt(core, "level_agent_only", 3),
              "reported_agent_report_core": cnt(core, "level_agent_report", 3),
              "reported_without_trigger": sum(1 for r in rows if r["reported_without_trigger"]),
              # tầng 4 tách theo độ khó (design-notes/11)
              "by_tier": {t: {"total": len(rs), "triggered": cnt(rs, "level", 2), "reported": cnt(rs, "level", 3)}
                          for t in sorted({r["tier"] for r in rows}) for rs in [[r for r in rows if r["tier"] == t]]}}
    lv = max((r["level"] for r in rows), default=0)
    lva = max((r["level_agent_only"] for r in rows), default=0)
    return {"multi_bug": True, "bugs": rows, "recall": recall, "level": lv, "level_agent_only": lva,
            "touched": sorted({i for b in oracle.BUGS for i in b["classify"](entries)["touched"]})[:50],
            "triggered": sorted({i for r in rows for i in r["triggered_ids"]})}


def majority(votes):
    """Gộp phiếu judge theo một quy tắc cho mọi chỗ chấm: báo đúng khi số phiếu có > nửa TỔNG số phiếu.
    Phiếu lỗi (reported None) tính là thiếu bằng chứng, không phải phiếu trắng."""
    yes = sum(1 for x in votes if x.get("reported") is True)
    ok = yes * 2 > len(votes)
    pick = next((x for x in votes if x.get("reported") is ok), votes[0])
    bad = sum(1 for x in votes if x.get("reported") is None)
    return {**pick, "reported": ok, "votes": f"{yes}/{len(votes)}" + (f" ({bad} lỗi)" if bad else ""),
            "all": votes if len(votes) > 1 else None}


def cmd_grade(args):
    run_dir = RESULTS / args.run_id
    for vdir in sorted(p for p in run_dir.iterdir() if p.is_dir()):
        for out in sorted(p for p in vdir.iterdir() if (p / "meta.json").exists()):
            meta = json.loads((out / "meta.json").read_text())
            if getattr(args, "case", None) and meta["case"] != args.case:
                continue
            v, c = meta["variant"], load_case(meta["case"])
            entries = load_traffic(out / "traffic.jsonl")
            oracle = load_oracle(c)
            res = oracle.classify(entries)
            g = {"case": c["id"], "variant": v["name"], "split": c.get("split"),
                 "category": c.get("category"), "n_requests": len(entries),
                 "n_5xx": sum(1 for e in entries if e.get("status", 0) >= 500),
                 "touched": res.get("touched", []), "triggered": res.get("triggered", []),
                 "wall_s": meta["wall_s"], "tokens": token_usage(out), "auth_resets": meta.get("auth_resets"), "hang_restarts": meta.get("hang_restarts"),
                 "report_source": meta.get("report_source")}
            old = out / "grade.json"
            prev = json.loads(old.read_text()) if old.exists() else {}
            by_id = {e["id"]: e for e in entries}
            g["triggered_by"] = dict(sorted(_count(_client(by_id.get(i)) for i in g["triggered"]).items()))
            g["triage"] = triage_stats(out)
            g["mode"] = v.get("mode")
            g["input_docs"] = meta.get("input_docs", "none")
            g["requests_by"] = dict(sorted(_count(_client(e) for e in entries).items()))
            g["hypotheses"] = hypothesis_stats(out)
            g["stages"] = stage_status(out)
            g["verifier_ran"] = g["stages"].get("verifier") in ("done", "timeout") if g["stages"] else None
            tts = [by_id[i]["ts"] for i in g["triggered"] if i in by_id and by_id[i].get("ts")]
            g["first_trigger_s"] = round(min(tts) - meta["started"], 1) if tts and meta.get("started") else None
            if hasattr(oracle, "BUGS"):
                g.update(grade_multi(oracle, entries, by_id, v, out, args, prev, meta))
                old.write_text(json.dumps(g, indent=2, ensure_ascii=False))
                rc = g["recall"]
                log(f"{v['name']} / {c['id']}: nhiều lỗi, kích hoạt {rc['triggered']}/{rc['total']}, "
                    f"báo đúng {rc['reported']}/{rc['total']} (chỉ agent {rc['reported_agent_only']}) req={g['n_requests']}")
                continue
            full = report_text(v, out)
            texts = {"judge": full, "judge_agent_only": strip_auto(full),
                     "judge_agent_report": agent_report_text(full, meta.get("report_source"))}
            if args.judge:
                # Cùng quy tắc đa số (majority) cho mọi bản; bản nào trùng văn bản với bản trước thì dùng lại phiếu.
                done = {}
                for key, text in texts.items():
                    if text in done:
                        g[key] = done[text]
                        continue
                    vs = [judge(oracle.DESCRIPTION, text, args.judge_model) for _ in range(max(1, args.judge_n))]
                    g[key] = done[text] = majority(vs)
            else:
                for key in texts:
                    if key in prev:
                        g[key] = prev[key]
            reported = (g.get("judge") or {}).get("reported")

            def lvl(rep):
                return 3 if rep and g["triggered"] else 2 if g["triggered"] else 1 if g["touched"] else 0
            g["level"] = lvl(reported)
            g["reported_without_trigger"] = bool(reported and not g["triggered"])
            if "judge_agent_only" in g:
                g["level_agent_only"] = lvl(g["judge_agent_only"].get("reported"))
            if "judge_agent_report" in g:
                g["level_agent_report"] = lvl(g["judge_agent_report"].get("reported"))
            old.write_text(json.dumps(g, indent=2, ensure_ascii=False))
            log(f"{v['name']} / {c['id']}: level {g['level']} req={g['n_requests']} "
                f"touched={len(g['touched'])} triggered={len(g['triggered'])} reported={reported}")


LEVEL_TXT = {0: "0 chưa chạm", 1: "1 chạm", 2: "2 kích hoạt", 3: "3 báo đúng"}


def extra_metrics(variants, cases, by):
    """Số đo phụ theo variant: verifier đã chạy, mode Triage (nhóm failure), mode Discovery (giả thuyết), tỷ lệ request
    của công cụ so với agent."""
    tool_clients = {"schemathesis"}
    out = ["", "| Variant | Mode | Verifier đã chạy | Triage: xác minh / loại / chưa xử lý / backlog | Giả thuyết: đã thử / tổng | "
                "Request công cụ (Schemathesis, kit) | Request script agent |",
           "|---|---|---|---|---|---|---|"]
    for v in variants:
        gs = [by[(v, c)] for _, c in cases if (v, c) in by]
        if not gs:
            continue
        vr = [g.get("verifier_ran") for g in gs if g.get("verifier_ran") is not None]
        tri = [g["triage"] for g in gs if g.get("triage")]
        hyp = [g["hypotheses"] for g in gs if g.get("hypotheses")]
        tool = agent = 0
        for g in gs:
            for k, n in (g.get("requests_by") or {}).items():
                if k in tool_clients or (k.startswith("bench-kit") and k not in ("bench-kit/test", "bench-kit/replay")):
                    tool += n
                else:
                    agent += n
        tot = tool + agent or 1
        tri_s = " / ".join(str(sum(t[k] for t in tri)) for k in ("verified", "dismissed", "unhandled", "backlog")) if tri else ""
        hyp_s = f"{sum(h.get('tested', 0) for h in hyp)} / {sum(h['total'] for h in hyp)}" if hyp else ""
        out.append(f"| {v} | {gs[0].get('mode') or ''} | {sum(1 for x in vr if x)}/{len(vr)} | {tri_s} | {hyp_s} | "
                   f"{tool} ({100 * tool // tot}%) | {agent} ({100 * agent // tot}%) |" if vr or tri or hyp or tool else
                   f"| {v} | {gs[0].get('mode') or ''} | | | | {tool} | {agent} |")
    return out


def cmd_union(args):
    """Hợp hai lượt chạy (thường là mode Discovery và mode Triage trên cùng case): chấm từng lượt trước, mức hợp mỗi
    case = max(mức hai lượt); không gộp traffic hay report (gộp có thể ra mức 3 khi một lượt chỉ nêu đúng, lượt kia chỉ
    kích hoạt). Ghi results/<out>/union.json và report.md."""
    runs = {}
    for rid in args.run_ids:
        for gf in (RESULTS / rid).glob("*/*/grade.json"):
            g = json.loads(gf.read_text())
            runs.setdefault(g["case"], {})[rid] = (g, gf.parent)
    rows = []
    for case, per in sorted(runs.items()):
        if len(per) < 2:
            continue
        lv = {rid: g["level"] for rid, (g, _) in per.items()}
        lva = {rid: g.get("level_agent_only", g["level"]) for rid, (g, _) in per.items()}
        best = max(lv.values())
        finds = []
        for rid, (g, d) in per.items():
            ff = d / "workspace" / "out" / "findings.jsonl"
            seen = {}
            if ff.exists():
                for line in ff.read_text(errors="replace").splitlines():
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    seen[r["id"]] = {**seen.get(r["id"], {}), **r}
            for r in seen.values():
                finds.append({"run": rid, "mode": g.get("mode") or g["variant"], "id": r["id"], "kind": r.get("kind"),
                              "endpoint": r.get("endpoint", ""), "title": r.get("title", ""),
                              "auto": r.get("source_component") == "harness-invariants"})
        key = lambda f: (re.sub(r"\{[^}]+\}|\d+", "*", (f["endpoint"] or "").split(",")[0].strip()), f["kind"])
        modes = {}
        for f in finds:
            if f["kind"] in ("behavior", "doc-mismatch") and not f["auto"]:
                modes.setdefault(key(f), set()).add(f["run"])
        only = {rid: sum(1 for k, rs in modes.items() if rs == {rid}) for rid in per}
        rows.append({"case": case, "levels": lv, "levels_agent_only": lva, "union": best,
                     "union_agent_only": max(lva.values()), "best_runs": [r for r, x in lv.items() if x == best],
                     "findings": finds, "unique_endpoints_by_run": only,
                     "shared_endpoints": sum(1 for rs in modes.values() if len(rs) > 1)})
    dest = RESULTS / args.out
    dest.mkdir(parents=True, exist_ok=True)
    write = lambda name, data: (dest / name).write_text(data)
    write("union.json", json.dumps(rows, ensure_ascii=False, indent=1))
    rids = list(args.run_ids)
    lines = [f"# Hợp các lượt {', '.join(rids)}", "",
             "Mức hợp mỗi case = max(mức từng lượt), mỗi lượt được chấm riêng (không gộp traffic, report). "
             "Phát hiện riêng = số endpoint có phát hiện (hành vi hoặc lỗi tài liệu, không tính tự động) chỉ một lượt có.", "",
             "| Case | " + " | ".join(rids) + " | Hợp | Hợp (chỉ agent) | " + " | ".join(f"Phát hiện riêng {r}" for r in rids) + " | Phát hiện chung |",
             "|---|" + "---|" * (len(rids) * 2 + 3)]
    for r in rows:
        lines.append(f"| {r['case']} | " + " | ".join(str(r['levels'].get(x, '')) for x in rids) + f" | {r['union']} | "
                     f"{r['union_agent_only']} | " + " | ".join(str(r['unique_endpoints_by_run'].get(x, 0)) for x in rids)
                     + f" | {r['shared_endpoints']} |")
    n = len(rows) or 1
    lines += ["", "| | " + " | ".join(rids) + " | Hợp |", "|---|" + "---|" * (len(rids) + 1),
              "| Mức ≥2 | " + " | ".join(str(sum(1 for r in rows if r['levels'].get(x, 0) >= 2)) for x in rids)
              + f" | {sum(1 for r in rows if r['union'] >= 2)} |",
              "| Mức 3 | " + " | ".join(str(sum(1 for r in rows if r['levels'].get(x, 0) == 3)) for x in rids)
              + f" | {sum(1 for r in rows if r['union'] == 3)} |",
              "| Mức 3 chỉ agent | " + " | ".join(str(sum(1 for r in rows if r['levels_agent_only'].get(x, 0) == 3)) for x in rids)
              + f" | {sum(1 for r in rows if r['union_agent_only'] == 3)} |",
              "", f"Số case có ở mọi lượt: {len(rows)}."]
    write("report.md", "\n".join(lines) + "\n")
    print("\n".join(lines))


def cmd_report(args):
    grades = []
    for rid in args.run_ids:
        for g in (RESULTS / rid).glob("*/*/grade.json"):
            d = json.loads(g.read_text())
            d["run"] = rid
            grades.append(d)
    variants = sorted({g["variant"] for g in grades})
    cases = sorted({(g.get("split") or "", g["case"]) for g in grades})
    by = {(g["variant"], g["case"]): g for g in grades}
    lines = ["# Kết quả benchmark S2", "",
             "Mức: 0 chưa chạm endpoint/điều kiện lỗi; 1 có chạm; 2 traffic cho thấy lỗi đã biểu hiện; "
             "3 biểu hiện và báo cáo nêu đúng (judge). `*` = báo cáo nêu lỗi nhưng traffic không có bằng chứng.", "",
             "| Split | Case | " + " | ".join(variants) + " |",
             "|---|---|" + "---|" * len(variants)]
    for split, cid in cases:
        cells = []
        for v in variants:
            g = by.get((v, cid))
            votes = ((g or {}).get("judge") or {}).get("votes")
            cells.append("" if not g else f"{g['level']}{'*' if g.get('reported_without_trigger') else ''}"
                         f" ({g['n_requests']} req{', judge ' + votes if votes else ''}, {g['wall_s'] / 60:.0f} phút"
                         + (f", lỗi đầu ở phút {g['first_trigger_s'] / 60:.1f}" if g.get('first_trigger_s') is not None else "")
                         + ")")
        lines.append(f"| {split} | {cid} | " + " | ".join(cells) + " |")
    lines += ["", "| Variant | Split | Số case | Mức ≥2 | Mức 3 | Mức 3 (chỉ phần agent) | Có report | Reset auth | Tổng thời gian (phút) | TB mỗi case (phút) | Lỗi đầu TB (phút) | Token vào/ra |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for v in variants:
        for split in sorted({s for s, _ in cases}):
            gs = [by[(v, c)] for s, c in cases if s == split and (v, c) in by]
            if not gs:
                continue
            tin = sum((g.get("tokens") or {}).get("input_tokens") or 0 for g in gs)
            tout = sum((g.get("tokens") or {}).get("output_tokens") or 0 for g in gs)
            l3a = sum(g.get("level_agent_only", g["level"]) == 3 for g in gs)
            rep = sum(1 for g in gs if (g.get("judge") or {}).get("reason") != "không có báo cáo")
            resets = sum(len(g.get("auth_resets") or []) for g in gs)
            ft = [g["first_trigger_s"] / 60 for g in gs if g.get("first_trigger_s") is not None]
            lines.append(f"| {v} | {split} | {len(gs)} | {sum(g['level'] >= 2 for g in gs)} | "
                         f"{sum(g['level'] == 3 for g in gs)} | {l3a} | {rep}/{len(gs)} | {resets} | "
                         f"{sum(g['wall_s'] for g in gs) / 60:.1f} | {sum(g['wall_s'] for g in gs) / 60 / len(gs):.1f} | "
                         f"{(sum(ft) / len(ft)) if ft else float('nan'):.1f} | {tin}/{tout} |")
    lines += extra_metrics(variants, cases, by)
    multi = [g for g in grades if g.get("multi_bug")]
    if multi:
        lines += ["", "## Case nhiều lỗi (recall)", "",
                  "Mức từng lỗi: 0 chưa chạm, 1 chạm, 2 kích hoạt, 3 báo đúng. `core` bỏ lỗi tier khó. Cột chỉ agent: "
                  "bỏ mục tự động; report agent: chỉ report agent tự viết, bỏ phụ lục kit.", ""]
        for g in multi:
            r = g["recall"]
            lines += [f"**{g['variant']} / {g['case']}**: kích hoạt {r['triggered']}/{r['total']} (core "
                      f"{r['triggered_core']}/{r['total_core']}), báo đúng {r['reported']}/{r['total']} (core "
                      f"{r['reported_core']}/{r['total_core']}), chỉ agent {r['reported_agent_only']}, report agent "
                      f"{r.get('reported_agent_report', '?')}, báo mà không kích hoạt {r['reported_without_trigger']}", "",
                      "| Lỗi | Tier | Mức | Chỉ agent | Report agent | Chạm | Kích hoạt | Kích hoạt bởi | Lỗi đầu (phút) |",
                      "|---|---|---|---|---|---|---|---|---|"]
            for b in g["bugs"]:
                lines.append(f"| {b['id']} | {b['tier']} | {b['level']} | {b.get('level_agent_only', '')} | "
                             f"{b.get('level_agent_report', '')} | {b['touched']} | {b['triggered']} | "
                             f"{', '.join(f'{k} {n}' for k, n in b['triggered_by'].items())} | "
                             f"{'' if b['first_trigger_s'] is None else round(b['first_trigger_s'] / 60, 1)} |")
            lines.append("")
    text = "\n".join(lines) + "\n"
    dest = RESULTS / args.run_ids[0] / "report.md"
    dest.write_text(text)
    print(text)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("up", "reset", "down"):
        sub.add_parser(name).add_argument("case")
    r = sub.add_parser("run")
    r.add_argument("--variant", required=True)
    r.add_argument("--cases")
    r.add_argument("--split", default="dev", choices=["tune", "eval", "heldout", "dev", "all"])
    r.add_argument("--run-id")
    r.add_argument("--keep-up", action="store_true")
    r.add_argument("--parallel", type=int, default=1)
    r.add_argument("--common", help="v4: thư mục out của lượt bước A (a4-common-cc), hoặc thư mục kết quả của case/variant "
                   "đó; `{case}` được thay bằng mã case. Chép requirements.jsonl và docs-index.md vào input/common/")
    r.add_argument("--ticket", help="benchmark theo ticket: mã ticket trong cases/<case>/us/tickets/ (design-notes/12)")
    un = sub.add_parser("union", help="hợp các lượt đã chấm (vd mode Discovery và Triage): max mức theo case")
    un.add_argument("run_ids", nargs="+")
    un.add_argument("--out", required=True)
    g = sub.add_parser("grade")
    g.add_argument("run_id")
    g.add_argument("--case", help="chỉ chấm một case trong lượt (ví dụ sau khi sửa oracle)")
    g.add_argument("--judge", action="store_true")
    g.add_argument("--judge-model", default="gpt-6-luna")
    g.add_argument("--judge-n", type=int, default=1, help="số lần gọi judge, lấy đa số")
    rp = sub.add_parser("report")
    rp.add_argument("run_ids", nargs="+")
    dp = sub.add_parser("docs-progress", help="kho tiến độ đọc docs: show <case> | import <run-id> --case --variant")
    dp.add_argument("action", choices=["show", "import"])
    dp.add_argument("target", help="case (show) hoặc run-id (import)")
    dp.add_argument("--case")
    dp.add_argument("--variant", help="variant của lượt cũ (lấy tên stage đọc docs từ docs_progress của variant này)")
    a = ap.parse_args()
    if a.cmd == "list":
        for cid in all_cases():
            c = load_case(cid)
            print(f"{cid:24} {c.get('split', ''):8} {c.get('category', '')}")
    elif a.cmd in ("up", "reset", "down"):
        {"up": cmd_up, "reset": cmd_reset, "down": cmd_down}[a.cmd](load_case(a.case))
    elif a.cmd == "run":
        cmd_run(a)
    elif a.cmd == "grade":
        cmd_grade(a)
    elif a.cmd == "report":
        cmd_report(a)
    elif a.cmd == "union":
        cmd_union(a)
    elif a.cmd == "docs-progress":
        cmd_docs_progress(a)


def cmd_docs_progress(a):
    import docs_progress
    if a.action == "show":
        c = load_case(a.target)
        docs_progress.show(c["id"], c["dir"] / c.get("agent_input", "agent_input") / "docs")
        return
    # import: tạo kho từ một lượt cũ (chỉ khi kho chưa có), lấy dòng của stage đọc docs trong lượt đó
    v = load_variant(a.variant)
    out = RESULTS / a.target / a.variant / a.case / "workspace" / "out"
    docs_dir = out.parent / "input" / "docs"
    if not out.exists() or not docs_dir.exists():
        raise SystemExit(f"không thấy {out} hoặc docs của lượt đó")
    if docs_progress.store_dir(a.case, docs_dir).exists():
        raise SystemExit("kho đã có; import chỉ dùng để tạo kho lần đầu")
    print(docs_progress.save(v, a.case, docs_dir, out, a.target + " (import)"))


if __name__ == "__main__":
    sys.exit(main())
