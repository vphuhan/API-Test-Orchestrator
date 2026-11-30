"""Autonomy level theo cấu hình (docs/features/F23-inbox-autonomy.md, `docs/arch/04-human-in-the-loop.md` mục 1, 2).

Mức của từng loại decision là cấu hình của dự án (`autonomy: {loại: A|B|C|D}`); thiếu thì theo bảng mặc định.
- A: department tự quyết theo mặc định, đóng decision, không báo.
- B: như A, nhưng nêu trong campaign report (mục "Department tự quyết").
- C: làm theo mặc định, chờ người trả lời bất đồng bộ (hành vi của F23 bản đầu).
- D: không làm việc liên quan cho tới khi người trả lời; việc độc lập vẫn chạy."""
DEFAULTS = {"question": "C", "budget": "C", "escalation": "C", "system_op": "D"}
LEVELS = ("A", "B", "C", "D")


def levels(cfg):
    out = dict(DEFAULTS)
    for k, v in ((cfg or {}).get("autonomy") or {}).items():
        v = str(v).upper()
        if v not in LEVELS:
            raise ValueError(f"autonomy.{k}: mức {v!r} không hợp lệ (A, B, C, D)")
        out[k] = v
    return out


def level_of(lv, kind):
    return (lv or DEFAULTS).get(kind or "question", "C")


def apply(led, lv, campaign=None, actor="department"):
    """Đóng decision mở có mức A hoặc B theo mặc định đã ghi. Không ghi `input/decisions.md` (không phải câu trả lời
    của người). Trả số decision đã đóng."""
    n = 0
    for d in led.query("SELECT id, kind, \"default\" AS dflt FROM decisions WHERE status = 'open' ORDER BY id"):
        lvl = level_of(lv, d["kind"])
        if lvl in ("A", "B"):
            led.append("decision.resolved", actor, {"id": d["id"], "resolution": d["dflt"] or "theo mặc định",
                                                   "by": f"department ({lvl})", "level": lvl, "auto": True},
                       campaign=campaign)
            n += 1
    return n


def self_decided(led):
    """Decision department tự đóng ở mức B (để báo trong campaign report)."""
    rows = led.query("SELECT d.id, d.kind, d.question, d.resolution FROM decisions d WHERE d.status = 'resolved' "
                     "AND d.actor = 'department (B)' ORDER BY d.id")
    return rows
