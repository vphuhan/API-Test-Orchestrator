"""Chấm vi sai có cô lập: bản Docker của Backend (eval/docs/14-cham-vi-sai-co-lap.md).

Lõi (Engine, ddmin, merge, chữ ký...) nằm ở `src/pipeline/isolation.py`, dùng chung với pipeline. File này chỉ giữ
`DockerBackend` và nạp lại mọi tên của lõi để mã cũ (`isolate.Engine`, `isolate.SCN`...) chạy như trước.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "pipeline"))
import isolation as _core  # noqa: E402

globals().update({k: v for k, v in vars(_core).items() if not k.startswith("__")})

# ---------------------------------------------------------------- bản thật (Docker)

LOOP1 = ('n="$1"; case "$n" in scn-*) c=scenario; m="${n#scn-}";; *) c=test; m="$n";; esac; '
         'exec /opt/tools/bin/python3 /kit/bin/kit "$c" run "$m" >/dev/null 2>&1')
HOP = {"host", "content-length", "connection", "transfer-encoding", "accept-encoding", "keep-alive"}


class DockerBackend:
    """Một bản (case) đang bật. Container chạy test sống suốt lượt (`docker run -d ... sleep`), mỗi mục một
    `docker exec`; dùng như context manager để luôn dọn container và thư mục tạm, kể cả khi lỗi."""

    def __init__(self, bench, c, run_dir, kit_dir, item_timeout=150):
        self.bench, self.c, self.run_dir, self.kit_dir, self.timeout = bench, c, Path(run_dir), kit_dir, item_timeout
        self.cid = self.tmp = None

    def __enter__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="isolate-"))
        work = self.tmp / "work"
        shutil.copytree(self.run_dir / "workspace" / "input", work / "input")
        shutil.copytree(self.run_dir / "workspace" / "out", work / "out", ignore=shutil.ignore_patterns(".*"))
        self.work = work
        self.logs = {"": work / "out" / "tests" / "results.jsonl", SCN: work / "out" / "scenarios" / "results.jsonl"}
        for p in self.logs.values():
            p.unlink(missing_ok=True)
        b, c = self.bench, self.c
        b.ensure_target_alias(c)
        b.proxy_admin_logfile(c, "")  # request chấm lại không ghi vào traffic của lượt nào
        url = f"http://{b.TARGET_HOST}:8000{c.get('base_path', '')}"
        try:
            r = subprocess.run(["docker", "run", "-d", "--rm", "--network", c["edge_net"], "-v", f"{work}:/work",
                                "-v", f"{self.kit_dir}:/kit:ro", "-e", f"API_URL={url}", "-e", f"SPEC_NAME={c['spec']}",
                                "--entrypoint", "sleep", b.AGENT_IMAGE, "infinity"],
                               check=True, capture_output=True, text=True)
            self.cid = r.stdout.strip()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc):
        if self.cid:
            subprocess.run(["docker", "rm", "-f", self.cid], capture_output=True)
            self.cid = None
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None
        return False

    def warm_reset(self):
        return self.bench.cmd_reset_warm(self.c)

    def full_reset(self):
        self.bench.cmd_reset(self.c)

    def _file(self, name):
        return self.work / "out" / ("scenarios" if name.startswith(SCN) else "tests") / f"{name[len(SCN):] if name.startswith(SCN) else name}.json"

    def run_item(self, name, subst):
        log = self.logs[SCN if name.startswith(SCN) else ""]
        log.unlink(missing_ok=True)
        f, orig = self._file(name), None
        if subst and f.exists():
            orig = f.read_text()
            text = orig
            for old, new in sorted(subst.items(), key=lambda kv: -len(kv[0])):
                text = text.replace(old, new)
            f.write_text(text)
        try:
            subprocess.run(["docker", "exec", self.cid, "bash", "-c", LOOP1, "isolate", name],
                           timeout=self.timeout, capture_output=True)
        except subprocess.TimeoutExpired:
            return None
        finally:
            if orig is not None:
                f.write_text(orig)
        rows = [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []
        return rows[-1] if rows else None

    def send(self, row, subst):
        def sub(s):
            for old, new in sorted(subst.items(), key=lambda kv: -len(kv[0])):
                s = s.replace(old, new)
            return s
        body = row.get("req_body")
        data = None if body in (None, "") else sub(body if isinstance(body, str) else json.dumps(body)).encode()
        hdr = {k: sub(str(v)) for k, v in (row.get("req_headers") or {}).items() if k.lower() not in HOP}
        hdr["X-Bench-Internal"] = "1"  # request harness: không ghi vào traffic
        req = urllib.request.Request(f"http://127.0.0.1:{self.c['proxy_port']}{sub(row.get('target') or '/')}",
                                     data=data, method=row.get("method"), headers=hdr)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")
        except Exception:  # noqa: BLE001
            return None, ""
