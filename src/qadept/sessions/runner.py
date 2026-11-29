"""Chạy một session trong container riêng (docs/tech/04-sessions-sandbox.md, docs/features/F06-session-runner.md).

Mỗi session: `docker run --rm --name qa-<session>` ở nền, stdout ghi vào out/agent-events.jsonl. Mode `claude` chạy
Claude Code headless; mode `fake` chạy fake_tester.py (không gọi model) để kiểm trọn luồng ở L1.
Bí mật chỉ truyền theo TÊN biến (`-e TÊN`); giá trị nằm trong môi trường của tiến trình docker, không nằm trong lệnh.
"""
import json
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..env.backend import SessionResult

PATH_IN = "/kit/bin:/opt/tools/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
DISALLOWED = ("WebFetch", "WebSearch")
FAKE_DIR = Path(__file__).resolve().parent


@dataclass
class SandboxConfig:
    image: str
    network: str
    base_url: str                      # URL service nhìn từ container (qua proxy)
    input_dir: Path                    # service.md, accounts.json, spec
    kit_dir: Path
    repo_dir: Optional[Path] = None
    docs_dir: Optional[Path] = None
    api_url: Optional[str] = None
    spec_name: str = "openapi.json"
    auth_args: list = field(default_factory=list)     # ["-e", "TÊN", ...]
    auth_env: dict = field(default_factory=dict)      # biến thêm vào môi trường của tiến trình docker
    secrets: list = field(default_factory=list)       # giá trị cần lọc khỏi output
    model: str = "claude-opus-5-5"
    effort: Optional[str] = "high"
    mode: str = "claude"               # claude | fake
    prompt: str = ""                   # prompt mặc định (mode claude)
    prompts: dict = field(default_factory=dict)       # prompt theo role (F15); thiếu role thì dùng `prompt`
    extra_env: dict = field(default_factory=dict)     # biến thêm cho container (không chứa bí mật)
    grace_seconds: int = 60
    name_prefix: str = "qa"            # tên container `<tiền tố>-<session>`; khác nhau giữa các workspace chạy cùng lúc
    extra_mounts: list = field(default_factory=list)  # F30: [(thư mục host, đường dẫn trong container)], chỉ đọc


def build_command(sb, spec):
    """Lệnh `docker run` cho một session. Tách riêng để kiểm ở L0."""
    name = f"{sb.name_prefix}-{spec.session_id}"
    minutes = float((spec.budget or {}).get("minutes", 20))
    mounts = [("task", spec.task_dir, "ro"), ("out", spec.out_dir, "rw"), ("input", sb.input_dir, "ro")]
    args = ["docker", "run", "--rm", "-i", "--name", name, "--network", sb.network, "-w", "/work"]
    for sub, host, mode in mounts:
        args += ["-v", f"{Path(host).resolve()}:/work/{sub}:{mode}"]
    if sb.repo_dir:
        args += ["-v", f"{Path(sb.repo_dir).resolve()}:/work/repo:ro"]
    if sb.docs_dir:
        args += ["-v", f"{Path(sb.docs_dir).resolve()}:/work/docs:ro"]
    for host, target in sb.extra_mounts:
        args += ["-v", f"{Path(host).resolve()}:{target}:ro"]
    args += ["-v", f"{Path(sb.kit_dir).resolve()}:/kit:ro"]
    if sb.mode == "fake":
        args += ["-v", f"{FAKE_DIR}:/fake:ro"]
    envs = {"BASE_URL": sb.base_url, "API_URL": sb.api_url or sb.base_url, "SPEC_NAME": sb.spec_name,
            "PATH": PATH_IN, "IS_SANDBOX": "1", "CLAUDE_CONFIG_DIR": "/work/out/.claude-home",
            "KIT_STAGE_DEADLINE": "/work/task/deadline"}  # `kit time` đọc hạn của task từ đây
    for k, v in {**envs, **sb.extra_env}.items():
        args += ["-e", f"{k}={v}"]
    args += list(sb.auth_args)
    secs = int(minutes * 60)
    if sb.mode == "fake":
        inner = f"timeout {secs} python3 /fake/fake_{spec.role}.py"
    else:
        cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", spec.model or sb.model,
               "--permission-mode", "bypassPermissions", "--disallowedTools", *DISALLOWED]
        if (spec.budget or {}).get("usd"):
            cmd += ["--max-budget-usd", str(spec.budget["usd"])]
        if sb.effort:
            cmd += ["--effort", sb.effort]
        inner = f"timeout {secs} " + " ".join(shlex.quote(x) for x in cmd)
    args += ["--entrypoint", "bash", sb.image, "-c", inner]
    return name, args


API_ERROR_MARKERS = ("API Error", "rate_limit", "overloaded", "authentication_error", "429", "401", "529")


def api_error(events_path):
    """Thông báo lỗi API model nếu session kết thúc vì lỗi API (không phải vì role làm sai). None nếu không có."""
    p = Path(events_path)
    if not p.exists():
        return None
    last = None
    for line in p.read_text(errors="replace").splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict) and o.get("type") == "result":
            last = o
    if last and last.get("is_error"):
        text = str(last.get("result") or last.get("subtype") or "")
        if any(m in text for m in API_ERROR_MARKERS):
            return text[:500]
    return None


def read_result(events_path):
    """(cost_usd, turns, subtype) từ dòng `result` cuối của stream-json."""
    cost, turns, sub = 0.0, None, None
    p = Path(events_path)
    if p.exists():
        for line in p.read_text(errors="replace").splitlines():
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if isinstance(o, dict) and o.get("type") == "result":
                cost = float(o.get("total_cost_usd") or 0.0)
                turns = o.get("num_turns")
                sub = o.get("subtype")
    return cost, turns, sub


def scrub(root, secrets):
    """Thay giá trị bí mật trong mọi file văn bản dưới root bằng <redacted>. Trả số file đã sửa."""
    secrets = [s for s in secrets if s and len(s) >= 8]
    n = 0
    if not secrets:
        return 0
    for f in Path(root).rglob("*"):
        if not f.is_file() or f.stat().st_size > 50_000_000:
            continue
        try:
            t = f.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        new = t
        for s in secrets:
            new = new.replace(s, "<redacted>")
        if new != t:
            f.write_text(new)
            n += 1
    return n


class DockerSessionHandle:
    def __init__(self, sb, spec, name, proc, events_path):
        self.sb, self.spec, self.name, self.proc, self.events = sb, spec, name, proc, events_path
        self.killed = False
        self._result = None

    def poll(self):
        return self.proc.poll() is not None

    def kill(self):
        self.killed = True
        subprocess.run(["docker", "kill", self.name], capture_output=True)
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def result(self):
        if self._result is None:
            if self.proc.poll() is None:
                self.proc.wait()
            self._fh.close()
            cost, turns, _ = read_result(self.events)
            scrub(self.spec.out_dir, self.sb.secrets)
            self._result = SessionResult(exit_code=self.proc.returncode, cost_usd=cost, turns=turns,
                                         error=api_error(self.events))
        return self._result


class DockerSessionBackend:
    def __init__(self, sandbox):
        self.sb = sandbox

    def kill_session(self, session_id):
        """Dừng container của session do tiến trình trước để lại (chạy tiếp sau khi bị dừng)."""
        for name in {f"{self.sb.name_prefix}-{session_id}", f"qa-{session_id}"}:  # cả tên kiểu cũ trước F15
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)

    def run_session(self, spec):
        import os
        import time
        name, args = build_command(self.sb, spec)
        minutes = float((spec.budget or {}).get("minutes", 20))
        Path(spec.task_dir).mkdir(parents=True, exist_ok=True)
        (Path(spec.task_dir) / "deadline").write_text(str(time.time() + minutes * 60))
        out = Path(spec.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "docker-command.txt").write_text(" ".join(shlex.quote(a) for a in args))
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        events = out / "agent-events.jsonl"
        fh = events.open("w")
        prompt = self.sb.prompts.get(spec.role, self.sb.prompt) if self.sb.mode == "claude" else ""
        proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=fh, stderr=subprocess.STDOUT, text=True,
                                env={**os.environ, **self.sb.auth_env})
        proc.stdin.write(prompt)
        proc.stdin.close()
        h = DockerSessionHandle(self.sb, spec, name, proc, events)
        h._fh = fh
        return h
