"""Tool container: chạy kit cho Verifier (và Scanner về sau) suốt một campaign (docs/features/F11-qadept-run.md)."""
import subprocess
from pathlib import Path

from ..sessions.runner import PATH_IN


class ToolContainer:
    def __init__(self, sandbox, workdir, name, reset_cmd=None):
        self.sb, self.name, self.reset_cmd = sandbox, name, reset_cmd
        self.work = Path(workdir)
        self.out_dir = self.work / "out"

    def start(self):
        self.out_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)
        sb = self.sb
        args = ["docker", "run", "-d", "--rm", "--name", self.name, "--network", sb.network, "-w", "/work",
                "-v", f"{Path(sb.input_dir).resolve()}:/work/input:ro",
                "-v", f"{self.out_dir.resolve()}:/work/out:rw",
                "-v", f"{Path(sb.kit_dir).resolve()}:/kit:ro",
                "-e", f"BASE_URL={sb.base_url}", "-e", f"API_URL={sb.api_url or sb.base_url}",
                "-e", f"SPEC_NAME={sb.spec_name}", "-e", f"PATH={PATH_IN}",
                "--entrypoint", "sleep", sb.image, "infinity"]
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"không bật được tool container: {r.stderr.strip()[-500:]}")
        return self

    def stop(self):
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)

    def sh(self, cmd, timeout=600):
        try:
            r = subprocess.run(["docker", "exec", "-w", "/work", self.name, "bash", "-c", cmd], capture_output=True,
                               text=True, timeout=timeout, stdin=subprocess.DEVNULL)
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            return 124, "timeout"

    def reset(self):
        """True hoặc False theo `reset_cmd`; None khi môi trường không reset được."""
        if not self.reset_cmd:
            return None
        return subprocess.run(self.reset_cmd, shell=True, capture_output=True).returncode == 0
