"""Human queue bản gọn (docs/features/F23-human-queue.md): gom unit `inconclusive` vì thiếu kỳ vọng thành câu hỏi
theo resource, nhận câu trả lời của người làm nguồn kỳ vọng (`input/decisions.md`), đưa unit về `ready`."""
import datetime as dt
import json
from pathlib import Path

ACTOR = "human-queue"
REASONS = ("ambiguous_expectation",)
CAP = 20
NOTE_CHARS = 200
QUESTION = {
    "K3": "Với {res}: role nào được phép gọi từng thao tác dưới đây (trong cùng tổ chức hoặc nhóm)? Tài liệu hiện có "
          "không quy định nên Tester chưa kết luận được.",
    "K4": "Với {res}: dữ liệu của tổ chức, nhóm hoặc chủ sở hữu khác có được đọc hay sửa qua các thao tác dưới đây "
          "không? Phạm vi đúng là gì?",
}
QUESTION_OTHER = "Với {res}: hành vi đúng của các thao tác dưới đây là gì? Tài liệu hiện có chưa đủ để Tester kết luận."
DEFAULT = "Unit giữ inconclusive, không báo finding cho tới khi có câu trả lời."


def resource(subject):
    """`METHOD /a/b/{id}/c` thành `/a/b`: phần path trước tham số đầu tiên."""
    path = subject.split(" ", 1)[-1]
    return path.split("{", 1)[0].rstrip("/") or path


def _taken(led, allow=None):
    """Unit đã thuộc decision, hoặc đang chờ Analyst trả lời (clarification mở, F46; trừ clarification `allow`)."""
    return ({r["unit"] for r in led.query("SELECT unit FROM decision_units")} |
            {r["unit"] for r in led.query("SELECT cu.unit FROM clarification_units cu JOIN clarifications c "
                                          "ON c.id = cu.clarification WHERE c.status = 'open' AND c.id != ?",
                                          (allow or "",))})


def _next_id(led):
    return f"Q{led.one('SELECT COUNT(*) AS n FROM decisions')['n'] + 1:03d}"


def raise_decision(led, campaign, question, aspect, res, units, cap=CAP, allow=None, **extra):
    """Một decision với câu hỏi viết sẵn (F46: câu Analyst viết lại). `allow`: clarification đang được đóng, unit của
    nó không tính là đã thuộc việc khác. Trả mã, hoặc None khi chạm trần."""
    taken = _taken(led, allow)
    units = [u for u in units if u not in taken]
    if not units or led.one("SELECT COUNT(*) AS n FROM decisions WHERE status = 'open'")["n"] >= cap:
        return None
    did = _next_id(led)
    led.append("decision.raised", ACTOR, {"id": did, "kind": "question", "level": "C", "question": question,
                                          "default": DEFAULT, "aspect": aspect, "resource": res, "units": units,
                                          **extra}, campaign=campaign)
    return did


def raise_decisions(led, campaign, cap=CAP, reasons=REASONS):
    """Tạo decision cho unit chưa kết luận được vì thiếu kỳ vọng. Trả danh sách id mới."""
    taken = _taken(led)
    groups = {}
    for u in led.query("SELECT * FROM units WHERE status = 'inconclusive' ORDER BY subject"):
        cc = json.loads(u["conclusion"] or "{}") or {}
        if u["id"] in taken or cc.get("reason_code") not in reasons:
            continue
        groups.setdefault((resource(u["subject"]), u["aspect"]), []).append((u, cc.get("note") or ""))
    open_n = led.one("SELECT COUNT(*) AS n FROM decisions WHERE status = 'open'")["n"]
    n = led.one("SELECT COUNT(*) AS n FROM decisions")["n"]
    new = []
    for (res, aspect), items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if open_n + len(new) >= cap:
            break
        n += 1
        did = f"Q{n:03d}"
        ops = "\n".join(f"- {u['subject']} ({u['aspect']}): {note[:NOTE_CHARS]}" for u, note in items)
        q = QUESTION.get(aspect, QUESTION_OTHER).format(res=res) + "\n" + ops
        led.append("decision.raised", ACTOR, {"id": did, "kind": "question", "level": "C", "question": q,
                                              "default": DEFAULT, "aspect": aspect, "resource": res,
                                              "units": [u["id"] for u, _ in items]}, campaign=campaign)
        new.append(did)
    return new


def open_decisions(led, include_resolved=False):
    rows = led.query("SELECT * FROM decisions" + ("" if include_resolved else " WHERE status = 'open'") +
                     " ORDER BY id")
    for r in rows:
        r["units"] = [x["unit"] for x in led.query("SELECT unit FROM decision_units WHERE decision = ? ORDER BY unit",
                                                    (r["id"],))]
        p = led.one("SELECT payload FROM events WHERE kind = 'decision.raised' AND ref = ?", (r["id"],))
        meta = json.loads(p["payload"]) if p else {}
        r["aspect"], r["resource"] = meta.get("aspect"), meta.get("resource")
    return rows


def answer(led, did, text, input_dir, by="human", campaign=None):
    """Ghi câu trả lời: event, `input/decisions.md`, unit về `ready`. Trả số unit mở lại."""
    text = (text or "").strip()
    if not text:
        raise ValueError("câu trả lời rỗng")
    d = next((r for r in open_decisions(led, True) if r["id"] == did), None)
    if d is None:
        raise ValueError(f"không có decision {did}")
    if d["status"] != "open":
        raise ValueError(f"decision {did} đã {d['status']}")
    f = Path(input_dir) / "decisions.md"
    head = "" if f.exists() else ("# Câu trả lời của người phụ trách sản phẩm\n\nNguồn kỳ vọng hợp lệ: trích nguyên văn "
                                  "câu trả lời khi báo finding (`--expect-from docs`).\n")
    today = dt.date.today().isoformat()
    with f.open("a") as fh:
        fh.write(f"{head}\n## {did} ({d['aspect']}, {d['resource']}), {by} trả lời {today}\n\n{text}\n")
    reopened = 0
    with led.transaction():
        led.append("decision.resolved", ACTOR, {"id": did, "resolution": text, "by": by, "file": str(f)},
                   campaign=campaign)
        for uid in d["units"]:
            u = led.one("SELECT status FROM units WHERE id = ?", (uid,))
            if u and u["status"] == "inconclusive":
                led.append("unit.status", ACTOR, {"id": uid, "status": "ready"}, campaign=campaign)
                reopened += 1
    return reopened


def human_answers(led, unit_id):
    """Câu trả lời đã có cho một unit (để đưa vào task Tester)."""
    return [{"decision": r["id"], "answer": r["resolution"], "source": "input/decisions.md"}
            for r in led.query("SELECT d.id, d.resolution FROM decisions d JOIN decision_units du ON du.decision = d.id "
                               "WHERE du.unit = ? AND d.status = 'resolved' ORDER BY d.id", (unit_id,))]
