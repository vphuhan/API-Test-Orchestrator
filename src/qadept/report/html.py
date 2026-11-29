"""Campaign report bằng HTML tự chứa (docs/features/F32-report-html.md 2.3). Chỉ đọc ledger.

Mọi chuỗi lấy từ ledger do agent viết, nên đều qua `esc`. Không tải tài nguyên ngoài.
"""
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

from .kind import REACH_LABEL, REACH_ORDER, classify, groups
from .repro import failing_response, failing_step, repro_script, repro_steps, step_request
from .reporter import ORDER, _j, _last_payload, campaign_data

F_LABEL = {"accepted": "Reviewer chấp nhận", "verified": "Đã xác minh, chưa review", "returned": "Verifier trả về",
           "review_returned": "Reviewer trả về", "rejected": "Reviewer loại", "drafted": "Nháp"}
F_ORDER = ("accepted", "verified", "review_returned", "returned", "rejected", "drafted")
U_LABEL = {"passed": "passed", "defect": "defect", "inconclusive": "inconclusive", "blocked": "blocked",
           "ready": "ready", "in_progress": "đang làm", "waiting": "chờ", "new": "mới", "dropped": "bỏ",
           "stale": "stale"}
CONF_RANK = {"high": 0, "medium": 1, "low": 2}


def _ts(x):
    return (x or "-")[:16].replace("T", " ") + (" UTC" if x and x.endswith("+00:00") else "")


def esc(x):
    return escape("" if x is None else str(x), quote=True)


def _groups(findings, reviews):
    return groups(findings, reviews)


def _steps_table(steps):
    if not steps:
        return "<p class=muted>Finding không có test.</p>"
    rows = []
    for s in steps:
        actual = "không chạy" if not s["ran"] else ("-" if s["status"] is None else s["status"])
        cls = "fail" if s["failing"] else ("skip" if not s["ran"] else "")
        rows.append(f"<tr class='{cls}'><td>{s['n']}</td><td>{esc(s['account'] or '-')}</td>"
                    f"<td><code>{esc(step_request(s))}</code></td><td>{esc(s['expect'])}</td>"
                    f"<td class=num>{esc(actual)}</td></tr>")
    return ("<table class=steps><thead><tr><th>#</th><th>Tài khoản</th><th>Request</th><th>Mong đợi</th>"
            "<th>Thực tế</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def _checks(v):
    c = v.get("checks") or {}
    if not c:
        return ""
    items = []
    for k, label in (("rerun", "Chạy lại"), ("status", "Status"), ("quote", "Câu trích"), ("code", "Vị trí code")):
        x = c.get(k)
        if not x:
            continue
        res = x.get("result", "")
        extra = ""
        if k == "rerun" and x.get("runs"):
            extra = " (" + ", ".join(map(str, x["runs"])) + ")"
        elif k == "status" and x.get("rerun"):
            extra = f" (báo {x.get('claimed')}, chạy lại {x.get('rerun')})"
        elif x.get("reason"):
            extra = f" ({x['reason']})"
        items.append(f"<li><span class='pill {esc(res)}'>{esc(res)}</span> {label}{esc(extra)}</li>")
    return "<ul class=checks>" + "".join(items) + "</ul>"


def _finding(led, f, units_by_id, review, gi, gsize, cl=None):
    d = _j(f["detail"], {}) or {}
    v = _last_payload(led, "finding.verified", f["id"])
    steps = repro_steps(led, f)
    fs = failing_step(steps)
    subj = [units_by_id.get(u) for u in _j(f["units"], []) or []]
    subj = [u for u in subj if u]
    area = ", ".join(sorted({u["area"] for u in subj})) or "-"
    aspect = ", ".join(sorted({u["aspect"] for u in subj})) or "-"
    req = step_request(fs) if fs else (step_request(steps[-1]) if steps else "")
    actual = f"{fs['status']}" if fs and fs["status"] is not None else "-"
    exp = fs["expect"] if fs else (d.get("expected") or "")
    conf = review.get("confidence") or f["confidence"] or ""
    tests = _j(f["tests"], []) or []
    status = f["status"] or "drafted"
    group = f"<span class=grp title='Cùng gốc với {gsize - 1} finding khác'>nhóm {gi}</span>" if gsize > 1 else ""
    if cl and cl["kind"] == "robustness":
        group += f"<br><span class='reach {cl['reach']}' title='Độ khó với tool quét'>{esc(REACH_LABEL[cl['reach']])}</span>"
    body = [
        "<div class=detail>",
        f"<div class=kv><b>Unit</b><span>{esc('; '.join(u['aspect'] + ' ' + u['subject'] for u in subj) or '-')}</span></div>",
        f"<div class=kv><b>Mong đợi</b><span>{esc(d.get('expected') or '-')}</span></div>",
        f"<div class=kv><b>Quan sát</b><span>{esc(f['observed'] or '-')}</span></div>",
        f"<div class=kv><b>Kỳ vọng từ</b><span><span class=tag>{esc(d.get('expect_from') or '-')}</span> "
        f"<q>{esc(d.get('quote') or '-')}</q></span></div>",
    ]
    if d.get("code"):
        body.append(f"<div class=kv><b>Vị trí code</b><span><code>{esc(d['code'])}</code></span></div>")
    from ..verify.retest import latest_retest  # F25
    rt = latest_retest(led, f["id"])
    if rt:
        body.append(f"<div class=kv><b>Retest</b><span>{esc({'fixed': 'đã sửa', 'still_fails': 'còn lỗi'}.get(rt['result'], 'không ổn định'))}"
                    f"{' (' + esc(rt.get('label')) + ')' if rt.get('label') else ''}</span></div>")
    body += [f"<h4>Tái hiện <span class=muted>test <code>{esc(tests[0]) if tests else '-'}</code></span></h4>",
             _steps_table(steps)]
    if status in ("accepted", "verified") and steps:
        fr = failing_response(led, f, steps)
        if fr:
            bad = "".join(f" <code>{esc(x)}</code>" for x in fr["failed"])
            body += [f"<h4>Response thực tế <span class=muted>bước {fs['n'] if fs else '-'}, status "
                     f"{esc(fr['status'])}{'; check sai:' + bad if bad else ''}</span></h4>",
                     f"<pre class=resp>{esc(fr['body'] or '(rỗng)')}</pre>"]
        script = repro_script(led, f)
        if script:
            body += ["<details class=script><summary>Lệnh tái hiện (bash, curl qua proxy: đặt <code>BASE</code>)"
                     "</summary><button type=button class=copy>Chép</button>"
                     f"<pre><code>{esc(script)}</code></pre></details>"]
    if v:
        body += ["<h4>Verifier</h4>", _checks(v) or f"<p>{esc(v.get('reason'))}</p>"]
    if review:
        merge = review.get("merge_with") or []
        body += [f"<h4>Reviewer <span class='pill {esc(review.get('verdict'))}'>{esc(review.get('verdict'))}</span> "
                 f"<span class=muted>{esc(review.get('classification') or '')}"
                 f"{', cùng gốc với ' + esc(', '.join(merge)) if merge else ''}</span></h4>",
                 f"<p>{esc(review.get('reason'))}</p>"]
    elif f["note"]:
        body += ["<h4>Ghi chú</h4>", f"<p>{esc(f['note'])}</p>"]
    body.append("</div>")
    return (f"<details class=frow data-status='{esc(status)}'><summary>"
            f"<span class=id>{esc(f['id'])}{group}</span>"
            f"<span class=title>{esc(f['title'])}</span>"
            f"<span class=where>{esc(area)}<br><small>{esc(aspect)}</small></span>"
            f"<span class=req><code>{esc(req or '-')}</code></span>"
            f"<span class=exp><small>{esc(exp or '-')}</small><br><b class=bad>{esc(actual)}</b></span>"
            f"<span><span class='conf {esc(conf)}'>{esc(conf or '-')}</span></span>"
            f"<span><span class='st {esc(status)}'>{esc(F_LABEL.get(status, status))}</span></span>"
            "</summary>" + "".join(body) + "</details>")


CSS = """
:root{--bg:#fafafa;--fg:#1d2430;--muted:#667085;--card:#fff;--line:#e4e7ec;--soft:#f2f4f7;--accent:#3559c7;
--ok:#1f7a4d;--okbg:#e3f4ea;--bad:#b42318;--badbg:#fde8e7;--warn:#9a6700;--warnbg:#fdf3d7;--info:#3559c7;--infobg:#e6ecfb}
@media (prefers-color-scheme:dark){:root{--bg:#14161a;--fg:#e6e8eb;--muted:#9aa3af;--card:#1c1f24;--line:#2c3139;
--soft:#23272e;--accent:#8aa6ff;--ok:#6fd39f;--okbg:#17352a;--bad:#ff8a80;--badbg:#3d1d1b;--warn:#f2c94c;
--warnbg:#3a3117;--info:#8aa6ff;--infobg:#1e2747}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{max-width:1200px;margin:0 auto;padding:28px 20px 60px}h1{font-size:22px;margin:0 0 4px}
h2{font-size:17px;margin:34px 0 12px}h4{font-size:13px;margin:16px 0 6px}
.muted{color:var(--muted);font-weight:normal}code{font:12px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;
word-break:break-all}small{color:var(--muted)}
.meta{color:var(--muted);margin-bottom:18px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card .n{font-size:24px;font-weight:600}.card .l{color:var(--muted);font-size:12px}
.card .sub{font-size:12px;color:var(--muted);margin-top:4px}
.filters{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 10px}.filters button{border:1px solid var(--line);
background:var(--card);color:var(--fg);border-radius:999px;padding:4px 12px;cursor:pointer;font:inherit;font-size:12px}
.filters button.on{background:var(--accent);border-color:var(--accent);color:#fff}
.ftable{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.fhead,.frow>summary{display:grid;grid-template-columns:130px minmax(180px,2.2fr) 120px minmax(160px,1.6fr) 120px 70px 120px;
gap:10px;padding:10px 14px;align-items:start}
.fhead{background:var(--soft);font-size:12px;color:var(--muted);font-weight:600}
.frow{border-top:1px solid var(--line)}.fgroup.multi{box-shadow:inset 3px 0 0 var(--accent)}.frow>summary{cursor:pointer;list-style:none}
.frow>summary::-webkit-details-marker{display:none}.frow>summary:hover{background:var(--soft)}
.frow[open]>summary{background:var(--soft)}.id{font:12px ui-monospace,Menlo,monospace;color:var(--muted)}
.title{font-weight:600}.grp{display:inline-block;margin-left:4px;font:11px sans-serif;background:var(--infobg);
color:var(--info);border-radius:4px;padding:0 5px}.bad{color:var(--bad)}
.detail{padding:6px 18px 18px;border-top:1px dashed var(--line)}.kv{display:grid;grid-template-columns:110px 1fr;gap:10px;
padding:3px 0}.kv b{color:var(--muted);font-weight:600;font-size:12px}q{font-style:italic}
.tag{background:var(--soft);border-radius:4px;padding:0 6px;font-size:12px}
table{border-collapse:collapse;width:100%;background:var(--card)}th,td{border-bottom:1px solid var(--line);
padding:6px 8px;text-align:left;vertical-align:top}th{font-size:12px;color:var(--muted);background:var(--soft)}
td.num,th.num{text-align:right}.steps tr.fail td{background:var(--badbg);font-weight:600}.steps tr.skip td{color:var(--muted)}
.tablewrap{border:1px solid var(--line);border-radius:10px;overflow:auto}
.pill,.st,.conf{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:600;background:var(--soft)}
.pill.ok,.pill.accept,.st.accepted{background:var(--okbg);color:var(--ok)}
.pill.fail,.pill.reject,.st.rejected,.st.returned,.pill.return{background:var(--badbg);color:var(--bad)}
.st.review_returned,.pill.unchecked{background:var(--warnbg);color:var(--warn)}.st.verified{background:var(--infobg);color:var(--info)}
.conf.high{background:var(--okbg);color:var(--ok)}.conf.medium{background:var(--infobg);color:var(--info)}
.conf.low{background:var(--warnbg);color:var(--warn)}.checks{margin:0;padding-left:0;list-style:none}.checks li{padding:2px 0}
.cov td.c{text-align:center}.cov .passed{background:var(--okbg);color:var(--ok)}.cov .defect{background:var(--badbg);color:var(--bad)}
.cov .inconclusive,.cov .blocked{background:var(--warnbg);color:var(--warn)}
.fsec{padding:8px 14px;background:var(--soft);border-top:2px solid var(--line);font-size:13px}
.reach{display:inline-block;margin-top:3px;font:11px sans-serif;border-radius:4px;padding:0 5px;background:var(--soft)}
.reach.multi_account{background:var(--okbg);color:var(--ok)}.reach.single{background:var(--warnbg);color:var(--warn)}
.note{max-width:620px}pre{background:var(--soft);border:1px solid var(--line);border-radius:8px;padding:10px;
overflow:auto;font:12px/1.45 ui-monospace,Menlo,monospace;white-space:pre;margin:6px 0}pre.resp{white-space:pre-wrap;max-height:220px}
.script{margin-top:12px;position:relative}.script>summary{cursor:pointer;font-weight:600}.copy{position:absolute;right:8px;
top:30px;border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:6px;padding:2px 10px;cursor:pointer;
font:inherit;font-size:12px}footer{margin-top:40px;color:var(--muted);font-size:12px}
@media (max-width:900px){.fhead{display:none}.frow>summary{grid-template-columns:1fr}}
"""

JS = """
document.querySelectorAll('.filters button[data-s]').forEach(b=>b.addEventListener('click',()=>{
document.querySelectorAll('.filters button[data-s]').forEach(x=>x.classList.remove('on'));b.classList.add('on');
const s=b.dataset.s;document.querySelectorAll('.frow').forEach(r=>{r.hidden=!(s==='all'||r.dataset.status===s)});
document.querySelectorAll('.fgroup').forEach(g=>{g.hidden=![...g.querySelectorAll('.frow')].some(r=>!r.hidden)});
document.querySelectorAll('.fsec').forEach(h=>{let n=h.nextElementSibling,v=false;
while(n&&!n.classList.contains('fsec')){if(!n.hidden)v=true;n=n.nextElementSibling}h.hidden=!v})}));
document.getElementById('expand').addEventListener('click',e=>{const open=e.target.dataset.open!=='1';
document.querySelectorAll('.frow:not([hidden])').forEach(d=>d.open=open);e.target.dataset.open=open?'1':'0';
e.target.textContent=open?'Thu gọn tất cả':'Mở tất cả'});
document.querySelectorAll('.copy').forEach(b=>b.addEventListener('click',()=>{const t=b.nextElementSibling.textContent;
const done=()=>{b.textContent='Đã chép';setTimeout(()=>b.textContent='Chép',1500)};
const fb=()=>{const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();
document.execCommand('copy');a.remove();done()};
navigator.clipboard?navigator.clipboard.writeText(t).then(done,fb):fb()}));
"""


def campaign_html(led, campaign):
    c, sessions, units, findings = campaign_data(led, campaign)
    units_by_id = {u["id"]: u for u in led.query("SELECT * FROM units")}
    reviews = {f["id"]: _last_payload(led, "finding.reviewed", f["id"]) for f in findings}
    cost = sum(s["cost_usd"] or 0 for s in sessions)
    ust = Counter(u["status"] for u in units)
    fst = Counter(f["status"] for f in findings)

    def fkey(f):
        r = reviews.get(f["id"]) or {}
        st = f["status"] if f["status"] in F_ORDER else "drafted"
        return (F_ORDER.index(st), CONF_RANK.get(r.get("confidence") or f["confidence"], 3), f["id"])

    cls = {f["id"]: classify(f, repro_steps(led, f)) for f in findings}
    groups = sorted((sorted(g, key=fkey) for g in _groups(findings, reviews)), key=lambda g: fkey(g[0]))
    ok = ("accepted", "verified")
    sec_logic = [g for g in groups if g[0]["status"] in ok and cls[g[0]["id"]]["kind"] == "logic"]
    sec_5xx = sorted([g for g in groups if g[0]["status"] in ok and cls[g[0]["id"]]["kind"] == "robustness"],
                     key=lambda g: (REACH_ORDER.index(cls[g[0]["id"]]["reach"]), fkey(g[0])))
    sec_other = [g for g in groups if g[0]["status"] not in ok]
    n_logic = sum(1 for f in findings if f["status"] in ok and cls[f["id"]]["kind"] == "logic")
    good = fst["accepted"] + fst["verified"]
    roots = sum(1 for g in groups if any(f["status"] in ("accepted", "verified") for f in g))

    H = ["<!doctype html><html lang=vi><head><meta charset=utf-8>",
         "<meta name=viewport content='width=device-width,initial-scale=1'>",
         f"<title>Campaign report {esc(campaign)}</title><style>{CSS}</style></head><body><main>",
         f"<h1>Campaign report {esc(campaign)}</h1>",
         f"<div class=meta>{esc(c['goal'])}<br>Trạng thái {esc(c['status'])} · bắt đầu {esc(_ts(c['started']))} · "
         f"kết thúc {esc(_ts(c['ended']))}</div>",
         "<div class=cards>",
         f"<div class=card><div class=n>{good}</div><div class=l>Finding đã xác minh</div>"
         f"<div class=sub>{roots} nhóm cùng gốc · {fst['accepted']} Reviewer chấp nhận</div></div>",
         f"<div class=card><div class=n>{n_logic}</div><div class=l>Lỗi logic đã xác minh</div>"
         f"<div class=sub>{len(sec_5xx)} nhóm lỗi 5xx</div></div>",
         f"<div class=card><div class=n>{len(findings)}</div><div class=l>Finding tất cả</div><div class=sub>"
         + esc(", ".join(f"{F_LABEL.get(k, k)} {v}" for k, v in fst.items())) + "</div></div>",
         f"<div class=card><div class=n>{len(units)}</div><div class=l>Work unit</div><div class=sub>"
         + esc(", ".join(f"{k} {ust[k]}" for k in ORDER if ust[k])) + "</div></div>",
         f"<div class=card><div class=n>{cost:.2f}</div><div class=l>USD</div>"
         f"<div class=sub>{len(sessions)} session</div></div>",
         "</div>"]

    H += ["<h2>Finding</h2>",
          "<p class=muted>Bấm vào một dòng để xem bước tái hiện, nguồn của kỳ vọng và kết luận của Verifier, "
          "Reviewer. Finding được Reviewer chấp nhận vẫn cần người đọc lại trước khi gửi đi.</p>",
          "<div class=filters><button class=on data-s=all>Tất cả</button>"]
    H += [f"<button data-s='{k}'>{esc(F_LABEL[k])} ({fst[k]})</button>" for k in F_ORDER if fst[k]]
    H += ["<button id=expand style='margin-left:auto'>Mở tất cả</button></div>"]
    if findings:
        H += ["<div class=ftable><div class=fhead><span>Mã</span><span>Lỗi</span><span>Area / aspect</span>"
              "<span>Request lỗi</span><span>Mong đợi / thực tế</span><span>Độ tin</span><span>Trạng thái</span></div>"]
        gi = 0
        for title, note, secs in (("Lỗi logic", "bước hỏng không phải 5xx: loại tool quét theo spec thường bỏ sót", sec_logic),
                                  ("Lỗi 5xx (độ bền)", "xếp theo độ khó với tool quét: nhiều tài khoản, chuỗi bước, "
                                   "một request", sec_5xx),
                                  ("Chưa xác minh hoặc bị trả về", "", sec_other)):
            if not secs:
                continue
            H.append(f"<div class=fsec><b>{esc(title)}</b> <span class=muted>{len(secs)} nhóm"
                     f"{' · ' + esc(note) if note else ''}</span></div>")
            for g in secs:
                gi += 1
                H.append("<div class='fgroup multi'>" if len(g) > 1 else "<div class=fgroup>")
                H += [_finding(led, f, units_by_id, reviews.get(f["id"]) or {}, gi, len(g), cls[f["id"]]) for f in g]
                H.append("</div>")
        H.append("</div>")
    else:
        H.append("<p class=muted>Không có finding.</p>")

    grid = defaultdict(Counter)
    for u in units:
        grid[(u["area"], u["aspect"])][u["status"]] += 1
    cols = [k for k in ORDER if ust[k]]
    H += ["<h2>Độ phủ theo area và aspect</h2><div class=tablewrap><table class=cov><thead><tr><th>Area</th>"
          "<th>Aspect</th>" + "".join(f"<th class=num>{esc(U_LABEL.get(k, k))}</th>" for k in cols) + "</tr></thead><tbody>"]
    for (area, aspect), cnt in sorted(grid.items()):
        H.append(f"<tr><td>{esc(area)}</td><td>{esc(aspect)}</td>" + "".join(
            f"<td class='c {k if cnt[k] else ''}'>{cnt[k] or ''}</td>" for k in cols) + "</tr>")
    H.append("</tbody></table></div>")

    rows = [u for u in units if u["status"] in ("inconclusive", "blocked")]
    H.append("<h2>Unit không kết luận được hoặc bị chặn</h2>")
    if rows:
        H.append("<div class=tablewrap><table><thead><tr><th>Unit</th><th>Area</th><th>Trạng thái</th><th>Lý do</th>"
                 "<th>Ghi chú</th></tr></thead><tbody>")
        for u in rows:
            cc = _j(u["conclusion"], {}) or {}
            H.append(f"<tr><td>{esc(u['aspect'])} <code>{esc(u['subject'])}</code></td><td>{esc(u['area'])}</td>"
                     f"<td><span class='pill unchecked'>{esc(u['status'])}</span></td>"
                     f"<td><code>{esc(cc.get('reason_code') or '-')}</code></td>"
                     f"<td class=note>{esc(cc.get('note') or '')}</td></tr>")
        H.append("</tbody></table></div>")
    else:
        H.append("<p class=muted>Không có.</p>")

    by_role = defaultdict(lambda: [0, 0.0])
    for s in sessions:
        by_role[s["role"]][0] += 1
        by_role[s["role"]][1] += s["cost_usd"] or 0
    H += ["<h2>Session</h2><div class=tablewrap><table><thead><tr><th>Session</th><th>Role</th><th>Task</th>"
          "<th class=num>Chi phí (USD)</th><th class=num>Mã thoát</th></tr></thead><tbody>"]
    H += [f"<tr><td>{esc(s['id'])}</td><td>{esc(s['role'])}</td><td>{esc(s['task'])}</td>"
          f"<td class=num>{(s['cost_usd'] or 0):.2f}</td><td class=num>{esc(s['exit_code'])}</td></tr>" for s in sessions]
    H.append("</tbody></table></div>")
    H.append("<p class=muted>" + esc(" · ".join(f"{r}: {n} session, {u:.2f} USD" for r, (n, u) in sorted(by_role.items())))
             + "</p>")
    H += ["<footer>Sinh từ ledger bởi qadept (docs/features/F32-report-html.md). "
          "Bản Markdown cùng nội dung nằm cạnh file này.</footer>",
          f"</main><script>{JS}</script></body></html>"]
    return "\n".join(H) + "\n"


def write_html_report(led, campaign, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(campaign_html(led, campaign))
    return p
