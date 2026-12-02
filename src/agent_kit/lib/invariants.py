"""`kit invariants`: kiểm bất biến tổng quát trên traffic của chính lượt chạy (offline, không gửi request).

Mỗi bất biến báo số mẫu đủ điều kiện (n_samples) và các vi phạm kèm id request trong traffic. Vi phạm là
**ứng viên**: phải gọi lại để xác minh rồi mới ghi `kit finding add --verified`.

I1 list/detail: cùng tài khoản, list trả phần tử nhưng detail của phần tử bị 401/403, hoặc list bị từ chối
   nhưng detail cho phép.
I2 kiểu nội dung: trường khai báo kiểu nội dung (mediaType, contentType, mimeType...) của một object không
   khớp nội dung thật lấy về từ path kết thúc bằng tên/id của object đó; header Content-Type JSON mà body
   không phải JSON.
I3 tổng số: total/count khác số phần tử khi đây là trang đầu và số phần tử nhỏ hơn giới hạn trang.
I4 lọc: query field=value nhưng phần tử trả về có field khác value.
I5 đọc lại sau ghi: giá trị vô hướng đã gửi khác giá trị đọc lại ngay sau đó.
I6 trường đã gửi bị báo thiếu: lỗi 4xx nói một trường là bắt buộc/null/thiếu dù request đã gửi giá trị
   khác null cho trường đó.
I7 dùng sau khi xóa: DELETE 2xx rồi GET cùng path vẫn 2xx.
I8 lỗi 5xx: nhóm theo (method, path chuẩn hóa, thông báo), mỗi nhóm một request.
v3.1 (21/11, báo cáo "Cải thiện kiểm thử API tự động", dòng 1, 2, 9):
I9 cấu trúc: object của cùng một loại (cùng collection, cùng giá trị trường phân loại `type`/`kind` nếu có) mà thiếu
   khóa có ở >= 90% object cùng nhóm (ít nhất 5 object), kể cả khóa lồng một cấp (`summary_fields.x.y`).
I10 liên kết khóa ngoại: object có `related` thì khóa ngoại có giá trị (`x` khác null, cùng tên với khóa của
   `related` ở đa số object cùng loại) phải có `related.x`.
I11 phiên của người gọi: request mang cookie phiên mà response đặt lại cookie phiên khác (phiên bị xoay) trên một
   request không phải đăng nhập/đăng xuất.
I12 ghi bị từ chối không đổi trạng thái: GET 2xx, rồi PUT/PATCH/POST cùng path bị 4xx, rồi GET 2xx: các trường vô
   hướng không biến động phải giữ nguyên.

Hai loại (cổng bằng chứng, quyết định Q-02 ngày 19/11):
- **giao thức** (`class: protocol`): vi phạm quy ước HTTP, báo thẳng là lỗi được sau khi gọi lại: I8 (5xx),
  header Content-Type khác body (phần header của I2), I7 (đã xóa vẫn đọc được).
- **thiết kế** (`class: design`): kỳ vọng phụ thuộc thiết kế của service, chỉ là **nghi vấn**, mặc định ASSUMED:
  I1 (list cho xem, detail chặn có thể là chính sách hợp lệ), I2 phần `mediaType` khai báo, I3, I4, I5 (server
  có thể chuẩn hóa giá trị), I6. Chỉ thành lỗi khi có nguồn (spec, service.md, tài liệu) nói rõ kỳ vọng; với I1
  cần thêm: list lộ chính các trường mà detail bảo vệ.

Nguồn gốc (20/11): I1, phần trường khai báo của I2, I4, I5, I6 được gợi từ dạng lỗi của các case tune và chỉnh trên
traffic tune; tắt được bằng KIT_DEV_DERIVED=off (lib/devflags.py). I2 phần header, I3, I7, I8 là quy ước chung.
"""
import json
import re
from collections import defaultdict

from devflags import DEV_INVARIANTS, dev_derived_on
from oracle_layers import apply as apply_layers, i5_options, load_rules
from kitcore import OUT, accounts, write_json
from traffic import account_of, as_json, header, item_ids, items_of, load, norm_path, split_target

CT_KEYS = ("mediaType", "mediatype", "media_type", "contentType", "content_type", "mimeType", "mime_type", "mimetype")
NON_FILTER = {"limit", "offset", "page", "size", "start", "sort", "order", "ordering", "fields", "expand", "format",
              "q", "search", "per_page", "page_size", "pagesize", "brief", "include", "exclude", "lang", "depth",
              "api_key", "access_token", "token", "_", "callback", "sqlfilters", "properties"}
TOTAL_KEYS = ("total", "count", "totalCount", "total_count", "totalElements", "total_results")
LIMIT_KEYS = ("limit", "size", "per_page", "page_size", "pageSize", "max", "top")
OFFSET_KEYS = ("offset", "start", "page", "skip", "first")
MISSING_RE = re.compile(r"is required|field required|required field|cannot be null|may not be null|must not be null|"
                        r"is missing|must be provided|cannot be blank|may not be blank|cannot be empty|missing required", re.I)


def _family(s):
    s = (s or "").lower()
    if "json" in s:
        return "json"
    if "xml" in s or "bpmn" in s:
        return "xml"
    if "html" in s:
        return "html"
    if s.startswith("text/"):
        return "text"
    if s.startswith("image/") or "octet" in s or "zip" in s or "pdf" in s:
        return "binary"
    return None


def _sniff(body):
    if not isinstance(body, str) or not body.strip():
        return None
    if body.startswith("base64:"):
        return "binary"
    t = body.lstrip()
    if t[0] in "{[":
        try:
            json.loads(t)
            return "json"
        except ValueError:
            return None
    if t.startswith("<"):
        return "html" if t[:200].lower().startswith(("<!doctype html", "<html")) else "xml"
    return "text"


ISO_DT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}(?::\d{2})?)(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$")


def _norm_text(x):
    import unicodedata
    return " ".join(unicodedata.normalize("NFC", str(x)).split()).casefold()


def _dt_eq(a, b):
    """Hai chuỗi ngày giờ ISO coi là bằng nhau nếu phần có ở cả hai khớp (bỏ phần thập phân giây, múi giờ Z/+00:00)."""
    ma, mb = ISO_DT_RE.match(str(a).strip()), ISO_DT_RE.match(str(b).strip())
    if not (ma and mb) or ma.group(1) != mb.group(1):
        return False
    ta, tb = ma.group(2), mb.group(2)
    if ta and tb and ta[:5] != tb[:5]:
        return False
    za, zb = (ma.group(3) or "").replace("+00:00", "Z").replace("+0000", "Z"), (mb.group(3) or "").replace("+00:00", "Z").replace("+0000", "Z")
    return not (za and zb and za != zb)


def _scalar_eq(sent, got):
    """So giá trị vô hướng đã gửi với giá trị đọc lại (I5). Sửa 25/11: đọc lại là list thì khớp khi có phần tử khớp
    (server bọc giá trị đơn thành list); chuỗi so sau chuẩn hóa Unicode, khoảng trắng, hoa thường; ngày giờ ISO so theo
    phần chung."""
    if isinstance(got, list):
        return any(_scalar_eq(sent, g) for g in got)
    if isinstance(got, dict):
        for k in ("id", "value", "key", "name", "label", "slug"):
            if k in got and _scalar_eq(sent, got[k]):
                return True
        return False
    if isinstance(sent, bool) or isinstance(got, bool):
        return str(sent).lower() == str(got).lower()
    try:
        return float(sent) == float(got)
    except (TypeError, ValueError):
        pass
    return _norm_text(sent) == _norm_text(got) or _dt_eq(sent, got)


# I5: trường server tự tính (đọc lại khác giá trị gửi là bình thường) và trường chỉ ghi (không đọc lại hoặc bị che)
I5_COMPUTED_RE = re.compile(r"(^|_)(created|modified|updated|timestamp|version|etag|revision)($|_)|_at$|_on$|"
                            r"^(date|last)_?(added|updated|modified|made)$", re.I)
I5_COMPUTED_CAMEL_RE = re.compile(r"[a-z](At|On)$|^(createdAt|updatedAt|modifiedAt|dateAdded|dateUpdated|lastModified)$")
I5_WRITE_ONLY_RE = re.compile(r"pass(word)?|secret|token|api_?key|private_?key|credential", re.I)
MASKED_RE = re.compile(r"^(\*+|\$encrypted\$|<redacted>|redacted|\*\*\*\*.*)$", re.I)


def _spec_flag_fields():
    """Tên trường mà MỌI schema có trường đó đều khai readOnly (hoặc writeOnly). Xấp xỉ theo tên: trường chỉ readOnly
    ở một vài schema (ví dụ `name` của object lồng) vẫn được so, tránh bỏ sót lỗi thật."""
    seen, ro_n, wo_n = {}, {}, {}
    try:
        from kitcore import load_spec
        spec = load_spec()
    except (Exception, SystemExit):  # noqa: BLE001
        return set(), set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in (x.get("properties") or {}).items():
                if isinstance(v, dict):
                    seen[k] = seen.get(k, 0) + 1
                    ro_n[k] = ro_n.get(k, 0) + bool(v.get("readOnly"))
                    wo_n[k] = wo_n.get(k, 0) + bool(v.get("writeOnly"))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(spec)
    return ({k for k, n in seen.items() if ro_n[k] == n}, {k for k, n in seen.items() if wo_n[k] == n})


def i5_skip(field, sent, got, opts, spec_ro=(), spec_wo=()):
    """Lý do bỏ qua một trường khi so I5, hoặc None nếu phải so."""
    if field in opts.get("ignore_fields", ()):
        return "luật bỏ qua"
    if (field in opts.get("computed_fields", ()) or field in spec_ro or I5_COMPUTED_RE.search(field)
            or I5_COMPUTED_CAMEL_RE.search(field)):
        return "server tính"
    if field in opts.get("write_only_fields", ()) or field in spec_wo or I5_WRITE_ONLY_RE.search(field):
        return "chỉ ghi"
    if isinstance(got, str) and MASKED_RE.match(got.strip()) and not (isinstance(sent, str) and MASKED_RE.match(sent.strip())):
        return "bị che"
    return None


PROTOCOL = {"I7", "I8"}  # cộng phần header của I2 (gắn riêng trên từng vi phạm)


# F43: bất biến của kit ứng với standard invariant nào (/kit/standards/invariants.md); dùng mã này làm nguồn
# (`kit finding add --expect-from standard`, quote của rule) khi xác minh vi phạm.
STANDARD = {"I5": "S03", "I7": "S13", "I8": "S08", "I12": "S07"}


def _v(code, title, req_ids, detail, cls=None):
    out = {"code": code, "class": cls or ("protocol" if code in PROTOCOL else "design"), "title": title,
           "request_ids": req_ids, "detail": detail}
    if code in STANDARD:
        out["standard"] = STANDARD[code]
    return out


def check(entries, accts, literal_paths=(), rules=None):
    rules = rules or []
    spec_ro, spec_wo = _spec_flag_fields()
    acct = {e["id"]: account_of(e, accts) for e in entries}
    res = {k: {"n_samples": 0, "violations": []} for k in ("I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8",
                                                            "I9", "I10", "I11", "I12")}
    check_v31(entries, res)
    gets = [e for e in entries if e.get("method") == "GET"]

    # I1 list/detail
    lists = defaultdict(lambda: {"allow": [], "deny": [], "ids": set()})
    for e in gets:
        path, q = split_target(e["target"])
        body = as_json(e.get("resp_body"))
        items = items_of(body)
        st = e.get("status", 0)
        L = lists[(acct[e["id"]], path)]
        if 200 <= st < 300 and items:
            L["allow"].append(e["id"])
            for it in items:
                L["ids"].update(item_ids(it)[:1])
        elif st in (401, 403) and not q:
            L["deny"].append(e["id"])
    details = defaultdict(lambda: {"allow": [], "deny": []})
    lits = tuple(p.rstrip("/") for p in literal_paths if "{" not in p and p.count("/") >= 2)
    for e in gets:
        path, _ = split_target(e["target"])
        parent, _, last = path.rpartition("/")
        if not parent or (lits and path.endswith(lits)):  # path cố định trong spec (ví dụ /users/info), không phải detail
            continue
        st = e.get("status", 0)
        D = details[(acct[e["id"]], parent, last)]
        body = as_json(e.get("resp_body"))
        if 200 <= st < 300 and isinstance(body, dict) and len(body) >= 3 and last in {str(v) for v in body.values() if isinstance(v, (str, int))}:
            D["allow"].append(e["id"])  # chỉ tính khi detail trả về đúng object được hỏi
        elif st in (401, 403):
            D["deny"].append(e["id"])
    seen = set()
    for (a, parent, last), D in details.items():
        L = lists.get((a, parent))
        if not L:
            continue
        key = (a, parent)
        if L["allow"] and D["deny"] and (last in L["ids"] or not L["ids"]):
            res["I1"]["n_samples"] += 1
            if key not in seen:
                seen.add(key)
                res["I1"]["violations"].append(_v("I1", f"[{a}] list {parent} cho phép (2xx có phần tử) nhưng detail {parent}/{last} bị {details[(a, parent, last)]['deny'] and 'từ chối'}",
                                                  [L["allow"][0], D["deny"][0]], {"account": a, "list": parent, "detail_id": last}))
        elif L["deny"] and D["allow"]:
            res["I1"]["n_samples"] += 1
            if key not in seen:
                seen.add(key)
                res["I1"]["violations"].append(_v("I1", f"[{a}] list {parent} bị từ chối nhưng detail {parent}/{last} cho phép",
                                                  [L["deny"][0], D["allow"][0]], {"account": a, "list": parent, "detail_id": last}))
        elif (L["allow"] and D["allow"]) or (L["deny"] and D["deny"]):
            res["I1"]["n_samples"] += 1

    res["I1"]["violations"].sort(key=lambda v: 0 if "cho phép (2xx" in v["title"] else 1)

    # I2 kiểu nội dung
    declared = {}
    for e in gets:
        if not (200 <= e.get("status", 0) < 300):
            continue
        body = as_json(e.get("resp_body"))
        objs = items_of(body) or ([body] if isinstance(body, dict) else [])
        for o in objs:
            ct = next((o[k] for k in CT_KEYS if isinstance(o.get(k), str)), None)
            if not ct:
                continue
            for k in ("name", "id", "filename", "fileName", "key"):
                if isinstance(o.get(k), str) and o[k]:
                    declared.setdefault(o[k].rsplit("/", 1)[-1], (ct, e["id"]))
    for e in gets:
        st = e.get("status", 0)
        if not (200 <= st < 300):
            continue
        path, _ = split_target(e["target"])
        last = path.rsplit("/", 1)[-1]
        sniff = _sniff(e.get("resp_body"))
        meta = as_json(e.get("resp_body"))
        is_meta = isinstance(meta, dict) and any(k in meta for k in CT_KEYS)  # đây là metadata, không phải nội dung
        if last in declared and sniff and not is_meta:
            ct, src = declared[last]
            fam = _family(ct)
            if fam and sniff:
                res["I2"]["n_samples"] += 1
                compatible = fam == sniff or (fam == "text" and sniff in ("json", "xml", "text")) or (fam == "xml" and sniff == "html")
                if not compatible:
                    res["I2"]["violations"].append(_v("I2", f"object '{last}' khai {ct} nhưng nội dung thật là {sniff}",
                                                      [src, e["id"]], {"declared": ct, "actual": sniff, "path": path}))
        hct = header(e, "content-type", "resp_headers")
        if hct and _family(hct) == "json" and sniff and sniff not in ("json",) and not e.get("resp_body_truncated"):
            res["I2"]["violations"].append(_v("I2", f"{path}: header Content-Type {hct} nhưng body là {sniff}", [e["id"]],
                                              {"header": hct, "actual": sniff}, cls="protocol"))
    res["I2"]["violations"] = _dedupe(res["I2"]["violations"], lambda v: v["title"])

    # I3 tổng số, I4 lọc
    for e in gets:
        if not (200 <= e.get("status", 0) < 300):
            continue
        path, q = split_target(e["target"])
        body = as_json(e.get("resp_body"))
        items = items_of(body)
        if items is None or e.get("resp_body_truncated"):
            continue
        if isinstance(body, dict):
            tot = next((body[k] for k in TOTAL_KEYS if isinstance(body.get(k), int)), None)
            lim = next((q[k] for k in LIMIT_KEYS if k in q), None)
            off = next((q[k] for k in OFFSET_KEYS if k in q), None)
            first = off in (None, "0", "1") if off is not None else True
            if tot is not None and first:
                res["I3"]["n_samples"] += 1
                small = lim is not None and lim.isdigit() and len(items) < int(lim)
                if len(items) > tot or (small and tot != len(items)):
                    res["I3"]["violations"].append(_v("I3", f"{path}: total={tot} nhưng trả {len(items)} phần tử (limit={lim})",
                                                      [e["id"]], {"query": q}))
        for k, val in q.items():
            if k.lower() in NON_FILTER or not val or not items:
                continue
            if not any(k in it for it in items):
                continue
            res["I4"]["n_samples"] += 1
            bad = [it for it in items if k in it and not _scalar_eq(val, it[k]) and not isinstance(it[k], list)]
            if bad and len(bad) == len([it for it in items if k in it]):
                res["I4"]["violations"].append(_v("I4", f"{path}?{k}={val}: {len(bad)}/{len(items)} phần tử có {k} khác giá trị lọc",
                                                  [e["id"]], {"example": str(bad[0].get(k))[:80]}))
    res["I4"]["violations"] = _dedupe(res["I4"]["violations"], lambda v: v["title"].split(":")[0])

    # I5 đọc lại sau ghi, I7 dùng sau khi xóa
    order = sorted(entries, key=lambda e: e["id"])
    pending, deleted = {}, {}
    for e in order:
        m, st = e.get("method"), e.get("status", 0)
        path, _ = split_target(e["target"])
        a = acct[e["id"]]
        if m in ("POST", "PUT", "PATCH") and 200 <= st < 300:
            sent = as_json(e.get("req_body"))
            if not isinstance(sent, dict):
                continue
            target = path
            if m == "POST":
                rb = as_json(e.get("resp_body"))
                rid = item_ids(rb)[:1] if isinstance(rb, dict) else []
                loc = header(e, "location", "resp_headers")
                if loc:
                    target = split_target(loc)[0]
                elif rid:
                    target = path + "/" + rid[0]
                else:
                    continue
            pending[(a, target)] = (e["id"], {k: v for k, v in sent.items() if isinstance(v, (str, int, float, bool))})
            deleted.pop((a, target), None)
        elif m == "DELETE" and 200 <= st < 300:
            deleted[(a, path)] = e["id"]
            pending.pop((a, path), None)
        elif m == "GET":
            got = as_json(e.get("resp_body"))
            if (a, path) in pending and 200 <= st < 300 and isinstance(got, dict):
                wid, sent = pending.pop((a, path))
                res["I5"]["n_samples"] += 1
                opts = i5_options(path, rules)
                diff = {k: (v, got[k]) for k, v in sent.items() if k in got and got[k] is not None
                        and not i5_skip(k, v, got[k], opts, spec_ro, spec_wo) and not _scalar_eq(v, got[k])}
                if diff:
                    res["I5"]["violations"].append(_v("I5", f"{path}: đọc lại khác giá trị đã ghi ở {len(diff)} trường "
                                                      f"({', '.join(list(diff)[:5])})", [wid, e["id"]],
                                                      {k: [str(x)[:60] for x in v] for k, v in list(diff.items())[:5]}))
            if (a, path) in deleted:
                res["I7"]["n_samples"] += 1
                if 200 <= st < 300:
                    res["I7"]["violations"].append(_v("I7", f"{path}: DELETE thành công nhưng GET sau đó vẫn {st}",
                                                      [deleted[(a, path)], e["id"]], {}))
                deleted.pop((a, path), None)

    # I6 trường đã gửi bị báo thiếu/null
    for e in entries:
        st = e.get("status", 0)
        if e.get("method") not in ("POST", "PUT", "PATCH") or not (400 <= st < 500):
            continue
        sent = as_json(e.get("req_body"))
        err = as_json(e.get("resp_body"))
        if not isinstance(sent, dict):
            continue
        flat = {}
        for k, v in sent.items():
            flat[k] = v
        msgs = []
        if isinstance(err, dict):
            for k, v in err.items():
                if k in flat:
                    txt = json.dumps(v, ensure_ascii=False)
                    msgs.append((k, txt))
        elif isinstance(e.get("resp_body"), str):
            for k in flat:
                if re.search(rf"\b{re.escape(k)}\b", e["resp_body"]):
                    msgs.append((k, e["resp_body"][:300]))
        for k, txt in msgs:
            if flat.get(k) in (None, "", [], {}):
                continue
            res["I6"]["n_samples"] += 1
            if MISSING_RE.search(txt) and not re.search(r"invalid|not found|does not exist|incorrect|unknown|not a valid", txt, re.I):
                res["I6"]["violations"].append(_v("I6", f"{e['method']} {norm_path(split_target(e['target'])[0])}: trường '{k}' "
                                                  f"đã gửi giá trị {str(flat[k])[:40]!r} nhưng server báo thiếu/null",
                                                  [e["id"]], {"error": txt[:200]}))
    res["I6"]["violations"] = _dedupe(res["I6"]["violations"], lambda v: v["title"])

    # I8 5xx: gom theo (method, path chuẩn hóa, thông báo lỗi chuẩn hóa, có/không xác thực); bỏ lỗi hạ tầng của proxy
    auth_names = {"authorization", "cookie"} | {k.lower() for a in (accts or []) for k in (a.get("headers") or {})}
    groups = {}
    for e in entries:
        st = e.get("status") or 0
        if st < 500 or e.get("proxy_error"):
            continue
        body = e.get("resp_body") or ""
        if body.startswith("bench-proxy") or "schemathesis-probe" in e.get("target", ""):
            continue
        path, _ = split_target(e["target"])
        js = as_json(body)
        msg = ""
        if isinstance(js, dict):
            msg = str(js.get("exception") or js.get("message") or js.get("detail") or js.get("error") or "")
        if not msg:
            msg = re.sub(r"<[^>]+>", " ", body)
        msg = re.sub(r"\s+", " ", re.sub(r"\d+", "N", msg)).strip()[:100]
        # Tách nhóm có và không có header xác thực: 500 khi gọi không xác thực (ví dụ cột "(không xác thực)" của
        # authz-matrix) chỉ tái hiện được khi gửi lại đúng không xác thực (lượt n2: verifier gọi lại có auth, ra 200, loại nhầm).
        noauth = not any(k.lower() in auth_names for k in (e.get("req_headers") or {}))
        # v3.2: đặc trưng kích hoạt (khóa query trừ phân trang/sắp xếp, phần phép so sánh của khóa lọc) vào khóa nhóm
        _, q = split_target(e["target"])
        qkeys = sorted(k for k in (q or {}) if k.lower() not in NON_FILTER)
        feat = ",".join(("*__" + k.split("__", 1)[1]) if "__" in k else k for k in qkeys)[:80]
        key = (e.get("method"), norm_path(path), st, msg, noauth, feat)
        g = groups.setdefault(key, {"first": e, "n": 0, "clients": set()})
        g["n"] += 1
        g["clients"].add((header(e, "user-agent") or "").split("/")[0] or "?")
    res["I8"]["n_samples"] = sum(1 for e in entries if (e.get("status") or 0) >= 500)
    # gộp qua endpoint các nhóm cùng (method, mã, thông báo, xác thực, đặc trưng) khi có đặc trưng query
    merged = {}
    for (m, p, st, msg, na, feat), g in groups.items():
        k2 = (m, st, msg, na, feat) if feat else (m, p, st, msg, na, feat)
        mg = merged.setdefault(k2, {"first": g["first"], "n": 0, "clients": set(), "paths": []})
        mg["n"] += g["n"]
        mg["clients"] |= g["clients"]
        mg["paths"].append(p)
    ordered = sorted(merged.items(), key=lambda kv: -kv[1]["n"])

    def _t8(k, g):
        m, st, msg, na, feat = (k[0], k[-4], k[-3], k[-2], k[-1])
        ps = g["paths"]
        where = ps[0] + (f" (và {len(ps) - 1} endpoint khác: {', '.join(ps[1:4])})" if len(ps) > 1 else "")
        cond = f" khi query có `{feat}` (ví dụ `{g['first']['target'][:120]}`)" if feat else ""
        return (f"{m} {where}{cond}: {st} {msg!r} ({g['n']} request{', KHÔNG xác thực' if na else ''})")
    res["I8"]["violations"] = [
        _v("I8", _t8(k, g), [g["first"]["id"]],
           {"status": k[-4], "count": g["n"], "clients": sorted(g["clients"]), "example_target": g["first"]["target"][:200],
            "example_body": (g["first"].get("req_body") or "")[:200], "no_auth": k[-2], "trigger": k[-1],
            "paths": g["paths"][:20]})
        for k, g in ordered[:60]]
    if not dev_derived_on():  # cấu hình đối chứng B0: tắt các bất biến rút từ lỗi tune (xem lib/devflags.py)
        for k in DEV_INVARIANTS:
            res[k] = {"n_samples": 0, "violations": [], "disabled": "KIT_DEV_DERIVED=off"}
        res["I2"]["violations"] = [v for v in res["I2"]["violations"] if v.get("class") == "protocol"]
    return res


VOLATILE_RE = re.compile(r"(^|_)(modified|created|updated|last|next|finished|started|elapsed|count|total|"
                         r"timestamp|time|date|at|version|etag|status)($|_)|_at$|_on$|^\$", re.I)
SESSION_COOKIE_RE = re.compile(r"(^|[;,]\s*)((?:\w*session\w*|sid|connect\.sid))=([^;,\s]+)", re.I)
AUTH_PATH_RE = re.compile(r"/(log_?in|log_?out|sign_?in|sign_?out|auth|session|token|o/token)(/|$)", re.I)


def _keyset(obj, depth=1, prefix=""):
    keys = set()
    if not isinstance(obj, dict):
        return keys
    for k, v in obj.items():
        keys.add(prefix + k)
        if depth > 0 and isinstance(v, dict) and k in ("summary_fields", "related", "_links", "links", "attributes"):
            for k2, v2 in v.items():
                keys.add(f"{prefix}{k}.{k2}")
                if isinstance(v2, dict) and k == "summary_fields":
                    keys.update(f"{prefix}{k}.{k2}.{k3}" for k3 in v2)
    return keys


def _objects(entries):
    """(nhóm, id, object, request id) từ GET 2xx: detail và phần tử list. Nhóm = collection + trường phân loại."""
    out = []
    for e in entries:
        if e.get("method") != "GET" or not (200 <= e.get("status", 0) < 300):
            continue
        path, _ = split_target(e["target"])
        body = as_json(e.get("resp_body"))
        items = items_of(body)
        np_ = norm_path(path)
        if items:
            col = np_
            objs = [x for x in items if isinstance(x, dict)]
        elif isinstance(body, dict) and np_.endswith("{id}") or (isinstance(body, dict) and np_.endswith("{id}/")):
            col = np_.rsplit("{id}", 1)[0]
            objs = [body]
        else:
            continue
        for o in objs:
            disc = next((str(o.get(k)) for k in ("type", "kind") if isinstance(o.get(k), str)), "")
            # nhóm theo trường phân loại nếu có (gộp list, detail, collection con cùng loại), không thì theo collection
            _, q = split_target(e["target"])
            shape = ",".join(sorted(k for k in (q or {})
                                    if k.lower() in ("brief", "fields", "omit", "exclude", "expand", "include")))
            out.append(((disc and "type" or col.rstrip("/"), disc + (f"|{shape}" if shape else "")),
                        o.get("id", o.get("uuid")), o, e["id"]))
    return out


def check_v31(entries, res):
    objs = _objects(entries)
    by = defaultdict(dict)
    for g, oid, o, rid in objs:
        if oid is not None:
            by[g].setdefault(oid, (o, rid))
    # I9: khóa thiếu so với đa số cùng nhóm
    for g, m in by.items():
        if len(m) < 5:
            continue
        sets = {oid: _keyset(o) for oid, (o, _) in m.items()}
        freq = defaultdict(int)
        for ks in sets.values():
            for k in ks:
                freq[k] += 1
        common = {k for k, n in freq.items() if n >= 0.9 * len(sets)}
        res["I9"]["n_samples"] += len(sets)
        miss_by_key = defaultdict(list)
        for oid, ks in sets.items():
            for k in common - ks:
                parent = k.rsplit(".", 1)[0] if "." in k else None
                if parent and parent not in ks:
                    continue  # thiếu cả nhóm cha: đã tính ở khóa cha
                miss_by_key[k].append(oid)
        by_objs = defaultdict(list)  # v3.2: gộp các khóa thiếu trên cùng tập object (một nguyên nhân)
        for k, oids in miss_by_key.items():
            if len(oids) <= 0.1 * len(sets):
                by_objs[tuple(sorted(oids, key=str))].append(k)
        for oids, keys in by_objs.items():
            rid = m[oids[0]][1]
            name = g[1] if g[0] == "type" else g[0]
            res["I9"]["violations"].append(_v("I9", f"{name}: {len(oids)}/{len(sets)} object thiếu khóa "
                                              f"{', '.join('`' + x + '`' for x in sorted(keys)[:5])} mà đa số object cùng loại có",
                                              [rid], {"group": list(g), "keys": sorted(keys), "object_ids": list(oids)[:10],
                                                      "rank": 2}, "design"))
    # I9 (anh em lồng nhau): các object tóm tắt trong summary_fields cùng danh từ cuối (x_credential, credential,
    # source_credential...) nên có cùng khóa; khóa có ở >= 90% (ít nhất 5) mà thiếu ở một tên khóa cụ thể
    nested = defaultdict(lambda: defaultdict(list))  # noun -> key name -> [(keyset, rid)]
    for g, oid, o, rid in objs:
        sf = o.get("summary_fields")
        if not isinstance(sf, dict):
            continue
        for k, v in sf.items():
            if isinstance(v, dict) and v and "id" in v:
                nested[k.rsplit("_", 1)[-1]][k].append((set(v), rid))
            elif isinstance(v, list):  # danh sách tóm tắt (credentials: [{id, name, kind...}])
                for x in v[:20]:
                    if isinstance(x, dict) and "id" in x:
                        nested[k.rsplit("_", 1)[-1].rstrip("s")][k].append((set(x), rid))
    for noun, kinds in nested.items():
        if len(kinds) < 2:
            continue
        for name, lst in kinds.items():
            others = [ks for n2, l2 in kinds.items() if n2 != name for ks, _ in l2]
            if len(others) < 5:
                continue
            res["I9"]["n_samples"] += len(lst)
            freq = defaultdict(int)
            for ks in others:
                for k in ks:
                    freq[k] += 1
            common = {k for k, n in freq.items() if n >= 0.9 * len(others)}
            miss = sorted(common - set.union(*(ks for ks, _ in lst)))
            if miss:
                res["I9"]["violations"].append(_v("I9", f"summary_fields.{name} thiếu {', '.join('`' + x + '`' for x in miss[:5])}, "
                                                  f"trong khi {len(others)} object tóm tắt cùng loại `*{noun}` dưới tên khác đều có",
                                                  [lst[0][1]], {"noun": noun, "key": name, "missing": miss[:10], "rank": 1},
                                                  "design"))
    rel_keys_anywhere = {k for _, _, o, _ in objs if isinstance(o.get("related"), dict) for k in o["related"]}
    allby = defaultdict(list)  # mọi lần thấy (không gộp theo id: giá trị có thể đổi trong lượt)
    for g, oid, o, rid in objs:
        allby[g].append((oid, o, rid))
    for g, lst in allby.items():
        withrel = [(oid, o, rid) for oid, o, rid in lst if isinstance(o.get("related"), dict)]
        if len(withrel) < 3:
            continue
        cand = {k for _, o, _ in withrel for k, v in o.items()
                if isinstance(v, int) and not isinstance(v, bool) and k != "id" and k in rel_keys_anywhere}
        for k in cand:
            have_val = [(oid, o, rid) for oid, o, rid in withrel if isinstance(o.get(k), int)]
            if len(have_val) < 2:
                continue
            res["I10"]["n_samples"] += len(have_val)
            lack = [(oid, rid) for oid, o, rid in have_val if k not in o["related"]]
            if lack and len(lack) == len(have_val):
                ids = sorted({x[0] for x in lack}, key=str)
                res["I10"]["violations"].append(_v("I10", f"{g[0] if g[0] != 'type' else g[1]}: trường `{k}` có giá trị "
                                                   f"nhưng `related` không có link `{k}` (mọi {len(have_val)} lần thấy; "
                                                   f"loại khác có `related.{k}`)", [lack[0][1]],
                                                   {"group": list(g), "field": k, "object_ids": ids[:10]}, "design"))
    # I11: phiên của người gọi bị xoay trên request không phải đăng nhập/đăng xuất
    for e in entries:
        ck = header(e, "Cookie") or ""
        sc = header(e, "Set-Cookie", "resp_headers") or ""
        sent = dict((m.group(2).lower(), m.group(3)) for m in SESSION_COOKIE_RE.finditer(ck))
        if not sent:
            continue
        res["I11"]["n_samples"] += 1
        path, _ = split_target(e["target"])
        if AUTH_PATH_RE.search(path):
            continue
        got = dict((m.group(2).lower(), m.group(3)) for m in SESSION_COOKIE_RE.finditer(sc))
        rot = [k for k, v in got.items() if k in sent and v and v != sent[k] and v not in ('""', "deleted")]
        if rot:
            res["I11"]["violations"].append(_v("I11", f"{e['method']} {norm_path(path)}: phiên của người gọi bị đặt lại "
                                               f"(cookie {rot[0]} mới) dù request không phải đăng nhập/đăng xuất",
                                               [e["id"]], {"cookie": rot[0], "status": e.get("status")}, "design"))
    # I12: ghi bị 4xx thì trạng thái không đổi
    last_get = {}
    pending = {}
    for e in entries:
        path, q = split_target(e["target"])
        st = e.get("status", 0)
        if e.get("method") == "GET" and not q and 200 <= st < 300:
            body = as_json(e.get("resp_body"))
            if isinstance(body, dict) and not items_of(body):
                if path in pending:
                    before, wid = pending.pop(path)
                    res["I12"]["n_samples"] += 1
                    diff = [k for k, v in before.items() if not VOLATILE_RE.search(k) and k in body
                            and not isinstance(v, (dict, list)) and body.get(k) != v]
                    if diff:
                        res["I12"]["violations"].append(_v("I12", f"{norm_path(path)}: request ghi bị từ chối (4xx) "
                                                           f"nhưng {len(diff)} trường đã đổi ({', '.join(diff[:4])})",
                                                           [wid, e["id"]], {"fields": diff[:8]}, "design"))
                last_get[path] = body
        elif e.get("method") in ("PUT", "PATCH", "POST", "DELETE") and 200 <= st < 300 and not norm_path(path).endswith("{id}"):
            for k in [k for k in last_get if k.startswith(path.rstrip("/") + "/")]:  # ghi hàng loạt trên list
                last_get.pop(k, None)
                pending.pop(k, None)
        elif e.get("method") in ("PUT", "PATCH") and 400 <= st < 500 and path in last_get and st not in (401, 403, 404, 405):
            pending[path] = (last_get[path], e["id"])
        elif e.get("method") in ("PUT", "PATCH", "POST", "DELETE") and 200 <= st < 300:
            last_get.pop(path, None)
            pending.pop(path, None)


def _dedupe(vs, key):
    out, seen = [], set()
    for v in vs:
        k = key(v)
        if k not in seen:
            seen.add(k)
            out.append(v)
    return out


# Phát hiện tự động sau run: (oracle, mức độ). Loại do class của vi phạm quyết định: protocol -> behavior,
# design -> unsure (nghi vấn cần nguồn). I8 (5xx) được thêm (tối đa AUTO_LIMIT nhóm), trừ endpoint agent đã ghi sổ.
# I1, I6 hạ từ high xuống medium 20/11 (review overfit): cả hai là bất biến thiết kế, chỉ thành lỗi khi có nguồn.
AUTO = {"I1": ("authz-policy", "medium"), "I2": ("consistency", "medium"), "I3": ("consistency", "low"),
        "I4": ("consistency", "medium"), "I5": ("consistency", "medium"), "I6": ("http-semantics", "medium"),
        "I7": ("http-semantics", "medium"), "I8": ("5xx", "medium"),
        "I9": ("consistency", "low"), "I10": ("consistency", "low"), "I11": ("http-semantics", "medium"),
        "I12": ("http-semantics", "medium")}
AUTO_LIMIT = {"I8": 15, "I9": 8, "I10": 8}  # v3.2: I9/I10 đã gộp theo nguyên nhân, xếp hạng trước khi cắt
if __import__("os").environ.get("KIT_AUTO_LIMIT") == "none":  # v3.3 variant không giới hạn: đưa mọi nhóm vào sổ
    AUTO_LIMIT = __import__("collections").defaultdict(lambda: 10 ** 6)


def _aid(*parts):
    """Id ổn định cho phát hiện tự động (v3.2): cùng ứng viên ở stage oracles và post_run không bị ghi hai lần."""
    import hashlib
    return "A" + hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:6]
CLASS_TXT = {"protocol": "giao thức", "design": "nghi vấn, cần nguồn"}


def run(args):
    entries = load()
    only = {x.strip() for x in args.only.split(",")} if args.only else None
    try:
        from kitcore import load_spec
        lits = list((load_spec().get("paths") or {}).keys())
    except (Exception, SystemExit):  # noqa: BLE001
        lits = []
    rules = load_rules()
    res = apply_layers(check(entries, accounts(), lits, rules), entries, rules)
    if only:
        res = {k: v for k, v in res.items() if k in only}
    write_json(OUT / ("invariants-post.json" if getattr(args, "post", False) else "invariants.json"), res)
    print(f"invariants trên {len(entries)} request:")
    lay = res.get("_layers") or {}
    print(f"lớp thiết kế: {lay.get('design_mode')}, luật: {', '.join(lay.get('rules') or []) or 'chưa có'}")
    for k, r in res.items():
        if k.startswith("_"):
            continue
        print(f"- {k}: {r['n_samples']} mẫu, {len(r['violations'])} vi phạm")
        for v in r["violations"][:8]:
            print(f"    [{'thiết kế, luật ' + v['rule'] if v.get('rule') else CLASS_TXT[v['class']]}] {v['title']} (request {', '.join(map(str, v['request_ids']))})")
    print("Vi phạm là ứng viên: gọi lại để xác minh rồi mới `kit finding add --verified`. "
          "Vi phạm [giao thức] báo được là lỗi; vi phạm [nghi vấn, cần nguồn] chỉ thành lỗi khi trích được nguồn "
          "(spec, service.md, tài liệu) nói rõ kỳ vọng, nếu không thì ghi `--kind unsure` với `ASSUMED`. "
          "Thiếu mẫu (n_samples thấp) thì gửi request có chủ đích trước khi kết luận không có lỗi.")
    if getattr(args, "post", False):
        _post_findings(res)


def _covered(v, findings):
    """Endpoint của nhóm 5xx đã có trong một phát hiện của agent (endpoint, tiêu đề hoặc request)."""
    m, _, rest = v["title"].partition(" ")
    path = rest.split(":")[0]
    base = path.split("{")[0].rstrip("/")
    for f in findings:
        if f.get("source_component") == "harness-invariants":
            continue
        txt = " ".join(str(f.get(k) or "") for k in ("endpoint", "title", "request"))
        if base and base in txt and (path in txt or m in txt):
            return True
    return False


PROBE_AUTO = {  # v3.1: bất thường của probe -> (loại, oracle, mức, tối đa mỗi probe)
    "5xx": ("behavior", "5xx", "medium"), "ignored": ("unsure", "consistency", "medium"),
    "change-class-rejected": ("unsure", "http-semantics", "low"),
    "caller-session-rotated": ("unsure", "http-semantics", "medium"),
    "probe-damage": ("unsure", "consistency", "low"),
    "null-rejected": ("unsure", "schema", "medium"),  # v3.3 schemaprobe: spec khai nullable mà server từ chối null
    "filter-partition": ("unsure", "consistency", "medium"),
    "search-miss": ("unsure", "consistency", "low"),  # v3.3: probe làm hỏng trạng thái, để người đọc biết
}


def _sig5xx(x):
    """Chữ ký nguyên nhân của một 5xx: tên ngoại lệ (nếu body có) hoặc đầu thông báo đã bỏ số/giá trị."""
    import re as _re
    txt = str(x.get("response") or "")
    m = _re.search(r'"exception"\s*:\s*"([A-Za-z_.]+)"', txt)
    if m:
        return m.group(1)
    return _re.sub(r"\d+|'[^']*'|\"[^\"]*\"", "_", txt)[:60]


def _probe_findings(fh, n, existing):
    import re as _re
    seen = set()
    have = {r.get("id") for r in existing}
    # v3.3: 5xx của probe gộp theo (công cụ, method, chữ ký ngoại lệ, khóa query) qua mọi endpoint, một mục mỗi nhóm
    groups = {}
    for f in sorted((OUT / "probes").glob("*.json")) if (OUT / "probes").exists() else []:
        try:
            data = json.loads(f.read_text())
        except ValueError:
            continue
        for x in data.get("anomalies") or []:
            if x.get("kind") == "5xx":
                g = (f.stem, x.get("method"), _sig5xx(x), json.dumps(sorted((x.get("params") or {}).keys())))
                groups.setdefault(g, []).append(x)
    used = set()
    for f in sorted((OUT / "probes").glob("*.json")) if (OUT / "probes").exists() else []:
        try:
            data = json.loads(f.read_text())
        except ValueError:
            continue
        for x in data.get("anomalies") or []:
            if x.get("kind") not in PROBE_AUTO:
                continue
            if x["kind"] == "5xx":
                g = (f.stem, x.get("method"), _sig5xx(x), json.dumps(sorted((x.get("params") or {}).keys())))
                if g in used:
                    continue
                used.add(g)
                eps = list(dict.fromkeys(_re.sub(r"/\d+/", "/{id}/", y.get("path", "")) for y in groups.get(g, [x])))
                x = {**x, "_others": [e for e in eps if e != _re.sub(r"/\d+/", "/{id}/", x.get("path", ""))]}
            key = (x["kind"], x.get("method", "PATCH"), _re.sub(r"/\d+/", "/{id}/", x.get("path", "")), x.get("field", ""),
                   json.dumps(sorted((x.get("params") or {}).keys())) if x["kind"] == "5xx" else "")
            if key in seen:
                continue
            seen.add(key)
            if x["kind"] == "5xx" and _covered({"title": f"{key[1]} {key[2]}: x"}, existing):
                continue
            kind, oracle, sev = PROBE_AUTO[x["kind"]]
            if x["kind"] == "5xx" and x.get("status") == 503:
                kind = "unsure"  # 503: thường là dịch vụ phụ (worker) chưa sẵn, không chắc là lỗi
            aid = _aid(f.stem, *key)
            if aid in have:
                continue
            n += 1
            others = x.get("_others") or []
            title = {"5xx": f"{key[1]} {key[2]}" + (f" (và {len(others)} endpoint khác: {', '.join(others[:4])}{', ...' if len(others) > 4 else ''})" if others else "")
                     + f" trả {x.get('status')} {_sig5xx(x)}" + (f" (query {', '.join(k for k in (x.get('params') or {}) if k != 'page_size')})" if x.get("params") else ""),
                     "null-rejected": f"PATCH {key[2]}: trường `{key[3]}` khai nullable trong spec nhưng gửi null bị {x.get('status')}: {str(x.get('response'))[:120]}",
                     "filter-partition": f"GET {key[2]}: filter `{key[3]}`=true ({x.get('true')}) + false ({x.get('false')}) khác tổng {x.get('total')}",
                     "search-miss": f"GET {key[2]}?q=<tên {key[3]}>: tìm theo tên object liên quan '{x.get('q')}' không trả object {x.get('object')} đang trỏ tới nó",
                     "probe-damage": f"Sau khi probe sửa object có sẵn ở {key[2]}, list {', '.join(b['path'] for b in x.get('broken') or [])} chuyển sang 5xx",
                     "ignored": f"PATCH {key[2]}: trường `{key[3]}` trả 2xx nhưng đọc lại không đổi (gửi {x.get('sent')!r}, đọc {x.get('got')!r})",
                     "change-class-rejected": f"PATCH {key[2]} đổi `{key[3]}` bị {x.get('status')} với thông báo không giải thích lý do: {str(x.get('response'))[:120]}",
                     "caller-session-rotated": f"PATCH {key[2]} ({', '.join(x.get('fields') or [])}) trên tài khoản khác làm phiên (cookie) của chính người gọi bị đặt lại"}[x["kind"]]
            src = ("SOURCED: RFC 9110 mục 15.6: 5xx nghĩa là server lỗi; phát hiện tự động bởi kit " + f.stem
                   if x["kind"] == "5xx" else f"ASSUMED: thăm dò tất định kit {f.stem}, chưa đối chiếu nguồn")
            rec = {"id": aid, "title": f"[tự động {f.stem}] {title}", "kind": kind, "oracle": oracle,
                   "severity": sev, "source": src, "endpoint": key[2],
                   "request": json.dumps({k: x.get(k) for k in ("method", "path", "body", "params", "field", "sent")
                                          if x.get(k) is not None}, ensure_ascii=False, default=str)[:300],
                   "observed": json.dumps({k: x.get(k) for k in ("status", "got", "response", "rotated")
                                           if x.get(k) is not None}, ensure_ascii=False, default=str)[:300],
                   "verified": False, "source_component": "harness-invariants"}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return n


def _post_findings(res):
    """Harness gọi sau khi agent dừng: ghi vi phạm vào sổ dưới dạng phát hiện tự động chưa xác minh."""
    from findings import FILE, load as load_f
    existing = load_f()
    n = len(existing)
    with FILE.open("a") as fh:
        n = _probe_findings(fh, n, existing)
        for code, r in res.items():
            if code.startswith("_") or code not in AUTO:
                continue
            oracle, sev = AUTO[code]
            vs = sorted(r["violations"], key=lambda v: (v["detail"].get("rank", 9) if isinstance(v.get("detail"), dict) else 9))
            have = {x.get("id") for x in existing}
            for v in vs[:AUTO_LIMIT.get(code, 5) if not hasattr(AUTO_LIMIT, "default_factory") else AUTO_LIMIT[code]]:
                if code == "I8" and _covered(v, existing):
                    continue  # agent đã ghi sổ endpoint này
                aid = _aid(code, v["title"][:160])
                if aid in have:
                    continue
                kind = "behavior" if v.get("class") == "protocol" or v.get("sourced") else "unsure"
                n += 1
                src = ("SOURCED: RFC 9110 mục 15.6: 5xx nghĩa là server gặp lỗi khi xử lý request; request sai phải "
                       f"được trả 4xx. Phát hiện tự động từ traffic, gửi bởi {', '.join(v['detail'].get('clients', []))}, "
                       "agent chưa xác minh" if code == "I8" else
                       (v.get("source") if v.get("sourced") else
                        f"ASSUMED: bất biến tổng quát {code} của kit, chưa được agent xác minh"))
                rec = {"id": aid, "title": f"[tự động {code}] {v['title']}", "kind": kind, "oracle": oracle,
                       "severity": v.get("severity") or sev, "source": src, **({"rule": v["rule"]} if v.get("rule") else {}),
                       "request_ids": v["request_ids"], "observed": json.dumps(v["detail"], ensure_ascii=False)[:300],
                       "verified": False, "source_component": "harness-invariants"}
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
