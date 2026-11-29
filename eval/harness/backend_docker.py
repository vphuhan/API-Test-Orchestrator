"""Backend Docker của pipeline (src/pipeline/backend.py) cho eval: một container agent sống suốt lượt.

Container chạy trên mạng edge của case, chỉ thấy proxy (alias `bench-target`). Mount:
  /work/input   service.md, accounts.json, openapi.json (chụp từ service lúc khởi động, request đánh dấu nội bộ)
  /work/out     đầu ra của agent (bind từ thư mục lượt)
  /work/repo    source của dự án, chỉ đọc (nếu bật)
  /kit          kit, chỉ đọc (nếu bật)
  /traffic      traffic.jsonl do proxy ghi, chỉ đọc
  /bench        deadline (host ghi trước mỗi phiên)
Không mount: eval/private, eval/cases/*/env, bản vá.

Phiên agent là `claude -p` chạy trong container (stream-json), nối tiếp bằng --resume. Xác thực: claude_local.docker_auth
(relay hoặc biến môi trường), chỉ truyền tên biến.
"""
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import claude_local
import env

AGENT_IMAGE = os.environ.get("BENCH_AGENT_IMAGE", "bench-agent:3")
PATH_IN = "/kit/bin:/opt/tools/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
DISALLOWED = ("WebFetch", "WebSearch")


class DockerBackend:
    def __init__(self, c, run_dir, kit_dir=None, repo_dir=None, model="claude-opus-5-5", effort="high", max_usd=15.0,
                 image=AGENT_IMAGE, service_md=None, auth=True):
        self.c, self.run_dir = c, Path(run_dir)
        self.kit_dir, self.repo_dir = kit_dir, repo_dir
        self.model, self.effort, self.max_usd, self.image = model, effort, max_usd, image
        self.service_md = service_md
        self.auth = auth  # False: không cấp xác thực model (kiểm môi trường, 0 token)
        self.work = self.run_dir / "workspace"
        self.out_dir = self.work / "out"
        self.bench = self.run_dir / "_bench"
        self.name = f"m2-agent-{c['id']}"
        self.sid = None
        self.n_agent = 0
        self.secrets = []

    # ---- vòng đời
    def __enter__(self):
        c = self.c
        for d in (self.work / "input", self.out_dir, self.bench):
            d.mkdir(parents=True, exist_ok=True)
        if self.service_md:
            shutil.copy(self.service_md, self.work / "input" / "service.md")
        env.neutralize_input(self.work / "input", c)
        (self.work / "input" / "accounts.json").write_text(json.dumps(c.get("accounts", []), ensure_ascii=False, indent=2))
        self._fetch_spec()
        rel = os.path.relpath(self.run_dir / "traffic.jsonl", env.RESULTS)
        env.proxy_admin_logfile(c, rel)
        (self.run_dir / "traffic.jsonl").touch()
        env.ensure_target_alias(c)
        base = f"http://{env.TARGET_HOST}:8000"
        args, add, self.secrets = claude_local.docker_auth(os.environ, self.model) if self.auth else ([], {}, [])
        mounts = ["-v", f"{self.work}:/work", "-v", f"{self.bench}:/bench:ro",
                  "-v", f"{self.run_dir / 'traffic.jsonl'}:/traffic/traffic.jsonl:ro"]
        if self.repo_dir:
            mounts += ["-v", f"{Path(self.repo_dir).resolve()}:/work/repo:ro"]
        if self.kit_dir:
            mounts += ["-v", f"{Path(self.kit_dir).resolve()}:/kit:ro"]
        envs = ["-e", f"BASE_URL={base}", "-e", f"API_URL={base}{c.get('base_path', '')}", "-e", f"SPEC_NAME={c['spec']}",
                "-e", f"PATH={PATH_IN}", "-e", "IS_SANDBOX=1", "-e", "CLAUDE_CONFIG_DIR=/work/.claude-home"]
        env.sh(["docker", "rm", "-f", self.name], check=False, capture=True)
        cmd = ["docker", "run", "-d", "--rm", "--name", self.name, "--network", c["edge_net"], *mounts, *envs, *args,
               "--entrypoint", "sleep", self.image, "infinity"]
        (self.run_dir / "docker-command.txt").write_text(" ".join(cmd))
        env.sh(cmd, env={**os.environ, **add} if add else None, capture=True)
        return self

    def __exit__(self, *exc):
        env.sh(["docker", "rm", "-f", self.name], check=False, capture=True)
        env.proxy_admin_logfile(self.c, "")
        n = claude_local.scrub(self.run_dir, self.secrets)
        env.log(f"scrub: {n} file có token đã được xóa" if n else "scrub: không file nào chứa token")
        return False

    def _fetch_spec(self):
        """Chụp /openapi.json của service vào input (kit cần file cục bộ). Request đánh dấu nội bộ nên không vào traffic."""
        c = self.c
        url = f"http://127.0.0.1:{c['proxy_port']}{env.spec_url_path(c)}"
        h = {"X-Bench-Internal": "1", **((c.get("accounts") or [{}])[0].get("headers") or {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
                (self.work / "input" / c["spec"]).write_bytes(r.read())
        except Exception as e:  # noqa: BLE001
            local = c["dir"] / c.get("agent_input", "agent_input") / c["spec"]
            if local.exists():
                shutil.copy(local, self.work / "input" / c["spec"])
                env.log(f"không lấy được spec ({e!r}); dùng bản chụp trong agent_input")
            else:
                env.log(f"không lấy được spec ({e!r}); agent tự gọi {c['spec']} hoặc dựng từ route trong source")

    # ---- giao diện Backend của pipeline
    def sh(self, cmd, timeout=600):
        try:
            r = subprocess.run(["docker", "exec", "-w", "/work", self.name, "bash", "-c", cmd], capture_output=True,
                               text=True, timeout=timeout, stdin=subprocess.DEVNULL)
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            return 124, "timeout"

    def reset(self, warm=True):
        c = self.c
        if warm and env.cmd_reset_warm(c):
            return True
        try:
            env.cmd_reset(c)
            return True
        except SystemExit:
            return False

    def agent(self, prompt, minutes, resume=False, model=None, fresh=False):
        self.n_agent += 1
        n = self.n_agent
        (self.bench / "deadline").write_text(str(time.time() + minutes * 60))
        cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", model or self.model,
               "--permission-mode", "bypassPermissions", "--disallowedTools", *DISALLOWED,
               "--max-budget-usd", str(self.max_usd)]
        if self.effort:
            cmd += ["--effort", self.effort]
        if resume and self.sid and not fresh:
            cmd += ["--resume", self.sid]
        inner = f"timeout {int(minutes * 60)} " + " ".join(_q(x) for x in cmd)
        ev = self.out_dir / f"agent-events-{n}.jsonl"
        sid, last = None, ""
        with ev.open("w") as fh:
            p = subprocess.Popen(["docker", "exec", "-i", "-w", "/work", self.name, "bash", "-c", inner], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            p.stdin.write(prompt)
            p.stdin.close()
            for line in p.stdout:
                fh.write(line)
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                sid = sid or o.get("session_id")
                if o.get("type") == "result":
                    last = o.get("result") or last
            rc = p.wait()
        (self.out_dir / f"last-message-{n}.md").write_text(last)
        if not fresh and sid:
            self.sid = sid
        return rc


def _q(s):
    import shlex
    return shlex.quote(str(s))
