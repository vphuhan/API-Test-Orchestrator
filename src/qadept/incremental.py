"""Kiểm thử tăng dần: baseline snapshot, diff, basis của unit, đánh dấu stale (docs/features/F25-incremental.md).

Code, 0 token (`docs/arch/07-incremental.md` mục 1, 2). Basis của unit (`docs/arch/05-work-and-state.md`, F13) tính lúc
chụp: hash phần spec của operation, dấu vân tay các file code của area (đường dẫn Analyst nhắc trong area map), hash câu
trích expectation, phiên bản service quan sát được."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

CODE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".java", ".kt", ".rb", ".php", ".cs", ".rs", ".scala"}
DOC_EXT = {".md", ".rst", ".txt", ".yaml", ".yml", ".json", ".html"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".mypy_cache", ".pytest_cache"}
METHODS = ("get", "put", "post", "delete", "patch", "head", "options")
PATH_RX = re.compile(r"[\w./-]+\.(?:py|js|ts|tsx|jsx|go|java|kt|rb|php|cs|rs|scala)\b")


def _h(obj):
    data = obj if isinstance(obj, (bytes, bytearray)) else json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()[:16]


def _resolve(spec, node, depth=0, seen=()):
    """Giải `$ref` nội bộ để hash phần schema mà operation thật sự dùng."""
    if depth > 12:
        return node
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/") and ref not in seen:
            cur = spec
            for part in ref[2:].split("/"):
                cur = cur.get(part, {}) if isinstance(cur, dict) else {}
            return _resolve(spec, cur, depth + 1, seen + (ref,))
        return {k: _resolve(spec, v, depth + 1, seen) for k, v in node.items() if k not in ("description", "summary",
                                                                                         "example", "examples")}
    if isinstance(node, list):
        return [_resolve(spec, x, depth + 1, seen) for x in node]
    return node


def spec_ops(spec):
    """{"METHOD /path": hash} theo tham số, request body, response, security (bỏ mô tả, ví dụ)."""
    default = spec.get("security")
    out = {}
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        shared = item.get("parameters") or []
        for m in METHODS:
            op = item.get(m)
            if isinstance(op, dict):
                body = {"parameters": _resolve(spec, shared + (op.get("parameters") or [])),
                        "requestBody": _resolve(spec, op.get("requestBody")),
                        "responses": _resolve(spec, op.get("responses")),
                        "security": op.get("security", default)}
                out[f"{m.upper()} {path}"] = _h(body)
    return out


def _walk(root, exts):
    root = Path(root)
    if not root.exists():
        return {}
    out = {}
    for p in root.rglob("*"):
        if p.is_file() and p.suffix in exts and not (set(p.relative_to(root).parts[:-1]) & SKIP_DIRS):
            try:
                out[str(p.relative_to(root))] = _h(p.read_bytes())
            except OSError:
                continue
    return out


def _roots_list(v):
    if not v:
        return {}
    return {k: Path(p) for k, p in v.items()} if isinstance(v, dict) else {"": Path(v)}


def area_files(led, repo_files, ws):
    """Đường dẫn file code Analyst nhắc trong area map mà có trong repo (khớp theo đuôi đường dẫn)."""
    out = {}
    names = list(repo_files)
    for a in led.query("SELECT id, map_path FROM areas"):
        text = ""
        for cand in (a["map_path"], Path(ws) / "area-maps" / f"{a['id']}.md"):
            if cand and Path(cand).exists():
                text = Path(cand).read_text(errors="replace")
                break
        hits = set()
        for m in PATH_RX.findall(text):
            m = m.lstrip("./")
            hits.update(n for n in names if n == m or n.endswith("/" + m))
        out[a["id"]] = sorted(hits)
    return out


def _quote_present(e, roots):
    src = e.get("source_path") or ""
    key, _, rel = src.partition("/")
    base = roots.get(key)
    cands = []
    if isinstance(base, dict):
        k2, _, rel2 = rel.partition("/")
        if k2 in base:
            cands.append(Path(base[k2]) / rel2)
    elif base:
        cands.append(Path(base) / rel)
    for p in cands:
        if p.exists():
            return " ".join((e.get("quote") or "").split()) in " ".join(p.read_text(errors="replace").split())
    return None   # không tìm được file: không kết luận


def take(led, spec, roots, ws, version=None):
    """Ảnh chụp: spec theo operation, file code và docs, câu trích expectation, basis từng unit."""
    repo = {}
    for name, p in _roots_list(roots.get("repo")).items():
        repo.update({(f"{name}/{k}" if name else k): v for k, v in _walk(p, CODE_EXT).items()})
    docs = {}
    for name, p in _roots_list(roots.get("docs")).items():
        docs.update({(f"{name}/{k}" if name else k): v for k, v in _walk(p, DOC_EXT).items()})
    if roots.get("input"):
        docs.update({f"input/{k}": v for k, v in _walk(roots["input"], DOC_EXT).items()})
    ops = spec_ops(spec)
    afiles = area_files(led, repo, ws)
    exps = {e["id"]: {"hash": _h(e["quote"] or ""), "present": _quote_present(e, roots)}
            for e in led.query("SELECT id, quote, source_path FROM expectations")}
    area_ops = {a["id"]: json.loads(a["operations"] or "[]") for a in led.query("SELECT id, operations FROM areas")}
    units = {}
    for u in led.query("SELECT id, area, subject, aspect, expectation, status FROM units"):
        subj = (u["subject"] or "").strip()
        covered = [subj] if " " in subj else [o for o in area_ops.get(u["area"], [])
                                             if o.partition(" ")[2] == subj.rstrip("/")
                                             or o.partition(" ")[2].startswith(subj.rstrip("/") + "/")]
        units[u["id"]] = {"ops": {o: ops.get(o) for o in covered},
                          "files": {f: repo.get(f) for f in afiles.get(u["area"], [])},
                          "expectation": u["expectation"],
                          "quote": (exps.get(u["expectation"]) or {}).get("hash") if u["expectation"] else None,
                          "status": u["status"]}
    return {"taken": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "version": version,
            "spec_ops": ops, "repo": repo, "docs": docs, "area_files": afiles, "expectations": exps, "units": units}


def save(led, snap, ws, campaign=None):
    d = Path(ws) / "snapshots"
    d.mkdir(parents=True, exist_ok=True)
    sid = f"S{len(list(d.glob('S*.json'))) + 1:03d}"
    p = d / f"{sid}.json"
    p.write_text(json.dumps(snap, ensure_ascii=False))
    led.append("snapshot.taken", "incremental", {"id": sid, "path": str(p), "ops": len(snap["spec_ops"]),
                                                 "files": len(snap["repo"]), "version": snap.get("version"),
                                                 "campaign": campaign}, ref=sid, campaign=campaign)
    return sid, p


def load(ws, sid=None):
    d = Path(ws) / "snapshots"
    files = sorted(d.glob("S*.json"))
    if not files:
        return None, None
    p = d / f"{sid}.json" if sid else files[-1]
    return p.stem, json.loads(p.read_text())


def diff(old, new):
    def kd(a, b):
        return {"added": sorted(set(b) - set(a)), "removed": sorted(set(a) - set(b)),
                "changed": sorted(k for k in set(a) & set(b) if a[k] != b[k])}
    exp_missing = sorted(k for k, v in new["expectations"].items() if v.get("present") is False
                         and (old["expectations"].get(k) or {}).get("present") is not False)
    return {"ops": kd(old["spec_ops"], new["spec_ops"]), "repo": kd(old["repo"], new["repo"]),
            "docs": kd(old["docs"], new["docs"]),
            "expectations_missing": exp_missing,
            "version": [old.get("version"), new.get("version")]}


def impact(old, d, new=None):
    """Unit bị ảnh hưởng (`arch/07` mục 2): {unit: (việc, lý do)}; việc là `stale` hoặc `dropped`.

    Area không ghi được file nào (basis thiếu) mà repo có file code đổi thì cả area stale (không chắc thì coi là đổi)."""
    out = {}
    removed, changed = set(d["ops"]["removed"]), set(d["ops"]["changed"])
    files = set(d["repo"]["changed"]) | set(d["repo"]["removed"])
    missing = set(d["expectations_missing"])
    any_code = bool(files or d["repo"]["added"])
    for uid, b in old["units"].items():
        ops = set(b["ops"])
        if ops and ops <= removed:
            out[uid] = ("dropped", "operation không còn trong spec")
        elif ops & changed:
            out[uid] = ("stale", "spec của operation đổi: " + ", ".join(sorted(ops & changed))[:200])
        elif set(b["files"]) & files:
            out[uid] = ("stale", "file code trong basis đổi: " + ", ".join(sorted(set(b["files"]) & files))[:200])
        elif b.get("expectation") and b["expectation"] in missing:
            out[uid] = ("stale", f"câu trích của {b['expectation']} không còn trong nguồn")
        elif not b["files"] and any_code:
            out[uid] = ("stale", "basis thiếu file code (area map không nhắc file nào) và repo có file đổi")
    return out


def apply(led, affected, campaign=None, requeue=True, actor="incremental"):
    """Ghi stale hoặc dropped; `requeue`: unit stale về ready cho run sau (lịch sử giữ event stale)."""
    n = {"stale": 0, "dropped": 0}
    for uid, (what, reason) in affected.items():
        u = led.one("SELECT status FROM units WHERE id = ?", (uid,))
        if not u or u["status"] in ("dropped", "in_progress"):
            continue
        led.append("unit.status", actor, {"id": uid, "status": what, "reason": reason}, campaign=campaign)
        n[what] += 1
        if what == "stale" and requeue:
            led.append("unit.requeued", actor, {"id": uid, "reason": "stale: " + reason}, campaign=campaign)
    return n


def format_diff(d, affected):
    L = [f"Phiên bản: {d['version'][0] or '-'} → {d['version'][1] or '-'}", ""]
    for k, title in (("ops", "Operation"), ("repo", "File code"), ("docs", "Docs")):
        x = d[k]
        L.append(f"- {title}: thêm {len(x['added'])}, xóa {len(x['removed'])}, đổi {len(x['changed'])}")
    L.append(f"- Câu trích expectation không còn trong nguồn: {len(d['expectations_missing'])}")
    st = sum(1 for v in affected.values() if v[0] == "stale")
    L += ["", f"Unit bị ảnh hưởng: {len(affected)} (stale {st}, dropped {len(affected) - st})"]
    for op in d["ops"]["added"][:30]:
        L.append(f"  - operation mới: `{op}`")
    return "\n".join(L)
