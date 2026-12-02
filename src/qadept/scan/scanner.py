"""Scanner (docs/features/F17-scanner.md): chạy `kit st-scan` theo area và `kit st-triage` trong tool container,
nạp nhóm lỗi vào ledger: 5xx thành finding thẳng (Verifier chạy lại, không qua LLM), phần cần phán đoán thành
triage unit cho Tester."""
import json
from pathlib import Path
from urllib.parse import urlsplit

from ..ledger.ids import unit_id
from .common import (RFC_5XX, TRIAGE_PRIORITY, WRITES, area_of_ops, finish_task, load_accounts, scanner_task)

ACTOR = "scanner"
ASPECT_OF = {"input": "K2", "authz": "K3", "authz-matrix": "K3"}


def _regex(ops):
    """Regex path cho `kit st-scan --ops`: khớp đúng các path của area."""
    import re
    paths = sorted({op.split(" ", 1)[1] for op in ops})
    alts = ["".join("[^/]+" if p.startswith("{") else re.escape(p) for p in re.split(r"(\{[^}]+\})", path))
            for path in paths]
    return "^(" + "|".join(alts) + ")$"


def run_scanner(led, tool, campaign, cfg, areas, department, api_url="", input_dir=None, log=print):
    """Quét các area (một lần mỗi campaign), rồi nạp `triage.json`. Trả tóm tắt hoặc None khi đã quét."""
    plan = prepare_scan(led, campaign, cfg, areas, input_dir)
    if plan is None:
        return None
    return finish_scan(led, campaign, plan, execute_scan(tool, plan, log), department, areas, api_url, log)


def prepare_scan(led, campaign, cfg, areas, input_dir=None):
    """Phần đọc ledger, chạy ở thread chính (F50). None khi campaign đã quét."""
    if led.one("SELECT 1 AS x FROM events WHERE kind = 'scan.completed' AND json_extract(payload, '$.campaign') = ?",
               (campaign,)):
        return None
    sc = cfg or {}
    accs = load_accounts(input_dir) if input_dir else []
    ops_by_area = {}
    for op, a in area_of_ops(led, areas).items():
        ops_by_area.setdefault(a, []).append(op)
    return {"sc": sc, "account": sc.get("account") or (accs[0]["name"] if accs else None),
            "ops_by_area": ops_by_area}


def execute_scan(tool, plan, log=print):
    """Phần gọi service, chỉ dùng tool container, không đụng ledger: chạy được ở thread nền (F50).
    Trả {"runs", "groups"} hoặc thêm "error" khi hỏng."""
    sc, account = plan["sc"], plan["account"]
    runs = []
    try:
        real = sc.get("real_ids", True)
        if real:  # F42: id thật từ GET (values.json) cho tham số path và trường id trong body
            rc, out = tool.sh("kit surface", timeout=900)
            runs.append({"area": None, "step": "surface", "rc": rc, "tail": out[-300:]})
            log(f"scanner surface: rc {rc}; {out.strip().splitlines()[0][:160] if out.strip() else ''}")
        for area, ops in sorted(plan["ops_by_area"].items()):
            for step, phases, minutes in scan_steps(sc):
                cmd = (f"kit st-scan --ops '{_regex(ops)}' --name area-{area}{'' if step == 'scan' else '-' + step} "
                       f"--methods {sc.get('methods', 'GET,POST')} --minutes {minutes} --mode {sc.get('mode', 'all')}"
                       + (f" --phases {phases}" if phases else "") + (" --real-ids enum" if real else " --real-ids off")
                       + (f" --account {account}" if account else ""))
                rc, out = tool.sh(cmd, timeout=int(float(minutes) * 60) + 300)
                runs.append({"area": area, "step": step, "rc": rc, "tail": out[-300:]})
                log(f"scanner {area} {step}: rc {rc}; {out.strip().splitlines()[-1][:160] if out.strip() else ''}")
        tool.sh("kit st-triage --per-aspect 1000 --show 0")
        f = Path(tool.out_dir) / "triage.json"
        groups = json.loads(f.read_text())["groups"] if f.exists() else []
        return {"runs": runs, "groups": groups}
    except Exception as e:  # noqa: BLE001  Scanner hỏng không dừng campaign
        log(f"scanner: lỗi {e}")
        return {"runs": runs, "groups": [], "error": str(e)[:500]}


def finish_scan(led, campaign, plan, res, department, areas=None, api_url="", log=print):
    """Nạp kết quả vào ledger, chạy ở thread chính."""
    groups = res["groups"]
    summary = ingest_triage(led, campaign, groups, department, areas, account=plan["account"], api_url=api_url,
                            max_triage=int(plan["sc"].get("max_triage_per_area", 6)))
    extra = {"error": res["error"]} if res.get("error") else {}
    led.append("scan.completed", ACTOR, {"campaign": campaign, "runs": res["runs"], "groups": len(groups),
                                         **summary, **extra}, campaign=campaign)
    log(f"scanner: {len(groups)} nhóm; {summary['findings']} finding thẳng, {summary['triage_units']} triage unit, "
        f"{summary['skipped']} bỏ (ngoài area, trùng, quá trần)")
    return summary


class BackgroundScan:
    """F50: Scanner chạy ở thread nền trong lúc Dispatcher giao task. Thread nền chỉ gọi service; Dispatcher gọi
    `tick()` mỗi vòng để nạp kết quả ở thread chính.

    `busy`: thread còn chạy (Verifier phải chờ vì reset môi trường làm hỏng lượt quét).
    `pending`: chưa nạp xong (campaign chưa được kết thúc)."""

    def __init__(self, led, tool, campaign, cfg, areas, department, api_url="", input_dir=None, log=print):
        import threading
        self.led, self.campaign, self.department, self.areas = led, campaign, department, areas
        self.api_url, self.log = api_url, log
        self.plan = prepare_scan(led, campaign, cfg, areas, input_dir)
        self.result, self.summary = None, None
        self._thread = None
        if self.plan is not None:
            self._thread = threading.Thread(target=self._work, args=(tool,), name="qadept-scanner", daemon=True)

    def _work(self, tool):
        self.result = execute_scan(tool, self.plan, self.log)

    def start(self):
        if self._thread is not None:
            self._thread.start()
            self.log("scanner: chạy nền (F50)")
        return self

    @property
    def busy(self):
        return self._thread is not None and self._thread.is_alive()

    @property
    def pending(self):
        return self.plan is not None and self.summary is None

    def tick(self, led=None):
        """Nạp kết quả khi thread đã xong. Trả True khi còn chờ."""
        if not self.pending:
            return False
        if self.busy or (self._thread is not None and not self._thread.ident):
            return True
        res = self.result or {"runs": [], "groups": [], "error": "thread nền không trả kết quả"}
        self.summary = finish_scan(led or self.led, self.campaign, self.plan, res, self.department, self.areas,
                                   self.api_url, self.log)
        return False


def scan_steps(sc):
    """Các lượt st-scan mỗi area: (tên, phases hoặc None là mặc định của kit, phút). F42: thêm lượt stateful riêng
    vì --max-time tính chung mọi pha và fuzzing dùng gần hết thời gian."""
    steps = [("scan", None, sc.get("minutes_per_area", 2))]
    if float(sc.get("stateful_minutes", 2) or 0) > 0:
        steps.append(("stateful", "stateful", sc.get("stateful_minutes", 2)))
    return steps


def _request(ex, api_url):
    """(METHOD, path tương đối với API_URL, body JSON hoặc None, body hợp lệ?)."""
    u = urlsplit(ex.get("url") or "")
    path = u.path + (f"?{u.query}" if u.query else "")
    base = urlsplit(api_url).path.rstrip("/") if api_url else ""
    if base and path.startswith(base + "/"):
        path = path[len(base):]
    raw = (ex.get("body") or "").strip()
    if not raw:
        return (ex.get("method") or "GET").upper(), path, None, True
    try:
        return (ex.get("method") or "GET").upper(), path, json.loads(raw), True
    except ValueError:
        return (ex.get("method") or "GET").upper(), path, None, False  # body bị cắt hoặc không phải JSON


def ingest_triage(led, campaign, groups, department, areas=None, account=None, api_url="", max_triage=6):
    op_area = area_of_ops(led, areas)
    have_units = {r["id"] for r in led.query("SELECT id FROM units")}
    have_findings = {r["id"] for r in led.query("SELECT id FROM findings")}
    direct, out = [], {"findings": 0, "triage_units": 0, "skipped": 0, "over_cap": []}
    # trần tính cả triage unit của lượt nạp trước (unit Scanner không nằm trong task `scanner`)
    own = {u for t in led.query("SELECT units FROM tasks WHERE role = 'scanner'") for u in json.loads(t["units"] or "[]")}
    per_area = {}
    for u in led.query("SELECT id, area FROM units WHERE origin = 'scanner'"):
        if u["id"] not in own:
            per_area[u["area"]] = per_area.get(u["area"], 0) + 1
    with led.transaction():
        for g in groups:
            ops = [g.get("operation")] + list(g.get("operations") or [])
            op = next((o for o in ops if o in op_area), None)
            if op is None:
                out["skipped"] += 1
                continue
            area, ex = op_area[op], g.get("example") or {}
            method, path, body, body_ok = _request(ex, api_url)
            key = f"scan:{g['code']}:{g.get('detail') or ''}"
            if g.get("kind") == "5xx" and body_ok and path:
                aspect = "K2" if method in WRITES and body is not None else "K1"
                uid = unit_id(department, "operation", op, aspect, key)
                fid = f"scan.{campaign}.{g['id']}"
                if uid in have_units or fid in have_findings:
                    out["skipped"] += 1
                    continue
                acc = account if ex.get("has_auth", True) else "none"
                tname = f"scanner/{campaign}-{g['id']}"
                spec = {"name": f"{campaign}-{g['id']}", "account": acc,
                        "request": f"{method} {path}" + (f" {json.dumps(body, ensure_ascii=False)}" if body is not None
                                                         else ""),
                        "expect": ["status < 500"], "source": f"Scanner (Schemathesis {g['code']}): {g.get('detail')}"}
                led.append("unit.created", ACTOR, {"id": uid, "area": area, "subject_kind": "operation", "subject": op,
                                                   "aspect": aspect, "origin": "scanner", "priority": TRIAGE_PRIORITY,
                                                   "basis": {"scanner": _basis(g)}}, campaign=campaign)
                led.append("test.added", ACTOR, {"name": tname, "units": [uid], "kind": "test", "spec": spec},
                           campaign=campaign)
                led.append("finding.drafted", ACTOR, {
                    "id": fid, "title": f"{op} trả {ex.get('status')} ({(g.get('detail') or g.get('title') or '')[:80]})",
                    "units": [uid], "tests": [tname], "observed": str(ex.get("status")),
                    "detail": {"expect_from": "rfc", "quote": RFC_5XX, "expected": "status < 500", "code": None,
                               "origin": "scanner", "scanner_group": g["id"], "count": g.get("count")}},
                    campaign=campaign)
                direct.append(uid)
                out["findings"] += 1
                continue
            aspect = ASPECT_OF.get(g.get("kind"), ASPECT_OF.get(g.get("aspect"), "K1"))
            uid = unit_id(department, "operation", op, aspect, key)
            if uid in have_units:
                out["skipped"] += 1
                continue
            if per_area.get(area, 0) >= max_triage:
                out["over_cap"].append(g["id"])
                out["skipped"] += 1
                continue
            per_area[area] = per_area.get(area, 0) + 1
            led.append("unit.created", ACTOR, {"id": uid, "area": area, "subject_kind": "operation", "subject": op,
                                               "aspect": aspect, "origin": "scanner", "priority": TRIAGE_PRIORITY,
                                               "basis": {"scanner": _basis(g)}}, campaign=campaign)
            led.append("unit.status", ACTOR, {"id": uid, "status": "ready"}, campaign=campaign)
            have_units.add(uid)
            out["triage_units"] += 1
        if direct:
            tid = scanner_task(led, campaign, direct, ACTOR)
            for uid in direct:
                led.append("unit.concluded", ACTOR, {"id": uid, "task": tid, "status": "defect",
                                                     "note": "Scanner: 5xx, finding chờ Verifier chạy lại"},
                           attempt=0, campaign=campaign)
            finish_task(led, campaign, tid, {"units": len(direct), "tests": len(direct), "findings": len(direct)})
    return out


def _basis(g):
    ex = g.get("example") or {}
    return {"group": g.get("id"), "check": g.get("code"), "title": g.get("title"), "kind": g.get("kind"),
            "detail": g.get("detail"), "count": g.get("count"), "operations": (g.get("operations") or [])[:10],
            "note": g.get("note"),
            "example": {"method": ex.get("method"), "url": ex.get("url"), "body": (ex.get("body") or "")[:300],
                        "status": ex.get("status"), "response": (ex.get("response") or "")[:300],
                        "message": (ex.get("message") or "")[:300]}}
