// UI qadept (docs/features/F38-ui.md): hash route, fetch JSON API, không có logic nghiệp vụ.
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const get = u => fetch(u).then(r => r.json());
const post = (u, b) => fetch(u, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)})
  .then(async r => { const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j; });
const toast = m => { const t = $("#toast"); t.textContent = m; t.style.display = "block"; setTimeout(() => t.style.display = "none", 2500); };
const ts = s => s ? String(s).replace("T", " ").slice(0, 16) : "-";
const ST = {passed: "green", defect: "red", inconclusive: "yellow", blocked: "yellow", ready: "blue", in_progress: "blue",
  accepted: "green", verified: "blue", rejected: "gray", returned: "yellow", review_returned: "yellow", draft: "gray",
  done: "green", running: "blue", budget: "yellow", paused: "yellow", open: "yellow", resolved: "green", approved: "green"};
const LABEL = {accepted: "Reviewer chấp nhận", verified: "Verifier xác minh", rejected: "Reviewer loại",
  returned: "Verifier trả về", review_returned: "Reviewer trả về", draft: "chưa xác minh"};
const tag = (s, l) => `<span class="tag tag-${ST[s] || "gray"}">${esc(l || LABEL[s] || s)}</span>`;
const kv = (k, v) => `<div class="prop"><b>${esc(k)}</b><span>${v}</span></div>`;

async function counts() {
  const [q, b] = await Promise.all([get("/api/queue"), get("/api/briefs")]);
  $("#qcnt").textContent = q.filter(x => x.status === "open").length || "";
  $("#bcnt").textContent = b.filter(x => x.status === "draft").length || "";
}

async function pageCampaigns() {
  const cs = await get("/api/campaigns");
  return `<div class="kind">CAMPAIGN</div><h1>Campaign</h1>
  <table><tr><th>Mã</th><th>Mục tiêu</th><th>Trạng thái</th><th>Brief</th><th class="num">Unit</th>
  <th class="num">Lỗi logic</th><th class="num">Finding 5xx</th><th class="num">USD</th><th>Bắt đầu</th></tr>
  ${cs.map(c => `<tr class="row" onclick="location.hash='#/c/${c.id}'"><td><code>${esc(c.id)}</code></td>
  <td>${esc(c.goal)}</td><td>${tag(c.status)}</td><td>${c.brief ? `<code>${esc(c.brief)}</code>` : "-"}</td>
  <td class="num">${c.units}</td><td class="num">${c.logic}</td><td class="num">${c.robustness}</td>
  <td class="num">${c.cost_usd.toFixed(2)}</td><td>${ts(c.started)}</td></tr>`).join("") || `<tr><td colspan=9 class="muted">Chưa có campaign.</td></tr>`}</table>`;
}

function stepsTable(steps) {
  if (!steps.length) return `<p class="muted">Finding không có test.</p>`;
  return `<table><tr><th>#</th><th>Tài khoản</th><th>Request</th><th>Mong đợi</th><th>Thực tế</th></tr>${steps.map(s =>
    `<tr class="${s.failing ? "fail" : ""}"><td>${s.n}</td><td>${esc(s.account || "-")}</td><td><code>${esc(s.method)} ${esc(s.actual_path || s.path)}</code></td>
    <td class="small">${esc(s.expect)}</td><td>${s.ran ? esc(s.status ?? "-") : '<span class="muted">không chạy</span>'}</td></tr>`).join("")}</table>`;
}

function findingDetail(f) {
  const r = f.response;
  return `<div class="detail">
  ${kv("Người báo", esc(f.reporter))}${kv("Unit", esc(f.units.join("; ")))}${kv("Mong đợi", esc(f.expected || "-"))}
  ${kv("Thực tế", esc(f.observed || "-"))}${kv("Nguồn kỳ vọng", `<span class="tag tag-gray">${esc(f.expect_from || "-")}</span> <q>${esc(f.quote || "-")}</q>`)}
  ${f.code ? kv("Vị trí code", `<code>${esc(f.code)}</code>`) : ""}
  <h3>Bước tái hiện</h3>${stepsTable(f.steps)}
  ${r ? `<h3>Response thực tế</h3><p class="small muted">status ${esc(r.status)}${r.failed.length ? "; check sai: " + r.failed.map(esc).join(", ") : ""}</p><pre class="wrap">${esc(r.body || "(rỗng)")}</pre>` : ""}
  ${f.script ? `<details><summary><b>Lệnh tái hiện (bash, curl qua proxy)</b></summary><pre>${esc(f.script)}</pre></details>` : ""}
  ${f.retest ? kv("Retest", `${tag(f.retest.result === "fixed" ? "passed" : "defect", f.retest.result === "fixed" ? "đã sửa" : f.retest.result === "still_fails" ? "còn lỗi" : "không ổn định")} ${esc(f.retest.label || "")}`) : ""}
  ${f.verifier ? `<h3>Verifier</h3><p class="small">${esc(f.verifier)}</p>` : ""}
  ${f.review ? `<h3>Reviewer ${tag(f.review.verdict === "accept" ? "accepted" : f.review.verdict, f.review.verdict)}</h3><p class="small">${esc(f.review.reason || "")}</p>` : ""}
  </div>`;
}

function findingsTab(c) {
  const row = id => { const f = c.findings[id]; return `<tr class="row" data-f="${esc(id)}"><td><code class="small">${esc(id)}</code></td>
    <td>${esc(f.title)}${f.kind === "robustness" ? ` <span class="tag tag-purple">${esc(f.reach_label)}</span>` : ""}</td>
    <td class="small">${esc(f.area)}<br><span class="muted">${esc(f.aspect)}</span></td><td><code class="small">${esc(f.request || "-")}</code></td>
    <td>${esc(f.confidence || "-")}</td><td>${tag(f.status)}</td></tr><tr class="det" hidden><td colspan=6>${findingDetail(f)}</td></tr>`; };
  const sec = (t, note, gs) => gs.length ? `<div class="sec">${esc(t)} <span class="muted small">${gs.length} nhóm · ${esc(note)}</span></div>
    <table><tr><th>Mã</th><th>Lỗi</th><th>Area / aspect</th><th>Request lỗi</th><th>Độ tin</th><th>Trạng thái</th></tr>
    ${gs.map(g => g.ids.map(row).join("")).join("")}</table>` : "";
  return sec("Lỗi logic", "loại tool quét theo spec thường bỏ sót", c.sections.logic)
    + sec("Lỗi 5xx (độ bền)", "xếp theo độ khó với tool quét", c.sections.robustness)
    + sec("Chưa xác minh hoặc bị trả về", "", c.sections.other) || `<p class="muted">Không có finding.</p>`;
}

function unitsTab(c) {
  const opts = (k) => [...new Set(c.units.map(u => u[k]))].sort().map(v => `<option>${esc(v)}</option>`).join("");
  return `<div class="filters"><select data-k="area"><option value="">mọi area</option>${opts("area")}</select>
  <select data-k="aspect"><option value="">mọi aspect</option>${opts("aspect")}</select>
  <select data-k="status"><option value="">mọi trạng thái</option>${opts("status")}</select></div>
  <table id="units"><tr><th>Area</th><th>Aspect</th><th>Subject</th><th>Nguồn</th><th>Trạng thái</th><th>Ghi chú</th></tr>
  ${c.units.map(u => `<tr data-area="${esc(u.area)}" data-aspect="${esc(u.aspect)}" data-status="${esc(u.status)}"><td class="small">${esc(u.area)}</td>
  <td>${esc(u.aspect)}</td><td><code class="small">${esc(u.subject)}</code></td><td class="small">${esc(u.origin)}</td>
  <td>${tag(u.status)}${u.reason ? `<br><span class="small muted">${esc(u.reason)}</span>` : ""}</td><td class="small">${esc((u.note || "").slice(0, 220))}</td></tr>`).join("")}</table>`;
}

function overviewTab(c) {
  const cols = ["passed", "defect", "inconclusive", "blocked", "ready", "in_progress"].filter(k => c.unit_status[k]);
  const ok = Object.values(c.findings).filter(f => ["accepted", "verified"].includes(f.status));
  return `<div class="cards"><div class="card"><div class="n">${ok.filter(f => f.kind === "logic").length}</div><div class="l">Lỗi logic đã xác minh</div></div>
  <div class="card"><div class="n">${c.sections.robustness.length}</div><div class="l">Nhóm lỗi 5xx</div></div>
  <div class="card"><div class="n">${c.units.length}</div><div class="l">Work unit</div></div>
  <div class="card"><div class="n">${c.cost_usd.toFixed(2)}</div><div class="l">USD</div></div></div>
  ${c.brief ? `<h2>Test brief <code>${esc(c.brief.id)}</code></h2><p>${esc(c.brief.intent)}</p><ul>${c.brief.rules.map(r => `<li>${esc(r.text)} <span class="muted small">(${esc(r.source)})</span></li>`).join("")}</ul>` : ""}
  <h2>Độ phủ theo area và aspect</h2><table class="cov"><tr><th>Area</th><th>Aspect</th>${cols.map(k => `<th class="num">${esc(k)}</th>`).join("")}</tr>
  ${c.coverage.map(r => `<tr><td>${esc(r.area)}</td><td>${esc(r.aspect)}</td>${cols.map(k => `<td class="c ${r[k] ? k : ""}">${r[k] || ""}</td>`).join("")}</tr>`).join("")}</table>`;
}

function sessionsTab(c) {
  return `<table><tr><th>Session</th><th>Role</th><th>Task</th><th class="num">USD</th><th class="num">Mã thoát</th></tr>
  ${c.sessions.map(s => `<tr><td>${esc(s.id)}</td><td>${esc(s.role)}</td><td>${esc(s.task)}</td><td class="num">${(s.cost_usd || 0).toFixed(2)}</td><td class="num">${esc(s.exit_code)}</td></tr>`).join("")}</table>`;
}

async function pageCampaign(id, tab) {
  const c = await get(`/api/campaign/${encodeURIComponent(id)}`);
  const tabs = [["overview", "Tổng quan"], ["progress", "Tiến độ và chi phí"], ["findings", "Finding"], ["units", "Unit"], ["sessions", "Session"]];
  tab = tab || "overview";
  const body = tab === "progress" ? await window.progressTab(c) :
    {overview: overviewTab, findings: findingsTab, units: unitsTab, sessions: sessionsTab}[tab](c);
  return `<div class="kind">CAMPAIGN</div><h1>${esc(c.goal)}</h1>
  <div class="props">${kv("Mã", `<code>${esc(c.id)}</code>`)}${kv("Trạng thái", tag(c.status))}${kv("Bắt đầu", ts(c.started))}
  ${kv("Kết thúc", ts(c.ended))}${kv("Chi phí", c.cost_usd.toFixed(2) + " USD")}${kv("Brief", c.brief ? `<code>${esc(c.brief.id)}</code>` : "-")}</div>
  <div class="tabs">${tabs.map(([k, l]) => `<a href="#/c/${esc(id)}/${k}" class="${k === tab ? "on" : ""}">${l}</a>`).join("")}</div>${body}`;
}

async function pageQueue() {
  const qs = await get("/api/queue");
  const open = qs.filter(q => q.status === "open"), done = qs.filter(q => q.status !== "open");
  const card = q => `<div class="q"><div><code>${esc(q.id)}</code> ${tag(q.status)} <span class="tag tag-gray">${esc(q.aspect)}</span>
    <code class="small">${esc(q.resource)}</code> <span class="muted small">${q.units.length} unit</span></div>
    <pre class="small">${esc(q.question)}</pre>
    ${q.status === "open" ? `<p class="small muted">Mặc định đang áp: ${esc(q.default || "")}</p>
      <textarea id="a-${esc(q.id)}" placeholder="Câu trả lời của người phụ trách sản phẩm (thành nguồn kỳ vọng)"></textarea>
      <p><button class="btn primary" onclick="decide('${esc(q.id)}')">Gửi câu trả lời</button></p>`
      : `<p><b>Trả lời (${esc(q.actor || "")}):</b> ${esc(q.resolution)}</p>`}</div>`;
  return `<div class="kind">HUMAN QUEUE</div><h1>Câu hỏi chờ người</h1>
  <p class="muted">Unit chưa kết luận được vì tài liệu không nói hành vi đúng, gom theo resource. Câu trả lời ghi vào
  <code>input/decisions.md</code>; unit về ready cho campaign sau.</p>
  ${open.map(card).join("") || `<p class="muted">Không có câu hỏi mở.</p>`}${done.length ? `<h2>Đã trả lời</h2>${done.map(card).join("")}` : ""}`;
}

async function pageBriefs() {
  const bs = await get("/api/briefs");
  return `<div class="kind">TEST BRIEF</div><h1>Test brief</h1><p class="muted">Tạo bằng <code>qadept intake</code>; duyệt rồi chạy <code>qadept run --new "..." --brief &lt;mã&gt;</code>.</p>
  ${bs.map(b => `<div class="q"><div><code>${esc(b.id)}</code> ${tag(b.status, b.status === "draft" ? "chờ duyệt" : "đã duyệt")}
  <span class="muted small">${b.cost_usd != null ? b.cost_usd.toFixed(2) + " USD" : ""}</span></div>
  <p class="small muted">Yêu cầu: ${esc(b.request)}</p><p>${esc(b.intent)}</p>
  <p class="small"><b>Area:</b> ${b.scope.areas.map(esc).join(", ")}</p>
  <h3>Luật cần kiểm</h3><ul>${b.rules.map(r => `<li>${esc(r.text)} <span class="muted small">(${esc(r.source)})</span></li>`).join("")}</ul>
  ${b.out_of_scope.length ? `<h3>Không kiểm</h3><ul>${b.out_of_scope.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
  ${b.questions.length ? `<h3>Hỏi dev</h3><ul>${b.questions.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
  ${b.status === "draft" ? `<p><button class="btn primary" onclick="approve('${esc(b.id)}')">Duyệt brief</button></p>` : `<p class="small muted">Đã duyệt bởi ${esc(b.approved_by || "")}</p>`}
  </div>`).join("") || `<p class="muted">Chưa có brief.</p>`}`;
}

async function decide(id) {
  const t = $(`#a-${id}`).value.trim();
  if (!t) return toast("Nhập câu trả lời trước");
  try { const r = await post("/api/decide", {id, answer: t, by: "ui"}); toast(`${id}: ${r.reopened} unit về ready`); route(); }
  catch (e) { toast("Lỗi: " + e.message); }
}
async function approve(id) {
  try { await post("/api/brief/approve", {id, by: "ui"}); toast(`${id}: đã duyệt`); route(); }
  catch (e) { toast("Lỗi: " + e.message); }
}

function wire() {
  document.querySelectorAll("tr.row[data-f]").forEach(tr => tr.addEventListener("click", () => {
    const d = tr.nextElementSibling; d.hidden = !d.hidden; }));
  document.querySelectorAll(".filters select").forEach(s => s.addEventListener("change", () => {
    const f = {}; document.querySelectorAll(".filters select").forEach(x => f[x.dataset.k] = x.value);
    document.querySelectorAll("#units tr[data-area]").forEach(tr =>
      tr.hidden = Object.entries(f).some(([k, v]) => v && tr.dataset[k] !== v)); }));
}

async function route() {
  const parts = (location.hash.replace(/^#\/?/, "") || "").split("/");
  let html, nav = "campaigns";
  try {
    if (window.PAGES && window.PAGES[parts[0]]) { html = await window.PAGES[parts[0]](parts.slice(1)); nav = parts[0]; }
    else if (parts[0] === "c" && parts[1]) html = await pageCampaign(parts[1], parts[2]);
    else if (parts[0] === "queue") { html = await pageQueue(); nav = "queue"; }
    else if (parts[0] === "briefs") { html = await pageBriefs(); nav = "briefs"; }
    else html = await pageCampaigns();
  } catch (e) { html = `<p class="muted">Lỗi tải dữ liệu: ${esc(e.message)}</p>`; }
  $("#main").innerHTML = html;
  document.querySelectorAll(".sidebar a").forEach(a => a.classList.toggle("on", a.dataset.nav === nav));
  wire(); counts(); if (window.afterRoute) window.afterRoute(parts);
}
window.addEventListener("hashchange", () => route());
// campaign đang chạy: tải lại mỗi 15 giây khi đang ở trang campaign, giữ dòng finding đang mở
setInterval(async () => {
  const parts = (location.hash.replace(/^#\/?/, "") || "").split("/");
  if (parts[0] !== "c" || !parts[1]) return;
  const st = document.querySelector(".props .tag");
  if (!st || !/running|budget|paused/.test(st.textContent)) return;
  const open = [...document.querySelectorAll("tr.det:not([hidden])")].map(d => d.previousElementSibling.dataset.f);
  await if (!window.PAGES_DEFER) route();
  open.forEach(id => { const r = document.querySelector(`tr.row[data-f="${CSS.escape(id)}"]`); if (r) r.nextElementSibling.hidden = false; });
}, 15000);
if (!window.PAGES_DEFER) route();
