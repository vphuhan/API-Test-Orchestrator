"""`kit suite`: biến các request đã đi trong lượt thành bộ kịch bản hồi quy chạy lại được trên bản sạch (v3.5).

    kit suite build [--max 800]     # đọc traffic của lượt, ghi /work/out/scenarios/suite-*.json và snap-*.json
    kit suite prune [--minutes 2]   # chạy lại mỗi snap 2 lần, chỉ giữ phép kiểm cho kết quả đúng cả 2 lần
    kit suite stats                 # số operation, nhóm status và số phép kiểm giá trị bộ suite có

Vì sao: bộ test agent để lại là thứ chạy lại được sau lượt (mutation score, tầng 2 của phương pháp đo). Trước v3.5
chỉ có test agent tự viết bằng `kit test`, thường dùng id của object tạo trong lượt (sau reset thì 404) và chỉ phủ
một phần nhỏ operation đã đi được. Chỉ số quá trình nhắm tới: operation được bộ test để lại phủ / operation có
response trong lượt.

Cách dựng (không phụ thuộc service nào):
- chọn mỗi (method, path template, nhóm status) một request đại diện (request đầu tiên), bỏ request có body không
  phải JSON hoặc bị cắt;
- giá trị tham số path không có sẵn từ trước mà do một request ghi 2xx trước đó trả về (id, slug...) thì nối request
  tạo ra nó vào đầu kịch bản (lưu giá trị bằng `save`, thay bằng `{{biến}}`), tối đa 3 tầng;
- `suite-*`: kiểm nhóm status như lúc chạy và các khóa cấp đầu của body JSON;
- `snap-*` (response 2xx dạng JSON): kiểm thêm giá trị. Đây là kiểm hồi quy: hành vi quan sát ở lượt này được coi
  là đúng, nên nguồn ghi ASSUMED.
v3.5 bản 2 (23/11, theo research/reports/Giải pháp sẵn có cho bộ test để lại và lỗi thật.md):
- sinh nhiều phép kiểm giá trị (kiểu EvoMaster): giá trị vô hướng cấp đầu, lồng một tầng, số phần tử danh sách và
  trường vô hướng của tối đa 3 phần tử đầu; chỉ bỏ trước giá trị trông như sinh ngẫu nhiên/theo giờ (UUID, ngày giờ,
  hash), không bỏ theo tên trường;
- `prune` (kiểu FlakyCatch): chạy lại 2 lần, phép kiểm sai ở lần nào thì bỏ; bước tiền đề hoặc nhóm status hỏng thì
  giữ nguyên snap (trạng thái cuối lượt không nói được gì về bản sạch; bước chấm tự loại mục không ổn định).
"""
import json
import re

from kitcore import OUT, accounts, load_spec
from traffic import load

DIR = OUT / "scenarios"
WRITE = {"POST", "PUT", "PATCH"}
VOLATILE_VAL = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-|^\d{4}-\d{2}-\d{2}|^[0-9a-f]{16,}$|kit-|probe|^\d{9,}", re.I)


def _base(spec):
    """Tiền tố path chung của spec: basePath (Swagger 2) hoặc phần path của servers[0].url (OpenAPI 3)."""
    from urllib.parse import urlparse
    b = spec.get("basePath") or ""
    if not b and spec.get("servers"):
        b = urlparse(str(spec["servers"][0].get("url") or "")).path
    return b.rstrip("/")


def _rel(target):
    """Path ghi trong traffic là path đầy đủ; runner kịch bản ghép với API_URL, nên bỏ phần path của API_URL (vd
    /api/index.php) nếu có, để không bị lặp tiền tố."""
    from urllib.parse import urlparse
    from kitcore import base_url
    p = urlparse(base_url()).path.rstrip("/")
    return target[len(p):] if p and target.startswith(p + "/") else target


class Tpl:
    def __init__(self, spec):
        self.base = _base(spec)
        self.rx = []
        for p in (spec.get("paths") or {}):
            names = re.findall(r"\{([^}]+)\}", p)
            r = "^" + re.sub(r"\\\{[^}]+\\\}", "([^/]+)", re.escape(p)) + "/?$"
            self.rx.append((len(names), re.compile(r), p, names))
        self.rx.sort(key=lambda x: x[0])

    def match(self, target):
        path = target.split("?", 1)[0]
        if self.base and path.startswith(self.base + "/"):
            path = path[len(self.base):]
        for _, r, p, names in self.rx:
            m = r.match(path)
            if m:
                return p, list(zip(names, m.groups()))
        return None, []


def _account(hdrs):
    low = {k.lower(): v for k, v in (hdrs or {}).items()}
    for a in accounts():
        h = {k.lower(): v for k, v in a["headers"].items()}
        if h and all(low.get(k) == v for k, v in h.items()):
            return a["name"]
    if not any(k in low for k in ("authorization", "cookie", "x-api-key")):
        return "none"
    return None


def _json(s):
    if s in (None, ""):
        return None, True
    if not isinstance(s, str) or s.startswith("base64:"):
        return None, False
    try:
        return json.loads(s), True
    except ValueError:
        return None, False


def _producers(rows):
    """giá trị (chuỗi) -> (id request ghi 2xx đầu tiên trả nó, biểu thức lấy lại)."""
    out = {}
    for e in rows:
        if e["method"] not in WRITE or not isinstance(e.get("status"), int) or e["status"] // 100 != 2:
            continue
        js, ok = _json(e.get("resp_body"))
        cands = []
        if isinstance(js, dict):
            cands = [(k, v) for k, v in js.items() if isinstance(v, (str, int)) and not isinstance(v, bool)]
        elif isinstance(js, (str, int)) and not isinstance(js, bool):
            cands = [(None, js)]
        for k, v in cands:
            sv = str(v)
            if len(sv) < 1 or sv in out:
                continue
            out[sv] = (e["id"], f"body.{k}" if k else "body")
    return out


def _scalar(v):
    if isinstance(v, bool) or v is None or isinstance(v, (int, float)):
        return True
    return isinstance(v, str) and len(v) <= 120 and not VOLATILE_VAL.search(v)


def _acc(path, k):
    import keyword
    if isinstance(k, int):
        return f"{path}[{k}]"
    return f"{path}.{k}" if k.isidentifier() and not keyword.iskeyword(k) else f"{path}[{k!r}]"


def _assertions(js, cap=40):
    """Phép kiểm giá trị từ một response JSON: (biểu thức). Không lọc theo tên trường; prune lọc bằng chạy lại."""
    out = []

    def obj(o, path, depth, per):
        n = 0
        for k, v in o.items():
            if not isinstance(k, str) or len(out) >= cap or n >= per:
                break
            if isinstance(v, (dict, list)):
                if depth < 1:
                    node(v, _acc(path, k), depth + 1)
                continue
            if _scalar(v):
                out.append(f"{_acc(path, k)} == {v!r}")
                n += 1

    def node(v, path, depth):
        if isinstance(v, dict):
            obj(v, path, depth, 10 if depth == 0 else 6)
        elif isinstance(v, list) and len(out) < cap:
            out.append(f"len({path}) == {len(v)}")
            for i, x in enumerate(v[:3]):
                if isinstance(x, dict):
                    obj(x, _acc(path, i), depth + 1, 6)
                elif _scalar(x) and not isinstance(x, (dict, list)):
                    out.append(f"{_acc(path, i)} == {x!r}")
    node(js, "body", 0)
    return out[:cap]


def build_suite(a):
    spec = load_spec()
    tpl = Tpl(spec)
    rows = [e for e in load() if isinstance(e.get("status"), int)]
    by_id = {e["id"]: e for e in rows}
    prod = _producers(rows)
    chosen, seen = [], set()
    for e in rows:
        if e.get("req_body_truncated"):
            continue
        t, params = tpl.match(e["target"])
        if not t:
            continue
        body, ok = _json(e.get("req_body"))
        if not ok:
            continue
        k = (e["method"], t, e["status"] // 100)
        if k in seen:
            continue
        seen.add(k)
        chosen.append((e, t, params, body))
        if len(chosen) >= a.max:
            break

    DIR.mkdir(parents=True, exist_ok=True)
    for old in list(DIR.glob("suite-*.json")) + list(DIR.glob("snap-*.json")):
        old.unlink()
    n_suite = n_snap = n_dep = 0

    def chain(e, depth, vars_used):
        """Bước tiền đề cho request e: thay giá trị path do request trước tạo bằng biến."""
        steps, target = [], e["target"]
        _, params = tpl.match(e["target"])
        for name, val in params:
            p = prod.get(val)
            if not p or p[0] >= e["id"] or depth >= 3:
                continue
            pe = by_id[p[0]]
            pbody, ok = _json(pe.get("req_body"))
            if not ok:
                continue
            var = f"v{len(vars_used) + 1}"
            vars_used.append(var)
            pre, ptarget = chain(pe, depth + 1, vars_used)
            steps += pre
            acc = _account(pe.get("req_headers"))
            st = {"request": f"{pe['method']} {_rel(ptarget)}", "expect": ["status // 100 == 2"], "save": {var: p[1]}}
            if pbody is not None:
                st["body"] = pbody
            if acc:
                st["account"] = acc
            else:
                st["headers"] = {k: v for k, v in pe["req_headers"].items() if k.lower() in ("authorization", "cookie")}
            steps.append(st)
            target = target.replace(val, "{{" + var + "}}")
        return steps, target

    for i, (e, t, params, body) in enumerate(chosen, 1):
        pre, target = chain(e, 0, [])
        n_dep += bool(pre)
        acc = _account(e.get("req_headers"))
        grp = e["status"] // 100
        js, _ = _json(e.get("resp_body"))
        exp = [f"status // 100 == {grp}"]
        if isinstance(js, dict) and not e.get("resp_body_truncated"):
            keys = [k for k in list(js)[:8] if isinstance(k, str)]
            if keys:
                exp.append(" and ".join(f"contains(body, {k!r})" for k in keys))  # eval không cho genexpr thấy body
        last = {"request": f"{e['method']} {_rel(target)}", "expect": exp, "check": True}
        if body is not None:
            last["body"] = body
        if acc:
            last["account"] = acc
        else:
            last["headers"] = {k: v for k, v in e["req_headers"].items() if k.lower() in ("authorization", "cookie")}
        slug = re.sub(r"[^A-Za-z0-9]+", "-", f"{e['method']}-{t}").strip("-")[:50]
        src = f"ASSUMED: hồi quy, hành vi quan sát ở lượt này (request #{e['id']}, {e['method']} {t} -> {e['status']})"
        sc = {"name": f"suite-{i:04d}-{slug}", "source": src, "steps": pre + [last]}
        (DIR / f"{sc['name']}.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1))
        n_suite += 1
        if grp == 2 and isinstance(js, (dict, list)) and not e.get("resp_body_truncated"):
            snap = _assertions(js)
            if snap:
                last2 = {**last, "expect": exp + snap}
                sc2 = {"name": f"snap-{i:04d}-{slug}", "source": src, "steps": pre + [last2]}
                (DIR / f"{sc2['name']}.json").write_text(json.dumps(sc2, ensure_ascii=False, indent=1))
                n_snap += 1
    ops = {(m, t) for (m, t, _) in seen}
    print(f"suite: {n_suite} kịch bản suite, {n_snap} snap, {n_dep} có tiền đề nối từ request trước; phủ {len(ops)} "
          f"operation, {len(seen)} cặp (operation, nhóm status). Lưu {DIR}/suite-*.json, snap-*.json")


def _replay(sc):
    """Chạy kịch bản (prune đã đổi RESULTS và chặn stdout); trả (ok tiền đề, [ok từng expect của bước cuối])."""
    import scenario
    rec = scenario.run_one(sc)
    steps = rec["steps"]
    if len(steps) < len(sc["steps"]) or not all(x.get("ok") for x in steps[:-1]):
        return False, []
    return True, [c["ok"] for c in steps[-1].get("checks", [])]


def prune(a):
    """Chạy lại mỗi snap 2 lần trên trạng thái cuối lượt, bỏ phép kiểm giá trị không đúng cả 2 lần.

    Tiền đề hoặc status hỏng khi chạy lại thường do lượt đã đổi trạng thái (xóa, sửa object), không nói được gì về
    bản sạch: giữ nguyên snap đó. Mục không ổn định trên bản sạch do bước chấm (2 lần chạy gốc) loại.
    """
    import contextlib
    import io
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    import scenario
    t_end = time.time() + float(a.minutes) * 60
    files = sorted(DIR.glob("snap-*.json"))
    stat = {"giữ": 0, "bỏ snap": 0, "không xét": 0, "chưa kịp": 0, "kiểm trước": 0, "kiểm sau": 0}
    lock = threading.Lock()

    def add(k, n=1):
        with lock:
            stat[k] += n

    def one(p):
        if time.time() > t_end:
            add("chưa kịp")
            return
        sc = json.loads(p.read_text())
        exp = sc["steps"][-1]["expect"]
        keep = [True] * len(exp)
        for _ in range(2):
            ok, checks = _replay(sc)
            if not ok or len(checks) != len(exp) or not checks[0]:
                add("không xét")
                return
            keep = [k and c for k, c in zip(keep, checks)]
        new = [e for e, k in zip(exp, keep) if k]
        add("kiểm trước", len(exp) - 1)
        n_val = sum(1 for i, (e, k) in enumerate(zip(exp, keep)) if k and i > 0 and not e.startswith("contains("))
        if n_val == 0:
            p.unlink()
            add("bỏ snap")
            return
        sc["steps"][-1]["expect"] = new
        p.write_text(json.dumps(sc, ensure_ascii=False, indent=1))
        add("giữ")
        add("kiểm sau", len(new) - 1)

    old = scenario.RESULTS
    scenario.RESULTS = DIR / ".prune-results.jsonl"
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            with ThreadPoolExecutor(4) as ex:
                list(ex.map(one, files))
    finally:
        scenario.RESULTS = old
        (DIR / ".prune-results.jsonl").unlink(missing_ok=True)
    print(f"suite prune: {len(files)} snap; giữ {stat['giữ']} (phép kiểm {stat['kiểm trước']} -> {stat['kiểm sau']}), "
          f"bỏ {stat['bỏ snap']} (không còn phép kiểm giá trị đúng cả 2 lần), không xét {stat['không xét']} "
          f"(tiền đề/status hỏng trên trạng thái cuối lượt, giữ nguyên), chưa kịp {stat['chưa kịp']}")


def stats(_a):
    ops, pairs, n_val = set(), set(), 0
    for p in DIR.glob("suite-*.json"):
        sc = json.loads(p.read_text())
        m, path = sc["steps"][-1]["request"].split(" ", 1)
        ops.add((m, path))
        pairs.add((m, path, sc["steps"][-1]["expect"][0]))
    snaps = list(DIR.glob("snap-*.json"))
    for p in snaps:
        n_val += sum(1 for e in json.loads(p.read_text())["steps"][-1]["expect"][1:] if not e.startswith("contains("))
    print(f"suite: {len(pairs)} kịch bản, {len(ops)} (method, path); snap: {len(snaps)} kịch bản, {n_val} phép kiểm giá trị")


def run(a):
    {"build": build_suite, "prune": prune, "stats": stats}[a.suite_cmd or "build"](a)
