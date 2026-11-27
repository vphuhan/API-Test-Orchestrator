"""`kit st-triage`: gom failure của các lượt `kit st-scan` (và kết quả `kit authz-matrix`) thành nhóm, phân loại, giao
cho khía cạnh điều tra (mode Triage).

Nguồn: /work/out/st/*/ndjson-*.ndjson (từng failure, kèm request và response) và /work/out/authz-matrix.json.
Đầu ra: /work/out/triage.json và tóm tắt in ra.

- Nhóm: (mã check, operation, thông báo chuẩn hóa). Với 5xx, thông báo lấy từ body lỗi; mỗi nhóm giữ ví dụ **ngắn nhất**
  (request tối thiểu), số lần gặp, response mẫu.
- Bỏ lỗi hạ tầng: proxy báo upstream lỗi, path rác `schemathesis-probe`.
- Khía cạnh điều tra (4 phiên): `authz` (ST401/ST402, 5xx khi không xác thực, kết quả authz-matrix), `input-validation`
  (ST201/ST202, 5xx ở thao tác ghi), `query-semantics` (5xx ở GET có tham số query), `contract-errors` (5xx còn lại,
  lệch status/content-type/schema ST103/ST105/ST108, dùng sau khi xóa).
- Ưu tiên: 5xx và lỗi phân quyền (1) > input hợp lệ bị từ chối hoặc input sai được nhận (2) > lệch tài liệu (3).
  Nhóm 5xx cùng thông báo ở nhiều operation được gắn chung một `family` (gợi ý nguyên nhân chung, tìm endpoint anh em).
- Mỗi khía cạnh được **giao** tối đa `--per-aspect` nhóm ưu tiên cao nhất (bắt buộc xử lý); phần còn lại là `backlog`.

Coverage cho mode Triage: mỗi nhóm được giao một dòng trong /work/out/coverage.md:
    - triage T003: đã xác minh (<request, kết quả, finding/test>)
    - triage T003: đã loại, vì <lý do cụ thể: spec sai, hành vi đúng thiết kế, không tái hiện được...>
"""
import base64
import json
import re
from collections import defaultdict

from devflags import dev_derived_on
from kitcore import OUT, write_json

ASPECTS = ("authz", "input-validation", "query-semantics", "contract-errors")
WRITES = {"POST", "PUT", "PATCH", "DELETE"}
AUTH_PARAMS = {"api_key", "apikey", "access_token", "token", "key", "auth", "DOLAPIKEY"}
DOC_CODES = {"ST103", "ST105", "ST108"}
# authz-matrix (AZ01) cùng mức với authz: trước 20/11 được xếp đầu hàng đợi, ưu tiên rút ra từ lỗi Dolibarr (review overfit).
PRIO = {"authz-matrix": 1, "5xx": 1, "authz": 1, "input": 2, "doc": 3, "other": 3, "contradicted": 4}
NOAUTH = "(không xác thực)"
COV_RE = re.compile(r"^\s*[-*]\s*triage\s+(T\d+)\s*:\s*(.*)$", re.I)


def _b64(x, limit=400):
    if isinstance(x, dict) and "$base64" in x:
        try:
            return base64.b64decode(x["$base64"]).decode("utf-8", "replace")[:limit]
        except (ValueError, TypeError):
            return ""
    if isinstance(x, (dict, list)):
        return json.dumps(x, ensure_ascii=False)[:limit]
    return str(x or "")[:limit]


def _msg5xx(text):
    try:
        js = json.loads(text)
        if isinstance(js, dict):
            m = js.get("exception") or js.get("message") or js.get("detail") or js.get("error")
            if m:
                return str(m)
    except ValueError:
        pass
    t = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", t).strip()


def _norm(s):
    """Chuẩn hóa thông báo: thay UUID và số không phải mã status (khác 3 chữ số) bằng N; giữ mã status để phân biệt."""
    s = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{20,}", "N", s or "")
    s = re.sub(r"(?<!\d)(?!\d{3}(?!\d))\d+", "N", s)
    return re.sub(r"\s+", " ", s).strip()[:120]


def _aspect(code, method, has_auth, has_query):
    if code == "AZ01":
        return "authz", "authz-matrix"
    if code in ("ST401", "ST402"):
        return "authz", "authz"
    if code in ("ST201", "ST202"):
        return "input-validation", "input"
    if code == "ST101":
        if not has_auth:
            return "authz", "5xx"
        if method in WRITES:
            return "input-validation", "5xx"
        if has_query:
            return "query-semantics", "5xx"
        return "contract-errors", "5xx"
    if code in DOC_CODES:
        return "contract-errors", "doc"
    return "contract-errors", "other"


def _scan_failures():
    """Duyệt NDJSON, trả các bản ghi failure đã giải mã."""
    rows = []
    for nd in sorted((OUT / "st").glob("*/ndjson-*.ndjson")) if (OUT / "st").exists() else []:
        for line in nd.open(errors="replace"):
            if '"failure"' not in line:
                continue
            try:
                sf = json.loads(line).get("ScenarioFinished")
            except ValueError:
                continue
            if not sf or sf.get("status") != "failure":
                continue
            rec = sf.get("recorder") or {}
            for cid, checks in (rec.get("checks") or {}).items():
                case = ((rec.get("cases") or {}).get(cid) or {}).get("value") or {}
                it = (rec.get("interactions") or {}).get(cid) or {}
                req, resp = it.get("request") or {}, it.get("response") or {}
                body = _b64(req.get("body"), 300)
                text = _b64(resp.get("content"), 800)
                for c in checks:
                    f = (c.get("failure_info") or {}).get("failure")
                    if c.get("status") != "failure" or not f:
                        continue
                    rows.append({"code": f.get("code") or c.get("name"), "title": f.get("title") or c.get("name"),
                                 "operation": f.get("operation") or rec.get("label", "?"),
                                 "message": f.get("message") or "", "method": req.get("method") or case.get("method"),
                                 "url": req.get("uri") or "", "body": body, "status": resp.get("status_code"),
                                 "response": text, "has_auth": bool(case.get("headers", {}).get("Authorization")
                                                                     or (req.get("headers") or {}).get("Authorization")
                                                                     or case.get("auth_identity")),
                                 "has_query": bool(set(case.get("query") or {}) - AUTH_PARAMS), "scan": nd.parent.name})
    return rows


def _matrix():
    f = OUT / "authz-matrix.json"
    return json.loads(f.read_text()).get("rows", []) if f.exists() else []


def _list_detail_pairs(ops):
    """{detail_op: list_op} cho cặp GET /x và GET /x/{tham số}."""
    out = {}
    for op in ops:
        m, _, p = op.partition(" ")
        if m == "GET" and re.search(r"/\{[^}/]+\}/?$", p):
            lst = "GET " + re.sub(r"/\{[^}/]+\}/?$", "", p)
            if lst in ops or lst + "/" in ops:
                out[op] = lst if lst in ops else lst + "/"
    return out


def _matrix_rows():
    rows = []
    mat = _matrix()
    for r in mat:
        st = r.get("status") or 0
        noauth = r.get("account") == NOAUTH
        if st >= 500:
            code = "ST101"
        elif noauth and 200 <= st < 300 and r.get("secured"):
            code = "ST401"
        else:
            continue
        m, _, p = r["op"].partition(" ")
        rows.append({"code": code, "title": "Server error" if code == "ST101" else "Truy cập được khi không xác thực",
                     "operation": r["op"], "message": "", "method": m, "url": r["url"], "body": "", "status": st,
                     "response": r.get("body", ""), "has_auth": not noauth, "has_query": False,
                     "scan": f"authz-matrix[{r['account']}]"})
    # AZ01: cùng một tài khoản, list cho xem mà detail chặn (hoặc ngược lại): quyền không nhất quán trên cùng tài nguyên.
    by = defaultdict(dict)
    for r in mat:
        if r.get("account") != NOAUTH and r.get("status"):
            by[r["account"]][r["op"]] = r
    full = defaultdict(int)  # độ dài response 2xx lớn nhất của mỗi operation (tài khoản thấy nhiều nhất)
    for ops in by.values():
        for op, r in ops.items():
            if 200 <= r["status"] < 300:
                full[op] = max(full[op], r.get("len") or 0)
    for acc, ops in by.items():
        if not dev_derived_on():  # AZ01 rút từ lỗi tune; tắt ở cấu hình đối chứng B0 (lib/devflags.py)
            break
        for det, lst in _list_detail_pairs(set(ops)).items():
            a, b = ops[lst]["status"], ops[det]["status"]
            ok_a, ok_b = 200 <= a < 300, 200 <= b < 300
            # Không lọc theo độ dài list (ngưỡng 0,95 trước 20/11 chỉnh theo hình dạng lỗi Dolibarr): độ dài gần bằng
            # nhau không chứng minh list chứa cùng object. Sai khác list/detail chỉ là tín hiệu cần đối chiếu với quyền
            # kỳ vọng trong nguồn; agent quyết định theo service.md.
            if ok_a != ok_b and (a in (401, 403) or b in (401, 403)):
                rows.append({"code": "AZ01", "title": "Cùng tài khoản, list và detail cùng tài nguyên cho quyền khác nhau",
                             "operation": lst, "message": f"{lst} -> {a}, {det} -> {b}", "method": "GET",
                             "url": ops[lst]["url"], "body": "", "status": a, "response": "",
                             "has_auth": True, "has_query": False, "scan": f"authz-matrix[{acc}]", "account": acc,
                             "related": f"{det} ({ops[det]['url']})"})
    return rows


def _noauth_denied():
    """Operation mà authz-matrix đã gọi không xác thực và nhận 401/403."""
    return {r["op"] for r in _matrix() if r.get("account") == NOAUTH and r.get("status") in (401, 403)}


def build(per_aspect=8):
    rows = [r for r in _scan_failures() + _matrix_rows()
            if not (r["response"].startswith("bench-proxy") or "schemathesis-probe" in r["url"])]
    groups = {}
    denied = _noauth_denied()
    for r in rows:
        aspect, kind = _aspect(r["code"], r["method"], r["has_auth"], r["has_query"])
        # ST401 của Schemathesis mâu thuẫn với ma trận quyền (gọi không xác thực bị chặn): thường do công cụ không
        # bỏ hết thông tin xác thực. Chỉ nối theo operation nên chưa chắc cùng điều kiện request: để "chưa phân xử",
        # xếp cuối hàng đợi nhưng vẫn được giao nếu còn suất (20/11, review overfit; trước đây không bao giờ giao).
        if r["code"] == "ST401" and not r["scan"].startswith("authz-matrix") and r["operation"] in denied:
            kind = "contradicted"
        detail = _norm(_msg5xx(r["response"])) if r["code"] == "ST101" else _norm(r["message"])
        # Lệch tài liệu (status, content-type, schema): gom qua mọi operation theo (mã, thông báo) để không vỡ vụn
        key = (r["code"], "*" if kind == "doc" else r["operation"], detail, aspect)
        g = groups.get(key)
        size = len(r["url"]) + len(r["body"])
        if g is None:
            groups[key] = g = {"code": r["code"], "title": r["title"], "operation": r["operation"], "aspect": aspect,
                               "kind": kind, "detail": detail, "count": 0, "sources": set(), "example": r, "_size": size,
                               "operations": set(), "accounts": set()}
            if kind == "contradicted":
                g["note"] = ("chưa phân xử: authz-matrix gọi operation này không xác thực và nhận 401/403; phát lại đúng "
                             "request gốc bằng `kit replay` trước khi kết luận báo sai")
            if r.get("related"):
                g["related"] = r["related"]
        g["count"] += 1
        g["operations"].add(r["operation"])
        if r.get("account"):
            g["accounts"].add(r["account"])
        g["sources"].add(r["scan"].split("[")[0])
        if size < g["_size"]:
            g["example"], g["_size"] = r, size
    fam = defaultdict(list)
    for g in groups.values():
        if g["kind"] == "5xx" and g["detail"]:
            fam[g["detail"]].append(g)
    for i, (detail, gs) in enumerate(sorted(fam.items(), key=lambda kv: -len(kv[1])), 1):
        if len(gs) > 1:
            for g in gs:
                g["family"] = f"F{i}:{len(gs)} operation"
    ordered = sorted(groups.values(), key=lambda g: (PRIO.get(g["kind"], 3), -len(fam.get(g["detail"], [])), -g["count"]))
    out, used = [], defaultdict(int)
    for i, g in enumerate(ordered, 1):
        ex = g.pop("example")
        g.pop("_size")
        accs = sorted(g.pop("accounts"))
        if accs:
            g["accounts"] = accs
        # nhóm contradicted xếp cuối (PRIO 4), chỉ được giao khi còn suất
        assigned = used[g["aspect"]] < per_aspect and g["kind"] != "doc" or (g["kind"] == "doc" and used[g["aspect"]] < per_aspect // 2)
        if assigned:
            used[g["aspect"]] += 1
        ops = sorted(g.pop("operations"))
        if g["kind"] == "doc":
            g["operation"] = f"{len(ops)} operation" if len(ops) > 1 else ops[0]
        out.append({"id": f"T{i:03d}", **g, "sources": sorted(g["sources"]), "assigned": assigned,
                    "operations": ops[:40], "n_operations": len(ops),
                    "example": {k: ex[k] for k in ("method", "url", "body", "status", "response", "message", "has_auth")}})
    return out


def coverage_status():
    f = OUT / "coverage.md"
    st = {}
    if f.exists():
        for line in f.read_text(errors="replace").splitlines():
            m = COV_RE.match(line)
            if m:
                st[m.group(1).upper()] = m.group(2).strip()
    return st


def stats(groups, cov=None):
    cov = coverage_status() if cov is None else cov
    s = {"đã xác minh": 0, "đã loại": 0, "chưa xử lý": 0, "backlog": 0}
    for g in groups:
        c = cov.get(g["id"], "")
        if c.lower().startswith("đã xác minh"):
            s["đã xác minh"] += 1
        elif c.lower().startswith("đã loại") and not re.search(r"hết giờ|không đủ thời gian|chưa kịp", c, re.I):
            s["đã loại"] += 1
        elif g["assigned"]:
            s["chưa xử lý"] += 1
        else:
            s["backlog"] += 1
    return s


def assigned(aspect):
    """In nhóm được giao cho một khía cạnh, kèm request ví dụ (path tương đối) và lệnh `kit test add` mẫu."""
    import shlex
    from kitcore import base_url
    f = OUT / "triage.json"
    if not f.exists():
        raise SystemExit("chưa có triage.json (stage triage chưa chạy)")
    base = base_url().rstrip("/")
    gs = [g for g in json.loads(f.read_text())["groups"] if g["aspect"] == aspect and g["assigned"]]
    if not gs:
        print(f"không có nhóm nào được giao cho {aspect}; ghi một dòng decision log rồi kết thúc")
        return
    cov = coverage_status()
    print(f"{len(gs)} nhóm được giao cho {aspect} (ưu tiên từ trên xuống):")
    for g in gs:
        ex = g["example"]
        url = ex["url"]
        rel = url[len(base):] if base and url.startswith(base) else re.sub(r"^https?://[^/]+", "", url)
        rel = re.sub(r"[?&]api_key=[^&]*", "", rel).replace("?&", "?")
        body = ex.get("body") or ""
        req = f"{ex['method']} {rel}" + (f" {body}" if body.strip().startswith(("{", "[")) else "")
        done = cov.get(g["id"])
        print(f"\n{g['id']} [{g['code']} {g['kind']}] {g['operation']} x{g['count']}"
              + (f" family {g['family']}" if g.get("family") else "") + (f"  (đã có coverage: {done[:60]})" if done else ""))
        print(f"  thông báo: {(g['detail'] or g['title'])[:160]}")
        print(f"  ví dụ: {req[:300]} -> {ex['status']} (xác thực: {'có' if ex.get('has_auth') else 'KHÔNG'})")
        print(f"  response: {re.sub(chr(10), ' ', (ex.get('response') or ''))[:160]}")
        if g["code"] == "AZ01":
            print(f"  tài khoản: {', '.join(g.get('accounts', []))}; so với: {g.get('related', '')}")
            print("  việc: đọc quyền của các tài khoản này trong service.md; nếu nguồn nói tài khoản không có quyền với "
                  "tài nguyên thì bên trả 2xx là lỗi phân quyền (trích nguyên câu làm SOURCED), ngược lại ghi đã loại")
        acct = " --account none" if ex.get("has_auth") is False else " --account <tên>"
        exp = "status < 500" if g["kind"] == "5xx" else "status in [401, 403]" if g["code"] == "ST401" else "<kỳ vọng theo nguồn>"
        print(f"  mẫu: kit test add --name {g['id'].lower()} --request {shlex.quote(req[:300])}{acct} --expect '{exp}' "
              f"--source 'SOURCED: <RFC 9110 / spec / service.md>'")


def run(a):
    if getattr(a, "assigned", None):
        assigned(a.assigned)
        return
    if getattr(a, "stats", False):
        f = OUT / "triage.json"
        if not f.exists():
            raise SystemExit("chưa có triage.json")
        print(json.dumps(stats(json.loads(f.read_text())["groups"]), ensure_ascii=False))
        return
    groups = build(int(a.per_aspect))
    write_json(OUT / "triage.json", {"groups": groups})
    by = defaultdict(list)
    for g in groups:
        by[g["aspect"]].append(g)
    print(f"st-triage: {len(groups)} nhóm failure ({sum(g['assigned'] for g in groups)} được giao, "
          f"{sum(not g['assigned'] for g in groups)} backlog) -> {OUT/'triage.json'}")
    for asp in ASPECTS:
        gs = by.get(asp, [])
        if not gs:
            continue
        print(f"[{asp}] {sum(g['assigned'] for g in gs)} được giao / {len(gs)} nhóm")
        for g in [x for x in gs if x["assigned"]][:a.show]:
            ex = g["example"]
            print(f"  {g['id']} {g['code']} {g['operation']} x{g['count']}{' ' + g['family'] if g.get('family') else ''}: "
                  f"{(g['detail'] or g['title'])[:90]} | ví dụ {ex['method']} {ex['url'][-90:]} -> {ex['status']}")
    print("Mỗi nhóm được giao cần một dòng coverage: '- triage Txxx: đã xác minh (...)' hoặc '- triage Txxx: đã loại, vì ...'.")
