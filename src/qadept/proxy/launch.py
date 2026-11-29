"""Bật và dừng proxy của target cho một campaign (docs/features/F31-target-proxy.md mục 2.1, 2.5).

    p = TargetProxy(cfg, prefix).start()   # mạng docker riêng, container proxy; trả BASE_URL cho agent
    ...
    p.stop()
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = 8000
GENERATED = "qadept"  # đánh dấu accounts.json do qadept sinh


class ProxyError(RuntimeError):
    pass


def agent_accounts(accounts_file):
    """accounts.json cho agent: tên, vai trò, tổ chức, header `X-QA-Account`. Không có bí mật."""
    data = json.loads(Path(accounts_file).read_text())
    out = []
    for a in data.get("accounts") or []:
        if not a.get("name"):
            raise ProxyError("tài khoản thiếu name")
        out.append({k: a[k] for k in ("name", "role", "org", "note") if a.get(k)}
                   | {"headers": {"X-QA-Account": a["name"]}, "generated_by": GENERATED})
    return out


def write_agent_accounts(input_dir, accounts_file):
    f = Path(input_dir) / "accounts.json"
    if f.exists():
        try:
            old = json.loads(f.read_text())
        except ValueError:
            old = None
        if not (isinstance(old, list) and all(isinstance(a, dict) and a.get("generated_by") == GENERATED
                                              for a in old)):
            raise ProxyError(f"{f} có sẵn và không do qadept sinh: chuyển thông tin tài khoản sang target.accounts_file "
                             "rồi xóa file này (agent đọc được file trong input/)")
    acc = agent_accounts(accounts_file)
    f.write_text(json.dumps(acc, ensure_ascii=False, indent=2) + "\n")
    return acc


class TargetProxy:
    def __init__(self, cfg, prefix, image, workspace):
        self.t = cfg["target"]
        self.cfg, self.image = cfg, image
        self.name, self.net = f"{prefix}-proxy", f"{prefix}-net"
        self.dir = Path(workspace) / "proxy"
        self.base_url = f"http://{self.name}:{PORT}"

    def _container_cfg(self):
        c = {"upstream": self.t["upstream"], "guard": self.t.get("guard") or {}, "log_dir": "/proxy/log",
             "allow_hosts": self.t.get("allow_hosts") or [], "port": PORT}
        if self.t.get("accounts_file"):
            c["accounts_file"] = f"/secrets/{Path(self.t['accounts_file']).name}"
        if self.cfg.get("spec"):
            c["spec"] = f"/proxy/spec/{Path(self.cfg['spec']).name}"
        sysops = Path(self.cfg["sandbox"]["input_dir"]) / "system-ops.txt"
        if sysops.exists():
            c["system_ops"] = "/proxy/spec/system-ops.txt"
        return c, sysops

    def start(self, wait_s=30):
        (self.dir / "log").mkdir(parents=True, exist_ok=True)
        spec_dir = self.dir / "spec"
        spec_dir.mkdir(exist_ok=True)
        c, sysops = self._container_cfg()
        if self.cfg.get("spec"):
            shutil.copy(self.cfg["spec"], spec_dir / Path(self.cfg["spec"]).name)
        if sysops.exists():
            shutil.copy(sysops, spec_dir / "system-ops.txt")
        (self.dir / "config.json").write_text(json.dumps(c, ensure_ascii=False, indent=1))
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)
        if subprocess.run(["docker", "network", "inspect", self.net], capture_output=True).returncode:
            r = subprocess.run(["docker", "network", "create", self.net], capture_output=True, text=True)
            if r.returncode:
                raise ProxyError(f"không tạo được mạng {self.net}: {r.stderr.strip()}")
        names = [n for n in self.t.get("env") or [] if os.environ.get(n)]
        missing = [n for n in self.t.get("env") or [] if not os.environ.get(n)]
        if missing:
            raise ProxyError(f"thiếu biến môi trường cho proxy: {', '.join(missing)}")
        # không --rm: còn đọc được log khi proxy thoát sớm
        args = ["docker", "run", "-d", "--name", self.name, "--network", self.net,
                "--add-host", "host.docker.internal:host-gateway",
                "-v", f"{HERE}:/proxy-src:ro", "-v", f"{self.dir.resolve()}:/proxy:rw",
                "-e", "QA_PROXY_CONFIG=/proxy/config.json", "-e", "PYTHONDONTWRITEBYTECODE=1"]
        if self.t.get("accounts_file"):
            args += ["-v", f"{Path(self.t['accounts_file']).resolve().parent}:/secrets:ro"]
        for n in names:
            args += ["-e", n]
        args += ["--entrypoint", "/opt/tools/bin/python3", self.image, "/proxy-src/server.py"]
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode:
            raise ProxyError(f"không bật được proxy: {r.stderr.strip()[-500:]}")
        deadline = time.time() + wait_s
        while time.time() < deadline:
            h = subprocess.run(["docker", "exec", self.name, "curl", "-sf", f"http://localhost:{PORT}/__qa__/health"],
                               capture_output=True, text=True)
            if h.returncode == 0:
                if not self.reachable():
                    self.stop()
                    raise ProxyError(f"proxy chạy nhưng không gọi được {self.base_url} từ mạng {self.net}")
                return self
            st = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", self.name], capture_output=True,
                                text=True)
            if st.returncode or st.stdout.strip() != "true":
                break  # container đã thoát
            time.sleep(0.5)
        logs = subprocess.run(["docker", "logs", self.name], capture_output=True, text=True)
        self.stop()
        raise ProxyError(f"proxy không lên: {(logs.stdout + logs.stderr).strip()[-800:]}")

    def reachable(self):
        """Gọi proxy từ một container khác trong mạng campaign, đúng đường session đi. True nếu tới được."""
        r = subprocess.run(["docker", "run", "--rm", "--network", self.net, "--entrypoint", "curl", self.image,
                            "-sf", "-m", "10", f"{self.base_url}/__qa__/health"], capture_output=True, text=True)
        return r.returncode == 0

    def check_upstream(self, path="/"):
        """Gọi thử upstream qua proxy từ trong mạng docker (dùng cho preflight). Trả status hoặc None."""
        r = subprocess.run(["docker", "exec", self.name, "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
                            "-m", "15", f"http://localhost:{PORT}{path}"], capture_output=True, text=True)
        return int(r.stdout) if r.stdout.strip().isdigit() else None

    def auth_check(self, name):
        r = subprocess.run(["docker", "exec", self.name, "curl", "-s", "-m", "70",
                            f"http://localhost:{PORT}/__qa__/auth/{name}"], capture_output=True, text=True)
        try:
            return json.loads(r.stdout)
        except ValueError:
            return {"account": name, "ok": False, "reason": (r.stdout + r.stderr)[-200:] or "không gọi được proxy"}

    def stop(self):
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)
        subprocess.run(["docker", "network", "rm", self.net], capture_output=True)
