"""Thao tác của UI cho cả pipeline (docs/features/F48-ui-pipeline.md): cấu hình, preflight, tiến độ, inbox, chạy
campaign, trợ lý (intake). Mọi lệnh tốn token chạy đúng lệnh CLI trong tiến trình con, như người gõ ở terminal."""
import datetime as dt
import io
import json
import os
import signal
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

from ..ledger import Ledger

QUICK = {"trạng thái", "tiến độ", "status", "progress", "chi phí", "cost"}


class Ops:
    def __init__(self, cfg_path):
        self.cfg_path = Path(cfg_path).resolve()

    # ---- cấu hình
    def cfg(self):
        from ..cli import load_config
        return load_config(self.cfg_path)

    @property
    def ws(self):
        return Path(self.cfg()["workspace"])

    def config(self):
        text = self.cfg_path.read_text()
        try:
            c = self.cfg()
            err = None
        except Exception as e:  # noqa: BLE001
            c, err = {}, str(e)
        t = c.get("target") or {}
        b = c.get("budget") or {}
        return {"path": str(self.cfg_path), "format": "yaml" if self.cfg_path.suffix in (".yaml", ".yml") else "json",
                "text": text, "error": err,
                "summary": {"department": c.get("department"), "mode": c.get("mode"), "areas": c.get("areas"),
                            "aspects": c.get("aspects"), "spec": c.get("spec"),
                            "repos": (c.get("sources") or {}).get("repos") or c.get("sandbox", {}).get("repo_dir"),
                            "docs": (c.get("sources") or {}).get("docs") or c.get("sandbox", {}).get("docs_dir"),
                            "target": t.get("upstream"), "accounts_file": t.get("accounts_file"),
                            "write_scope": (t.get("guard") or {}).get("write_scope"),
                            "hard_usd": b.get("hard_usd"), "soft_usd": b.get("soft_usd"),
                            "max_parallel": b.get("max_parallel"), "autonomy": c.get("autonomy"),
                            "models": {"default": (c.get("sandbox") or {}).get("model"), **(c.get("role_models") or {})},
                            "health": (c.get("health") or {}).get("url")}}

    def save_config(self, text):
        """Ghi cấu hình sau khi kiểm nạp được; sai thì không ghi. Giữ bản cũ ở `<file>.bak`."""
        from ..cli import ConfigError, load_config
        tmp = self.cfg_path.with_name(self.cfg_path.stem + ".ui-check" + self.cfg_path.suffix)
        tmp.write_text(text)
        try:
            load_config(tmp)
        except ConfigError as e:
            tmp.unlink()
            raise ValueError(f"cấu hình chưa hợp lệ: {e}")
        tmp.unlink()
        self.cfg_path.with_name(self.cfg_path.name + ".bak").write_text(self.cfg_path.read_text())
        self.cfg_path.write_text(text)
        return {"saved": str(self.cfg_path)}

    def preflight(self):
        from ..preflight import check
        lines = []
        buf = io.StringIO()
        with redirect_stdout(buf):
            res = check(self.cfg(), out=lines.append)
        items = []
        for ln in lines + buf.getvalue().splitlines():
            lvl = ln[1:5].strip() if ln.startswith("[") else ("head" if ln.startswith(("===", "---")) else "info")
            items.append({"level": lvl, "text": ln})
        return {"items": items, "result": list(res) if isinstance(res, tuple) else res}

    # ---- tiến độ
    def progress(self, campaign=None):
        from ..report.coverage import coverage, default_traffic
        from ..report.cost import cost
        led = Ledger(self.ws / "ledger.db")
        try:
            row = led.one("SELECT id FROM campaigns WHERE id = ?", (campaign,)) if campaign else led.one(
                "SELECT id FROM campaigns ORDER BY started DESC")
            if not row:
                return {"campaign": None}
            cid = row["id"]
            cv = coverage(led, cid, default_traffic(self.ws))
            cs = cost(led, cid)
            b = self.cfg().get("budget") or {}
            marks = [json.loads(r["payload"]) for r in led.query(
                "SELECT payload FROM events WHERE kind IN ('budget.checkpoint', 'budget.soft_cap') AND campaign = ? "
                "ORDER BY seq", (cid,))]
            env = led.query("SELECT kind, ts FROM events WHERE campaign = ? AND kind IN "
                            "('circuit.opened', 'circuit.closed', 'campaign.paused', 'task.lease_expired') "
                            "ORDER BY seq DESC LIMIT 20", (cid,))
            return {"campaign": cid, "coverage": {k: cv[k] for k in ("matrix", "op_total", "op_2xx", "op_concluded")},
                    "gaps": [op for op, o in cv["ops"].items() if not o["concluded"]][:40],
                    "cost": cs, "hard_usd": b.get("hard_usd"), "soft_usd": b.get("soft_usd"), "marks": marks,
                    "env": env}
        finally:
            led.close()

    # ---- inbox
    def inbox(self):
        from ..human import inbox
        led = Ledger(self.ws / "ledger.db")
        try:
            return inbox.items(led)
        finally:
            led.close()

    def inbox_add(self, text, by="ui"):
        from ..human import inbox
        led = Ledger(self.ws / "ledger.db")
        try:
            return {"id": inbox.add(led, text, by)}
        finally:
            led.close()

    # ---- chạy
    def _job_file(self, name):
        d = self.ws / "ui"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{name}.json"

    def _spawn(self, name, args):
        cur = self.job(name)
        if cur.get("running"):
            raise ValueError(f"đang có {name} chạy (pid {cur['pid']}); dừng trước khi chạy mới")
        log = self.ws / "ui" / f"{name}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, "-m", "qadept", *args, "--config", str(self.cfg_path)]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2]) + os.pathsep + env.get("PYTHONPATH", "")
        fh = open(log, "w")
        p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=str(self.cfg_path.parent), env=env,
                             start_new_session=True)
        info = {"pid": p.pid, "cmd": cmd[2:], "started": dt.datetime.now().isoformat(timespec="seconds"),
                "log": str(log)}
        self._job_file(name).write_text(json.dumps(info, ensure_ascii=False))
        return info

    def job(self, name):
        f = self._job_file(name)
        if not f.exists():
            return {"running": False}
        info = json.loads(f.read_text())
        try:
            os.kill(info["pid"], 0)
            pid, rc = os.waitpid(info["pid"], os.WNOHANG)   # tiến trình con của server: thu hồi khi đã xong
            info["running"] = pid == 0
        except ChildProcessError:
            info["running"] = _alive(info["pid"])
        except (ProcessLookupError, OSError):
            info["running"] = False
        log = Path(info.get("log") or "")
        info["tail"] = log.read_text(errors="replace").splitlines()[-60:] if info.get("log") and log.is_file() else []
        return info

    def run(self, body):
        """`mode`: new (mục tiêu), resume, request (yêu cầu cho run mới), inbox (lấy yêu cầu cũ nhất)."""
        mode = (body or {}).get("mode") or "resume"
        if mode == "new":
            goal = (body.get("goal") or "").strip()
            if not goal:
                raise ValueError("cần mục tiêu cho campaign mới")
            args = ["run", "--new", goal]
        elif mode == "request":
            req = (body.get("request") or "").strip()
            if not req:
                raise ValueError("cần yêu cầu cho run mới")
            args = ["run", "--request", req]
        elif mode == "inbox":
            args = ["run", "--from-inbox"]
        else:
            args = ["run"]
        return self._spawn("run", args)

    def stop(self, name="run"):
        info = self.job(name)
        if not info.get("running"):
            return {"stopped": False, "reason": "không có tiến trình đang chạy"}
        os.killpg(os.getpgid(info["pid"]), signal.SIGTERM)   # cli bắt SIGTERM, kết thúc gọn rồi ghi report
        return {"stopped": True, "pid": info["pid"]}

    # ---- trợ lý
    def _chat_file(self):
        f = self.ws / "ui" / "chat.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        return f

    def _chat_add(self, role, text, **extra):
        rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "role": role, "text": text, **extra}
        with self._chat_file().open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def chat(self):
        f = self._chat_file()
        msgs = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []
        job = self.job("intake")
        if not job.get("running") and job.get("pid") and not any(m.get("done_pid") == job["pid"] for m in msgs):
            msgs.append(self._intake_result(job))
        return {"messages": msgs[-80:], "busy": bool(job.get("running"))}

    def _intake_result(self, job):
        from ..roles import intake
        led = Ledger(self.ws / "ledger.db")
        try:
            bs = intake.briefs(led)
        finally:
            led.close()
        if not bs:
            return self._chat_add("assistant", "Intake không ra được test brief. Xem log ở màn Chạy.", done_pid=job["pid"])
        bid, b = max(bs.items(), key=lambda kv: kv[0])
        br = b["brief"]
        lines = [f"Test brief {bid} ({b['status']}): {br.get('intent') or ''}".strip()]
        areas = (br.get("scope") or {}).get("areas") or []
        if areas:
            lines.append("Area: " + ", ".join(str(a) for a in areas))
        if br.get("rules"):
            lines.append("Luật cần kiểm: " + "; ".join(r.get("text", "") for r in br["rules"][:6]))
        if br.get("out_of_scope"):
            lines.append("Không kiểm: " + "; ".join(str(x) for x in br["out_of_scope"][:4]))
        if br.get("questions"):
            lines.append("Câu hỏi cho anh: " + "; ".join(str(q) for q in br["questions"][:5]))
        return self._chat_add("assistant", "\n".join(lines), done_pid=job["pid"], brief=bid, brief_status=b["status"])

    def chat_send(self, text):
        text = (text or "").strip()
        if not text:
            raise ValueError("tin nhắn rỗng")
        self._chat_add("user", text)
        if text.lower() in QUICK:   # câu hỏi về trạng thái: trả lời từ ledger, 0 token
            p = self.progress()
            if not p.get("campaign"):
                return self._chat_add("assistant", "Chưa có campaign nào.")
            c, cv = p["cost"], p["coverage"]
            return self._chat_add("assistant", f"Campaign {p['campaign']}: {c['total_usd']:.2f} USD, "
                                               f"{c['concluded_units']} unit đã kết luận, {c['accepted_findings']} finding "
                                               f"được chấp nhận; {cv['op_concluded']}/{cv['op_total']} operation có kết luận.")
        job = self._spawn("intake", ["intake", text])
        return self._chat_add("system", "Đang gửi yêu cầu cho intake (một session LLM, tốn token); kết quả hiện ở đây "
                                        "khi xong.", pid=job["pid"])


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
