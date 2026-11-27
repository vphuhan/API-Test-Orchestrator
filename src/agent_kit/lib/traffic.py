"""Đọc traffic.jsonl do proxy ghi (chép logic giải mã từ harness/bench.py, vì container không import được harness)."""
import base64
import json
import re
import urllib.parse
import zlib

from kitcore import TRAFFIC, accounts

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def decode_body(body):
    if not isinstance(body, str) or not body.startswith("base64:"):
        return body
    raw = base64.b64decode(body[7:])
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
        except zlib.error:
            return body
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return body


def load(path=None):
    p = path or TRAFFIC
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(errors="replace").split("\n"):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("internal"):
            continue
        r["req_body"] = decode_body(r.get("req_body"))
        r["resp_body"] = decode_body(r.get("resp_body"))
        rows.append(r)
    return rows


def as_json(text):
    if not isinstance(text, str) or not text.strip() or text[0] not in "[{":
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def split_target(target):
    u = urllib.parse.urlsplit(target)
    return urllib.parse.unquote(u.path).rstrip("/") or "/", dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))


def norm_path(path):
    segs = []
    for s in path.split("/"):
        if s.isdigit() or UUID.match(s) or (len(s) >= 20 and re.fullmatch(r"[0-9a-zA-Z_-]+", s) and re.search(r"\d", s)):
            segs.append("{id}")
        else:
            segs.append(s)
    return "/".join(segs)


def header(entry, name, where="req_headers"):
    for k, v in (entry.get(where) or {}).items():
        if k.lower() == name.lower():
            return v
    return None


def account_of(entry, accts=None):
    accts = accts if accts is not None else accounts()
    hdrs = {k.lower(): v for k, v in (entry.get("req_headers") or {}).items()}
    for a in accts:
        if a["headers"] and all(hdrs.get(k.lower()) == v for k, v in a["headers"].items()):
            return a["name"]
    for a in accts:  # khớp một phần (ví dụ thiếu header phụ)
        if any(hdrs.get(k.lower()) == v for k, v in a["headers"].items()):
            return a["name"] + "?"
    auth = [k for k in hdrs if k in ("authorization", "x-api-key", "api-key", "x-token", "token") or "key" in k or "auth" in k]
    return "anon" if not auth else "other:" + ",".join(sorted(auth))


ITEM_KEYS = ("results", "data", "items", "content", "value", "records", "rows", "list", "entries")


def items_of(body):
    """Phần tử của một response dạng danh sách (mảng gốc, hoặc mảng dưới khóa phổ biến)."""
    if isinstance(body, list):
        return [x for x in body if isinstance(x, dict)]
    if isinstance(body, dict):
        for k in ITEM_KEYS:
            v = body.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
    return None


ID_KEYS = ("id", "key", "uuid", "ref", "name", "code")


def item_ids(item):
    return [str(item[k]) for k in ID_KEYS if k in item and isinstance(item[k], (str, int)) and str(item[k])]
