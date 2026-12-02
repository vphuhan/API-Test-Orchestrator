"""Điều khiển môi trường của case: dựng và hạ service, proxy, reset nóng và đầy đủ, chờ health, tài khoản.

Tách từ runner cũ (`legacy/bench_legacy.py`), bỏ phần Mode 1 và nhiều variant. Một case = một compose project
(`bench-<case>`), một proxy (`bench-<case>-proxy`, alias `bench-target` trên mạng edge riêng) ghi traffic.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import yaml

BENCH = Path(__file__).resolve().parent.parent  # eval/
CASES = BENCH / "cases"
RESULTS = BENCH / "results"
PROXY_IMAGE = os.environ.get("BENCH_PROXY_IMAGE", "bench-proxy:1")
DEFAULT_PROXY_PORT = 18000
TARGET_HOST = "bench-target"  # tên host agent thấy (không lộ id case)
_print_lock = threading.Lock()


def load_case(cid):
    d = CASES / cid
    c = yaml.safe_load((d / "case.yaml").read_text())
    if parent := c.get("extends"):
        base = yaml.safe_load((CASES / parent / "case.yaml").read_text())
        c = {**base, **c}
    c["dir"] = d
    c.setdefault("accounts", [])
    c.setdefault("proxy_port", DEFAULT_PROXY_PORT)
    c["id"] = cid
    # Tiền tố `m2-` để không đụng stack của repo cũ (cùng case, cùng tên `bench-<case>`) khi chạy song song
    c["project"] = f"m2-{cid}"
    c["edge_net"] = f"m2-{cid}-edge"
    c["proxy_name"] = f"m2-{cid}-proxy"
    return c


def grade_case(cid):
    """ID dữ liệu chấm dùng chung. Case cũ hoặc lượt lưu chỉ có ledger giữ ID ban đầu."""
    path = CASES / cid / "case.yaml"
    if path.is_file():
        return yaml.safe_load(path.read_text()).get("grade_as", cid)
    return cid


def evidence_dir(results, name, cid):
    """Kết quả upstream/replay của case dùng chung dữ liệu có thêm thư mục riêng theo ID thực thi."""
    dest = results / name
    return dest / cid if grade_case(cid) != cid else dest


def main_checkout(root):
    """Tìm checkout chính để dùng dữ liệu cục bộ của repo trong Git worktree."""
    try:
        common = sh(["git", "-C", str(root), "rev-parse", "--git-common-dir"], capture=True, check=False)
    except OSError:
        return root
    return (root / common.stdout.strip()).resolve().parent if common.returncode == 0 else root


def spec_url_path(c):
    """Path để chụp spec qua proxy: `spec_path` của case nếu có (service phục vụ spec ở path riêng), ngược lại
    `<base_path>/<spec>`."""
    return c.get("spec_path") or f"{c.get('base_path', '')}/{c['spec']}"


def log(msg):
    tag = threading.current_thread().name
    tag = "" if tag == "MainThread" else f" {tag}"
    with _print_lock:
        print(f"[bench {dt.datetime.now():%H:%M:%S}{tag}] {msg}", flush=True)

def sh(cmd, check=True, capture=False, env=None, cwd=None, timeout=None):
    # stdin=DEVNULL: codex exec đọc stdin nếu stdin còn mở, khi chạy nền thì treo mãi (judge 18/11)
    r = subprocess.run(cmd, check=False, text=True, env=env, cwd=cwd, timeout=timeout, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None)
    if check and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {' '.join(map(str, cmd))}\n{r.stdout or ''}")
    return r

def compose(c, *args, **kw):
    return sh(["docker", "compose", "-p", c["project"], "-f", str(c["dir"] / c["env"]["compose"]), *args], **kw)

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
    if c.get("extends"):
        e["BENCH_COMPOSE"] = str(c["dir"] / c["env"]["compose"])
    return e

def run_hook(c, key):
    script = c["env"].get(key)
    if script:
        log(f"{c['id']}: {key} ({script})")
        sh(["bash", str(c["dir"] / script)], env=case_env(c), cwd=c["dir"])

class CaseBusy(SystemExit):
    pass


def case_lock(c, run_id):
    """F44: khóa theo case (flock không chờ) cho lượt dùng SUT, DB và proxy log chung. Giữ khi file còn mở;
    tự nhả khi tiến trình kết thúc. Trả file handle (caller giữ tới khi xong)."""
    import fcntl
    d = RESULTS / ".locks"
    d.mkdir(parents=True, exist_ok=True)
    fh = open(d / f"{c['id']}.lock", "a+")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.seek(0)
        holder = fh.read().strip() or "không rõ"
        fh.close()
        raise CaseBusy(f"case {c['id']} đang có lượt khác chạy ({holder}); chờ lượt đó xong, không chạy chồng (F44)")
    fh.seek(0)
    fh.truncate()
    fh.write(f"run {run_id}, pid {os.getpid()}, bắt đầu {dt.datetime.now().isoformat(timespec='seconds')}\n")
    fh.flush()
    return fh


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
