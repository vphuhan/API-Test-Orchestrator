"""Dispatcher tuần tự của W0 (docs/features/F07-dispatcher.md, docs/tech/00-overview.md mục 2).

    d = Dispatcher(ledger, backend, DispatchConfig(campaign="c1", workspace=Path("ws")))
    d.run()          # chạy tới khi campaign kết thúc
    d.step()         # một vòng, dùng trong test

Chỉ tiến trình này ghi ledger. Mỗi lúc một session (song song để W3).
"""
import datetime as dt
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..env.backend import SessionSpec
from ..ledger.ingest import ingest_tester
from ..roles import analyst, clarify, cross, followup, manager, reviewer
from ..roles.tester import build_task, write_task_dir
from . import queue, rework

ACTOR = "dispatcher"


@dataclass
class DispatchConfig:
    campaign: str
    workspace: Path
    task_units: int = 8
    task_budget: dict = field(default_factory=lambda: {"usd": 2.0, "minutes": 20})
    lease_grace_minutes: float = 5.0
    max_attempts: int = 3
    hard_usd: float = 100.0
    model: str = None
    poll_seconds: float = 5.0
    review: bool = False             # F15: giao task Reviewer cho finding verified khi hết việc Tester
    review_batch: int = 10
    review_budget: dict = field(default_factory=lambda: {"usd": 1.0, "minutes": 10})
    mounts: tuple = ()               # (thư mục host, đường dẫn trong container) cho bằng chứng của Reviewer
    review_passed_sample: float = 0.0  # F15: tỷ lệ unit passed mỗi area đưa Reviewer rà (arch/09 mục 3.3)
    review_reopen_weak: bool = True    # test của unit passed bị chê yếu thì unit về ready
    reopen_returned: bool = False      # finding bị Verifier hoặc Reviewer trả về: unit về ready một lần (rework.py)
    role_models: dict = field(default_factory=dict)  # model theo role; thiếu role thì dùng `model`
    analyst: bool = False            # F13: task Analyst cho area chưa có area map, giao trước Tester
    analyst_budget: dict = field(default_factory=lambda: {"usd": 2.0, "minutes": 15})
    analyst_roots: dict = field(default_factory=dict)  # {"repo"|"input"|"docs": thư mục host} để kiểm câu trích
    department: str = "d"
    analyze_only: bool = False       # F30: chỉ task Analyst; campaign xong khi mọi area đã map
    areas: tuple = None              # F30: campaign chỉ làm trong các area này (None: mọi area trong ledger)
    analyst_aspects: tuple = ("K3", "K4", "K5", "K6", "K7")  # F34: aspect Analyst được sinh
    max_parallel: int = 1            # F21: số session chạy cùng lúc
    end_hook: object = None          # F18: gọi một lần khi hết việc, trước khi kết thúc; trả số unit mới
    analyst_followup: bool = False   # F40: Analyst vòng hai cho area Tester đã xong
    clarify: bool = False            # F46: Tester hỏi, Analyst trả lời câu hỏi về expectation mơ hồ
    clarify_batch_min: int = 6       # F46: số câu mở để giao Analyst trước khi Tester xong area
    health: object = None            # F20: CircuitBreaker; mở thì không giao task cần service
    soft_usd: float = None           # F22: soft cap; chạm thì báo người (mức C), chỉ làm tiếp unit rủi ro cao
    checkpoints: tuple = (0.25, 0.5, 0.75)  # F22: mốc theo hard_usd; mỗi mốc ghi event và gọi checkpoint_hook
    checkpoint_hook: object = None   # F22: hàm(led, campaign, pct) dựng progress report (F24)
    autonomy: dict = None            # F23: {loại decision: A|B|C|D}; None thì theo mặc định
    cross_area: bool = False         # F29: task Analyst xuyên area khi mọi area đã có area map
    manager: bool = False            # F22: Manager LLM ở mốc 50%, 75%: thứ tự ưu tiên area cho phần còn lại
    background: object = None        # F50: việc nền (Scanner): `tick(led)` nạp kết quả, `busy`, `pending`


def _iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat(timespec="seconds")


def _parse(s):
    return dt.datetime.fromisoformat(s).timestamp()


class Dispatcher:
    def __init__(self, ledger, backend, config, clock=time.time, verifier=None):
        self.led, self.be, self.cfg, self.clock = ledger, backend, config, clock
        self.verifier = verifier  # F09: chạy lại finding draft khi không có session nào chạy
        self.running = {}  # session_id -> {"handle", "task": task.json dict, "out": Path}
        self._pause = None  # lý do tạm dừng (lỗi API model); campaign chạy tiếp bằng `qadept run`
        self._orphans_done = False

    # ---- tiện ích
    def _append(self, kind, payload, attempt=None):
        return self.led.append(kind, ACTOR, payload, attempt=attempt, campaign=self.cfg.campaign)

    def spent_usd(self):
        """Chi phí tính vào trần `hard_usd`. F45: từ run thứ hai chỉ tính session của run hiện tại (trần theo run)."""
        from .. import runs as runmod
        run = runmod.current(self.led, self.cfg.campaign)
        since = run["seq"] if run and run["id"] != "r01" else 0
        r = self.led.one("SELECT COALESCE(SUM(s.cost_usd), 0) AS usd FROM sessions s JOIN tasks t ON s.task = t.id "
                         "JOIN events e ON e.kind = 'session.started' AND e.ref = s.id "
                         "WHERE t.campaign = ? AND e.seq > ?", (self.cfg.campaign, since))
        return r["usd"]

    def campaign_status(self):
        r = self.led.one("SELECT status FROM campaigns WHERE id = ?", (self.cfg.campaign,))
        return r and r["status"]

    # ---- 0. session của tiến trình trước
    def _recover_orphans(self):
        for t in self.led.query("SELECT * FROM tasks WHERE campaign = ? AND status = 'in_progress'", (self.cfg.campaign,)):
            if t["session"] not in self.running:
                if t["session"] and hasattr(self.be, "kill_session"):
                    self.be.kill_session(t["session"])  # container cũ có thể còn chạy
                row = t["session"] and self.led.one("SELECT ended FROM sessions WHERE id = ?", (t["session"],))
                if row and row["ended"] is None:
                    self._append("session.ended", {"id": t["session"], "exit_code": None,
                                                   "note": "tiến trình trước dừng giữa chừng"})
                self._expire(t, reason="tiến trình trước dừng giữa chừng")
        self._orphans_done = True

    # ---- 1. thu session đã xong
    def _collect(self):
        for sid, r in list(self.running.items()):
            if not r["handle"].poll():
                continue
            del self.running[sid]
            res = r["handle"].result()
            self._append("session.ended", {"id": sid, "exit_code": res.exit_code, "cost_usd": res.cost_usd,
                                           "turns": res.turns, "limited_until": res.limited_until})
            task = r["task"]
            if res.error and not (Path(r["out"]) / "task-result.json").exists():
                # model không trả lời (429, 401...): không phải lỗi của tester; trả task về và tạm dừng campaign
                self._append("task.lease_expired", {"id": task["task_id"], "reason": f"lỗi API: {res.error}"},
                             attempt=task["attempt"])
                self._release_unconcluded(task["task_id"])
                self._pause = f"lỗi API model: {res.error}"
                continue
            if task.get("role") == reviewer.ROLE:
                ing = reviewer.ingest_reviewer(self.led, task, r["out"], actor="ingest",
                                               reopen_weak=self.cfg.review_reopen_weak)
            elif task.get("role") == manager.ROLE:
                ing = manager.ingest_manager(self.led, task, r["out"], actor="ingest")
            elif task.get("role") == clarify.ROLE:
                ing = clarify.ingest_clarify(self.led, task, r["out"], self.cfg.analyst_roots, actor="ingest")
            elif task.get("role") in (analyst.ROLE, followup.ROLE, cross.ROLE):
                ing = analyst.ingest_analyst(self.led, task, r["out"], self.cfg.analyst_roots, self.cfg.department,
                                             Path(self.cfg.workspace) / "area-maps", actor="ingest",
                                             followup=task.get("role") in (followup.ROLE, cross.ROLE))
            else:
                ing = ingest_tester(self.led, task, r["out"], actor="ingest")
                h = self.cfg.health
                if h is not None and h.opened_at is not None and h.opened_at >= r.get("started", 0) - 1:
                    self._env_requeue(task)   # F20: kết quả trong lúc service hỏng không dùng làm kết luận
            if ing.get("stale"):
                continue
            if ing["ok"]:
                self._append("task.completed", {"id": task["task_id"], "summary": {k: ing[k] for k in
                                                                                     ("units", "tests", "findings")}},
                             attempt=task["attempt"])
                self._release_unconcluded(task["task_id"])
            else:
                # unit giữ in_progress: task sẽ được giao lại với attempt mới, hoặc hết lượt thì thành inconclusive
                self._append("task.failed", {"id": task["task_id"], "reason": "; ".join(ing["errors"])[:2000],
                                             "exit_code": res.exit_code}, attempt=task["attempt"])

    def _env_requeue(self, task):
        """F20: unit đã kết luận trong task chạy lúc breaker mở về ready, lý do môi trường."""
        for u in task.get("units") or []:
            uid = u["id"] if isinstance(u, dict) else u
            row = self.led.one("SELECT status FROM units WHERE id = ?", (uid,))
            if row and row["status"] in ("passed", "defect", "inconclusive", "blocked"):
                self._append("unit.requeued", {"id": uid, "reason": "không kết luận: môi trường (circuit breaker mở)"})

    def _release_unconcluded(self, task_id):
        """Task xong mà còn unit chưa kết luận: trả unit về ready để gom vào task mới."""
        t = self.led.one("SELECT units FROM tasks WHERE id = ?", (task_id,))
        for uid in json.loads(t["units"] or "[]"):
            u = self.led.one("SELECT status FROM units WHERE id = ?", (uid,))
            if u and u["status"] == "in_progress":
                self._append("unit.status", {"id": uid, "status": "ready"})

    # ---- 2. hết lease
    def _expire(self, t, reason="hết lease"):
        r = self.running.pop(t["session"], None)
        if r:
            r["handle"].kill()
            res = r["handle"].result()
            self._append("session.ended", {"id": t["session"], "exit_code": res.exit_code, "cost_usd": res.cost_usd,
                                           "turns": res.turns})
        self._append("task.lease_expired", {"id": t["id"], "reason": reason}, attempt=t["attempt"])

    def _check_leases(self):
        now = self.clock()
        for t in self.led.query("SELECT * FROM tasks WHERE campaign = ? AND status = 'in_progress'", (self.cfg.campaign,)):
            if t["lease_until"] and _parse(t["lease_until"]) < now:
                self._expire(t)

    # ---- 3. hết lượt thử
    def _exhausted(self):
        for t in self.led.query("SELECT * FROM tasks WHERE campaign = ? AND status IN ('failed', 'ready') "
                                "AND attempt >= ?", (self.cfg.campaign, self.cfg.max_attempts)):
            for uid in json.loads(t["units"] or "[]"):
                u = self.led.one("SELECT status FROM units WHERE id = ?", (uid,))
                if u and u["status"] in ("ready", "in_progress"):
                    self._append("unit.concluded", {"id": uid, "task": t["id"], "status": "inconclusive",
                                                    "reason_code": "session_error",
                                                    "note": f"hết {self.cfg.max_attempts} lượt thử"},
                                 attempt=t["attempt"])
            self._append("task.failed", {"id": t["id"], "reason": "hết lượt thử", "exhausted": True},
                         attempt=t["attempt"])

    # ---- 5. giao việc
    def _eligible(self):
        """Task kế tiếp được giao (F21): như `queue.next_task`, nhưng khi có Analyst thì task Tester của area chưa có
        area map phải chờ task Analyst của area đó xong."""
        rows = self.led.query("SELECT * FROM tasks WHERE campaign = ? AND (status = 'ready' OR (status = 'failed' AND "
                              "attempt < ?)) ORDER BY CASE role WHEN 'analyst' THEN 0 WHEN 'analyst_followup' THEN 0 "
                              "WHEN 'analyst_clarify' THEN 0 WHEN 'analyst_cross' THEN 0 WHEN 'manager' THEN 0 "
                              "WHEN 'tester' THEN 1 ELSE 2 END, id",
                              (self.cfg.campaign, self.cfg.max_attempts))
        if self.cfg.soft_usd and self._soft_hit() and self._budget_gate():  # F23 mức D: chờ người, không Tester
            rows = [t for t in rows if t["role"] != "tester"]
        if self.cfg.soft_usd and self._soft_hit():  # F22: sau soft cap chỉ Tester có unit rủi ro cao
            keep = []
            for t in rows:
                if t["role"] == "tester":
                    ids = json.loads(t["units"] or "[]")
                    if not ids or not self.led.one(f"SELECT 1 AS x FROM units WHERE risk = 'high' AND id IN "
                                                   f"({','.join('?' * len(ids))})", ids):
                        continue
                keep.append(t)
            rows = keep
        if self.cfg.health is not None and self.cfg.health.open:  # F20: chỉ việc không cần service
            from ..env.health import SERVICE_ROLES
            rows = [t for t in rows if t["role"] not in SERVICE_ROLES]
        plan = manager.latest_plan(self.led, self.cfg.campaign) if self.cfg.manager else None
        if plan:  # F22: task Tester theo kế hoạch Manager; area bị pause không giao thêm
            rows = sorted(rows, key=lambda t: manager.order_key(self.led, plan, t))
            rows = [t for t in rows if not manager.order_key(self.led, plan, t)[0]]
        if not rows or self.cfg.max_parallel <= 1:
            return rows[0] if rows else None
        pending_areas = set()
        # chỉ Analyst còn có thể chạy (chưa xong, chưa hết lượt): Analyst hỏng hẳn thì Tester làm không có area map
        for t in self.led.query("SELECT units FROM tasks WHERE campaign = ? AND role = 'analyst' AND (status IN "
                                "('ready', 'in_progress') OR (status = 'failed' AND attempt < ?))",
                                (self.cfg.campaign, self.cfg.max_attempts)):
            pending_areas.update(json.loads(t["units"] or "[]"))
        for t in rows:
            if t["role"] == "tester" and pending_areas:
                units = json.loads(t["units"] or "[]")
                u = units and self.led.one("SELECT area FROM units WHERE id = ?", (units[0],))
                if u and u["area"] in pending_areas:
                    continue
            if t["role"] == reviewer.ROLE and self.running:
                continue  # Reviewer chờ Tester và Verifier xong
            return t
        return None

    def _budget_marks(self):
        """F22: budget checkpoint và soft cap của run hiện tại, mỗi mốc một lần."""
        from .. import runs as runmod
        run = runmod.current(self.led, self.cfg.campaign)
        since = run["seq"] if run and run["id"] != "r01" else 0
        spent = self.spent_usd()
        done = {round(json.loads(r["payload"])["pct"], 2) for r in self.led.query(
            "SELECT payload FROM events WHERE kind = 'budget.checkpoint' AND campaign = ? AND seq > ?",
            (self.cfg.campaign, since))}
        for pct in self.cfg.checkpoints:
            if self.cfg.hard_usd and spent >= pct * self.cfg.hard_usd and round(pct, 2) not in done:
                self._append("budget.checkpoint", {"campaign": self.cfg.campaign, "pct": pct, "spent_usd": round(spent, 3),
                                                   "hard_usd": self.cfg.hard_usd})
                if self.cfg.manager:  # F22: Manager ở mốc 50%, 75%
                    manager.make_manager_task(self.led, self.cfg.campaign, pct, self.cfg.analyst_budget)
                if self.cfg.checkpoint_hook:
                    try:
                        self.cfg.checkpoint_hook(self.led, self.cfg.campaign, pct)
                    except Exception as e:  # noqa: BLE001  báo cáo hỏng không dừng campaign
                        print(f"checkpoint {pct:.0%}: không dựng được progress report: {e}", flush=True)
        if self.cfg.soft_usd and spent >= self.cfg.soft_usd and not self._soft_hit(since):
            self._append("budget.soft_cap", {"campaign": self.cfg.campaign, "usd": round(spent, 3),
                                             "soft_usd": self.cfg.soft_usd})
            from ..human.queue import _next_id
            self._append("decision.raised", {
                "id": _next_id(self.led), "kind": "budget", "level": "C",
                "question": f"Campaign đã dùng {spent:.2f} USD, chạm soft cap {self.cfg.soft_usd:.2f} USD (hard cap "
                            f"{self.cfg.hard_usd:.2f}). Làm tiếp toàn bộ, chỉ unit rủi ro cao, hay dừng?",
                "default": "Chỉ làm tiếp unit rủi ro cao tới hard cap.", "units": []})

    def _budget_gate(self):
        """F23: decision budget ở mức D và chưa được người trả lời."""
        from ..human import autonomy
        if autonomy.level_of(self.cfg.autonomy, "budget") != "D":
            return False
        return self.led.one("SELECT 1 AS x FROM decisions WHERE kind = 'budget' AND status = 'open'") is not None

    def _soft_hit(self, since=0):
        return self.led.one("SELECT 1 AS x FROM events WHERE kind = 'budget.soft_cap' AND campaign = ? AND seq > ?",
                            (self.cfg.campaign, since)) is not None

    def _reserved_usd(self):
        return sum((r["task"].get("budget") or {}).get("usd", 0) for r in self.running.values())

    def _dispatch(self):
        if len(self.running) >= max(1, self.cfg.max_parallel):
            return
        if not self.cfg.analyze_only:
            queue.make_tasks(self.led, self.cfg.campaign, self.cfg.task_units, self.cfg.task_budget,
                             self.cfg.max_attempts, areas=self.cfg.areas)
        if self.cfg.analyst or self.cfg.analyze_only:
            analyst.make_analyst_tasks(self.led, self.cfg.campaign, self.cfg.analyst_budget, scope=self.cfg.areas)
        if self.cfg.analyst and self.cfg.cross_area and not self.cfg.analyze_only:  # F29
            cross.make_cross_task(self.led, self.cfg.campaign, self.cfg.analyst_budget, scope=self.cfg.areas)
        if self.cfg.analyst and self.cfg.analyst_followup and not self.cfg.analyze_only:  # F40
            followup.make_followup_tasks(self.led, self.cfg.campaign, self.cfg.analyst_budget, scope=self.cfg.areas,
                                         max_attempts=self.cfg.max_attempts)
        if self.cfg.clarify and not self.cfg.analyze_only:  # F46
            clarify.raise_clarifications(self.led, self.cfg.campaign, scope=self.cfg.areas)
            clarify.make_clarify_tasks(self.led, self.cfg.campaign, self.cfg.analyst_budget, scope=self.cfg.areas,
                                       max_attempts=self.cfg.max_attempts, batch_min=self.cfg.clarify_batch_min)
        while len(self.running) < max(1, self.cfg.max_parallel):
            t = self._eligible()
            if t is None and not self.running and self.cfg.review and not self.cfg.analyze_only and (
                    reviewer.pending(self.led, self.cfg.campaign) or reviewer.pending_passed(
                    self.led, self.cfg.campaign, self.cfg.review_passed_sample)):
                reviewer.make_review_tasks(self.led, self.cfg.campaign, self.cfg.review_budget, self.cfg.review_batch,
                                           sample=self.cfg.review_passed_sample)
                t = self._eligible()
            if t is None:
                return
            if not self._launch(t):
                return

    def _launch(self, t):
        budget = json.loads(t["budget"] or "{}")
        if self.spent_usd() + self._reserved_usd() + budget.get("usd", 0) > self.cfg.hard_usd:
            self._over_budget = True
            return False
        n = self.led.one("SELECT COUNT(*) AS n FROM sessions")["n"]
        sid = f"s{n + 1:04d}"
        attempt = t["attempt"] + 1
        lease = self.clock() + 60 * (budget.get("minutes", 20) + self.cfg.lease_grace_minutes)
        self._append("task.leased", {"id": t["id"], "session": sid, "lease_until": _iso(lease)}, attempt=attempt)
        for uid in json.loads(t["units"] or "[]"):
            u = self.led.one("SELECT status FROM units WHERE id = ?", (uid,))
            if u and u["status"] == "ready":
                self._append("unit.status", {"id": uid, "status": "in_progress"})
        sdir = Path(self.cfg.workspace) / "sessions" / sid
        if t["role"] == reviewer.ROLE:
            task = reviewer.build_review_task(self.led, t["id"], self.cfg.mounts)
        elif t["role"] == analyst.ROLE:
            task = analyst.build_analyst_task(self.led, t["id"], self.cfg.analyst_aspects)
        elif t["role"] == followup.ROLE:
            task = followup.build_followup_task(self.led, t["id"], self.cfg.analyst_aspects)
        elif t["role"] == cross.ROLE:
            task = cross.build_cross_task(self.led, t["id"], self.cfg.analyst_aspects)
        elif t["role"] == manager.ROLE:
            task = manager.build_manager_task(self.led, t["id"], self.cfg.workspace, self.cfg.hard_usd, self.cfg.soft_usd)
        elif t["role"] == clarify.ROLE:
            task = clarify.build_clarify_task(self.led, t["id"])
        else:
            task = build_task(self.led, t["id"])
        write_task_dir(sdir / "task", task)
        (sdir / "out").mkdir(parents=True, exist_ok=True)
        model = self.cfg.role_models.get(t["role"]) or (
            self.cfg.role_models.get(analyst.ROLE) if t["role"] in (followup.ROLE, clarify.ROLE, cross.ROLE, manager.ROLE) else None) or self.cfg.model
        self._append("session.started", {"id": sid, "task": t["id"], "role": t["role"], "model": model,
                                         "workdir": str(sdir)})
        handle = self.be.run_session(SessionSpec(sid, t["role"], sdir / "task", sdir / "out", budget, model))
        self.running[sid] = {"handle": handle, "task": task, "out": sdir / "out", "started": self.clock()}
        return True

    # ---- 6. kết thúc
    def _maybe_end(self):
        if self.running:
            return False
        if self.cfg.background is not None and self.cfg.background.pending:  # F50: chờ Scanner nền nạp xong
            return False
        if getattr(self, "_over_budget", False):
            self._append("campaign.ended", {"id": self.cfg.campaign, "status": "budget",
                                            "spent_usd": round(self.spent_usd(), 4)})
            return True
        open_tasks = queue.next_task(self.led, self.cfg.campaign, self.cfg.max_attempts)
        if self.cfg.analyze_only:  # unit giữ `ready` cho campaign full sau; chỉ chờ hết task Analyst
            if open_tasks is None:
                self._append("campaign.ended", {"id": self.cfg.campaign, "status": "done",
                                                "spent_usd": round(self.spent_usd(), 4)})
                return True
            return False
        ready = sum(1 for u in self.led.query("SELECT area FROM units WHERE status IN ('ready', 'in_progress')")
                    if self.cfg.areas is None or u["area"] in self.cfg.areas)
        if ready == 0 and open_tasks is None and self.cfg.end_hook and not getattr(self, "_end_hook_done", False):
            self._end_hook_done = True
            if self.cfg.end_hook(self.led, self.cfg.campaign):  # có triage unit mới: chạy tiếp một vòng
                return False
        if ready == 0 and open_tasks is None:
            self._append("campaign.ended", {"id": self.cfg.campaign, "status": "done",
                                            "spent_usd": round(self.spent_usd(), 4)})
            return True
        return False

    def step(self):
        """Một vòng. Trả True khi campaign đã kết thúc."""
        if self.campaign_status() != "running":
            return True
        if not self._orphans_done:
            self._recover_orphans()
        self._collect()
        if self._pause and not self.running:
            self._append("campaign.paused", {"id": self.cfg.campaign, "reason": self._pause})
            return True
        self._check_leases()
        self._exhausted()
        self._budget_marks()  # F22
        if self.cfg.autonomy is not None:  # F23: đóng decision mức A, B theo mặc định
            from ..human import autonomy
            autonomy.apply(self.led, self.cfg.autonomy, self.cfg.campaign)
        if self.cfg.health is not None:  # F20
            self.cfg.health.tick()
            if self.cfg.health.too_long() and not self.running:
                self._pause = f"service hỏng quá {int(self.cfg.health.max_open // 60)} phút (circuit breaker)"
        bg = self.cfg.background
        if bg is not None:  # F50: nạp kết quả việc nền ở thread chính
            bg.tick(self.led)
        healthy = self.cfg.health is None or not self.cfg.health.open
        # F50: Verifier reset môi trường; không chạy khi Scanner nền còn gọi service
        if healthy and self.verifier and not self.running and not (bg is not None and bg.busy) \
                and self.verifier.drafts():
            self.verifier.verify_drafts()
        self._over_budget = False
        if self.cfg.reopen_returned and not self.running:
            rework.reopen_returned(self.led, self.cfg.campaign)
        if not self._pause:
            self._dispatch()
        return self._maybe_end()

    def run(self, sleep=time.sleep, max_steps=None):
        n = 0
        while not self.step():
            n += 1
            if max_steps and n >= max_steps:
                return False
            sleep(self.cfg.poll_seconds)
        return True
