"""Ghi event và dựng bảng trạng thái (docs/tech/02-ledger-schema.md, docs/features/F03-ledger.md).

    led = Ledger("workspace/ledger.db")
    led.append("unit.created", "system", {"id": ..., "area": ..., ...})
    led.query("SELECT * FROM units WHERE status = ?", ("ready",))

Event là nguồn sự thật; bảng trạng thái được cập nhật trong cùng transaction với event và dựng lại được bằng
`rebuild()`. Kind lạ hoặc payload thiếu trường bị từ chối trước khi ghi. Event của attempt cũ vẫn được ghi nhưng không
đổi trạng thái (tech/03 mục 6).
"""
import contextlib
import datetime as dt
import json

from .db import STATE, connect

UNIT_PLAN_STATUS = {"new", "ready", "waiting", "in_progress", "dropped", "stale"}
UNIT_CONCLUSION = {"passed", "defect", "inconclusive", "blocked"}
NEEDS_REASON = {"inconclusive", "blocked"}


class LedgerError(ValueError):
    """Event không hợp lệ: kind lạ, payload thiếu trường, hoặc vi phạm quy tắc (ví dụ attempt sai)."""


def _j(v):
    return None if v is None else json.dumps(v, ensure_ascii=False, sort_keys=True)


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


# ---- projection: mỗi kind một hàm (conn, event) -> True nếu đã áp, False nếu bỏ qua có chủ ý (attempt cũ)

def _task_attempt(conn, task_id):
    row = conn.execute("SELECT attempt FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise LedgerError(f"task không tồn tại: {task_id}")
    return row["attempt"]


def p_campaign_created(c, e):
    p = e["payload"]
    c.execute("INSERT INTO campaigns(id, goal, status, budget, started, last_seq) VALUES (?,?,?,?,?,?)",
              (p["id"], p["goal"], "running", _j(p.get("budget") or {}), e["ts"], e["seq"]))
    return True


def p_campaign_ended(c, e):
    p = e["payload"]
    c.execute("UPDATE campaigns SET status = ?, ended = ?, last_seq = ? WHERE id = ?",
              (p.get("status", "ended"), e["ts"], e["seq"], p["id"]))
    return True


def _campaign_status(status):
    def f(c, e):
        p = e["payload"]
        if c.execute("UPDATE campaigns SET status = ?, last_seq = ? WHERE id = ?", (status, e["seq"], p["id"])).rowcount == 0:
            raise LedgerError(f"campaign không tồn tại: {p['id']}")
        return True
    return f


def p_area_created(c, e):
    p = e["payload"]
    c.execute("INSERT OR IGNORE INTO areas(id, name, operations, map_path, risk, last_seq) VALUES (?,?,?,?,?,?)",
              (p["id"], p["name"], _j(p["operations"]), p.get("map_path"), p.get("risk"), e["seq"]))
    return True


def p_unit_created(c, e):
    p = e["payload"]
    c.execute("""INSERT OR IGNORE INTO units(id, area, subject_kind, subject, aspect, expectation, origin, risk,
                 priority, status, basis, last_seq) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
              (p["id"], p["area"], p["subject_kind"], p["subject"], p["aspect"], p.get("expectation"), p["origin"],
               p.get("risk"), p.get("priority", 0), "new", _j(p.get("basis")), e["seq"]))
    return True


def p_unit_status(c, e):
    p = e["payload"]
    if p["status"] not in UNIT_PLAN_STATUS:
        raise LedgerError(f"unit.status không nhận trạng thái {p['status']!r}; kết luận dùng unit.concluded")
    if c.execute("UPDATE units SET status = ?, last_seq = ? WHERE id = ?", (p["status"], e["seq"], p["id"])).rowcount == 0:
        raise LedgerError(f"unit không tồn tại: {p['id']}")
    return True


def p_unit_requeued(c, e):
    p = e["payload"]
    if c.execute("UPDATE units SET status = 'ready', last_seq = ? WHERE id = ?", (e["seq"], p["id"])).rowcount == 0:
        raise LedgerError(f"unit không tồn tại: {p['id']}")
    return True


def p_unit_concluded(c, e):
    p = e["payload"]
    if p["status"] not in UNIT_CONCLUSION:
        raise LedgerError(f"kết luận không hợp lệ: {p['status']!r}")
    if p["status"] in NEEDS_REASON and not p.get("reason_code"):
        raise LedgerError(f"kết luận {p['status']} cần reason_code")
    if e["attempt"] != _task_attempt(c, p["task"]):
        return False  # kết quả của attempt cũ: giữ event, không đổi unit
    conclusion = {k: p.get(k) for k in ("status", "task", "tests", "findings", "reason_code", "note")}
    if p.get("question"):  # F46: câu hỏi của Tester khi expectation mơ hồ
        conclusion["question"] = p["question"]
    conclusion["attempt"] = e["attempt"]
    if c.execute("UPDATE units SET status = ?, conclusion = ?, last_seq = ? WHERE id = ?",
                 (p["status"], _j(conclusion), e["seq"], p["id"])).rowcount == 0:
        raise LedgerError(f"unit không tồn tại: {p['id']}")
    return True


def p_expectation_added(c, e):
    p = e["payload"]
    c.execute("""INSERT OR IGNORE INTO expectations(id, quote, source_path, source_line, source_hash, kind, status,
                 revision, last_seq) VALUES (?,?,?,?,?,?,?,?,?)""",
              (p["id"], p["quote"], p["source_path"], p.get("source_line"), p.get("source_hash"), p["kind"],
               "active", 1, e["seq"]))
    return True


def p_task_created(c, e):
    p = e["payload"]
    c.execute("""INSERT INTO tasks(id, campaign, role, units, budget, status, attempt, parent, last_seq)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (p["id"], p["campaign"], p["role"], _j(p.get("units") or []), _j(p.get("budget") or {}), "ready", 0,
               p.get("parent"), e["seq"]))
    return True


def p_task_leased(c, e):
    p = e["payload"]
    cur = _task_attempt(c, p["id"])
    if e["attempt"] != cur + 1:
        raise LedgerError(f"task.leased cho {p['id']} phải mang attempt {cur + 1}, nhận {e['attempt']}")
    c.execute("UPDATE tasks SET status = 'in_progress', attempt = ?, session = ?, lease_until = ?, last_seq = ? "
              "WHERE id = ?", (e["attempt"], p.get("session"), p["lease_until"], e["seq"], p["id"]))
    return True


def _task_finish(status):
    def f(c, e):
        p = e["payload"]
        if e["attempt"] != _task_attempt(c, p["id"]):
            return False
        st = "exhausted" if status == "failed" and p.get("exhausted") else status
        extra = ", session = NULL, lease_until = NULL" if st == "ready" else ", lease_until = NULL"
        c.execute(f"UPDATE tasks SET status = ?{extra}, last_seq = ? WHERE id = ?", (st, e["seq"], p["id"]))
        return True
    return f


def p_session_started(c, e):
    p = e["payload"]
    c.execute("""INSERT INTO sessions(id, task, role, model, auth_mode, container, workdir, started, last_seq)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (p["id"], p["task"], p["role"], p.get("model"), p.get("auth_mode"), p.get("container"),
               p.get("workdir"), e["ts"], e["seq"]))
    return True


def p_session_ended(c, e):
    p = e["payload"]
    if c.execute("""UPDATE sessions SET ended = ?, exit_code = ?, cost_usd = ?, turns = ?, limited_until = ?,
                    last_seq = ? WHERE id = ?""",
                 (e["ts"], p.get("exit_code"), p.get("cost_usd"), p.get("turns"), p.get("limited_until"), e["seq"],
                  p["id"])).rowcount == 0:
        raise LedgerError(f"session không tồn tại: {p['id']}")
    return True


def p_test_added(c, e):
    p = e["payload"]
    c.execute("""INSERT INTO tests(name, units, kind, spec_path, spec, regression, last_seq) VALUES (?,?,?,?,?,0,?)
                 ON CONFLICT(name) DO UPDATE SET units = excluded.units, kind = excluded.kind,
                 spec_path = excluded.spec_path, spec = excluded.spec, last_seq = excluded.last_seq""",
              (p["name"], _j(p.get("units") or []), p.get("kind", "test"), p.get("spec_path"), _j(p.get("spec")),
               e["seq"]))
    return True


def p_test_run(c, e):
    p = e["payload"]
    if c.execute("UPDATE tests SET last_result = ?, last_run = ?, last_seq = ? WHERE name = ?",
                 (p["result"], e["ts"], e["seq"], p["name"])).rowcount == 0:
        raise LedgerError(f"test không tồn tại: {p['name']}")
    return True


def p_finding_drafted(c, e):
    p = e["payload"]
    c.execute("""INSERT INTO findings(id, units, tests, expectation, title, observed, status, detail, last_seq)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (p["id"], _j(p.get("units") or []), _j(p.get("tests") or []), p.get("expectation"), p["title"],
               p.get("observed"), "draft", _j(p.get("detail")), e["seq"]))
    return True


def _finding_status(status):
    def f(c, e):
        p = e["payload"]
        if c.execute("UPDATE findings SET status = ?, note = ?, last_seq = ? WHERE id = ?",
                     (status, p.get("reason"), e["seq"], p["id"])).rowcount == 0:
            raise LedgerError(f"finding không tồn tại: {p['id']}")
        return True
    return f


def p_area_mapped(c, e):
    """F13: Analyst đã viết area map cho area."""
    p = e["payload"]
    if c.execute("UPDATE areas SET map_path = ?, last_seq = ? WHERE id = ?",
                 (p["map_path"], e["seq"], p["id"])).rowcount == 0:
        raise LedgerError(f"area không tồn tại: {p['id']}")
    return True


REVIEW_STATUS = {"accept": "accepted", "reject": "rejected", "return": "review_returned"}


def p_finding_reviewed(c, e):
    """F15: phán quyết của Reviewer; độ tin cuối do ingest tính (trần theo bằng chứng)."""
    p = e["payload"]
    if p["verdict"] not in REVIEW_STATUS:
        raise LedgerError(f"verdict lạ: {p['verdict']!r}")
    if c.execute("UPDATE findings SET status = ?, classification = ?, confidence = ?, note = ?, last_seq = ? "
                 "WHERE id = ?", (REVIEW_STATUS[p["verdict"]], p.get("classification"), p.get("confidence"),
                                  p.get("reason"), e["seq"], p["id"])).rowcount == 0:
        raise LedgerError(f"finding không tồn tại: {p['id']}")
    return True


def p_decision_raised(c, e):
    p = e["payload"]
    c.execute("""INSERT INTO decisions(id, kind, level, question, "default", status, resolution, actor, last_seq)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (p["id"], p.get("kind", "question"), p.get("level", "C"), p["question"], p.get("default"), "open", None,
               None, e["seq"]))
    for u in p.get("units") or []:
        c.execute("INSERT OR IGNORE INTO decision_units(decision, unit) VALUES (?, ?)", (p["id"], u))
    return True


def p_decision_resolved(c, e):
    p = e["payload"]
    row = c.execute("SELECT status FROM decisions WHERE id = ?", (p["id"],)).fetchone()
    if row is None:
        raise LedgerError(f"decision không tồn tại: {p['id']}")
    if row["status"] != "open":
        raise LedgerError(f"decision {p['id']} đã {row['status']}")
    c.execute("UPDATE decisions SET status = 'resolved', resolution = ?, actor = ?, last_seq = ? WHERE id = ?",
              (p["resolution"], p.get("by"), e["seq"], p["id"]))
    return True


CLARIFICATION_STATUS = {"answered", "lead"}


def p_clarification_raised(c, e):
    """F46: Tester hỏi về expectation mơ hồ; gom theo (area, resource, aspect)."""
    p = e["payload"]
    c.execute("INSERT INTO clarifications(id, campaign, area, aspect, resource, question, status, answer, decision, "
              "raised_seq, last_seq) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (p["id"], p.get("campaign"), p["area"], p.get("aspect"), p.get("resource"),
               p["question"], "open", None, None, e["seq"], e["seq"]))
    for u in p["units"]:
        c.execute("INSERT OR IGNORE INTO clarification_units(clarification, unit) VALUES (?, ?)", (p["id"], u))
    return True


def _clarification_open(c, cid):
    row = c.execute("SELECT status FROM clarifications WHERE id = ?", (cid,)).fetchone()
    if row is None:
        raise LedgerError(f"clarification không tồn tại: {cid}")
    if row["status"] != "open":
        raise LedgerError(f"clarification {cid} đã {row['status']}")


def p_clarification_answered(c, e):
    p = e["payload"]
    if p["status"] not in CLARIFICATION_STATUS:
        raise LedgerError(f"clarification.answered không nhận trạng thái {p['status']!r}")
    _clarification_open(c, p["id"])
    answer = {k: p.get(k) for k in ("rule", "quote", "source", "kind", "expectation", "lead", "units", "task")}
    c.execute("UPDATE clarifications SET status = ?, answer = ?, last_seq = ? WHERE id = ?",
              (p["status"], _j(answer), e["seq"], p["id"]))
    return True


def p_clarification_escalated(c, e):
    p = e["payload"]
    _clarification_open(c, p["id"])
    c.execute("UPDATE clarifications SET status = 'escalated', answer = ?, decision = ?, last_seq = ? WHERE id = ?",
              (_j({k: p.get(k) for k in ("reason", "question", "searched", "task")}), p.get("decision"), e["seq"],
               p["id"]))
    return True


# kind -> (trường bắt buộc trong payload, cần attempt?, hàm projection)
KINDS = {
    "campaign.created": (("id", "goal"), False, p_campaign_created),
    "campaign.ended": (("id",), False, p_campaign_ended),
    "campaign.paused": (("id", "reason"), False, _campaign_status("paused")),
    "campaign.resumed": (("id",), False, _campaign_status("running")),
    "campaign.reopened": (("id", "run"), False, _campaign_status("running")),  # F45: run mới trên campaign đã xong
    "run.started": (("id", "campaign", "request"), False, lambda c, e: True),  # F45: chỉ ghi; ranh giới run theo seq
    "unit.requeued": (("id", "reason"), False, p_unit_requeued),  # F45: run brief đưa unit đã kết luận về ready
    "area.created": (("id", "name", "operations"), False, p_area_created),
    "area.mapped": (("id", "map_path"), False, p_area_mapped),
    "unit.created": (("id", "area", "subject_kind", "subject", "aspect", "origin"), False, p_unit_created),
    "unit.status": (("id", "status"), False, p_unit_status),
    "unit.concluded": (("id", "task", "status"), True, p_unit_concluded),
    "expectation.added": (("id", "quote", "source_path", "kind"), False, p_expectation_added),
    "task.created": (("id", "campaign", "role"), False, p_task_created),
    "task.leased": (("id", "lease_until"), True, p_task_leased),
    "task.lease_expired": (("id",), True, _task_finish("ready")),
    "task.completed": (("id",), True, _task_finish("done")),
    "task.failed": (("id", "reason"), True, _task_finish("failed")),
    "session.started": (("id", "task", "role"), False, p_session_started),
    "session.ended": (("id",), False, p_session_ended),
    "test.added": (("name",), False, p_test_added),
    "test.run": (("name", "result"), False, p_test_run),
    "finding.drafted": (("id", "title"), False, p_finding_drafted),
    "finding.verified": (("id",), False, _finding_status("verified")),
    "finding.returned": (("id", "reason"), False, _finding_status("returned")),
    "finding.reviewed": (("id", "verdict", "reason"), False, p_finding_reviewed),
    "unit.reviewed": (("id", "verdict", "reason"), False, lambda c, e: True),
    "unit.reopened": (("id", "finding", "reason"), False, lambda c, e: True),
    "scan.completed": (("campaign",), False, lambda c, e: True),  # F17: chỉ ghi
    "area.followed_up": (("id", "campaign", "task"), False, lambda c, e: True),  # F40: chỉ ghi
    "campaign.cross_analyzed": (("campaign", "task"), False, lambda c, e: True),  # F29: chỉ ghi
    "manager.planned": (("campaign", "task"), False, lambda c, e: True),  # F22: chỉ ghi, Dispatcher đọc bản mới nhất
    "decision.raised": (("id", "question"), False, p_decision_raised),  # F23
    "clarification.raised": (("id", "area", "question", "units"), False, p_clarification_raised),  # F46
    "clarification.answered": (("id", "status"), False, p_clarification_answered),  # F46
    "clarification.escalated": (("id", "reason"), False, p_clarification_escalated),  # F46
    "brief.drafted": (("id", "brief"), False, lambda c, e: True),  # F22 intake: chỉ ghi
    "finding.retested": (("id", "result"), False, lambda c, e: True),  # F25: chỉ ghi, người quyết đóng finding
    "brief.approved": (("id",), False, lambda c, e: True),
    "decision.resolved": (("id", "resolution"), False, p_decision_resolved),
    "traffic.reviewed": (("campaign",), False, lambda c, e: True),  # F18: chỉ ghi  # chỉ ghi; trạng thái đổi bằng unit.status  # F15: rà mẫu passed, chỉ ghi event
    "progress.reported": (("campaign",), False, lambda c, e: True),  # F24: chỉ ghi, mốc cho lần báo sau
    "snapshot.taken": (("id", "path"), False, lambda c, e: True),  # F25: chỉ ghi, ảnh chụp nằm ở ws/snapshots
    "circuit.opened": (("reason",), False, lambda c, e: True),  # F20: chỉ ghi
    "circuit.closed": (("reason",), False, lambda c, e: True),  # F20: chỉ ghi
    "budget.checkpoint": (("campaign", "pct"), False, lambda c, e: True),  # F22: chỉ ghi
    "budget.soft_cap": (("campaign", "usd"), False, lambda c, e: True),  # F22: chỉ ghi
    "inbox.added": (("id", "text"), False, lambda c, e: True),  # F23: chỉ ghi
    "inbox.taken": (("id",), False, lambda c, e: True),  # F23: chỉ ghi
}


def _validate(kind, payload, attempt):
    if kind not in KINDS:
        raise LedgerError(f"kind lạ: {kind!r}")
    required, needs_attempt, _ = KINDS[kind]
    if not isinstance(payload, dict):
        raise LedgerError(f"{kind}: payload phải là dict")
    missing = [k for k in required if payload.get(k) in (None, "")]
    if missing:
        raise LedgerError(f"{kind}: thiếu trường {missing}")
    if needs_attempt and not isinstance(attempt, int):
        raise LedgerError(f"{kind}: cần attempt (số nguyên)")


class Ledger:
    def __init__(self, path):
        self.path = path
        self.conn = connect(path)
        self._in_tx = False

    @contextlib.contextmanager
    def transaction(self):
        """Gộp nhiều append vào một transaction: lỗi ở bất kỳ append nào thì không event nào được ghi."""
        if self._in_tx:
            yield self
            return
        self.conn.execute("BEGIN IMMEDIATE")
        self._in_tx = True
        try:
            yield self
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        finally:
            self._in_tx = False

    def close(self):
        self.conn.close()

    def append(self, kind, actor, payload, ref=None, attempt=None, campaign=None, ts=None):
        """Ghi một event và áp projection trong cùng transaction. Trả (seq, applied)."""
        _validate(kind, payload, attempt)
        ts = ts or _now()
        ref = ref if ref is not None else payload.get("id") or payload.get("name")
        c = self.conn
        with self.transaction():
            cur = c.execute("INSERT INTO events(ts, campaign, kind, actor, ref, attempt, payload) VALUES (?,?,?,?,?,?,?)",
                            (ts, campaign, kind, actor, ref, attempt, _j(payload)))
            e = {"seq": cur.lastrowid, "ts": ts, "kind": kind, "attempt": attempt, "payload": payload}
            applied = KINDS[kind][2](c, e)
        return e["seq"], applied

    def rebuild(self):
        """Xóa bảng trạng thái rồi áp lại mọi event theo thứ tự seq."""
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            for table in STATE:
                c.execute(f"DELETE FROM {table}")
            for row in c.execute("SELECT * FROM events ORDER BY seq").fetchall():
                e = {"seq": row["seq"], "ts": row["ts"], "kind": row["kind"], "attempt": row["attempt"],
                     "payload": json.loads(row["payload"])}
                KINDS[row["kind"]][2](c, e)
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise

    def query(self, sql, args=()):
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.query(sql, args)
        return rows[0] if rows else None

    def dump_state(self):
        """Toàn bộ bảng trạng thái, sắp theo khóa: dùng để so trước và sau rebuild."""
        out = {}
        for table in STATE:
            key = ("name" if table == "tests" else "decision, unit" if table == "decision_units"
                   else "clarification, unit" if table == "clarification_units" else "id")
            out[table] = self.query(f"SELECT * FROM {table} ORDER BY {key}")
        return out
