"""Lõi cô lập và delta debugging (eval/docs/14-cham-vi-sai-co-lap.md). Dùng chung cho pipeline (giai đoạn 2) và chấm eval.

Phần điều khiển (Engine, merge, cột báo riêng) không biết Docker: nó chỉ gọi một Backend nhỏ

    warm_reset() -> bool      reset nóng; False = health hỏng hoặc không có chế độ nóng (Engine tự reset đầy đủ)
    full_reset()              reset đầy đủ
    run_item(name, subst)     chạy một mục, trả bản ghi kết quả của kit (None nếu không chạy được)
    send(row, subst)          gửi lại một request ghi của traffic, trả (status, body text)

nên test offline dùng service giả. `DockerBackend` ở cuối file là bản thật (container chạy test sống suốt lượt).
"""
import json
import re
import subprocess
import tempfile
import time
import shutil
import urllib.error
import urllib.request
from pathlib import Path

SCN = "scn-"
PASS, FAIL, BLOCKED, ERROR = "PASS", "FAIL", "BLOCKED", "ERROR"
FLAKY_B = "chap_chon"       # kết quả một bản: hai lượt chạy riêng (hoặc hai chuỗi) khác nhau
UNKNOWN = "khong_xac_dinh"  # kết quả một bản và lớp: delta debugging không tìm được hoặc chạm trần
DIFF, BOTH_FAIL, BOTH_PASS, REVERSE, FLAKY, INFRA = (
    "khac_biet", "fail_ca_hai", "pass_ca_hai", "nguoc", "khong_on_dinh", "loi_ha_tang")
ITEM_CAP, RUN_CAP = 30, 300
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")


# ---------------------------------------------------------------- chữ ký

def signature(rec):
    """Chữ ký của một bản ghi kết quả (test hoặc kịch bản). Mục PASS: ("PASS",). Không so thân response."""
    if rec is None:
        return (ERROR, None, ())
    if "steps" in rec:
        res = rec.get("result") if rec.get("result") in (PASS, FAIL, BLOCKED) else ERROR
        if res == PASS:
            return (PASS,)
        bad = next((s for s in rec.get("steps") or [] if not s.get("ok")), None) or {}
        return (res, bad.get("step"), bad.get("status"),
                tuple(sorted(c["expect"] for c in bad.get("checks") or [] if not c.get("ok"))))
    status = (rec.get("response") or {}).get("status")
    res = rec.get("result") if rec.get("result") in (PASS, FAIL) else ERROR
    if status is None:
        res = ERROR
    if res == PASS:
        return (PASS,)
    return (res, status, tuple(sorted(c["expect"] for c in rec.get("checks") or [] if not c.get("ok"))))


def result_of(sig):
    return sig[0]


def status_of(sig):
    """Mã trạng thái trong chữ ký (test: phần tử 1; kịch bản: mã của bước hỏng)."""
    if sig[0] == PASS:
        return None
    return sig[2] if len(sig) == 4 else sig[1]


def no_response(sig):
    return sig[0] == ERROR


def jsonable(sig):
    return None if sig is None else [list(x) if isinstance(x, tuple) else x for x in sig]


# ---------------------------------------------------------------- bộ đếm, trần

class Budget:
    """Trần reset delta debugging: ITEM_CAP mỗi mục (cộng cả hai bản), RUN_CAP mỗi lượt (cộng cả hai bản)."""

    def __init__(self, item_cap=ITEM_CAP, run_cap=RUN_CAP):
        self.item_cap, self.run_cap, self.used, self.per_item = item_cap, run_cap, 0, {}

    def take(self, item):
        if self.used >= self.run_cap or self.per_item.get(item, 0) >= self.item_cap:
            return False
        self.used += 1
        self.per_item[item] = self.per_item.get(item, 0) + 1
        return True


class CapHit(Exception):
    pass


class Engine:
    """Chạy một bản qua một Backend, đếm reset."""

    def __init__(self, backend, budget=None, build="buggy"):
        self.b, self.budget, self.build = backend, budget or Budget(), build
        self.n_warm = self.n_full = self.n_warm_failed = 0
        self._chain2 = None  # chuỗi chạy lại (một lần cho cả bản, dùng chung cho cắt FAIL và tiền đề đạt)

    # reset
    def full(self):
        self.n_full += 1
        self.b.full_reset()

    def warm(self):
        """Reset nóng; hỏng thì reset đầy đủ. Trả True nếu reset nóng đạt."""
        self.n_warm += 1
        if self.b.warm_reset():
            return True
        self.n_warm_failed += 1
        self.full()
        return False

    def run(self, name, subst=None):
        return signature(self.b.run_item(name, subst or {}))

    # 1. chạy riêng
    def isolated_pass(self, items):
        self.full()
        out, retried = {}, []
        for n in items:
            if not self.warm():
                # Health hỏng sau reset nóng: warm() đã reset đầy đủ; chạy riêng mục đó một lần trên nền sạch
                sig = self.run(n)
                retried.append(n)
            else:
                sig = self.run(n)
                if no_response(sig):  # không nhận được response: reset đầy đủ rồi chạy lại một lần
                    self.full()
                    sig = self.run(n)
                    retried.append(n)
            out[n] = sig
        return out, retried

    # 2. chạy chuỗi
    def chain(self, items):
        self.full()
        return {n: self.run(n) for n in items}

    def rechain(self, items):
        """Chạy lại chuỗi một lần (lười); gọi lần sau trả lại kết quả đã có."""
        if self._chain2 is None:
            self._chain2 = self.chain(items)
        return self._chain2

    def run_with_prefix(self, prefix, name, full=False, subst_of=None):
        """Reset (nóng hoặc đầy đủ), chạy tiền tố rồi mục. Trả (chữ ký mục, chữ ký các mục tiền tố)."""
        self.full() if full else self.warm()
        pre = [self.run(p) for p in prefix]
        return self.run(name), pre

    def try_prefix(self, prefix, name, target):
        if not self.budget.take(name):
            raise CapHit
        sig, _ = self.run_with_prefix(prefix, name)
        return sig == target

    def ddmin(self, units, name, target):
        """Delta debugging (ddmin) trên `units` (giữ thứ tự). Trả tập con nhỏ nhất tìm được hoặc None. CapHit khi chạm trần."""
        if not self.try_prefix(units, name, target):
            return None  # cả tiền tố cũng không ra lại chữ ký chuỗi
        if not units or self.try_prefix([], name, target):
            cur = []
        else:
            cur, n = list(units), 2
            while len(cur) >= 2:
                size = -(-len(cur) // n)
                chunks = [cur[i:i + size] for i in range(0, len(cur), size)]
                done = False
                for ch in chunks:  # thử từng mảnh
                    if self.try_prefix(ch, name, target):
                        cur, n, done = ch, 2, True
                        break
                if not done and len(chunks) > 2:
                    for i in range(len(chunks)):  # thử phần bù
                        comp = [x for j, c in enumerate(chunks) if j != i for x in c]
                        if self.try_prefix(comp, name, target):
                            cur, n, done = comp, max(n - 1, 2), True
                            break
                if not done:
                    if n >= len(cur):
                        break
                    n = min(len(cur), 2 * n)
        if not self.try_prefix(cur, name, target):  # xác nhận thêm một lần
            return None
        return cur


def decide_build(engine, items, iso1, iso2, chain1, rechain):
    """Kết quả từng mục trên một bản theo bảng "Kết quả của một mục trên một bản". `rechain()` chạy lại chuỗi (lười,
    một lần cho cả bản). Trả {mục: {"kind": chu_ky|chap_chon|khong_xac_dinh, "sig", "prefix", ...}}."""
    out, chain2 = {}, None
    for idx, n in enumerate(items):
        a, b, c = iso1[n], iso2[n], chain1[n]
        row = {"iso": [jsonable(a), jsonable(b)], "chain": [jsonable(c)], "prefix": None,
               "chi_dat_nho_du_lieu": False, "dd": False, "cap": False}
        if a != b:
            row.update(kind=FLAKY_B, sig=None)
        elif c == a:
            row.update(kind="sig", sig=a)
        elif result_of(c) == FAIL:
            if chain2 is None:
                chain2 = rechain()
            row["chain"].append(jsonable(chain2[n]))
            if chain2[n] != c:
                row.update(kind=FLAKY_B, sig=None)
            else:
                row["dd"] = True
                try:
                    pre = engine.ddmin(items[:idx], n, c)
                except CapHit:
                    pre, row["cap"] = None, True
                if pre is None:
                    row.update(kind=UNKNOWN, sig=None)
                else:
                    row.update(kind="sig", sig=c, prefix=pre)
        else:  # chuỗi khác nhưng không FAIL: chữ ký chạy riêng
            row.update(kind="sig", sig=a, chi_dat_nho_du_lieu=result_of(c) == PASS and result_of(a) != PASS)
        out[n] = row
    return out


def run_build(engine, items):
    """Chạy riêng 2 lượt, rồi chuỗi 1 lượt (không chồng nhau), rồi xếp kết quả mục."""
    t0 = time.time()
    iso1, r1 = engine.isolated_pass(items)
    iso2, r2 = engine.isolated_pass(items)
    chain1 = engine.chain(items)
    res = decide_build(engine, items, iso1, iso2, chain1, lambda: engine.rechain(items))
    for n in res:
        res[n]["retried"] = (n in r1) + (n in r2)
    return res, time.time() - t0


def pair_class(rb, rf):
    """Xếp lớp từ kết quả hai bản (đã ghép tiền tố)."""
    if FLAKY_B in (rb["kind"], rf["kind"]):
        return FLAKY
    if UNKNOWN in (rb["kind"], rf["kind"]):
        return UNKNOWN
    ob, of = result_of(rb["sig"]), result_of(rf["sig"])
    if ob in (BLOCKED, ERROR) or of in (BLOCKED, ERROR):
        return INFRA
    return {(FAIL, PASS): DIFF, (FAIL, FAIL): BOTH_FAIL, (PASS, PASS): BOTH_PASS, (PASS, FAIL): REVERSE}[(ob, of)]


def as_sig(x):
    return None if x is None else tuple(tuple(v) if isinstance(v, list) else v for v in x)


def _rerun_with_prefix(eng, pre, n):
    """Reset nóng, tiền tố rồi mục, 2 lượt. Khác chữ ký: chap_chon; một mục tiền tố không ra PASS/FAIL: khong_xac_dinh
    (chap_chon xét trước, đúng thứ tự xếp lớp). Trả các trường cập nhật vào kết quả bản."""
    s1, p1 = eng.run_with_prefix(pre, n)
    s2, p2 = eng.run_with_prefix(pre, n)
    upd = {"with_prefix": [jsonable(s1), jsonable(s2)]}
    if s1 != s2:
        upd.update(kind=FLAKY_B, sig=None)
    elif any(result_of(s) not in (PASS, FAIL) for s in p1 + p2):
        upd.update(kind=UNKNOWN, sig=None, prefix_broken=True)
    else:
        upd.update(kind="sig", sig=s1)
    return upd


def premise_pass(eng_f, items, n, rf):
    """Mục "Tiền đề đạt" (bản vá): chạy lại chuỗi, rồi delta debugging đích PASS. Trả tiền tố hoặc None (đã ghi kết
    quả chap_chon / khong_xac_dinh vào rf)."""
    rf["tien_de_dat"] = True
    c2 = eng_f.rechain(items)[n]
    rf["chain"] = list(rf.get("chain") or []) + [jsonable(c2)]
    if result_of(c2) != PASS:
        rf.update(kind=FLAKY_B, sig=None)
        return None
    rf["dd_tien_de_dat"] = True
    try:
        pre = eng_f.ddmin(items[:items.index(n)], n, (PASS,))
    except CapHit:
        pre, rf["cap"] = None, True
    if pre is None:
        rf.update(kind=UNKNOWN, sig=None)
    return pre


def merge(eng_b, eng_f, items, res_b, res_f):
    """Ghép hai bản: tiền tố gây FAIL của bản lỗi (ưu tiên) hoặc tiền tố tiền đề đạt của bản vá được chạy lại trên bản
    còn lại / cả hai bản; xếp lớp; xác nhận 5xx. Trả {mục: hàng}; `prefix` của hàng là tiền tố hiệu lực (quy lỗi dùng)."""
    rows = {}
    for n in items:
        rb, rf = dict(res_b[n]), dict(res_f[n])
        pre, source = None, None
        if rb["kind"] == "sig" and rb.get("prefix"):
            pre, source = rb["prefix"], "fail"
            rf.update(_rerun_with_prefix(eng_f, pre, n))
        elif rf["kind"] == "sig" and rf.get("chi_dat_nho_du_lieu"):
            found = premise_pass(eng_f, items, n, rf)
            if found is not None:
                pre, source = found, "tien_de_dat"
                rf["prefix"] = found
                rb.update(_rerun_with_prefix(eng_b, found, n))
                rf.update(_rerun_with_prefix(eng_f, found, n))
        cls = pair_class(rb, rf)
        if cls == DIFF:
            st = status_of(rb["sig"])
            if isinstance(st, int) and 500 <= st < 600:
                s, _ = eng_b.run_with_prefix(pre or [], n, full=True)
                rb["confirm_5xx"] = jsonable(s)
                if s != rb["sig"]:
                    cls = FLAKY
        rows[n] = {"class": cls, "buggy": rb, "fixed": rf, "prefix": pre, "prefix_source": source}
    return rows


def row_prefix(row):
    """Tiền tố hiệu lực của một hàng; replay.json cũ (trước tiền đề đạt) chỉ có tiền tố của bản lỗi."""
    if "prefix_source" in row:
        return row.get("prefix") or []
    return (row.get("buggy") or {}).get("prefix") or []


def isolation_counts(rows, engines, seconds):
    kinds = lambda key: sum(1 for r in rows.values() for b in ("buggy", "fixed") if r[b].get(key))
    dd_fail, dd_pre = kinds("dd"), kinds("dd_tien_de_dat")
    return {
        "chap_chon": sum(1 for r in rows.values() for b in ("buggy", "fixed") if r[b]["kind"] == FLAKY_B),
        "chi_dat_nho_du_lieu": kinds("chi_dat_nho_du_lieu"),
        "delta_debugging": dd_fail + dd_pre, "delta_debugging_cat_fail": dd_fail,
        "delta_debugging_tien_de_dat": dd_pre,
        "tien_de_dat_xet": kinds("tien_de_dat"),
        "duoc_tien_de_dat_cuu": sum(1 for r in rows.values() if r.get("prefix_source") == "tien_de_dat"),
        "cham_tran": kinds("cap"),
        "cham_tran_muc": sorted(n for n, r in rows.items() if r["buggy"].get("cap") or r["fixed"].get("cap")),
        "co_tien_to": sum(1 for r in rows.values() if r.get("prefix_source") == "fail"),
        "reset_nong": sum(e.n_warm for e in engines), "reset_nong_hong": sum(e.n_warm_failed for e in engines),
        "reset_day_du": sum(e.n_full for e in engines), "giay": round(seconds, 1)}


def score_run(backend_b, backend_f, items):
    """Toàn bộ cách chấm mới trên một lượt. Trả (rows, isolation)."""
    budget = Budget()
    eb, ef = Engine(backend_b, budget, "buggy"), Engine(backend_f, budget, "fixed")
    t0 = time.time()
    res_b, _ = run_build(eb, items)
    res_f, _ = run_build(ef, items)
    rows = merge(eb, ef, items, res_b, res_f)
    iso = isolation_counts(rows, (eb, ef), time.time() - t0)
    iso["dd_reset_dung"] = budget.used
    return rows, iso


def legacy_lists(row, build):
    """Danh sách kết quả kiểu replay.json cũ (PASS/FAIL/ERROR) để đọc chung với cách cũ."""
    r = row[build]
    if r["kind"] == FLAKY_B:
        return [PASS, FAIL]
    if r["kind"] == UNKNOWN:
        return []
    o = result_of(r["sig"])
    return [ERROR if o == BLOCKED else o]


# ---------------------------------------------------------------- quy lỗi

def attribute_items(engine, items, prefixes):
    """Trên bản lỗi cộng một bản vá: reset nóng, tiền tố (nếu có) rồi mục; PASS thì tính. Trả tập mục PASS."""
    ok = set()
    engine.full()
    for n in items:
        s, _ = engine.run_with_prefix(prefixes.get(n) or [], n)
        if result_of(s) == PASS:
            ok.add(n)
    return ok


# ---------------------------------------------------------------- cột báo riêng: cắt theo kết quả gốc

def _epoch(t):
    try:
        import datetime as dt
        return dt.datetime.strptime(str(t).rstrip("Z"), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp()
    except ValueError:
        return None


def _own_requests(rec):
    """(method, path) của các request do chính lần chạy gốc gửi, theo thứ tự."""
    if "steps" in rec:
        return [(s.get("method"), s.get("path")) for s in rec.get("steps") or [] if s.get("method")]
    m = re.match(r"\s*([A-Z]+)\s+(\S+)", rec.get("request") or "")
    return [(m.group(1), m.group(2))] if m else []


def _path(target):
    return (target or "").split("?")[0].rstrip("/") or "/"


def writes_before(rec, traffic):
    """Request ghi (không nội bộ) đứng trước lần chạy gốc của mục. Lần chạy gốc định vị bằng các request của chính
    mục khớp ngược từ mốc thời gian bản ghi; không khớp được thì cắt ở mốc thời gian trừ 1 giây (thận trọng)."""
    t = _epoch(rec.get("time"))
    if t is None:
        return None
    rows = [r for r in traffic if not r.get("internal") and (r.get("ts") or 0) <= t + 1]
    own = _own_requests(rec)
    cut, j = None, len(rows) - 1
    for m, p in reversed(own):
        while j >= 0 and not (rows[j].get("method") == m and _path(rows[j].get("target")) == _path(p)):
            j -= 1
        if j < 0:
            cut = None
            break
        cut, j = j, j - 1
    if cut is None:
        rows = [r for r in rows if (r.get("ts") or 0) < t - 1]
    else:
        rows = rows[:cut]
    return [r for r in rows if (r.get("method") or "").upper() in WRITE_METHODS]


ID_KEYS = ("id", "slug", "uuid", "token", "code", "key")


def new_ids(body):
    """Giá trị định danh cấp đầu của object trong response (có bọc data/result)."""
    try:
        js = json.loads(body) if isinstance(body, str) else body
    except ValueError:
        return {}
    if isinstance(js, dict):
        out = {}
        for k, v in js.items():
            if k.lower() in ID_KEYS and isinstance(v, (str, int)) and not isinstance(v, bool) and len(str(v)) >= 1:
                out[k.lower()] = v
            elif k.lower() in ("data", "result") and isinstance(v, dict):
                out.update({kk: vv for kk, vv in new_ids(v).items() if kk not in out})
        return out
    return {}


def remap(old_resp, new_resp, subst):
    """Nối lại id: giá trị id của response gốc thay bằng giá trị cùng khóa của response mới."""
    old, new = new_ids(old_resp), new_ids(new_resp)
    for k, v in old.items():
        if k in new and str(v) != str(new[k]) and len(str(v)) >= 4:  # giá trị quá ngắn dễ thay nhầm
            subst[str(v)] = str(new[k])


class OriginalCut:
    """Delta debugging trên request ghi trong traffic đứng trước lần chạy gốc. Trần riêng (Budget riêng)."""

    def __init__(self, engine, budget):
        self.e, self.budget = engine, budget

    def attempt(self, rows, name, full=False):
        self.e.full() if full else self.e.warm()
        subst = {}
        for r in rows:
            st, body = self.e.b.send(r, subst)
            if st is not None and 200 <= st < 300:
                remap(r.get("resp_body"), body, subst)
        return self.e.run(name, subst)

    def tryit(self, rows, name, target):
        if not self.budget.take(name):
            raise CapHit
        return self.attempt(rows, name) == target

    def ddmin(self, units, name, target):
        """Như Engine.ddmin nhưng đơn vị là request ghi."""
        fake = Engine.__new__(Engine)
        fake.try_prefix = lambda sub, n, t: self.tryit(sub, n, t)
        return Engine.ddmin(fake, units, name, target)


def original_cut(eng_b, eng_f, items, originals, main_rows, traffic):
    """Cột báo riêng. originals: {mục: bản ghi gốc} hoặc None (lượt không ghi kết quả gốc). Không tính điểm."""
    if originals is None:
        return "N/A"
    budget = Budget()
    cb, cf = OriginalCut(eng_b, budget), OriginalCut(eng_f, Budget(10 ** 9, 10 ** 9))
    out = {"muc": 0, "tai_hien": 0, "dat_ban_va": 0, "cham_tran": 0, "khong_dinh_vi": 0}
    for n in items:
        rec = originals.get(n)
        if not rec or result_of(signature(rec)) != FAIL:
            continue
        rb = main_rows[n]["buggy"]
        if rb["kind"] != "sig" or result_of(rb["sig"]) != PASS:
            continue
        out["muc"] += 1
        units = writes_before(rec, traffic)
        if units is None:
            out["khong_dinh_vi"] += 1
            continue
        target = signature(rec)
        try:
            sub = cb.ddmin(units, n, target)
        except CapHit:
            out["cham_tran"] += 1
            continue
        if sub is None:
            continue
        out["tai_hien"] += 1
        if all(result_of(cf.attempt(sub, n)) == PASS for _ in range(2)):
            out["dat_ban_va"] += 1
    out["dd_reset_dung"] = budget.used
    return out
