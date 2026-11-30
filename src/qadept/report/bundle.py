"""Diagnostic bundle (docs/features/F28-bundle.md, `docs/arch/10-observability-eval.md` mục 4).

Một file zip gửi về để gỡ lỗi: ledger, log session, traffic đã lọc, cấu hình không bí mật, kết quả preflight, phiên bản
framework, kit, model, report. Bí mật bị thay bằng `<redacted>`: giá trị biến môi trường được khai báo (`auth.vars`,
`target.env`), header xác thực, token dạng JWT, khóa có tên chứa password, secret, token, cookie, authorization."""
import io
import json
import os
import platform
import re
import sqlite3
import subprocess
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

SECRET_KEYS = re.compile(r"(password|passwd|secret|token|cookie|authorization|api[_-]?key|session[_-]?id)", re.I)
JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}")
KEYLIKE = re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|xox[abp]-[A-Za-z0-9-]{10,})\b")
TEXT_EXT = {".md", ".json", ".jsonl", ".txt", ".log", ".html", ".yaml", ".yml", ".csv", ".py", ".sh"}
MAX_FILE = 20_000_000


def secret_values(cfg):
    names = list((cfg.get("auth") or {}).get("vars") or []) + list((cfg.get("target") or {}).get("env") or [])
    return sorted({os.environ[n] for n in names if os.environ.get(n) and len(os.environ[n]) >= 8}, key=len, reverse=True)


def scrub_text(text, secrets):
    for s in secrets:
        text = text.replace(s, "<redacted>")
    text = JWT.sub("<redacted-jwt>", text)
    text = BEARER.sub(lambda m: m.group(1) + " <redacted>", text)
    return KEYLIKE.sub("<redacted-key>", text)


def scrub_obj(o, secrets):
    if isinstance(o, dict):
        return {k: ("<redacted>" if SECRET_KEYS.search(str(k)) and isinstance(v, (str, int, float)) and v not in ("", None)
                    else scrub_obj(v, secrets)) for k, v in o.items()}
    if isinstance(o, list):
        return [scrub_obj(x, secrets) for x in o]
    if isinstance(o, str):
        return scrub_text(o, secrets)
    return o


def _scrub_jsonl(text, secrets):
    out = []
    for line in text.splitlines():
        try:
            out.append(json.dumps(scrub_obj(json.loads(line), secrets), ensure_ascii=False))
        except ValueError:
            out.append(scrub_text(line, secrets))
    return "\n".join(out) + "\n"


def _versions(cfg):
    root = Path(__file__).resolve().parents[3]
    def git(*a):
        try:
            return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    kit = Path((cfg.get("sandbox") or {}).get("kit_dir") or "")
    return {"framework_commit": git("rev-parse", "HEAD"), "framework_dirty": bool(git("status", "--porcelain")),
            "python": platform.python_version(), "platform": platform.platform(),
            "kit_files": len(list(kit.rglob("*.py"))) if kit.exists() else None,
            "models": {"default": (cfg.get("sandbox") or {}).get("model"), **(cfg.get("role_models") or {})},
            "image": (cfg.get("sandbox") or {}).get("image")}


def _ledger_copy(src):
    """Bản chép nhất quán của SQLite (backup API), cả khi đang có tiến trình ghi."""
    tmp = io.BytesIO()
    a = sqlite3.connect(str(src))
    path = Path(str(src) + ".bundle-tmp")
    b = sqlite3.connect(str(path))
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    data = path.read_bytes()
    path.unlink()
    tmp.write(data)
    return tmp.getvalue()


def build(cfg, out_path=None, include_traffic=True, max_traffic_lines=20000):
    ws = Path(cfg["workspace"])
    secrets = secret_values(cfg)
    out_path = Path(out_path or ws / "reports" / "diagnostic-bundle.zip")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {"files": [], "skipped": []}
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name, data):
            z.writestr(name, data)
            manifest["files"].append(name)

        put("config.json", json.dumps(scrub_obj(cfg, secrets), ensure_ascii=False, indent=1, default=str))
        put("versions.json", json.dumps(_versions(cfg), ensure_ascii=False, indent=1))
        buf = io.StringIO()
        try:
            from ..preflight import check
            with redirect_stdout(buf):
                check(cfg, out=lambda s: print(s))
        except Exception as e:  # noqa: BLE001  preflight hỏng vẫn đóng bundle
            buf.write(f"preflight lỗi: {type(e).__name__}: {e}\n")
        put("preflight.txt", scrub_text(buf.getvalue(), secrets))
        led = ws / "ledger.db"
        if led.exists():
            raw = _ledger_copy(led)
            # Ledger có thể chứa câu trả lời model nhắc bí mật: lọc qua bản chép văn bản của event.
            tmpdb = out_path.with_suffix(".tmp.db")
            tmpdb.write_bytes(raw)
            c = sqlite3.connect(str(tmpdb))
            rows = c.execute("SELECT seq, ts, campaign, kind, actor, ref, attempt, payload FROM events ORDER BY seq").fetchall()
            for (seq, payload) in [(r[0], r[7]) for r in rows]:
                new = json.dumps(scrub_obj(json.loads(payload), secrets), ensure_ascii=False)
                if new != payload:
                    c.execute("UPDATE events SET payload = ? WHERE seq = ?", (new, seq))
            c.commit()
            c.close()
            from ..ledger.events import Ledger
            lb = Ledger(tmpdb)       # bảng trạng thái dựng lại từ event đã lọc
            lb.rebuild()
            lb.close()
            put("ledger.db", tmpdb.read_bytes())
            tmpdb.unlink()
        for sub, pattern in (("reports", "*"), ("area-maps", "*"), ("snapshots", "*.json")):
            d = ws / sub
            if d.exists():
                for f in sorted(d.rglob(pattern)):
                    if f.is_file() and f != out_path and f.suffix in TEXT_EXT and f.stat().st_size < MAX_FILE:
                        put(f"{sub}/{f.relative_to(d)}", scrub_text(f.read_text(errors="replace"), secrets))
        sess = ws / "sessions"
        if sess.exists():
            for f in sorted(sess.rglob("*")):
                if not f.is_file() or f.suffix not in TEXT_EXT:
                    continue
                if f.stat().st_size > MAX_FILE:
                    manifest["skipped"].append(f"sessions/{f.relative_to(sess)} (quá lớn)")
                    continue
                t = f.read_text(errors="replace")
                put(f"sessions/{f.relative_to(sess)}", _scrub_jsonl(t, secrets) if f.suffix == ".jsonl"
                    else scrub_text(t, secrets))
        if include_traffic:
            from .coverage import default_traffic
            tp = default_traffic(ws)
            if tp:
                lines = tp.read_text(errors="replace").splitlines()
                if len(lines) > max_traffic_lines:
                    manifest["skipped"].append(f"traffic: giữ {max_traffic_lines} dòng cuối trên {len(lines)}")
                    lines = lines[-max_traffic_lines:]
                put("traffic.jsonl", _scrub_jsonl("\n".join(lines), secrets))
        z.writestr("MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=1))
    return out_path, manifest
