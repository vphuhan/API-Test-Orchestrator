// UI cả pipeline (docs/features/F48-ui-pipeline.md): trợ lý, chạy campaign, inbox, thiết lập, tiến độ.
// Dùng lại helper của app.js ($, esc, get, post, toast, ts, tag, kv). Không có logic nghiệp vụ ở đây.
window.PAGES = {};
const LV = {ok: "green", fail: "red", warn: "yellow", todo: "yellow", head: "gray", info: "gray"};
const money = x => (x == null ? "-" : Number(x).toFixed(2));
const pct = (a, b) => (b ? Math.min(100, Math.round(100 * a / b)) : 0);

// ---------- Trợ lý
PAGES.assistant = async () => {
  const c = await get("/api/chat");
  const msg = m => `<div class="msg ${esc(m.role)}"><div class="who">${{user: "Anh", assistant: "Department", system: "Hệ thống"}[m.role] || esc(m.role)}
    <span class="muted small">${ts(m.ts)}</span></div><div class="txt">${esc(m.text)}</div>
    ${m.brief ? `<div class="small"><a href="#/briefs">Xem test brief <code>${esc(m.brief)}</code></a>${m.brief_status === "draft"
      ? ` · <button class="btn small" onclick="approve('${esc(m.brief)}')">Duyệt brief</button>` : ""}</div>` : ""}</div>`;
  return `<div class="kind">TRỢ LÝ</div><h1>Trao đổi với department</h1>
  <p class="muted">Gõ yêu cầu kiểm thử bằng lời thường, ví dụ "kiểm kỹ phân quyền của mealplan trước khi release".
  Intake đọc yêu cầu và area map, viết test brief để anh duyệt (một session LLM, tốn token). Gõ <code>tiến độ</code> hoặc
  <code>chi phí</code> để xem nhanh, không tốn token.</p>
  <div class="chat" id="chat">${c.messages.map(msg).join("") || `<div class="empty">Chưa có trao đổi. Gửi yêu cầu đầu tiên ở dưới.</div>`}
  ${c.busy ? `<div class="msg system"><div class="txt">Intake đang làm việc…</div></div>` : ""}</div>
  <form class="composer" id="chatform"><textarea id="chatin" rows="2" placeholder="Yêu cầu kiểm thử, hoặc: tiến độ"></textarea>
  <button class="btn primary" type="submit" ${c.busy ? "disabled" : ""}>Gửi</button></form>`;
};

// ---------- Chạy campaign
PAGES.run = async () => {
  const [j, cs, inbox] = await Promise.all([get("/api/run"), get("/api/campaigns"), get("/api/inbox")]);
  const cur = cs[0];
  const pending = inbox.filter(i => i.status === "pending").length;
  return `<div class="kind">CHẠY</div><h1>Chạy campaign</h1>
  <div class="runstate ${j.running ? "on" : ""}"><b>${j.running ? "Đang chạy" : "Không có tiến trình đang chạy"}</b>
    ${j.pid ? `<span class="muted small">pid ${j.pid} · bắt đầu ${ts(j.started)} · <code>${esc((j.cmd || []).join(" "))}</code></span>` : ""}
    ${j.running ? `<button class="btn danger" onclick="stopRun()">Dừng (kết thúc gọn, ghi report)</button>` : ""}</div>
  ${cur ? `<p>Campaign gần nhất: <a href="#/c/${esc(cur.id)}/progress"><code>${esc(cur.id)}</code> ${esc(cur.goal)}</a> ${tag(cur.status)}
    · ${money(cur.cost_usd)} USD</p>` : `<p class="muted">Chưa có campaign.</p>`}
  <div class="grid2">
    <form class="panel" onsubmit="event.preventDefault(); startRun('new')"><h3>Campaign mới</h3>
      <label for="goal">Mục tiêu</label><input id="goal" placeholder="Ví dụ: kiểm phân quyền và phạm vi dữ liệu của các area đã chọn">
      <button class="btn primary" ${j.running ? "disabled" : ""}>Bắt đầu</button></form>
    <form class="panel" onsubmit="event.preventDefault(); startRun('request')"><h3>Thêm một run vào campaign</h3>
      <label for="req">Yêu cầu</label><input id="req" placeholder="Ví dụ: đào sâu quanh các lỗi đã tìm">
      <button class="btn primary" ${j.running ? "disabled" : ""}>Chạy run mới</button></form>
    <div class="panel"><h3>Từ inbox</h3><p class="small muted">${pending} yêu cầu đang chờ.</p>
      <button class="btn" onclick="startRun('inbox')" ${j.running || !pending ? "disabled" : ""}>Lấy yêu cầu cũ nhất</button></div>
    <div class="panel"><h3>Chạy tiếp</h3><p class="small muted">Campaign đang dở hoặc tạm dừng (hết budget, lỗi API).</p>
      <button class="btn" onclick="startRun('resume')" ${j.running ? "disabled" : ""}>Chạy tiếp</button></div>
  </div>
  <h2>Log</h2><pre class="log" id="runlog">${esc((j.tail || []).join("\n")) || "(chưa có)"}</pre>`;
};
async function startRun(mode) {
  const body = {mode};
  if (mode === "new") body.goal = $("#goal").value;
  if (mode === "request") body.request = $("#req").value;
  try { const r = await post("/api/run", body); toast(`Đã chạy: pid ${r.pid}`); route(); }
  catch (e) { toast("Không chạy được: " + e.message); }
}
async function stopRun() {
  try { const r = await post("/api/run/stop", {}); toast(r.stopped ? "Đã gửi tín hiệu dừng" : r.reason); route(); }
  catch (e) { toast("Lỗi: " + e.message); }
}

// ---------- Inbox
PAGES.inbox = async () => {
  const items = await get("/api/inbox");
  return `<div class="kind">INBOX</div><h1>Inbox</h1>
  <p class="muted">Yêu cầu gửi cho department. Mỗi yêu cầu thành một run khi chạy "Từ inbox" ở màn Chạy campaign.</p>
  <form class="composer" id="inboxform"><textarea id="inboxin" rows="2" placeholder="Ví dụ: kiểm lại bản 3.1 sau khi dev sửa lỗi phân quyền"></textarea>
  <button class="btn primary" type="submit">Gửi vào inbox</button></form>
  <table><tr><th>Mã</th><th>Yêu cầu</th><th>Trạng thái</th><th>Run</th><th>Gửi lúc</th></tr>
  ${items.slice().reverse().map(i => `<tr><td><code>${esc(i.id)}</code></td><td>${esc(i.text)}</td>
  <td>${tag(i.status === "pending" ? "open" : "done", i.status === "pending" ? "chờ" : "đã nhận")}</td><td>${esc(i.run || "")}</td><td>${ts(i.ts)}</td></tr>`).join("")
  || `<tr><td colspan="5" class="muted">Inbox trống.</td></tr>`}</table>`;
};

// ---------- Thiết lập
PAGES.setup = async () => {
  const c = await get("/api/config");
  const s = c.summary || {};
  const fmt = v => v == null || (Array.isArray(v) && !v.length) ? `<span class="muted">chưa đặt</span>`
    : typeof v === "object" ? `<code>${esc(Array.isArray(v) ? v.join(", ") : Object.entries(v).map(([k, x]) => `${k}: ${x}`).join(" · "))}</code>`
    : String(v).length > 42 && String(v).includes("/") ? `<code title="${esc(v)}">…/${esc(String(v).split("/").slice(-2).join("/"))}</code>`
    : `<code>${esc(v)}</code>`;
  return `<div class="kind">THIẾT LẬP</div><h1>Thiết lập môi trường</h1>
  ${c.error ? `<p class="err">Cấu hình hiện tại chưa nạp được: ${esc(c.error)}</p>` : ""}
  <div class="grid2">
    <section class="panel"><h3>Service và nguồn</h3>
      ${kv("Department", fmt(s.department))}${kv("Chế độ", fmt(s.mode))}${kv("Spec", fmt(s.spec))}
      ${kv("Repo", fmt(s.repos))}${kv("Docs", fmt(s.docs))}${kv("Area", fmt(s.areas))}${kv("Aspect", fmt(s.aspects))}</section>
    <section class="panel"><h3>Môi trường thử</h3>
      ${kv("Target", fmt(s.target))}${kv("File tài khoản", fmt(s.accounts_file))}${kv("Phạm vi ghi", fmt(s.write_scope))}
      ${kv("Kiểm sức khỏe", fmt(s.health))}</section>
    <section class="panel"><h3>Ngân sách và model</h3>
      ${kv("Trần cứng", s.hard_usd != null ? money(s.hard_usd) + " USD" : fmt(null))}
      ${kv("Soft cap", s.soft_usd != null ? money(s.soft_usd) + " USD" : fmt(null))}
      ${kv("Session song song", fmt(s.max_parallel))}${kv("Model", fmt(s.models))}</section>
    <section class="panel"><h3>Mức tự quyết</h3>${kv("Theo loại", fmt(s.autonomy))}
      <p class="small muted">A tự quyết · B tự quyết có báo · C làm theo mặc định, chờ người · D chặn chờ người.</p></section>
  </div>
  <h2>Kiểm môi trường</h2>
  <p class="muted">Preflight kiểm Docker, image, xác thực model, kit, spec, nguồn, workspace, mức tự quyết, kiểm sức khỏe,
  và với target thì thử đăng nhập từng tài khoản qua proxy. Không gọi model.</p>
  <p><button class="btn primary" onclick="preflight()">Chạy preflight</button></p><div id="pf"></div>
  <h2>File cấu hình</h2><p class="small muted"><code>${esc(c.path)}</code> · lưu chỉ khi nạp được; bản cũ giữ ở <code>.bak</code>.
  Bí mật không ghi ở đây: dùng tên biến môi trường (<code>target.env</code>) và file tài khoản ngoài repo.</p>
  <textarea id="cfgtext" class="code" rows="22" spellcheck="false">${esc(c.text)}</textarea>
  <p><button class="btn primary" onclick="saveCfg()">Lưu cấu hình</button></p>`;
};
async function preflight() {
  $("#pf").innerHTML = `<p class="muted">Đang kiểm…</p>`;
  try {
    const r = await post("/api/preflight", {});
    $("#pf").innerHTML = `<ul class="checks">${r.items.map(i => `<li class="lv-${esc(i.level)}">
      ${i.level === "head" || i.level === "info" ? "" : tag("x", i.level).replace("tag-gray", "tag-" + (LV[i.level] || "gray"))}
      <span>${esc(i.text.replace(/^\[[a-z ]+\]\s*/, ""))}</span></li>`).join("")}</ul>`;
  } catch (e) { $("#pf").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}
async function saveCfg() {
  try { await post("/api/config", {text: $("#cfgtext").value}); toast("Đã lưu cấu hình"); route(); }
  catch (e) { toast(e.message); }
}

// ---------- Tab tiến độ của campaign
window.progressTab = async c => {
  const p = await get(`/api/progress?campaign=${encodeURIComponent(c.id)}`);
  if (!p.campaign) return `<p class="muted">Chưa có số liệu.</p>`;
  const cost = p.cost, cv = p.coverage;
  const cap = p.hard_usd || 0;
  const bar = `<div class="budget" role="img" aria-label="Đã dùng ${money(cost.total_usd)} trên ${money(cap)} USD">
    <div class="fill" style="width:${pct(cost.total_usd, cap)}%"></div>
    ${p.soft_usd && cap ? `<div class="mark soft" style="left:${pct(p.soft_usd, cap)}%" title="soft cap"></div>` : ""}
    ${[25, 50, 75].map(x => `<div class="mark" style="left:${x}%"></div>`).join("")}</div>`;
  const roles = Object.entries(cost.by_role), areas = Object.entries(cost.by_area);
  const mx = Math.max(...areas.map(([, v]) => v), 0.001);
  return `<div class="grid2">
  <section class="panel"><h3>Ngân sách</h3><div class="big">${money(cost.total_usd)} <span class="muted small">/ ${money(cap)} USD trần cứng${p.soft_usd ? `, soft cap ${money(p.soft_usd)}` : ""}</span></div>${bar}
    <p class="small muted">Mốc 25, 50, 75% có progress report. Mất vào session lỗi: ${money(cost.failed_sessions_usd)} USD.</p>
    ${p.marks.length ? `<ul class="small">${p.marks.map(m => `<li>${m.pct != null ? `Mốc ${Math.round(m.pct * 100)}%` : "Chạm soft cap"}: ${money(m.spent_usd ?? m.usd)} USD</li>`).join("")}</ul>` : ""}</section>
  <section class="panel"><h3>Hiệu quả</h3>
    ${kv("Mỗi unit kết luận", money(cost.per_concluded_unit) + " USD")}${kv("Mỗi finding chấp nhận", money(cost.per_accepted_finding) + " USD")}
    ${kv("Operation có 2xx", `${cv.op_2xx}/${cv.op_total}`)}${kv("Operation có kết luận", `${cv.op_concluded}/${cv.op_total}`)}
    ${roles.map(([k, v]) => kv("Role " + k, money(v) + " USD")).join("")}</section></div>
  <h2>Chi phí theo area</h2><div class="bars">${areas.map(([k, v]) => `<div class="barrow"><span>${esc(k)}</span>
    <div class="bar"><div style="width:${Math.max(2, 100 * v / mx)}%"></div></div><span class="num">${money(v)}</span></div>`).join("")}</div>
  ${p.gaps.length ? `<h2>Operation chưa có kết luận (${p.gaps.length})</h2><p>${p.gaps.map(g => `<code>${esc(g)}</code>`).join(" ")}</p>` : ""}
  ${p.env.length ? `<h2>Sự cố môi trường</h2><ul class="small">${p.env.map(e => `<li>${ts(e.ts)} ${esc(e.kind)}</li>`).join("")}</ul>` : ""}`;
};

// ---------- gắn sự kiện, đếm, theme
window.afterRoute = parts => {
  const f = $("#chatform");
  if (f) {
    const ch = $("#chat"); ch.scrollTop = ch.scrollHeight;
    f.addEventListener("submit", async e => {
      e.preventDefault(); const t = $("#chatin").value.trim(); if (!t) return;
      try { await post("/api/chat", {text: t}); route(); } catch (err) { toast(err.message); }
    });
    $("#chatin").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); f.requestSubmit(); } });
  }
  const ib = $("#inboxform");
  if (ib) ib.addEventListener("submit", async e => {
    e.preventDefault(); const t = $("#inboxin").value.trim(); if (!t) return;
    try { const r = await post("/api/inbox", {text: t}); toast(`Đã gửi ${r.id}`); route(); } catch (err) { toast(err.message); }
  });
  extraCounts();
};
async function extraCounts() {
  try {
    const [inbox, run, cfg] = await Promise.all([get("/api/inbox"), get("/api/run"), get("/api/config")]);
    $("#icnt").textContent = inbox.filter(i => i.status === "pending").length || "";
    $("#rundot").hidden = !run.running;
    $("#dept").textContent = (cfg.summary || {}).department || "";
  } catch (e) { /* server cũ không có thao tác pipeline */ }
}
// màn Trợ lý và Chạy: làm mới khi có việc đang chạy
setInterval(async () => {
  const p = (location.hash.replace(/^#\/?/, "") || "").split("/")[0];
  if (p === "run" || p === "assistant") {
    const busy = p === "run" ? (await get("/api/run")).running : (await get("/api/chat")).busy;
    if (busy || p === "assistant") {
      const keep = $("#chatin") ? $("#chatin").value : null;
      await route();
      if (keep && $("#chatin")) $("#chatin").value = keep;
    }
  }
}, 5000);
(function theme() {
  const order = ["auto", "light", "dark"], label = {auto: "tự động", light: "sáng", dark: "tối"};
  let cur = "auto";
  try { cur = localStorage.getItem("qadept-theme") || "auto"; } catch (e) {}
  const apply = () => {
    if (cur === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", cur);
    $("#theme").textContent = "Giao diện: " + label[cur];
  };
  $("#theme").addEventListener("click", () => {
    cur = order[(order.indexOf(cur) + 1) % 3];
    try { localStorage.setItem("qadept-theme", cur); } catch (e) {}
    apply();
  });
  apply();
})();
route();
