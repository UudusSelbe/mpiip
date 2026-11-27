/* MPIIP single-page frontend (vanilla JS + ECharts + Cytoscape). */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const S = { lang: localStorage.mpiip_lang || "en", theme: localStorage.mpiip_theme || "dark", token: localStorage.mpiip_token, user: null, charts: [], cy: null,
  aud: localStorage.mpiip_aud || "" };
if (!localStorage.mpiip_lang) { S.lang = "mn"; localStorage.mpiip_lang = "mn"; }
const INV = () => S.aud === "investigator";
const t = (k) => (I18N[S.lang] && I18N[S.lang][k]) || I18N.en[k] || k;
const esc = (s) => (s === null || s === undefined ? "" : String(s)).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

// ------------------------------------------------------------------ formatting
function money(v, short = true) {
  if (v === null || v === undefined || isNaN(v)) return "—";
  v = Number(v);
  const u = S.lang === "mn" ? { b: "тэрбум", m: "сая" } : { b: "bn", m: "M" };
  if (short && Math.abs(v) >= 1e9) return (v / 1e9).toLocaleString(undefined, { maximumFractionDigits: 1 }) + " " + u.b + " ₮";
  if (short && Math.abs(v) >= 1e6) return (v / 1e6).toLocaleString(undefined, { maximumFractionDigits: 1 }) + " " + u.m + " ₮";
  return Math.round(v).toLocaleString() + " ₮";
}
const num = (v) => (v === null || v === undefined ? "—" : Number(v).toLocaleString());
const pct = (v, d = 1) => (v === null || v === undefined ? "—" : (100 * v).toFixed(d) + "%");
const dt = (v) => (v ? String(v).slice(0, 10) : "—");
const band = (s) => (s >= 80 ? "critical" : s >= 60 ? "high" : s >= 35 ? "medium" : "low");
const BAND_MN = { critical: "Ноцтой", high: "Өндөр", medium: "Дунд", low: "Бага" };
const bandLabel = (b) => (S.lang === "mn" ? BAND_MN[b] : b[0].toUpperCase() + b.slice(1));
const badge = (s) => (!INV() ? "" : s === null || s === undefined ? '<span class="muted">—</span>' : `<span class="badge b-${band(s)}" title="${bandLabel(band(s))}">${Number(s).toFixed(0)} · ${bandLabel(band(s))}</span>`);
const sevBadge = (sev) => `<span class="badge b-${sev === "critical" ? "critical" : sev === "high" ? "high" : sev === "medium" ? "medium" : "low"}">${esc(sev)}</span>`;
const coLink = (reg, name) => `<a href="#/company/${encodeURIComponent(reg)}">${esc(name || reg)}</a>`;
const tLink = (code, label) => `<a href="#/tender/${encodeURIComponent(code)}">${esc(label || code)}</a>`;
const agLink = (reg, name) => `<a href="${INV() ? "#/agency/" : "#/supplier/agency/"}${encodeURIComponent(reg)}">${esc(name || reg)}</a>`;
const ruleName = (r) => (S.lang === "mn" ? r.name_mn : r.name_en);

// ------------------------------------------------------------------ api
async function api(path, opts = {}) {
  const r = await fetch(path, { ...opts, headers: { "Content-Type": "application/json", Authorization: "Bearer " + (S.token || ""), ...(opts.headers || {}) } });
  if (r.status === 401) { showLogin(); throw new Error("login required"); }
  if (!r.ok) { const d = await r.json().catch(() => ({})); toast(d.detail || r.statusText); throw new Error(d.detail || r.statusText); }
  return r.json();
}
const post = (p, body, method = "POST") => api(p, { method, body: JSON.stringify(body) });
const dl = (path) => `${path}${path.includes("?") ? "&" : "?"}token=${encodeURIComponent(S.token || "")}`;
function toast(msg) { const el = $("#toast"); el.textContent = msg; el.classList.remove("hidden"); clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.add("hidden"), 3500); }

// ------------------------------------------------------------------ shell
const NAV_AUD = {
  supplier: [["#/supplier", "⌂", "nav_supplier"], ["#/companies", "▣", "nav_companies"], ["#/citizen", "◎", "nav_citizen"], ["#/learn", "?", "nav_learn"]],
  buyer: [["#/buyer", "✓", "nav_buyer"], ["#/companies", "▣", "nav_companies"], ["#/supplier", "⌂", "nav_supplier"], ["#/citizen", "◎", "nav_citizen"], ["#/learn", "?", "nav_learn"]],
  citizen: [["#/citizen", "◎", "nav_citizen"], ["#/learn", "?", "nav_learn"], ["#/companies", "▣", "nav_companies"]],
};
const NAV = [
  ["sec_overview"], ["#/dashboard", "◧", "nav_dashboard"], ["#/flags", "⚑", "nav_flags"],
  ["sec_investigate"], ["#/companies", "▣", "nav_companies"], ["#/tenders", "▤", "nav_tenders"], ["#/network", "⌘", "nav_network"], ["#/bidrigging", "⚖", "nav_bidrigging"],
  ["sec_analytics"], ["#/price", "₮", "nav_price"], ["#/agencies", "⌂", "nav_agencies"], ["#/geo", "◎", "nav_geo"],
  ["sec_work"], ["#/assistant", "✦", "nav_assistant"], ["#/cases", "▦", "nav_cases"], ["#/methodology", "ⓘ", "nav_method"], ["#/learn", "?", "nav_learn"],
];
function renderShell() {
  document.documentElement.dataset.theme = S.theme;
  document.documentElement.lang = S.lang;
  document.body.dataset.aud = S.aud || "none";
  const nav = S.aud && S.aud !== "investigator" ? [["sec_" + S.aud], ...NAV_AUD[S.aud]] : S.aud ? NAV : [];
  $("#nav").innerHTML = `<a href="#/start" data-r="#/start"><span class="ico">⇄</span>${t("nav_start")}</a>` +
    (S.aud ? `<div class="aud-pill">${t("aud_" + S.aud)}</div>` : "") +
    nav.map((n) => (n.length === 1 ? `<div class="sec">${t(n[0])}</div>` : `<a href="${n[0]}" data-r="${n[0]}"><span class="ico">${n[1]}</span>${t(n[2])}</a>`)).join("");
  $$("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
  $$("[data-i18n-ph]").forEach((el) => (el.placeholder = t(el.dataset.i18nPh)));
  $("#langBtn").textContent = S.lang === "en" ? "MN" : "EN";
  if (S.user) $("#who").textContent = `${S.user.full_name} · ${S.user.role}`;
  markNav();
}
function markNav() {
  const h = location.hash || "#/";
  $$("#nav a").forEach((a) => a.classList.toggle("active", h.split("?")[0] === a.dataset.r || (h.startsWith(a.dataset.r + "/") && a.dataset.r !== "#/start")));
}
function showLogin() { $("#login").classList.remove("hidden"); }
$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const r = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.fromEntries(f)) });
  if (!r.ok) { $("#loginErr").textContent = "Invalid credentials"; return; }
  const d = await r.json();
  S.token = d.token; localStorage.mpiip_token = d.token; S.user = d;
  $("#login").classList.add("hidden"); renderShell(); route();
});
$("#logoutBtn").onclick = async () => { await post("/api/auth/logout", {}).catch(() => {}); localStorage.removeItem("mpiip_token"); S.token = null; showLogin(); };
$("#langBtn").onclick = () => { S.lang = S.lang === "en" ? "mn" : "en"; localStorage.mpiip_lang = S.lang; renderShell(); route(); };
$("#themeBtn").onclick = () => { S.theme = S.theme === "dark" ? "light" : "dark"; localStorage.mpiip_theme = S.theme; renderShell(); route(); };

// global search
let sTimer;
$("#gsearch").addEventListener("input", (e) => {
  clearTimeout(sTimer);
  const v = e.target.value.trim();
  if (v.length < 2) return $("#gresults").classList.add("hidden");
  sTimer = setTimeout(async () => {
    const r = await api("/api/search?q=" + encodeURIComponent(v));
    const g = (title, rows, fn) => (rows.length ? `<div class="grp">${title}</div>` + rows.map(fn).join("") : "");
    const html = g(t("companies"), r.companies, (c) => `<a href="#/company/${c.reg}"><span>${esc(c.name)} <span class="muted mono">${c.reg}</span></span>${badge(c.score)}</a>`) +
      g(t("tender"), r.tenders, (x) => `<a href="#/tender/${encodeURIComponent(x.tender_code)}"><span><span class="mono">${esc(x.tender_code)}</span> ${esc((x.tender_name || "").slice(0, 60))}</span>${badge(x.score)}</a>`) +
      g(t("agency"), r.agencies, (x) => `<a href="${INV() ? "#/agency/" : "#/supplier/agency/"}${x.agency_reg}"><span>${esc(x.agency)} <span class="muted">${esc(x.aimag || "")}</span></span>${badge(x.score)}</a>`) +
      (INV() ? g(S.lang === "mn" ? "Хүмүүс" : "Persons", r.persons, (x) => `<a href="#/network/${encodeURIComponent(x.person_id)}"><span>${esc(x.person_name)}</span><span class="muted small">${x.companies} co. · ${x.bidders} bidders</span></a>`) : "") +
      g(t("registry"), r.registry, (x) => `<a href="#/company/${x.reg}"><span>${esc(x.name)} <span class="muted mono">${x.reg}</span></span><span class="muted small">${esc(x.status || "")}</span></a>`);
    $("#gresults").innerHTML = html || `<div class="muted small" style="padding:8px">${t("none")}</div>`;
    $("#gresults").classList.remove("hidden");
  }, 220);
});
document.addEventListener("click", (e) => { if (!e.target.closest(".search")) $("#gresults").classList.add("hidden"); if (e.target.closest("#gresults a")) { $("#gresults").classList.add("hidden"); $("#gsearch").value = ""; } });

// ------------------------------------------------------------------ table helper
function table(rows, cols, opts = {}) {
  if (!rows || !rows.length) return `<p class="muted">${t("none")}</p>`;
  if (!INV()) cols = cols.filter((c) => c.h !== t("score") && !c.inv);
  const id = "t" + Math.random().toString(36).slice(2, 8);
  const head = cols.map((c, i) => `<th data-i="${i}" class="${c.num ? "num" : ""}">${esc(c.h)}</th>`).join("");
  const body = rows.map((r, ri) => `<tr data-ri="${ri}" class="${opts.onclick ? "click" : ""}">${cols.map((c) => `<td class="${c.num ? "num" : ""} ${c.cls || ""}">${c.f ? c.f(r) : esc(r[c.k])}</td>`).join("")}</tr>`).join("");
  setTimeout(() => {
    const el = document.getElementById(id);
    if (!el) return;
    if (opts.onclick) el.querySelectorAll("tbody tr").forEach((tr) => tr.addEventListener("click", (e) => { if (!e.target.closest("a,button")) opts.onclick(rows[tr.dataset.ri]); }));
    el.querySelectorAll("th").forEach((th) => th.addEventListener("click", () => {
      const c = cols[th.dataset.i]; if (!c.k) return;
      const dir = th.dataset.dir === "asc" ? "desc" : "asc"; th.dataset.dir = dir;
      rows.sort((a, b) => { const x = a[c.k], y = b[c.k]; if (x === y) return 0; if (x === null || x === undefined) return 1; if (y === null || y === undefined) return -1; return (x > y ? 1 : -1) * (dir === "asc" ? 1 : -1); });
      el.outerHTML = table(rows, cols, { ...opts, _id: id });
    }));
  });
  return `<div class="tw ${opts.short ? "short" : ""}" id="${opts._id || id}"><table class="t"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

// ------------------------------------------------------------------ chart helper
function chart(el, option) {
  const node = typeof el === "string" ? document.getElementById(el) : el;
  if (!node) return;
  const c = echarts.init(node, null, { renderer: "canvas" });
  const ink = css("--ink-2"), grid = css("--grid"), axis = css("--axis");
  const base = {
    textStyle: { fontFamily: "system-ui, Segoe UI, sans-serif", color: ink },
    grid: { left: 52, right: 18, top: 28, bottom: 34, containLabel: true },
    tooltip: { trigger: "axis", backgroundColor: css("--surface"), borderColor: css("--line"), textStyle: { color: css("--ink") }, confine: true },
    legend: { top: 0, right: 0, textStyle: { color: ink }, itemWidth: 10, itemHeight: 10, icon: "roundRect" },
    color: ["--s1", "--s2", "--s3", "--s4", "--s5", "--s6", "--s7", "--s8"].map(css),
  };
  const ax = (a) => a && ({ axisLine: { lineStyle: { color: axis } }, axisTick: { show: false }, splitLine: { lineStyle: { color: grid } }, axisLabel: { color: css("--muted"), hideOverlap: true }, ...a });
  if (option.xAxis) option.xAxis = Array.isArray(option.xAxis) ? option.xAxis.map(ax) : ax(option.xAxis);
  if (option.yAxis) option.yAxis = Array.isArray(option.yAxis) ? option.yAxis.map(ax) : ax(option.yAxis);
  c.setOption({ ...base, ...option, grid: { ...base.grid, ...(option.grid || {}) }, tooltip: { ...base.tooltip, ...(option.tooltip || {}) }, legend: option.legend === false ? { show: false } : { ...base.legend, ...(option.legend || {}) } });
  S.charts.push(c);
  return c;
}
window.addEventListener("resize", () => S.charts.forEach((c) => c.resize()));
const barStyle = { borderRadius: [4, 4, 0, 0] };
const STATUS = () => ({ critical: css("--critical"), high: css("--serious"), medium: css("--warning"), low: css("--muted") });

// ------------------------------------------------------------------ router
const ROUTES = [
  [/^#?\/?$/, viewHome], [/^#\/start/, viewStart], [/^#\/dashboard/, viewDashboard], [/^#\/supplier\/agency\/(.+)$/, viewSupplierAgency],
  [/^#\/supplier/, viewSupplier], [/^#\/buyer/, viewBuyer], [/^#\/citizen/, viewCitizen], [/^#\/flags/, viewFlags], [/^#\/companies/, viewCompanies], [/^#\/company\/(.+)$/, viewCompany],
  [/^#\/tenders/, viewTenders], [/^#\/tender\/(.+)$/, viewTender], [/^#\/network\/?(.*)$/, viewNetwork], [/^#\/bidrigging/, viewBidRigging],
  [/^#\/price/, viewPrice], [/^#\/agencies/, viewAgencies], [/^#\/agency\/(.+)$/, viewAgency], [/^#\/geo/, viewGeo],
  [/^#\/assistant/, viewAssistant], [/^#\/cases\/?$/, viewCases], [/^#\/case\/(\d+)/, viewCase], [/^#\/methodology/, viewMethod], [/^#\/learn/, viewLearn],
];
function qs() { const i = location.hash.indexOf("?"); return new URLSearchParams(i >= 0 ? location.hash.slice(i + 1) : ""); }
const INV_ONLY = [/^#\/dashboard/, /^#\/flags/, /^#\/tenders\/?$/, /^#\/network/, /^#\/bidrigging/, /^#\/price/, /^#\/agencies\/?$/, /^#\/agency\//, /^#\/geo/, /^#\/assistant/, /^#\/cases/, /^#\/case\//, /^#\/methodology/];
async function route() {
  if (!S.token) return showLogin();
  S.charts.forEach((c) => c.dispose()); S.charts = [];
  if (S.cy) { S.cy.destroy(); S.cy = null; }
  closeDrawer();
  markNav();
  const h = (location.hash || "#/").split("?")[0];
  if (!INV() && INV_ONLY.some((re) => re.test(h))) {
    location.replace((typeof HOME !== "undefined" && HOME[S.aud]) || "#/start");
    return;
  }
  const v = $("#view");
  v.innerHTML = `<div class="spinner">${t("loading")}</div>`;
  v.scrollTop = 0;
  for (const [re, fn] of ROUTES) {
    const m = h.match(re);
    if (m) {
      try { await fn(v, ...m.slice(1).map(decodeURIComponent)); } catch (e) { if (e.message !== "login required") v.innerHTML = `<div class="note warn">${esc(e.message)}</div>`; }
      return;
    }
  }
  v.innerHTML = "<p>Not found</p>";
}
window.addEventListener("hashchange", route);

// ------------------------------------------------------------------ dashboard
async function viewDashboard(v) {
  const d = await api("/api/overview");
  const k = d.kpi;
  $("#dataStamp").innerHTML = `${S.lang === "mn" ? "Шинжилгээ" : "Analysis run"}: ${dt(d.meta.run_ts)}<br>${S.lang === "mn" ? "Өгөгдөл" : "Data"}: ${dt(k.first_date)} → ${dt(k.last_date)}`;
  const kpi = (l, val, s = "", cls = "", href = "") => {
    const body = `<div class="l">${l}</div><div class="v">${val}</div><div class="s">${s}</div>`;
    return `<div class="kpi ${cls}">${href ? `<a href="${href}">${body}</a>` : body}</div>`;
  };
  const critRules = ["T11", "T15", "T19", "P01", "P02", "P05", "P06"];
  const ruleHit = (code) => d.rules.find((r) => r.rule === code);
  const attn = [
    ...d.top_tenders.slice(0, 3).map((r) => ({
      href: `#/tender/${encodeURIComponent(r.tender_code)}`,
      mark: badge(r.score),
      t: r.tender_name || r.tender_code,
      s: `${esc(r.agency || "")} · ${money(r.value)} · ${(r.rules || "").split(",").filter(Boolean).slice(0, 4).map((x) => `<span class="tag">${esc(x)}</span>`).join("")}`,
    })),
    ...critRules.map(ruleHit).filter(Boolean).slice(0, 3).map((r) => ({
      href: `#/flags?rule=${r.rule}`,
      mark: `<span class="tag">${esc(r.rule)}</span>`,
      t: ruleName(r),
      s: `${num(r.n)} ${S.lang === "mn" ? "тэмдэглэгээ" : "flags"} · ${money(r.value)}`,
    })),
  ];
  const pulseMain = S.lang === "mn"
    ? `${num(k.high_tenders)} өндөр эрсдэлтэй тендер · ${money(k.high_value)} эрсдэлд өртсөн дүн`
    : `${num(k.high_tenders)} high/critical tenders · ${money(k.high_value)} value at risk`;
  const pulseSub = S.lang === "mn"
    ? `${num(k.identical_bids)} ижил үнэ (T19) · ${money(k.linked_value)} холбоотой оролцогч (T11) · ${num(k.high_networks)} сүлжээ`
    : `${num(k.identical_bids)} identical-bid lots (T19) · ${money(k.linked_value)} linked bidders (T11) · ${num(k.high_networks)} high-risk networks`;
  v.innerHTML = `
  <div class="page-head"><div><h1>${t("nav_dashboard")}</h1>
    <div class="exec-pulse"><span class="pulse-main">${pulseMain}</span><span class="pulse-sub">${pulseSub}</span></div>
    <div class="muted small">${num(k.tenders)} ${S.lang === "mn" ? "тендер" : "tenders"} · ${num(k.lots)} ${S.lang === "mn" ? "багц" : "lots"} · ${dt(k.first_date)} – ${dt(k.last_date)}</div></div>
   <div class="actions"><a class="btn" href="#/flags?min_score=60">⚑ ${t("k_high_t")}</a><a class="btn" href="#/bidrigging">⚖ ${t("nav_bidrigging")}</a><a class="btn primary" href="#/assistant">✦ ${t("nav_assistant")}</a></div></div>

  <h3>${t("k_risk_pulse")}</h3>
  <div class="kpis hero">
    ${kpi(t("k_high_t"), num(k.high_tenders), `${num(k.flagged_tenders)} ${S.lang === "mn" ? "тэмдэглэгдсэн (≥35)" : "flagged (≥35)"}`, "alert", "#/flags?min_score=60")}
    ${kpi(t("k_exposure"), money(k.high_value), S.lang === "mn" ? "алдагдал биш, шалгах дүн" : "not a loss — investigation exposure", "alert", "#/flags?min_score=60")}
    ${kpi(t("k_linked"), money(k.linked_value), "T11", "alert", "#/flags?rule=T11")}
    ${kpi(t("k_identical"), num(k.identical_bids), "T19", "alert", "#/flags?rule=T19")}
    ${kpi(t("k_networks"), num(k.high_networks), `${num(k.networks)} ${S.lang === "mn" ? "нийт" : "total"}`, "alert", "#/network")}
  </div>

  <div class="grid g23 mt">
    <div class="card"><h2>${t("attn_title")}</h2><div class="muted small" style="margin:-4px 0 10px">${t("attn_hint")}</div>
      <div class="attn">${attn.map((a) => `<a href="${a.href}"><span class="attn-k">${a.mark}</span><span class="attn-t">${esc(a.t)}</span><span class="right muted">›</span><span class="attn-s">${a.s}</span></a>`).join("")}</div></div>
    <div class="card"><h2>${t("k_scale")}</h2>
      <div class="kpis scale">
        ${kpi(t("k_budget"), money(k.budget_total), `${num(k.lots)} lots`)}
        ${kpi(t("k_contract"), money(k.contract_value), `${num(k.lots_with_bidders)} ${S.lang === "mn" ? "оролцогчтой" : "with bidders"}`)}
        ${kpi(t("k_companies"), num(k.companies), `${num(k.high_companies)} ${S.lang === "mn" ? "өндөр эрсдэл" : "high-risk"}`)}
        ${kpi(t("k_agencies"), num(k.agencies), `${num(k.awards)} ${S.lang === "mn" ? "ялалт" : "awards"}`)}
      </div>
      <div class="kpis mt">
        ${kpi(t("k_rejected"), money(k.rejected_premium), "T20", "warn", "#/flags?rule=T20")}
        ${kpi(t("k_excess"), money(k.indicative_excess), S.lang === "mn" ? "өрсөлдөөнт медиан" : "vs competitive median", "", "#/flags?rule=T01")}
        ${kpi(t("k_flagged_c"), num(k.flagged_companies), `${num(k.flags)} flags`, "warn", "#/companies")}
      </div>
      <p class="muted small mt">${t("flags_not_findings")}</p>
    </div>
  </div>

  <div class="grid g2 mt">
    <div class="card"><h2>${t("risk_by_year")}</h2><div id="c1" class="chart"></div></div>
    <div class="card"><h2>${t("single_trend")}</h2><div id="c2" class="chart"></div></div>
  </div>
  <div class="grid g2 mt">
    <div class="card"><h2>${t("trend")}</h2><div id="c3" class="chart"></div></div>
    <div class="card"><h2>${t("cancel_trend")}</h2><div id="c4" class="chart"></div></div>
  </div>
  <div class="grid g2 mt">
    <div class="card"><h2>${t("top_agencies")}</h2>${table(d.top_agencies, [
      { h: t("agency"), f: (r) => agLink(r.agency_reg, r.agency) }, { h: "HHI", k: "hhi", num: 1, f: (r) => (r.hhi || 0).toFixed(2) },
      { h: S.lang === "mn" ? "Ганц %" : "Single %", k: "single_rate", num: 1, f: (r) => pct(r.single_rate, 0) }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { short: 1 })}</div>
    <div class="card"><h2>${t("top_networks")}</h2>${table(d.top_networks, [
      { h: "ID", f: (r) => `<a href="#/network/${r.top_member}">${r.network_id}</a>` }, { h: S.lang === "mn" ? "Гишүүд" : "Members", f: (r) => r.members.slice(0, 3).map((m) => coLink(m.reg, m.name)).join(", ") + (r.size > 3 ? ` +${r.size - 3}` : "") },
      { h: S.lang === "mn" ? "Хамт тендер" : "Co-bid tenders", k: "co_bid_tenders", num: 1 }, { h: t("award_value"), k: "award_value", num: 1, f: (r) => money(r.award_value) }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { short: 1 })}</div>
  </div>
  <div class="grid g32 mt">
    <div class="card"><h2>${t("top_tenders")}</h2>${table(d.top_tenders, [
      { h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("name"), cls: "ellipsis", f: (r) => esc(r.tender_name) }, { h: t("agency"), cls: "ellipsis", k: "agency" },
      { h: t("rule"), f: (r) => (r.rules || "").split(",").map((x) => `<span class="tag">${x}</span>`).join("") }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { short: 1 })}</div>
    <div class="card"><h2>${t("rules_summary")}</h2><div id="c5" class="chart tall"></div></div>
  </div>
  <div class="note mt">${t("coverage_note")}</div>`;
  const years = [...new Set(d.risk_by_year.map((r) => r.year))].sort();
  const bands = ["medium", "high", "critical"], st = STATUS();
  chart("c1", { xAxis: { type: "category", data: years }, yAxis: { type: "value" },
    series: bands.map((b) => ({ name: bandLabel(b), type: "bar", stack: "s", itemStyle: { color: st[b], borderColor: css("--surface"), borderWidth: 1 }, barMaxWidth: 34,
      data: years.map((y) => (d.risk_by_year.find((r) => r.year === y && r.band === b) || { n: 0 }).n) })) });
  chart("c2", { xAxis: { type: "category", data: d.monthly.map((r) => r.month) }, yAxis: { type: "value", axisLabel: { formatter: (x) => (x * 100).toFixed(0) + "%" } }, legend: false,
    tooltip: { valueFormatter: (x) => pct(x) }, series: [{ name: S.lang === "mn" ? "Ганц оролцогч" : "Single bidder", type: "line", data: d.monthly.map((r) => r.single_rate), lineStyle: { width: 2 }, symbolSize: 6 }] });
  chart("c3", { xAxis: { type: "category", data: d.trend.map((r) => r.year) }, yAxis: { type: "value" }, legend: false,
    series: [{ name: t("k_tenders"), type: "bar", data: d.trend.map((r) => r.tenders), itemStyle: barStyle, barMaxWidth: 34 }] });
  chart("c4", { xAxis: { type: "category", data: d.trend.map((r) => r.year) }, yAxis: { type: "value", axisLabel: { formatter: (x) => (x * 100).toFixed(1) + "%" } }, tooltip: { valueFormatter: (x) => pct(x, 2) },
    series: [{ name: S.lang === "mn" ? "Хүчингүй" : "Cancelled", type: "line", data: d.trend.map((r) => r.cancel_rate), lineStyle: { width: 2 } },
      { name: S.lang === "mn" ? "Шууд гэрээ" : "Direct award", type: "line", data: d.trend.map((r) => r.direct_rate), lineStyle: { width: 2 } }] });
  const rs = [...d.rules].reverse();
  const c5 = chart("c5", { grid: { left: 10, right: 30 }, xAxis: { type: "log", min: 1 }, yAxis: { type: "category", data: rs.map((r) => r.rule + " " + ruleName(r)), axisLabel: { width: 170, overflow: "truncate" } }, legend: false,
    tooltip: { trigger: "item" }, series: [{ type: "bar", data: rs.map((r) => r.n), itemStyle: { borderRadius: [0, 4, 4, 0] }, label: { show: true, position: "right", color: css("--ink-2"), fontSize: 11 } }] });
  c5 && c5.on("click", (p) => (location.hash = "#/flags?rule=" + rs[p.dataIndex].rule));
}

// ------------------------------------------------------------------ red flag center
async function viewFlags(v) {
  const p = qs();
  const rules = await api("/api/rules");
  const st = { rule: p.get("rule") || "", category: p.get("category") || "", severity: "", q: p.get("q") || "", year: p.get("year") || "", min_score: p.get("min_score") || "", status: "", sort: "score", offset: 0 };
  const opt = (arr, cur) => arr.map(([val, lab]) => `<option value="${esc(val)}" ${String(cur) === String(val) ? "selected" : ""}>${esc(lab)}</option>`).join("");
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_flags")}</h1><div class="muted" id="fcount"></div></div>
    <div class="actions"><a class="btn" id="xcsv">⇩ CSV</a><a class="btn" id="xxlsx">⇩ Excel</a></div></div>
    <div class="filters">
      <input id="fq" placeholder="${S.lang === "mn" ? "Хайх: тендер, захиалагч, регистр, ID" : "Search tender, agency, reg. no., flag ID"}" value="${esc(st.q)}" style="width:280px">
      <select id="frule"><option value="">${t("rule")}: ${t("all")}</option>${opt(rules.map((r) => [r.code, r.code + " " + ruleName(r)]), st.rule)}</select>
      <select id="fcat"><option value="">${t("category")}: ${t("all")}</option>${opt([...new Set(rules.map((r) => r.category))].map((c) => [c, c]), st.category)}</select>
      <select id="fsev"><option value="">${t("severity")}: ${t("all")}</option>${opt([["critical", "critical"], ["high", "high"], ["medium", "medium"], ["low", "low"]], "")}</select>
      <select id="fyear"><option value="">${t("year")}: ${t("all")}</option>${opt([2026, 2025, 2024, 2023, 2022, 2021, 2020].map((y) => [y, y]), st.year)}</select>
      <select id="fmin"><option value="">${t("min_score")}</option>${opt([[35, "≥ 35"], [60, "≥ 60"], [80, "≥ 80"]], st.min_score)}</select>
      <select id="fstat"><option value="">${t("status")}: ${t("all")}</option>${opt(["new", "reviewing", "escalated", "confirmed", "dismissed"].map((x) => [x, x]), "")}</select>
      <select id="fsort">${opt([["score", t("score")], ["value", t("value")], ["rule", t("rule")], ["tender", t("tender")]], "score")}</select>
    </div><div id="ftable"></div><div class="pager"><button class="btn sm" id="prev">‹</button><span id="pinfo" class="muted small"></span><button class="btn sm" id="next">›</button></div>`;
  const load = async () => {
    const params = new URLSearchParams(Object.entries(st).filter(([, x]) => x !== "" && x !== null));
    params.set("limit", 50);
    const d = await api("/api/flags?" + params);
    $("#fcount").textContent = `${num(d.total)} ${S.lang === "mn" ? "тэмдэглэгээ" : "flags"} · ${money(d.total_value)}`;
    $("#pinfo").textContent = `${st.offset + 1}–${Math.min(st.offset + 50, d.total)} / ${num(d.total)}`;
    const ep = new URLSearchParams(params); ep.delete("limit"); ep.delete("offset");
    $("#xcsv").href = dl("/api/export/flags.csv?" + ep); $("#xxlsx").href = dl("/api/export/flags.xlsx?" + ep);
    $("#ftable").innerHTML = table(d.rows, [
      { h: "ID", f: (r) => `<span class="mono">${r.flag_id}</span>` }, { h: t("rule"), f: (r) => `<span class="tag">${r.rule}</span> ${esc(ruleName(r))}` },
      { h: t("score"), k: "score", f: (r) => badge(r.score) }, { h: t("severity"), f: (r) => sevBadge(r.severity) },
      { h: t("tender"), f: (r) => (r.tender_code ? tLink(r.tender_code) : "—") }, { h: t("companies"), cls: "ellipsis", f: (r) => r.companies.slice(0, 3).map((c) => coLink(c.reg, c.name)).join(", ") + (r.companies.length > 3 ? ` +${r.companies.length - 3}` : "") },
      { h: t("agency"), cls: "ellipsis", f: (r) => (r.agency_reg ? agLink(r.agency_reg, r.agency) : "—") }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) },
      { h: t("evidence"), k: "evidence_count", num: 1 }, { h: t("detected"), k: "detected_at" }, { h: t("status"), f: (r) => `<span class="tag">${r.status}</span>` }], { onclick: (r) => openFlag(r.flag_id) });
  };
  const bind = (id, key) => $(id).addEventListener("change", (e) => { st[key] = e.target.value; st.offset = 0; load(); });
  [["#frule", "rule"], ["#fcat", "category"], ["#fsev", "severity"], ["#fyear", "year"], ["#fmin", "min_score"], ["#fstat", "status"], ["#fsort", "sort"]].forEach(([a, b]) => bind(a, b));
  let qt; $("#fq").addEventListener("input", (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value; st.offset = 0; load(); }, 300); });
  $("#prev").onclick = () => { st.offset = Math.max(0, st.offset - 50); load(); };
  $("#next").onclick = () => { st.offset += 50; load(); };
  await load();
}

function renderEvidence(f) {
  const e = f.evidence || {};
  let html = "";
  if (e.pairs) html += table(e.pairs, [{ h: "A", f: (p) => coLink(p.a, p.a_name) }, { h: "B", f: (p) => coLink(p.b, p.b_name) },
    { h: S.lang === "mn" ? "Холбоос" : "Connection", f: (p) => p.links.map((l) => `<span class="tag ${l.strength === "verified" ? "v" : "i"}">${esc(l.link_type)}</span> ${esc(l.detail)}`).join("<br>") },
    { h: S.lang === "mn" ? "Ялагч оролцсон" : "Winner involved", f: (p) => (p.winner_involved ? "✔" : "") }]);
  if (e.members) html += table(e.members, [{ h: t("name"), f: (m) => coLink(m.reg, m.name) }, { h: t("wins"), k: "wins", num: 1 }]);
  if (e.sequence) html += `<p class="small muted">${S.lang === "mn" ? "Ялалтын дараалал" : "Winner sequence"}: ${e.sequence.map((s) => `<a href="#/tender/${encodeURIComponent(s.tender)}">${esc(s.winner || "–")}</a>`).join(" → ")}</p>`;
  if (e.identical) html += e.identical.map((x) => `<p class="small"><b>${money(x.amount, false)}</b> — ${x.companies.map((c) => coLink(c.reg, c.name)).join(", ")}</p>`).join("");
  if (e.bids) html += table([...e.bids].sort((a, b) => a.bid_amount - b.bid_amount), [{ h: t("name"), f: (b) => coLink(b.reg) }, { h: S.lang === "mn" ? "Үнийн санал" : "Bid", num: 1, f: (b) => money(b.bid_amount, false) },
    { h: t("status"), f: (b) => esc(b.bid_status || (b.is_winner ? "Шалгарсан" : "")) }, { h: S.lang === "mn" ? "Тайлбар" : "Comment", cls: "ellipsis", f: (b) => esc(b.bid_comment || "") }], { short: 1 });
  if (e.ratios) html += `<p class="small">${S.lang === "mn" ? "Ялагдагч / ялагч үнийн харьцаа" : "Loser ÷ winner bid ratios"}: ${e.ratios.map((x) => x.toFixed(4)).join(", ")}</p>`;
  if (e.cluster_tenders) html += `<p class="small">${S.lang === "mn" ? "Бөөгнөрөл" : "Cluster"}: ${e.cluster_tenders.map((x) => tLink(x)).join(", ")}</p>`;
  if (e.tenders && Array.isArray(e.tenders)) html += `<p class="small">${t("tender")}: ${e.tenders.map((x) => tLink(x)).join(", ")}</p>`;
  const flat = Object.fromEntries(Object.entries(e).filter(([k]) => !["pairs", "members", "sequence", "tenders", "cluster_tenders", "bids", "identical", "ratios"].includes(k)));
  if (Object.keys(flat).length) html += `<div class="evidence"><pre>${esc(JSON.stringify(flat, null, 2))}</pre></div>`;
  return html;
}

async function openFlag(id) {
  const f = await api("/api/flags/" + encodeURIComponent(id));
  openDrawer(`<div class="row"><h1>${f.flag_id}</h1>${badge(f.score)} ${sevBadge(f.severity)}<button class="btn sm right" onclick="closeDrawer()">✕</button></div>
    <h2><span class="tag">${f.rule}</span> ${esc(ruleName(f))}</h2>
    <dl class="kv"><dt>${t("tender")}</dt><dd>${f.tender_code ? tLink(f.tender_code, f.tender_code + " — " + (f.tender_name || "")) : "—"}</dd>
    <dt>${t("agency")}</dt><dd>${f.agency_reg ? agLink(f.agency_reg, f.agency) : "—"}</dd><dt>${t("companies")}</dt><dd>${f.companies.map((c) => coLink(c.reg, `${c.name || ""} (${c.reg})`)).join("<br>") || "—"}</dd>
    <dt>${t("value")}</dt><dd>${money(f.value, false)}</dd><dt>${t("detected")}</dt><dd>${f.detected_at}</dd><dt>${t("status")}</dt><dd>${esc(f.status.status)} ${f.status.updated_by ? `(${esc(f.status.updated_by)}, ${esc(f.status.updated_at)})` : ""}</dd></dl>
    <h3 class="mt">${t("evidence")}</h3>${renderEvidence(f)}
    <h3 class="mt">${t("logic")}</h3><p class="small">${esc(f.rule_info.logic)}</p>
    <h3>${t("alternative")}</h3><p class="small">${esc(f.rule_info.alternative)}</p>
    <h3>${t("lineage")}</h3>${table(f.source, [{ h: "Lot", k: "lot_no" }, { h: "File", k: "source_file" }, { h: "Row", k: "source_row", num: 1 }], { short: 1 })}
    <div class="row mt">${["reviewing", "escalated", "confirmed", "dismissed"].map((s) => `<button class="btn sm" data-st="${s}">${s}</button>`).join("")}
      <button class="btn sm primary right" id="fadd">＋ ${t("add_case")}</button></div>`);
  $$("[data-st]").forEach((b) => (b.onclick = async () => { await post(`/api/flags/${f.flag_id}/status`, { status: b.dataset.st }); toast("✔ " + b.dataset.st); openFlag(id); }));
  $("#fadd").onclick = () => addToCase("flag", f.flag_id, `${f.rule} ${f.tender_code || ""}`);
}
function openDrawer(html) { $("#drawerBody").innerHTML = html; $("#drawer").classList.remove("hidden"); }
function closeDrawer() { $("#drawer").classList.add("hidden"); }
window.closeDrawer = closeDrawer;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeDrawer(); $("#modal").classList.add("hidden"); } });

// ------------------------------------------------------------------ add to case modal
async function addToCase(kind, ref, label) {
  const cases = await api("/api/cases");
  $("#modalBody").innerHTML = `<h2>${t("add_case")}</h2><p class="small muted">${esc(kind)}: ${esc(ref)} ${esc(label || "")}</p>
    <label><span>${S.lang === "mn" ? "Хэрэг" : "Case"}</span><select id="mcase"><option value="new">＋ ${t("new_case")}</option>${cases.map((c) => `<option value="${c.id}">#${c.id} ${esc(c.title)}</option>`).join("")}</select></label>
    <label id="mtitleL"><span>${t("title")}</span><input id="mtitle" value="${esc(label || ref)}"></label>
    <label><span>${t("notes")}</span><textarea id="mnote" rows="3"></textarea></label>
    <div class="row"><button class="btn primary" id="mok">${t("save")}</button><button class="btn" id="mcancel">${t("cancel")}</button></div>`;
  $("#modal").classList.remove("hidden");
  $("#mcase").onchange = (e) => $("#mtitleL").classList.toggle("hidden", e.target.value !== "new");
  $("#mcancel").onclick = () => $("#modal").classList.add("hidden");
  $("#mok").onclick = async () => {
    let cid = $("#mcase").value;
    if (cid === "new") cid = (await post("/api/cases", { title: $("#mtitle").value })).id;
    await post(`/api/cases/${cid}/items`, { kind, ref, label, note: $("#mnote").value });
    $("#modal").classList.add("hidden");
    toast(`✔ #${cid}`);
  };
}

// ------------------------------------------------------------------ companies
async function viewCompanies(v) {
  const st = { sort: qs().get("sort") || (INV() ? "score" : "value"), q: "", offset: 0 };
  if (!INV() && st.sort === "score") st.sort = "value";
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_companies")}</h1><div class="muted" id="ccount"></div></div>
    <div class="actions"><a class="btn" href="${dl("/api/export/companies.csv")}">⇩ CSV</a><a class="btn" href="${dl("/api/export/companies.xlsx")}">⇩ Excel</a></div></div>
    <div class="filters"><input id="cq" placeholder="${t("search_ph")}" style="width:320px">
    <select id="csort">${INV() ? `<option value="score">${t("score")}</option>` : ""}<option value="value">${t("award_value")}</option><option value="bids">${t("bids")}</option><option value="wins">${t("wins")}</option><option value="winrate">${t("win_rate")}</option></select></div>
    <div id="ctable"></div><div class="pager"><button class="btn sm" id="prev">‹</button><span id="pinfo" class="muted small"></span><button class="btn sm" id="next">›</button></div>`;
  const load = async () => {
    const d = await api(`/api/companies?sort=${st.sort}&q=${encodeURIComponent(st.q)}&limit=50&offset=${st.offset}`);
    $("#ccount").textContent = `${num(d.total)} ${S.lang === "mn" ? "оролцогч компани" : "bidding companies"}`;
    $("#pinfo").textContent = `${st.offset + 1}–${Math.min(st.offset + 50, d.total)} / ${num(d.total)}`;
    $("#ctable").innerHTML = table(d.rows, [{ h: t("reg"), f: (r) => `<span class="mono">${r.reg}</span>` }, { h: t("name"), f: (r) => coLink(r.reg, r.name) },
      { h: t("founded"), f: (r) => dt(r.founding_date) }, { h: t("status"), k: "reg_status" }, { h: t("bids"), k: "tenders_bid", num: 1 }, { h: t("wins"), k: "tenders_won", num: 1 },
      { h: t("win_rate"), k: "win_rate", num: 1, f: (r) => pct(r.win_rate, 0) }, { h: t("award_value"), k: "award_value", num: 1, f: (r) => money(r.award_value) },
      { h: S.lang === "mn" ? "Захиалагч" : "Agencies", k: "agencies_won", num: 1 }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { onclick: (r) => (location.hash = "#/company/" + r.reg) });
  };
  $("#csort").value = st.sort;
  $("#csort").onchange = (e) => { st.sort = e.target.value; st.offset = 0; load(); };
  let qt; $("#cq").oninput = (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value; st.offset = 0; load(); }, 300); };
  $("#prev").onclick = () => { st.offset = Math.max(0, st.offset - 50); load(); };
  $("#next").onclick = () => { st.offset += 50; load(); };
  await load();
}

async function viewCompany(v, reg) {
  const c = await api("/api/company/" + encodeURIComponent(reg));
  const p = c.profile || {}, r = c.registry || {};
  const name = p.name || r.name || reg;
  const rep = (fmt, lang) => dl(`/api/report/company/${reg}?fmt=${fmt}&lang=${lang}`);
  v.innerHTML = `<div class="page-head"><div><div class="muted small">${t("nav_companies")} › <span class="mono">${reg}</span></div><h1>${esc(name)}</h1>
     <div class="row small muted">${esc(r.companyTypeFullName || "")} · ${esc(r.status || "")} · ${t("founded")} ${dt(r.foundingDate)} · ${esc(r.registeredAddress || "")}</div></div>
    <div class="actions"><a class="btn inv-only" href="#/network/${reg}">⌘ ${t("nav_network")}</a><button class="btn inv-only" id="cadd">＋ ${t("add_case")}</button>
     <a class="btn" href="${rep("pdf", S.lang)}">⇩ PDF</a><a class="btn" href="${rep("xlsx", S.lang)}">⇩ Excel</a></div></div>
  ${p.reg ? "" : `<div class="note warn">${S.lang === "mn" ? "Энэ байгууллага оролцогчийн өгөгдөлтэй тендерт оролцоогүй тул зөвхөн бүртгэлийн мэдээлэл харагдана." : "This entity did not bid in tenders with bidder data; only registry information is shown."}</div>`}
  <div class="grid g4 mt">
    <div class="card inv-only"><h3>${t("score")}</h3><div class="score-big">${p.score ?? "—"}</div><div class="mt">${badge(p.score)}</div></div>
    <div class="card"><h3>${t("bids")} / ${t("wins")}</h3><div class="score-big">${p.tenders_bid ?? 0} / ${p.tenders_won ?? 0}</div><div class="muted small mt">${t("win_rate")} ${pct(p.win_rate, 0)} (lots)</div></div>
    <div class="card"><h3>${t("award_value")}</h3><div class="score-big" style="font-size:28px">${money(p.award_value)}</div><div class="muted small mt inv-only">${S.lang === "mn" ? "Тэмдэглэгдсэн" : "Under flags"}: ${money(p.flagged_value)}</div></div>
    <div class="card inv-only"><h3>${S.lang === "mn" ? "Сүлжээ" : "Network"}</h3>${c.network ? `<div class="score-big" style="font-size:28px"><a href="#/network/${reg}">${c.network.network_id}</a></div><div class="small mt">${c.network.size} ${S.lang === "mn" ? "компани" : "companies"} · ${badge(c.network.score)}</div>` : `<p class="muted">${t("none")}</p>`}</div>
  </div>
  <div class="grid g2 mt">
    <div class="card inv-only"><h2>${t("risk_contrib")}</h2>${(p.contributions || []).length ? `<div id="cc" class="chart" style="height:${60 + 28 * p.contributions.length}px"></div>
      <p class="small muted">${S.lang === "mn" ? "Нэг нотлох бүлэгт хамгийн хүчтэй дүрэм л тооцогдоно; бүлгүүд 1 − Π(1 − оноо) томъёогоор нийлнэ." : "Only the strongest rule per evidence group counts; groups combine as 1 − Π(1 − points)."}</p>` : `<p class="muted">${t("none")}</p>`}</div>
    <div class="card"><h2>${t("registry")}</h2><dl class="kv">
      <dt>${t("reg")}</dt><dd class="mono">${reg} / ${esc(r.stateRegNumber || "")}</dd><dt>${S.lang === "mn" ? "Төрөл" : "Type"}</dt><dd>${esc(r.companyTypeFullName || "")} · ${esc(r.ownershipType || "")}</dd>
      <dt>${t("status")}</dt><dd>${esc(r.status || "")} ${r.dissolutionDate ? "· " + dt(r.dissolutionDate) : ""}</dd><dt>${S.lang === "mn" ? "Хаяг" : "Address"}</dt><dd>${esc(r.registeredAddress || "")}</dd>
      <dt>${S.lang === "mn" ? "Үүсгэн байгуулагч" : "Founders"}</dt><dd>${esc(r.founderCount || "")}</dd><dt>${S.lang === "mn" ? "Хөрөнгө" : "Capital"}</dt><dd>${c.capital.map((x) => money(x.amount, false) + " " + esc(x.currency || "")).slice(0, 1).join("") || "—"}</dd>
      <dt>${S.lang === "mn" ? "Хориг" : "Bans"}</dt><dd>${c.bans.map((b) => `${dt(b.banDate)} ${esc(b.status)} — ${esc(b.banOrg)}`).join("<br>") || "—"}</dd>
      <dt>${S.lang === "mn" ? "Салбар" : "Branches"}</dt><dd>${c.branches.map((b) => esc(`${b.branchName} · ${b.address || ""} · ${b.phone || ""}`)).join("<br>") || "—"}</dd>
      <dt>${S.lang === "mn" ? "Үйл ажиллагаа" : "Activities"}</dt><dd class="small">${c.activities.slice(0, 6).map((a) => esc(a.name)).join("; ") || "—"}</dd>
      <dt>${S.lang === "mn" ? "Бүртгэлийн огноо" : "Statement date"}</dt><dd>${dt(r.statementDate)}</dd></dl></div>
  </div>
  <div class="grid g2 mt">
    <div class="card"><h2>${t("persons")}</h2>${table(c.persons, [{ h: t("name"), f: (x) => `<a href="#/network/${encodeURIComponent(x.person_id)}">${esc(x.person_name)}</a>` }, { h: S.lang === "mn" ? "Үүрэг" : "Roles", k: "roles" },
      { h: S.lang === "mn" ? "Бусад компани" : "Other companies", k: "other_companies", num: 1 }], { short: 1 })}
      <p class="small muted">${S.lang === "mn" ? "Хүмүүсийг бүртгэлийн нууцлагдсан ID-аар тулгав; ижил нэртэй өөр хүмүүсийг нэгтгээгүй." : "Persons are matched by pseudonymous registry ID; namesakes are never merged."}</p></div>
    <div class="card"><h2>${t("links")}</h2>${table(c.links.concat(c.corporate.map((x) => ({ other: (x.party || "").replace("mn-le-", ""), other_name: x.name, link_type: "corporate", strength: "verified", detail: x.role })) ), [
      { h: t("name"), f: (x) => coLink(x.other, x.other_name) }, { h: S.lang === "mn" ? "Төрөл" : "Type", f: (x) => `<span class="tag ${x.strength === "verified" ? "v" : "i"}">${esc(x.link_type)}</span> <span class="small muted">${esc(x.strength)}</span>` },
      { h: t("evidence"), cls: "ellipsis", k: "detail" }], { short: 1 })}</div>
  </div>
  ${INV() ? "" : simpleSigns(c.flags, { links: 1, title: S.lang === "mn" ? "Энэ компанийн тендерээс анзаарсан зүйлс" : "What we noticed in this company's tenders" })}
  <div class="card mt inv-only"><h2>${t("flags")} (${c.flags.length})</h2>${table(c.flags, [{ h: "ID", f: (r) => `<span class="mono">${r.flag_id}</span>` },
    { h: t("rule"), f: (r) => `<span class="tag">${r.rule}</span> ${esc(ruleName(r))}` }, { h: t("tender"), f: (r) => (r.tender_code ? tLink(r.tender_code) : "—") },
    { h: t("agency"), cls: "ellipsis", k: "agency" }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { onclick: (r) => openFlag(r.flag_id), short: 1 })}</div>
  <div class="grid g2 mt">
    <div class="card"><h2>${t("competitors")}</h2>${table(c.pairs, [{ h: t("name"), f: (x) => coLink(x.other, x.other_name) }, { h: S.lang === "mn" ? "Хамт" : "Together", k: "co_bids", num: 1 },
      { h: S.lang === "mn" ? "Би ялсан" : "Won by this co.", k: "my_wins", num: 1 }, { h: S.lang === "mn" ? "Тэр ялсан" : "Won by other", k: "their_wins", num: 1 },
      { h: "p", k: "p_value", num: 1, inv: 1, f: (x) => (x.p_value < 1 ? x.p_value.toExponential(1) : "—") }, { h: S.lang === "mn" ? "Холбоос" : "Link", f: (x) => (x.link_types ? `<span class="tag v">${esc(x.link_types)}</span>` : "") }], { short: 1 })}</div>
    <div class="card"><h2>${t("agencies_rel")}</h2>${table(c.agencies, [{ h: t("agency"), f: (x) => agLink(x.agency_reg, x.agency) }, { h: t("bids"), k: "bids", num: 1 }, { h: t("wins"), k: "wins", num: 1 },
      { h: t("value"), k: "value", num: 1, f: (x) => money(x.value) }], { short: 1 })}</div>
  </div>
  <div class="card mt"><h2>${t("bid_history")} (${c.bids.length})</h2>${table(c.bids, [{ h: t("tender"), f: (b) => tLink(b.tender_code) }, { h: t("name"), cls: "ellipsis", k: "tender_name" },
    { h: t("agency"), cls: "ellipsis", k: "agency" }, { h: "Date", f: (b) => dt(b.publish_date) }, { h: S.lang === "mn" ? "Үр дүн" : "Result", f: (b) => (b.is_winner ? `<b>${S.lang === "mn" ? "Ялсан" : "Won"}</b>` : `<span class="muted">${S.lang === "mn" ? "Ялагдсан" : "Lost"}</span>`) },
    { h: t("bidders"), k: "bidder_count", num: 1 }, { h: t("budget"), k: "budget", num: 1, f: (b) => money(b.budget) }, { h: t("score"), k: "score", f: (b) => badge(b.score) }])}</div>`;
  if ($("#cadd")) $("#cadd").onclick = () => addToCase("company", reg, name);
  if ((p.contributions || []).length) {
    const cs = [...p.contributions].sort((a, b) => a.points - b.points);
    chart("cc", { grid: { left: 10, right: 40, top: 6, bottom: 20 }, legend: false, xAxis: { type: "value", max: 100 }, tooltip: { trigger: "item" },
      yAxis: { type: "category", data: cs.map((x) => `${x.rule} ${S.lang === "mn" ? x.name_mn : x.name_en} ×${x.hits}`), axisLabel: { width: 220, overflow: "truncate" } },
      series: [{ type: "bar", data: cs.map((x) => +(100 * x.points).toFixed(1)), itemStyle: { borderRadius: [0, 4, 4, 0] }, label: { show: true, position: "right", color: css("--ink-2") } }] });
  }
}

// ------------------------------------------------------------------ tenders
async function viewTenders(v) {
  const st = { min_score: qs().get("min_score") || "35", offset: 0, q: "" };
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_tenders")}</h1><div class="muted">${S.lang === "mn" ? "Тендерийн кодыг дээрх хайлтаар эсвэл доорх эрсдэлтэй тендерээс нээнэ үү." : "Open any tender from global search, or start from the risk-ranked list below."}</div></div></div>
    <div class="filters"><input id="tq" placeholder="${S.lang === "mn" ? "Тендерийн код эсвэл нэр" : "Tender code or name"}" style="width:320px">
     <select id="tmin"><option value="35">≥ 35</option><option value="60">≥ 60</option><option value="0">${t("all")}</option></select></div><div id="ttable"></div>`;
  const load = async () => {
    const d = await api(`/api/flags?min_score=${st.min_score}&q=${encodeURIComponent(st.q)}&sort=score&limit=300`);
    const seen = new Set(); const rows = d.rows.filter((r) => r.tender_code && !seen.has(r.tender_code) && seen.add(r.tender_code));
    $("#ttable").innerHTML = table(rows, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("name"), cls: "ellipsis", k: "tender_name" }, { h: t("agency"), cls: "ellipsis", k: "agency" },
      { h: t("year"), k: "year" }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { onclick: (r) => (location.hash = "#/tender/" + encodeURIComponent(r.tender_code)) });
  };
  $("#tmin").onchange = (e) => { st.min_score = e.target.value; load(); };
  let qt; $("#tq").oninput = (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value; load(); }, 300); };
  await load();
}

async function viewTender(v, code) {
  const d = await api("/api/tender/" + encodeURIComponent(code));
  const l0 = d.lots[0], sc = d.score || {};
  const tot = d.lots.filter((x) => x.in_totals);
  const sum = (k) => (k === "budget" && tot.length ? tot : d.lots).reduce((a, x) => a + (x[k] || 0), 0);
  const rep = (fmt) => dl(`/api/report/tender/${encodeURIComponent(code)}?fmt=${fmt}&lang=${S.lang}`);
  v.innerHTML = `<div class="page-head"><div><div class="muted small">${t("nav_tenders")} › <span class="mono">${esc(code)}</span></div><h1>${esc(l0.tender_name)}</h1>
    <div class="row small muted">${agLink(l0.agency_reg, l0.agency)} · ${esc(l0.aimag || "")} ${esc(l0.soum || "")} · ${esc(l0.method)} · ${esc(l0.category)} · ${esc(l0.funding)}</div></div>
    <div class="actions"><button class="btn inv-only" id="tadd">＋ ${t("add_case")}</button><a class="btn" href="${rep("pdf")}">⇩ PDF</a><a class="btn" href="${rep("xlsx")}">⇩ Excel</a>
    ${d.portal[0] && d.portal[0].detail_url ? `<a class="btn" target="_blank" rel="noopener" href="${esc(d.portal[0].detail_url)}">tender.gov.mn ↗</a>` : ""}</div></div>
  <div class="grid g4">
    <div class="card inv-only"><h3>${t("score")}</h3><div class="score-big">${sc.score ?? 0}</div><div class="mt">${badge(sc.score || 0)}</div></div>
    <div class="card"><h3>${t("budget")}</h3><div class="score-big" style="font-size:26px">${money(sum("budget"))}</div><div class="small muted mt">${d.lots.length} ${t("lots")}</div></div>
    <div class="card"><h3>${t("contract")}</h3><div class="score-big" style="font-size:26px">${money(sum("lot_value") || null)}</div><div class="small muted mt">${t("ratio")}: ${l0.price_ratio ? l0.price_ratio.toFixed(3) : "—"}</div></div>
    <div class="card"><h3>${t("bidders")}</h3><div class="score-big">${d.bidders.length || (l0.bidder_count ?? "—")}</div><div class="small muted mt">${S.lang === "mn" ? "Хугацаа" : "Bid window"}: ${l0.window_days ?? "—"} ${S.lang === "mn" ? "хоног" : "days"}</div></div>
  </div>
  ${d.lots.some((x) => x.has_bidder_data) ? "" : `<div class="note warn mt">${S.lang === "mn" ? "Энэ тендерт оролцогч/ялагчийн өгөгдөл байхгүй. Зөвхөн журам, хугацаа, төсвийн шинжилгээ хийгдэнэ." : "No bidder/winner data for this tender (e.g. 2025, cancelled or not yet awarded); only procedure, timing and budget checks apply."}</div>`}
  ${INV() ? "" : simpleSigns(d.flags)}
  <div class="card mt inv-only"><h2>${t("flags")} (${d.flags.length})</h2>${d.flags.map((f) => `<div class="evidence" style="margin-bottom:8px"><div class="row"><span class="tag">${f.rule}</span><b>${esc(ruleName(f))}</b>${sevBadge(f.severity)}<a class="right small" href="javascript:void(0)" data-f="${f.flag_id}">${f.flag_id} ›</a></div>${renderEvidence(f)}</div>`).join("") || `<p class="muted">${t("none")}</p>`}</div>
  <div class="grid g2 mt">
    <div class="card"><h2>${t("bidders")}</h2>${table(d.bidders, [{ h: t("name"), f: (b) => coLink(b.reg, b.name || b.reg) + (b.in_registry ? "" : ' <span class="tag i">not in registry</span>') },
      { h: S.lang === "mn" ? "Үр дүн" : "Result", f: (b) => (b.won ? `<b>${S.lang === "mn" ? "Ялагч" : "Winner"}</b>` : `<span class="muted">${S.lang === "mn" ? "Ялагдсан" : "Lost"}</span>`) },
      { h: t("founded"), f: (b) => dt(b.founding_date) }, { h: S.lang === "mn" ? "Нийт оролцоо/ялалт" : "All bids/wins", f: (b) => `${b.total_bids ?? "—"} / ${b.total_wins ?? "—"}` }, { h: t("score"), k: "score", f: (b) => badge(b.score) }])}
      ${d.links.length ? `<h3 class="mt">${S.lang === "mn" ? "Оролцогчдын хоорондын холбоос" : "Links between bidders"}</h3>${table(d.links, [{ h: "A", f: (x) => coLink(x.reg_a) }, { h: "B", f: (x) => coLink(x.reg_b) },
        { h: S.lang === "mn" ? "Төрөл" : "Type", f: (x) => `<span class="tag ${x.strength === "verified" ? "v" : "i"}">${esc(x.link_type)}</span>` }, { h: t("evidence"), k: "detail" }])}` : ""}</div>
    <div class="card"><h2>${t("timeline")}</h2>${d.timeline.map((e) => `<div class="row small"><span class="mono">${esc(e.date.slice(0, 16))}</span><span>${esc(e.event)}</span></div>`).join("")}
      <h3 class="mt">${t("similar")}</h3>${table(d.similar, [{ h: t("tender"), f: (x) => tLink(x.tender_code) }, { h: t("year"), k: "year" }, { h: t("budget"), k: "budget", num: 1, f: (x) => money(x.budget) }, { h: t("score"), k: "score", f: (x) => badge(x.score) }], { short: 1 })}</div>
  </div>
  ${d.bids.some((b) => b.bid_amount) ? `<div class="card mt"><h2>${S.lang === "mn" ? "Үнийн саналууд" : "Bids"} (${d.bids.length})</h2>${table(d.bids, [{ h: "Lot", f: (b) => `<span class="mono small">${esc(b.lot_no.split("/").pop())}</span>` },
    { h: t("name"), f: (b) => coLink(b.reg, b.name || b.reg) + (b.match && b.match !== "register_number" ? ` <span class="tag i" title="${esc(b.match)}">${b.match === "name_unique" ? "name→reg" : "no reg"}</span>` : "") },
    { h: S.lang === "mn" ? "Үнийн санал" : "Bid", k: "bid_amount", num: 1, f: (b) => money(b.bid_amount, false) }, { h: "÷ " + t("budget"), k: "bid_ratio", num: 1, f: (b) => (b.bid_ratio ? pct(b.bid_ratio) : "—") },
    { h: t("status"), f: (b) => (b.is_winner ? `<b>${esc(b.bid_status || "Шалгарсан")}</b>` : esc(b.bid_status || "")) }, { h: S.lang === "mn" ? "Тайлбар" : "Reason / comment", cls: "ellipsis", f: (b) => `<span title="${esc(b.bid_comment || "")}">${esc(b.bid_comment || "")}</span>` }])}</div>` : ""}
  <div class="card mt"><h2>${t("lots")}</h2>${table(d.lots, [{ h: "Lot", f: (x) => `<span class="mono">${esc(x.lot_no)}</span>` }, { h: t("name"), cls: "ellipsis", k: "lot_name" }, { h: t("status"), k: "status" },
    { h: t("budget"), k: "budget", num: 1, f: (x) => money(x.budget) }, { h: t("contract"), k: "contract_amount", num: 1, f: (x) => money(x.contract_amount) }, { h: t("ratio"), k: "price_ratio", num: 1, f: (x) => (x.price_ratio ? x.price_ratio.toFixed(3) : "—") },
    { h: t("bidders"), k: "bidder_count", num: 1 }, { h: S.lang === "mn" ? "Ялагч" : "Winner(s)", f: (x) => (x.winner_regs || "").split(/[;,]\s*/).filter(Boolean).map((w) => coLink(w)).join(", ") }, { h: S.lang === "mn" ? "Гэрээ" : "Contract date", f: (x) => esc(x.contract_dates || "") }])}</div>
  <div class="card mt"><h2>${t("lineage")}</h2>${table(d.source, [{ h: "Lot", k: "lot_no" }, { h: "File", k: "source_file" }, { h: "Row", k: "source_row", num: 1 }], { short: 1 })}
   ${table(d.portal, [{ h: "Invitation", k: "invitationNumber" }, { h: "Status", k: "docStatusName" }, { h: "Last action", f: (x) => esc(x.actionDate || "") }, { h: "Fetched", f: (x) => esc((x.fetched_at || "").slice(0, 10)) }], { short: 1 })}</div>`;
  $$("[data-f]").forEach((a) => (a.onclick = () => openFlag(a.dataset.f)));
  if ($("#tadd")) $("#tadd").onclick = () => addToCase("tender", code, l0.tender_name);
}

// ------------------------------------------------------------------ network graph
async function viewNetwork(v, center) {
  center = center || "";
  const nets = await api("/api/networks?limit=40");
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_network")}</h1><div class="muted small">${t("expand_hint")}</div></div></div>
  <div class="grid g32"><div>
    <div class="filters"><input id="gc" placeholder="${t("center")}" value="${esc(center)}" style="width:300px"><select id="gd"><option value="1">${t("depth")} 1</option><option value="2">${t("depth")} 2</option></select>
     <label class="small row"><input type="checkbox" id="gcob" checked> ${t("show_cobid")}</label><button class="btn primary" id="gl">${t("open")}</button></div>
    <div class="legend" style="margin-bottom:8px"><span><i style="background:var(--s1)"></i>${S.lang === "mn" ? "Оролцогч компани" : "Bidding company"}</span><span><i style="background:var(--muted)"></i>${S.lang === "mn" ? "Бусад компани" : "Other company"}</span>
     <span><i style="background:var(--s4);border-radius:50%"></i>${S.lang === "mn" ? "Хүн" : "Person"}</span><span>— ${S.lang === "mn" ? "Өмчлөл/удирдлага (батлагдсан)" : "Ownership/management (verified)"}</span>
     <span style="color:var(--s2)">- - ${S.lang === "mn" ? "Хамт оролцсон" : "Co-bidding (observed)"}</span><span style="color:var(--serious)">··· ${S.lang === "mn" ? "Хаяг/утас (таамаг)" : "Address/phone (inferred)"}</span>
     <span>${S.lang === "mn" ? "Хүрээний өнгө = эрсдэл" : "Ring colour = risk band"}</span></div>
    <div id="cy"></div></div>
    <div><div class="card" id="ginfo"><p class="muted">${t("expand_hint")}</p></div>
    <div class="card mt"><h2>${t("top_networks")}</h2>${table(nets, [{ h: "ID", f: (r) => `<a href="#/network/${r.top_member}">${r.network_id}</a>` }, { h: S.lang === "mn" ? "Гишүүд" : "Members", cls: "ellipsis", f: (r) => esc(r.members.map((m) => m.name).slice(0, 3).join(", ")) },
      { h: "#", k: "size", num: 1 }, { h: S.lang === "mn" ? "Хамт" : "Co-bid", k: "co_bid_tenders", num: 1 }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { short: 1 })}
      <div class="row mt"><a class="btn sm" href="${dl("/api/export/networks.csv")}">⇩ CSV</a><a class="btn sm" href="${dl("/api/export/networks.xlsx")}">⇩ Excel</a></div></div></div></div>`;
  const go = () => { const c = $("#gc").value.trim(); if (c) location.hash = "#/network/" + encodeURIComponent(c); };
  $("#gl").onclick = go; $("#gc").onkeydown = (e) => e.key === "Enter" && go();
  if (!center) { if (nets[0]) location.hash = "#/network/" + nets[0].top_member; return; }
  let ctr = center;
  if (!/^\d+$|^mn-person-|^[A-ZА-ЯӨҮ]{1,3}\d+/.test(ctr)) { const s = await api("/api/search?q=" + encodeURIComponent(ctr)); if (s.companies[0]) ctr = s.companies[0].reg; }
  const g = await api(`/api/graph?center=${encodeURIComponent(ctr)}&depth=1&cobid=true`);
  drawGraph(g, ctr);
  $("#gd").onchange = async (e) => drawGraph(await api(`/api/graph?center=${encodeURIComponent(ctr)}&depth=${e.target.value}&cobid=${$("#gcob").checked}`), ctr);
  $("#gcob").onchange = () => S.cy && S.cy.edges('[type="cobid"]').style("display", $("#gcob").checked ? "element" : "none");
}

function drawGraph(g, center) {
  if (S.cy) S.cy.destroy();
  const st = STATUS();
  const els = g.nodes.map((n) => ({ data: { ...n, label: (n.label || n.id).slice(0, 34), ring: n.score >= 35 ? st[band(n.score)] : css("--line-2"), size: n.type === "person" ? 16 : 18 + Math.min(30, Math.sqrt((n.value || 0) / 1e8)) } }))
    .concat(g.edges.map((e, i) => ({ data: { id: "e" + i, ...e } })));
  S.cy = cytoscape({ container: document.getElementById("cy"), elements: els, wheelSensitivity: 0.25,
    style: [
      { selector: "node", style: { label: "data(label)", "font-size": 9, color: css("--ink-2"), "text-valign": "bottom", "text-margin-y": 3, width: "data(size)", height: "data(size)",
        "background-color": (n) => (n.data("type") === "person" ? css("--s4") : n.data("bidder") ? css("--s1") : css("--muted")), "border-width": 3, "border-color": "data(ring)", "text-wrap": "ellipsis", "text-max-width": 110 } },
      { selector: 'node[type="person"]', style: { shape: "ellipse", "border-width": 0 } },
      { selector: 'node[type="company"]', style: { shape: "round-rectangle" } },
      { selector: `node[id="${center}"]`, style: { "border-width": 5, "font-weight": "bold", "font-size": 11, color: css("--ink") } },
      { selector: "edge", style: { width: 1.4, "line-color": css("--line-2"), "curve-style": "bezier", "target-arrow-shape": "none", opacity: 0.85 } },
      { selector: 'edge[type="owns"]', style: { "target-arrow-shape": "triangle", "target-arrow-color": css("--line-2"), "line-color": css("--s7"), width: 2 } },
      { selector: 'edge[type="cobid"]', style: { "line-style": "dashed", "line-color": css("--s2"), width: (e) => Math.min(6, 1 + Math.log2(1 + (e.data("weight") || 1))) } },
      { selector: 'edge[strength="inferred"], edge[strength="unverified"]', style: { "line-style": "dotted", "line-color": css("--serious"), width: 2 } },
      { selector: ":selected", style: { "overlay-opacity": 0.15, "overlay-color": css("--accent") } },
    ],
    layout: { name: "cose", animate: false, nodeRepulsion: 9000, idealEdgeLength: 80, padding: 20 } });
  S.cy.on("tap", "node", (e) => nodeInfo(e.target.data()));
  S.cy.on("tap", "edge", (e) => { const d = e.target.data(); $("#ginfo").innerHTML = `<h2>${esc(d.type)}</h2><p><span class="tag ${d.strength === "verified" ? "v" : "i"}">${esc(d.strength)}</span></p><p class="small">${esc(d.label || "")}</p><p class="small muted">${esc(d.source)} → ${esc(d.target)}</p>`; });
  S.cy.on("dbltap", "node", async (e) => {
    const d = e.target.data();
    const more = await api(`/api/graph?center=${encodeURIComponent(d.id)}&depth=1&cobid=${$("#gcob").checked}`);
    const have = new Set(S.cy.nodes().map((n) => n.id()));
    const add = more.nodes.filter((n) => !have.has(n.id)).map((n) => ({ data: { ...n, label: (n.label || n.id).slice(0, 34), ring: n.score >= 35 ? st[band(n.score)] : css("--line-2"), size: n.type === "person" ? 16 : 18 + Math.min(30, Math.sqrt((n.value || 0) / 1e8)) } }));
    const ek = new Set(S.cy.edges().map((x) => x.data("source") + x.data("target") + x.data("type")));
    const ae = more.edges.filter((x) => !ek.has(x.source + x.target + x.type)).map((x, i) => ({ data: { id: "x" + Date.now() + i, ...x } }));
    S.cy.add(add.concat(ae));
    S.cy.layout({ name: "cose", animate: false, nodeRepulsion: 9000, idealEdgeLength: 80 }).run();
    toast(`+${add.length} nodes`);
  });
  nodeInfo(g.nodes.find((n) => n.id === center) || g.nodes[0]);
}
async function nodeInfo(n) {
  if (!n) return;
  if (n.type === "person") {
    const p = await api("/api/person/" + encodeURIComponent(n.id));
    $("#ginfo").innerHTML = `<h2>${esc(n.label)}</h2><p class="small muted mono">${esc(n.id.slice(0, 26))}…</p>${table(p.companies, [{ h: t("name"), f: (x) => coLink(x.reg, x.name) }, { h: S.lang === "mn" ? "Үүрэг" : "Role", k: "role_name" },
      { h: t("bids"), k: "lots_bid", num: 1 }, { h: t("score"), k: "score", f: (x) => badge(x.score) }], { short: 1 })}<button class="btn sm mt" onclick="addToCase('person','${esc(n.id)}','${esc(n.label).replace(/'/g, "")}')">＋ ${t("add_case")}</button>`;
  } else {
    $("#ginfo").innerHTML = `<h2>${esc(n.label)}</h2><p class="mono small">${esc(n.id)}</p><dl class="kv"><dt>${t("bids")}</dt><dd>${n.bids ?? "—"}</dd><dt>${t("wins")}</dt><dd>${n.wins ?? "—"}</dd>
      <dt>${t("award_value")}</dt><dd>${money(n.value)}</dd><dt>${t("score")}</dt><dd>${badge(n.score)}</dd></dl><div class="row mt"><a class="btn sm" href="#/company/${n.id}">${t("open")}</a>
      <a class="btn sm" href="#/network/${n.id}">⌘ ${S.lang === "mn" ? "Төв болгох" : "Re-center"}</a></div>`;
  }
}
window.addToCase = addToCase;

// ------------------------------------------------------------------ bid rigging
async function viewBidRigging(v) {
  const d = await api("/api/bidrigging");
  const tab = qs().get("tab") || "linked";
  const s = d.summary;
  const TABS = [["linked", S.lang === "mn" ? "Холбоотой өрсөлдөгчид (T11/T12)" : "Fake competition (T11/T12)"], ["P01", S.lang === "mn" ? "Халхавч санал" : "Cover bidding"],
    ["P02", S.lang === "mn" ? "Ялалт ээлжлэх" : "Bid rotation"], ["P03", S.lang === "mn" ? "Сүүдэр оролцогч" : "Shadow bidders"], ["P04", S.lang === "mn" ? "Байнга ялагдагч" : "Perennial losers"],
    ["price", S.lang === "mn" ? "Үнийн тохиролцоо (T19/T21/P05/P06)" : "Price collusion (T19/T21/P05/P06)"], ["T20", S.lang === "mn" ? "Хямд саналыг хассан" : "Lowest bid rejected"], ["matrix", S.lang === "mn" ? "Хосын матриц" : "Pair matrix"]];
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_bidrigging")}</h1><div class="muted small">${S.lang === "mn" ? "2019–2024 оны үнийн санал (оролцогч бүрээр) болон оролцоо/ялалтын хэв маягаар шинжилнэ." : "Uses bid amounts per bidder (2019–2024) plus participation and win/loss patterns."}</div></div>
    <div class="actions"><a class="btn" href="${dl("/api/export/pairs.csv")}">⇩ ${S.lang === "mn" ? "Хос" : "Pairs"} CSV</a><a class="btn" href="${dl("/api/export/flags.xlsx?rule=T11,T12,P01,P02,P03,P04")}">⇩ Excel</a></div></div>
  <div class="kpis"><div class="kpi"><div class="l">${S.lang === "mn" ? "Хамт оролцсон хос" : "Co-bidding pairs"}</div><div class="v">${num(s.pairs)}</div></div>
    <div class="kpi"><div class="l">${S.lang === "mn" ? "3+ удаа" : "Met ≥3 times"}</div><div class="v">${num(s.repeat_pairs)}</div></div>
    <div class="kpi warn"><div class="l">${S.lang === "mn" ? "Статистик ач холбогдолтой" : "Statistically unusual (p<1e-4)"}</div><div class="v">${num(s.significant_pairs)}</div></div>
    <div class="kpi alert"><div class="l">${S.lang === "mn" ? "Бүртгэлээр холбоотой өрсөлдөгч хос" : "Registry-linked competing pairs"}</div><div class="v">${num(s.linked_cobid_pairs)}</div></div>
    <div class="kpi alert"><div class="l">${S.lang === "mn" ? "Холбоотой оролцогчтой тендер" : "Tenders with linked bidders"}</div><div class="v">${num(d.linked.filter((x) => x.rule === "T11").length)}</div></div></div>
  <div class="tabs mt">${TABS.map(([k, l]) => `<a href="#/bidrigging?tab=${k}" class="${k === tab ? "active" : ""}">${l}</a>`).join("")}</div><div id="brbody"></div>`;
  const b = $("#brbody");
  const fl = (rows, cols) => table(rows, cols, { onclick: (r) => openFlag(r.flag_id) });
  if (tab === "linked") {
    b.innerHTML = `<div class="note">${S.lang === "mn" ? "Нэг тендерт өрсөлдсөн компаниуд улсын бүртгэлд ижил эзэмшигч, эцсийн өмчлөгч, гүйцэтгэх удирдлага, ТУЗ-ийн гишүүн эсвэл толгой компанитай." : "Companies that competed in the same tender while sharing an active owner, beneficial owner, executive, board member or corporate parent in the registry — competition that may be artificial."}</div>` +
      fl(d.linked, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("agency"), cls: "ellipsis", k: "agency" },
        { h: S.lang === "mn" ? "Холбоотой хос" : "Linked pair", f: (r) => (r.evidence.pairs || []).slice(0, 2).map((p) => `${coLink(p.a, p.a_name)} ⇄ ${coLink(p.b, p.b_name)}${p.winner_involved ? ' <span class="tag i">winner</span>' : ""}`).join("<br>") },
        { h: S.lang === "mn" ? "Холбоос" : "Connection", cls: "ellipsis", f: (r) => esc(((r.evidence.pairs || [])[0] || { links: [{}] }).links[0].detail || "") },
        { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }, { h: t("score"), k: "score", f: (r) => badge(r.score) }]);
  } else if (tab === "P01") {
    b.innerHTML = fl(d.P01, [{ h: S.lang === "mn" ? "Давуу компани" : "Preferred winner", f: (r) => coLink(r.evidence.preferred, r.evidence.preferred_name) }, { h: S.lang === "mn" ? "Халхавч" : "Cover bidder", f: (r) => coLink(r.evidence.cover, r.evidence.cover_name) },
      { h: S.lang === "mn" ? "Хамт" : "Met", f: (r) => r.evidence.co_bids, num: 1 }, { h: S.lang === "mn" ? "Ялсан" : "Preferred won", f: (r) => r.evidence.preferred_wins, num: 1 },
      { h: S.lang === "mn" ? "Халхавчийн нийт ялалт" : "Cover's total wins", f: (r) => `${r.evidence.cover_total_wins} / ${r.evidence.cover_total_bids}`, num: 1 },
      { h: "p (binomial)", f: (r) => Number(r.evidence.binomial_p).toExponential(1), num: 1 }, { h: S.lang === "mn" ? "Холбоотой" : "Linked", f: (r) => (r.evidence.linked ? `<span class="tag v">${esc(r.evidence.linked)}</span>` : "") }]);
  } else if (tab === "P02") {
    b.innerHTML = fl(d.P02, [{ h: S.lang === "mn" ? "Бүлэг (ялалт)" : "Group (wins)", f: (r) => r.evidence.members.map((m) => `${coLink(m.reg, m.name)} <b>${m.wins}</b>`).join(", ") },
      { h: S.lang === "mn" ? "Тендер" : "Tenders", f: (r) => r.evidence.tenders, num: 1 }, { h: S.lang === "mn" ? "Ээлжлэлт" : "Alternation", f: (r) => r.evidence.alternation, num: 1 },
      { h: S.lang === "mn" ? "Бүлэг доторх ялалт" : "Won in group", f: (r) => pct(r.evidence.group_win_share, 0), num: 1 }, { h: S.lang === "mn" ? "Холбоотой" : "Linked", f: (r) => (r.evidence.linked ? "✔" : "") },
      { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }]);
  } else if (tab === "P03") {
    b.innerHTML = fl(d.P03, [{ h: S.lang === "mn" ? "Сүүдэр" : "Shadow", f: (r) => coLink(r.evidence.shadow, r.evidence.shadow_name) }, { h: S.lang === "mn" ? "Үндсэн" : "Host", f: (r) => coLink(r.evidence.host, r.evidence.host_name) },
      { h: S.lang === "mn" ? "Оролцоо / хамт" : "Bids / together", f: (r) => `${r.evidence.shadow_bids} / ${r.evidence.together}`, num: 1 }, { h: S.lang === "mn" ? "Давхцал" : "Overlap", f: (r) => pct(r.evidence.overlap, 0), num: 1 },
      { h: "p (hypergeom.)", f: (r) => Number(r.evidence.hypergeom_p).toExponential(1), num: 1 }, { h: S.lang === "mn" ? "Холбоотой" : "Linked", f: (r) => (r.evidence.linked ? `<span class="tag v">${esc(r.evidence.linked)}</span>` : "") }]);
  } else if (tab === "P04") {
    b.innerHTML = fl(d.P04, [{ h: S.lang === "mn" ? "Ялагдагч" : "Loser", f: (r) => coLink(r.evidence.loser, r.evidence.loser_name) }, { h: S.lang === "mn" ? "Ашиг хүртэгч" : "Beneficiary", f: (r) => coLink(r.evidence.beneficiary, r.evidence.beneficiary_name) },
      { h: t("bids"), f: (r) => r.evidence.bids, num: 1 }, { h: S.lang === "mn" ? "Түүнд ялагдсан" : "Lost to beneficiary", f: (r) => r.evidence.losses_to_beneficiary, num: 1 }, { h: "%", f: (r) => pct(r.evidence.share, 0), num: 1 },
      { h: S.lang === "mn" ? "Холбоотой" : "Linked", f: (r) => (r.evidence.linked ? "✔" : "") }]);
  } else if (tab === "price") {
    const pr = (r) => `${coLink(r.evidence.winner, r.evidence.winner_name)} ← ${coLink(r.evidence.loser, r.evidence.loser_name)}`;
    b.innerHTML = `<h2>${S.lang === "mn" ? "Ялагдагч байнга бага зэрэг өндөр үнэтэй (P05)" : "Loser consistently 0–3% above winner (P05)"}</h2>` +
      fl(d.P05, [{ h: S.lang === "mn" ? "Ялагч ← ялагдагч" : "Winner ← loser", f: pr }, { h: t("lots"), f: (r) => r.evidence.lots, num: 1 },
        { h: "≤3%", f: (r) => pct(r.evidence.share_within_3pct, 0), num: 1 }, { h: S.lang === "mn" ? "Харьцаа" : "Ratios", cls: "ellipsis", f: (r) => r.evidence.ratios.slice(0, 8).map((x) => x.toFixed(3)).join(", ") },
        { h: S.lang === "mn" ? "Холбоотой" : "Linked", f: (r) => (r.evidence.linked ? "✔" : "") }]) +
      `<h2 class="mt">${S.lang === "mn" ? "Тогтмол үнийн зөрүү (P06)" : "Constant price gap (P06)"}</h2>` +
      fl(d.P06, [{ h: S.lang === "mn" ? "Ялагч ← ялагдагч" : "Winner ← loser", f: pr }, { h: t("lots"), f: (r) => r.evidence.lots, num: 1 },
        { h: S.lang === "mn" ? "Дундаж харьцаа" : "Mean ratio", f: (r) => r.evidence.mean_ratio, num: 1 }, { h: "CV", f: (r) => r.evidence.cv, num: 1 }, { h: S.lang === "mn" ? "Холбоотой" : "Linked", f: (r) => (r.evidence.linked ? "✔" : "") }]) +
      `<h2 class="mt">${S.lang === "mn" ? "Ижил үнийн санал (T19)" : "Identical bids (T19)"}</h2>` +
      fl(d.T19, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("agency"), cls: "ellipsis", k: "agency" },
        { h: S.lang === "mn" ? "Ижил дүн" : "Identical amount", f: (r) => (r.evidence.identical || []).map((x) => `${money(x.amount, false)}: ${x.companies.map((c) => coLink(c.reg, c.name)).join(", ")}`).join("<br>") }]) +
      `<h2 class="mt">${S.lang === "mn" ? "Хэт ойр үнийн санал (T21)" : "Tightly clustered bids (T21)"}</h2>` +
      fl(d.T21, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("agency"), cls: "ellipsis", k: "agency" }, { h: S.lang === "mn" ? "Зөрүү" : "Spread", f: (r) => pct(r.evidence.spread, 2), num: 1 },
        { h: t("companies"), cls: "ellipsis", f: (r) => (r.regs || "").split(";").filter(Boolean).slice(0, 5).map((x) => coLink(x)).join(", ") }]);
  } else if (tab === "T20") {
    b.innerHTML = `<div class="note">${S.lang === "mn" ? "Ялагчаас дор хаяж 1% хямд санал хасагдаж, үнэтэй санал шалгарсан. Хасагдсан шалтгааныг шалгана уу." : "A bid at least 1% cheaper than the winner was disqualified. Check the stated rejection reason — many are legitimate."}</div>` +
      fl(d.T20, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("agency"), cls: "ellipsis", k: "agency" }, { h: S.lang === "mn" ? "Ялагч" : "Winner", f: (r) => coLink(r.evidence.winner, r.evidence.winner_name) },
        { h: S.lang === "mn" ? "Ялсан үнэ" : "Winning bid", num: 1, f: (r) => money(r.evidence.winning_bid) }, { h: S.lang === "mn" ? "Хасагдсан хямд" : "Rejected cheaper", f: (r) => coLink(r.evidence.lowest_rejected, r.evidence.lowest_name) },
        { h: S.lang === "mn" ? "Үнэ" : "Its bid", num: 1, f: (r) => money(r.evidence.lowest_bid) }, { h: S.lang === "mn" ? "Илүү" : "Premium", num: 1, f: (r) => pct(r.evidence.premium) },
        { h: S.lang === "mn" ? "Шалтгаан" : "Reason", cls: "ellipsis", f: (r) => `<span title="${esc(r.evidence.rejection_reason || "")}">${esc(r.evidence.rejection_reason || "")}</span>` }]);
  } else {
    const m = d.matrix;
    const top = [...new Set(m.slice(0, 120).flatMap((r) => [r.reg_a, r.reg_b]))].slice(0, 24);
    const nm = {}; m.forEach((r) => { nm[r.reg_a] = r.name_a; nm[r.reg_b] = r.name_b; });
    const cells = []; m.forEach((r) => { const i = top.indexOf(r.reg_a), j = top.indexOf(r.reg_b); if (i >= 0 && j >= 0) { cells.push([i, j, r.co_bids]); cells.push([j, i, r.co_bids]); } });
    b.innerHTML = `<div class="grid g2"><div class="card"><h2>${S.lang === "mn" ? "Хамт оролцсон давтамж (шилдэг 24)" : "Co-bidding frequency (top 24 companies)"}</h2><div id="hm" class="chart" style="height:520px"></div></div>
      <div class="card"><h2>${S.lang === "mn" ? "Хосын матриц" : "Bidder relationship matrix"}</h2>${table(m, [{ h: "A", f: (r) => coLink(r.reg_a, r.name_a) }, { h: "B", f: (r) => coLink(r.reg_b, r.name_b) },
        { h: S.lang === "mn" ? "Хамт" : "Co-bids", k: "co_bids", num: 1 }, { h: "A↑", k: "a_wins", num: 1 }, { h: "B↑", k: "b_wins", num: 1 }, { h: S.lang === "mn" ? "Хэн ч" : "Neither", k: "neither_won", num: 1 },
        { h: "Jaccard", k: "jaccard", num: 1 }, { h: "p", k: "p_value", num: 1, f: (r) => r.p_value.toExponential(1) }, { h: S.lang === "mn" ? "Холбоос" : "Links", f: (r) => (r.link_types ? `<span class="tag v">${esc(r.link_types)}</span>` : "") }])}</div></div>`;
    chart("hm", { grid: { left: 10, bottom: 10, top: 10, right: 10 }, legend: false, tooltip: { trigger: "item", formatter: (p) => `${esc(nm[top[p.value[0]]])} × ${esc(nm[top[p.value[1]]])}: ${p.value[2]}` },
      xAxis: { type: "category", data: top.map((r) => (nm[r] || r).slice(0, 14)), axisLabel: { rotate: 60, fontSize: 9 } }, yAxis: { type: "category", data: top.map((r) => (nm[r] || r).slice(0, 18)), axisLabel: { fontSize: 9 } },
      visualMap: { min: 0, max: Math.max(...cells.map((c) => c[2]), 1), show: false, inRange: { color: [css("--seq1"), css("--seq5"), css("--seq9")] } },
      series: [{ type: "heatmap", data: cells, itemStyle: { borderColor: css("--surface"), borderWidth: 1 } }] });
  }
}

// ------------------------------------------------------------------ price intelligence
async function viewPrice(v) {
  const cat = qs().get("category") || "";
  const d = await api("/api/price" + (cat ? "?category=" + encodeURIComponent(cat) : ""));
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_price")}</h1><div class="muted small">${S.lang === "mn" ? "Гэрээний дүн / төсөв харьцаа (давхардсан гэрээний дүнг засаж, нэг ялагчтай багцаар)." : "Contract value ÷ budget (single-winner lots; contract values shared across lots de-duplicated)."}</div></div>
   <div class="actions"><select id="pcat"><option value="">${t("category")}: ${t("all")}</option>${d.by_category.map((c) => `<option ${c.category === cat ? "selected" : ""}>${esc(c.category)}</option>`).join("")}</select></div></div>
  <div class="grid g2"><div class="card"><h2>${S.lang === "mn" ? "Үнэ/төсөв харьцааны тархалт" : "Price ÷ budget distribution"}</h2><div id="p1" class="chart"></div>
    <p class="small muted">${S.lang === "mn" ? "Ганц оролцогчтой багцууд төсөвт ойр (98–100%) бөөгнөрдөг." : "Single-bidder lots pile up just under 100% of budget; competitive lots spread lower."}</p></div>
   <div class="card"><h2>${S.lang === "mn" ? "Оролцогчийн тоо ба үнэ" : "Median price ratio by number of bidders"}</h2><div id="p2" class="chart"></div></div></div>
  <div class="grid g2 mt"><div class="card"><h2>${t("category")}</h2>${table(d.by_category, [{ h: t("category"), k: "category" }, { h: "n", k: "n", num: 1 },
      { h: S.lang === "mn" ? "Ганц" : "Single median", k: "single_median", num: 1, f: (r) => pct(r.single_median) }, { h: S.lang === "mn" ? "Өрсөлдөөнт" : "Competitive median", k: "competitive_median", num: 1, f: (r) => pct(r.competitive_median) },
      { h: "98–100%", k: "near_budget_share", num: 1, f: (r) => pct(r.near_budget_share) }])}
      <p class="small muted">${S.lang === "mn" ? "Илүүдлийн тооцоо: ганц оролцогчтой багц бүрд (гэрээ − төсөв × өрсөлдөөнт медиан харьцаа), 0-ээс багагүй. Энэ нь баримжаа бөгөөд алдагдал биш." : "Indicative excess per single-bid lot = contract − budget × competitive median ratio (floored at 0). An indicator, not a measured loss."}</p></div>
   <div class="card"><h2>${S.lang === "mn" ? "Аймгаар" : "By province"}</h2><div id="p3" class="chart tall"></div></div></div>
  <div class="grid g2 mt"><div class="card"><h2>${S.lang === "mn" ? "Төсөвт ойр үнэтэй захиалагчид" : "Agencies with most near-budget awards"}</h2>${table(d.by_agency, [{ h: t("agency"), f: (r) => agLink(r.agency_reg, r.agency) }, { h: "n", k: "n", num: 1 },
      { h: S.lang === "mn" ? "Медиан" : "Median", k: "median_ratio", num: 1, f: (r) => pct(r.median_ratio) }, { h: "98–100%", k: "near_budget_share", num: 1, f: (r) => pct(r.near_budget_share, 0) }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }], { short: 1 })}</div>
   <div class="card"><h2>${S.lang === "mn" ? "Төсөвт ойр үнэтэй нийлүүлэгчид" : "Suppliers with most near-budget awards"}</h2>${table(d.by_supplier, [{ h: t("name"), f: (r) => coLink(r.reg, r.name) }, { h: "n", k: "n", num: 1 },
      { h: S.lang === "mn" ? "Медиан" : "Median", k: "median_ratio", num: 1, f: (r) => pct(r.median_ratio) }, { h: "98–100%", k: "near_budget_share", num: 1, f: (r) => pct(r.near_budget_share, 0) }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }], { short: 1 })}</div></div>
  <div class="grid g2 mt"><div class="card"><h2>${S.lang === "mn" ? "Төсвөөс хэтэрсэн гэрээ" : "Contracts above budget"}</h2>${table(d.over_budget, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("agency"), cls: "ellipsis", k: "agency" },
      { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) }, { h: t("contract"), k: "contract_amount", num: 1, f: (r) => money(r.contract_amount) }, { h: "×", k: "price_ratio", num: 1, f: (r) => r.price_ratio.toFixed(2) }], { short: 1 })}</div>
   <div class="card"><h2>${S.lang === "mn" ? "Ижил төсөвтэй давтагдсан худалдан авалт" : "Repeated purchases with identical budgets"}</h2>${table(d.repeated_budgets, [{ h: t("agency"), f: (r) => agLink(r.agency_reg, r.agency) }, { h: t("category"), k: "category" },
      { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) }, { h: S.lang === "mn" ? "Тендер" : "Tenders", k: "tenders", num: 1 }, { h: S.lang === "mn" ? "Хугацаа" : "Period", f: (r) => `${dt(r.first)} → ${dt(r.last)}` }], { short: 1 })}</div></div>
  <div class="card mt"><h2>${S.lang === "mn" ? "Аргаар" : "By procurement method"}</h2>${table(d.by_method, [{ h: t("method"), k: "method" }, { h: "n", k: "n", num: 1 }, { h: S.lang === "mn" ? "Медиан" : "Median ratio", k: "median_ratio", num: 1, f: (r) => pct(r.median_ratio) }], { short: 1 })}</div>`;
  $("#pcat").onchange = (e) => (location.hash = "#/price" + (e.target.value ? "?category=" + encodeURIComponent(e.target.value) : ""));
  const bins = [...new Set(d.hist.map((h) => h.bin))].sort((a, b) => a - b);
  const ser = (comp) => bins.map((b) => (d.hist.find((h) => h.bin === b && h.competitive === comp) || { n: 0 }).n);
  chart("p1", { xAxis: { type: "category", data: bins.map((b) => (b * 100).toFixed(0) + "%") }, yAxis: { type: "value" },
    series: [{ name: S.lang === "mn" ? "Өрсөлдөөнт" : "Competitive (≥2 bidders)", type: "bar", data: ser(true), itemStyle: barStyle }, { name: S.lang === "mn" ? "Ганц оролцогч" : "Single bidder", type: "bar", data: ser(false), itemStyle: barStyle }] });
  chart("p2", { xAxis: { type: "category", data: d.by_bidders.map((r) => (r.bidders >= 8 ? "8+" : r.bidders)), name: t("bidders") }, yAxis: { type: "value", min: 0.6, axisLabel: { formatter: (x) => (x * 100).toFixed(0) + "%" } }, legend: false,
    tooltip: { valueFormatter: (x) => pct(x) }, series: [{ type: "bar", data: d.by_bidders.map((r) => r.median_ratio), itemStyle: barStyle, barMaxWidth: 36 }] });
  const ag = [...d.by_aimag].reverse();
  chart("p3", { grid: { left: 10 }, legend: false, xAxis: { type: "value", min: 0.7, axisLabel: { formatter: (x) => (x * 100).toFixed(0) + "%" } }, yAxis: { type: "category", data: ag.map((r) => r.aimag) },
    tooltip: { valueFormatter: (x) => pct(x) }, series: [{ type: "bar", data: ag.map((r) => r.median_ratio), itemStyle: { borderRadius: [0, 4, 4, 0] } }] });
}

// ------------------------------------------------------------------ agencies
async function viewAgencies(v) {
  const st = { sort: qs().get("sort") || "score", q: "", offset: 0 };
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_agencies")}</h1><div class="muted" id="acount"></div></div>
    <div class="actions"><a class="btn" href="${dl("/api/export/agencies.csv")}">⇩ CSV</a><a class="btn" href="${dl("/api/export/agencies.xlsx")}">⇩ Excel</a></div></div>
    <div class="filters"><input id="aq" placeholder="${t("agency")} / ${S.lang === "mn" ? "аймаг" : "province"}" style="width:300px"><select id="asort">
    ${[["score", t("score")], ["hhi", "HHI"], ["single", S.lang === "mn" ? "Ганц оролцогч" : "Single-bid rate"], ["cancel", S.lang === "mn" ? "Хүчингүй" : "Cancellation rate"], ["value", t("award_value")], ["tenders", t("k_tenders")]].map(([a, b]) => `<option value="${a}">${b}</option>`).join("")}</select></div><div id="atable"></div>
    <div class="pager"><button class="btn sm" id="prev">‹</button><span id="pinfo" class="muted small"></span><button class="btn sm" id="next">›</button></div>`;
  const load = async () => {
    const d = await api(`/api/agencies?sort=${st.sort}&q=${encodeURIComponent(st.q)}&limit=50&offset=${st.offset}`);
    $("#acount").textContent = `${num(d.total)} ${S.lang === "mn" ? "захиалагч" : "agencies"}`;
    $("#pinfo").textContent = `${st.offset + 1}–${Math.min(st.offset + 50, d.total)} / ${num(d.total)}`;
    $("#atable").innerHTML = table(d.rows, [{ h: t("agency"), f: (r) => agLink(r.agency_reg, r.agency) }, { h: S.lang === "mn" ? "Аймаг" : "Province", k: "aimag" },
      { h: t("k_tenders"), k: "tenders_all", num: 1 }, { h: "HHI", k: "hhi", num: 1, f: (r) => (r.hhi ? r.hhi.toFixed(2) : "—") }, { h: S.lang === "mn" ? "Тэргүүлэх нийлүүлэгч" : "Top supplier", cls: "ellipsis", f: (r) => (r.top_reg ? coLink(r.top_reg, r.top_name) + ` <span class="muted small">${pct(r.top_share, 0)}</span>` : "—") },
      { h: S.lang === "mn" ? "Ганц %" : "Single %", k: "single_rate", num: 1, f: (r) => (r.single_rate == null ? "—" : pct(r.single_rate, 0)) }, { h: S.lang === "mn" ? "Хүчингүй %" : "Cancel %", k: "cancel_rate", num: 1, f: (r) => pct(r.cancel_rate) },
      { h: t("award_value"), k: "award_value", num: 1, f: (r) => money(r.award_value) }, { h: t("score"), k: "score", f: (r) => badge(r.score) }], { onclick: (r) => (location.hash = "#/agency/" + r.agency_reg) });
  };
  $("#asort").value = st.sort;
  $("#asort").onchange = (e) => { st.sort = e.target.value; st.offset = 0; load(); };
  let qt; $("#aq").oninput = (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value; st.offset = 0; load(); }, 300); };
  $("#prev").onclick = () => { st.offset = Math.max(0, st.offset - 50); load(); };
  $("#next").onclick = () => { st.offset += 50; load(); };
  await load();
}

async function viewAgency(v, reg) {
  const d = await api("/api/agency/" + encodeURIComponent(reg));
  const a = d.agency;
  v.innerHTML = `<div class="page-head"><div><div class="muted small">${t("nav_agencies")} › <span class="mono">${reg}</span></div><h1>${esc(a.agency)}</h1><div class="muted small">${esc(a.aimag || "")} · ${esc(a.governor || "")}</div></div>
   <div class="actions"><a class="btn" href="#/company/${reg}">${t("registry")}</a><a class="btn" href="#/flags?q=${encodeURIComponent(a.agency)}">⚑ ${t("flags")}</a><button class="btn" id="aadd">＋ ${t("add_case")}</button></div></div>
  <div class="kpis"><div class="kpi"><div class="l">${t("score")}</div><div class="v">${a.score}</div><div>${badge(a.score)}</div></div>
   <div class="kpi"><div class="l">${t("k_tenders")}</div><div class="v">${num(a.tenders_all)}</div><div class="s">${money(a.budget_all)}</div></div>
   <div class="kpi"><div class="l">HHI</div><div class="v">${(a.hhi || 0).toFixed(2)}</div><div class="s">${num(a.suppliers)} ${S.lang === "mn" ? "нийлүүлэгч" : "suppliers"}</div></div>
   <div class="kpi"><div class="l">${S.lang === "mn" ? "Ганц оролцогч" : "Single-bid rate"}</div><div class="v">${a.single_rate == null ? "—" : pct(a.single_rate, 0)}</div></div>
   <div class="kpi"><div class="l">${S.lang === "mn" ? "Хүчингүй" : "Cancellation rate"}</div><div class="v">${pct(a.cancel_rate)}</div></div>
   <div class="kpi"><div class="l">${S.lang === "mn" ? "Гомдол үндэслэлтэй" : "Complaints upheld"}</div><div class="v">${pct(a.complaint_rate, 2)}</div></div></div>
  <div class="grid g2 mt"><div class="card"><h2>${t("risk_contrib")}</h2>${table(a.contributions, [{ h: t("rule"), k: "rule" }, { h: S.lang === "mn" ? "Тохиолдол" : "Hits", k: "hits", num: 1 }, { h: S.lang === "mn" ? "Оноо" : "Points", k: "points", num: 1, f: (x) => (100 * x.points).toFixed(1) }], { short: 1 })}
     <h3 class="mt">${t("flags")}</h3>${table(d.rules, [{ h: t("rule"), f: (r) => `<a href="#/flags?rule=${r.rule}&q=${encodeURIComponent(a.agency)}"><span class="tag">${r.rule}</span> ${esc(ruleName(r))}</a>` }, { h: "n", k: "n", num: 1 }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }], { short: 1 })}</div>
   <div class="card"><h2>${S.lang === "mn" ? "Нийлүүлэгчийн төвлөрөл" : "Supplier concentration"}</h2><div id="ag1" class="chart tall"></div></div></div>
  <div class="grid g2 mt"><div class="card"><h2>${S.lang === "mn" ? "Жилээр" : "By year"}</h2><div id="ag2" class="chart"></div></div>
   <div class="card"><h2>${t("method")}</h2>${table(d.methods, [{ h: t("method"), k: "method" }, { h: "n", k: "n", num: 1 }, { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) }], { short: 1 })}</div></div>
  <div class="card mt"><h2>${t("top_tenders")}</h2>${table(d.tenders, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("name"), cls: "ellipsis", k: "tender_name" }, { h: t("year"), k: "year" },
    { h: t("rule"), f: (r) => (r.rules || "").split(",").filter(Boolean).map((x) => `<span class="tag">${x}</span>`).join("") }, { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) }, { h: t("score"), k: "score", f: (r) => badge(r.score) }])}</div>`;
  if ($("#aadd")) $("#aadd").onclick = () => addToCase("agency", reg, a.agency);
  const sp = d.suppliers.slice(0, 12).reverse();
  chart("ag1", { grid: { left: 10, right: 40 }, legend: false, xAxis: { type: "value", axisLabel: { formatter: (x) => money(x) } }, yAxis: { type: "category", data: sp.map((s) => (s.name || s.reg).slice(0, 28)) },
    tooltip: { trigger: "item", valueFormatter: (x) => money(x) }, series: [{ type: "bar", data: sp.map((s) => s.value || 0), itemStyle: { borderRadius: [0, 4, 4, 0] } }] });
  chart("ag2", { xAxis: { type: "category", data: d.years.map((y) => y.year) }, yAxis: { type: "value" }, legend: false, series: [{ name: t("k_tenders"), type: "bar", data: d.years.map((y) => y.tenders), itemStyle: barStyle, barMaxWidth: 34 }] });
}

// ------------------------------------------------------------------ geographic
const AIMAG_XY = { "Улаанбаатар": [106.92, 47.92], "Архангай": [101.45, 47.47], "Баян-Өлгий": [89.97, 48.97], "Баянхонгор": [100.72, 46.19], "Булган": [103.53, 48.81],
  "Говь-Алтай": [96.25, 46.37], "Говьсүмбэр": [108.36, 46.36], "Дархан-Уул": [105.97, 49.49], "Дорноговь": [110.12, 44.89], "Дорнод": [114.53, 48.07], "Дундговь": [106.27, 45.76],
  "Завхан": [96.85, 47.73], "Орхон": [104.07, 49.03], "Өвөрхангай": [102.77, 46.26], "Өмнөговь": [104.42, 43.57], "Сүхбаатар": [113.27, 46.68], "Сэлэнгэ": [106.2, 50.23],
  "Төв": [105.4, 47.2], "Увс": [92.07, 49.98], "Ховд": [91.64, 48.01], "Хөвсгөл": [100.16, 49.64], "Хэнтий": [110.66, 47.32] };
const MN_OUTLINE = [[87.75, 49.17], [89.0, 49.6], [90.0, 50.0], [92.0, 50.6], [94.3, 50.5], [96.0, 50.0], [97.8, 49.8], [98.3, 51.7], [100.0, 51.7], [102.1, 51.4], [103.7, 50.1], [105.9, 50.4],
  [107.9, 49.9], [110.0, 49.2], [112.0, 49.5], [114.4, 50.2], [116.7, 49.9], [117.8, 49.5], [116.2, 47.9], [119.9, 46.7], [118.0, 46.6], [116.7, 46.4], [113.5, 44.9], [111.9, 45.1],
  [111.3, 44.4], [111.8, 43.7], [110.4, 42.8], [107.7, 42.4], [105.0, 41.6], [100.8, 42.6], [96.4, 42.7], [95.3, 44.2], [93.5, 44.9], [90.9, 45.3], [90.6, 46.0], [91.0, 46.9],
  [90.3, 47.7], [88.9, 48.1], [87.75, 49.17]];
async function viewGeo(v) {
  const aimag = qs().get("aimag");
  const metric = qs().get("m") || "avg_score";
  const d = await api("/api/geo");
  const sub = aimag ? await api("/api/geo?level=soum&aimag=" + encodeURIComponent(aimag)) : null;
  const M = { avg_score: S.lang === "mn" ? "Дундаж эрсдэл" : "Average tender risk", single_rate: S.lang === "mn" ? "Ганц оролцогчийн хувь" : "Single-bid rate", high_tenders: S.lang === "mn" ? "Өндөр эрсдэлтэй тендер" : "High-risk tenders" };
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_geo")}</h1><div class="muted small">${S.lang === "mn" ? "Бөмбөлгийн хэмжээ = тендерийн тоо; өнгө = сонгосон үзүүлэлт. Хил нь бүдүүвч." : "Bubble size = number of tenders; colour = selected metric. Border outline is schematic. Location = procuring agency's province/district, not delivery site."}</div></div>
   <div class="actions"><select id="gm">${Object.entries(M).map(([k, l]) => `<option value="${k}" ${k === metric ? "selected" : ""}>${l}</option>`).join("")}</select></div></div>
  <div class="grid g32"><div class="card"><div id="map" class="chart" style="height:520px"></div></div>
   <div class="card">${aimag ? `<h2>${esc(aimag)} <a class="small" href="#/geo">✕</a></h2>${table(sub.rows, [{ h: S.lang === "mn" ? "Сум/дүүрэг" : "Soum / district", k: "name" }, { h: t("k_tenders"), k: "tenders", num: 1 },
      { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) }, { h: S.lang === "mn" ? "Ганц %" : "Single %", k: "single_rate", num: 1, f: (r) => pct(r.single_rate, 0) }, { h: S.lang === "mn" ? "Эрсдэл" : "Avg risk", k: "avg_score", num: 1, f: (r) => (r.avg_score || 0).toFixed(1) },
      { h: "≥60", k: "high_tenders", num: 1 }])}` : `<h2>${S.lang === "mn" ? "Аймаг, нийслэл" : "Provinces & capital"}</h2>${table(d.rows, [{ h: S.lang === "mn" ? "Аймаг" : "Province", f: (r) => `<a href="#/geo?aimag=${encodeURIComponent(r.name)}&m=${metric}">${esc(r.name)}</a>` },
      { h: t("k_tenders"), k: "tenders", num: 1 }, { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) }, { h: S.lang === "mn" ? "Ганц %" : "Single %", k: "single_rate", num: 1, f: (r) => pct(r.single_rate, 0) },
      { h: S.lang === "mn" ? "Эрсдэл" : "Avg risk", k: "avg_score", num: 1, f: (r) => (r.avg_score || 0).toFixed(1) }, { h: "≥60", k: "high_tenders", num: 1 }])}`}</div></div>`;
  $("#gm").onchange = (e) => (location.hash = `#/geo?m=${e.target.value}${aimag ? "&aimag=" + encodeURIComponent(aimag) : ""}`);
  echarts.registerMap("mn_schematic", { type: "FeatureCollection", features: [{ type: "Feature", properties: { name: "Mongolia" }, geometry: { type: "Polygon", coordinates: [MN_OUTLINE] } }] });
  const rows = d.rows.filter((r) => AIMAG_XY[r.name]);
  const vals = rows.map((r) => r[metric] || 0), maxT = Math.max(...rows.map((r) => r.tenders));
  const c = chart("map", { legend: false, tooltip: { trigger: "item", formatter: (p) => p.data ? `<b>${esc(p.data.name)}</b><br>${t("k_tenders")}: ${num(p.data.r.tenders)}<br>${t("budget")}: ${money(p.data.r.budget)}<br>${S.lang === "mn" ? "Ганц" : "Single"}: ${pct(p.data.r.single_rate, 0)}<br>${S.lang === "mn" ? "Эрсдэл" : "Avg risk"}: ${(p.data.r.avg_score || 0).toFixed(1)}<br>≥60: ${p.data.r.high_tenders}` : "" },
    geo: { map: "mn_schematic", roam: true, itemStyle: { areaColor: css("--surface-2"), borderColor: css("--line-2") }, emphasis: { disabled: true }, label: { show: false } },
    visualMap: { min: Math.min(...vals), max: Math.max(...vals), dimension: 3, inRange: { color: [css("--seq3"), css("--seq5"), css("--seq9")] }, text: [S.lang === "mn" ? "өндөр" : "high", S.lang === "mn" ? "бага" : "low"], textStyle: { color: css("--ink-2") }, left: 10, bottom: 10, calculable: false },
    series: [{ type: "scatter", coordinateSystem: "geo", data: rows.map((r) => ({ name: r.name, r, value: [...AIMAG_XY[r.name], r.tenders, r[metric] || 0] })),
      symbolSize: (val) => 10 + 46 * Math.sqrt(val[2] / maxT), itemStyle: { borderColor: css("--surface"), borderWidth: 2, opacity: 0.9 },
      label: { show: true, formatter: (p) => p.name, position: "bottom", color: css("--ink-2"), fontSize: 10 } }] });
  c && c.on("click", (p) => p.data && (location.hash = `#/geo?aimag=${encodeURIComponent(p.data.name)}&m=${metric}`));
}

// ------------------------------------------------------------------ AI assistant
const EXAMPLES = {
  en: ["Which companies appear to be competing against their own related companies?", "Which company networks have the highest risk?", "Which agencies repeatedly award contracts to connected companies?",
    "Find all cases of potential bid rotation", "Which tenders have suspiciously similar bid prices?", "Show companies that repeatedly lose to one specific competitor",
    "Which newly established companies won unusually large contracts?", "Find all procurement anomalies in 2025", "Find possible contract splitting", "Which bidders are linked to the procuring agency?"],
  mn: ["Өөрийн холбоотой компанитайгаа өрсөлдсөн компаниуд аль вэ?", "Аль компанийн сүлжээ хамгийн өндөр эрсдэлтэй вэ?", "Аль захиалагч холбоотой компаниудад давтан гэрээ олгосон бэ?",
    "Ялалтыг ээлжилсэн тохиолдлуудыг ол", "Шинээр байгуулагдсан компаниуд том гэрээ авсан уу?", "2025 оны зөрчлүүдийг харуул", "Нэг өрсөлдөгчдөө байнга ялагддаг компаниуд", "Худалдан авалт хуваасан байж болзошгүй тохиолдол"],
};
const CHAT = [];
async function viewAssistant(v) {
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_assistant")}</h1><div class="muted small">${S.lang === "mn" ? "Хариулт бүр бодит өгөгдлийн сангаас асуулгаар гарна; тендерийн код, регистр, эх сурвалж, хязгаарлалттай." : "Every answer is computed from the analysis database — with tender IDs, registration numbers, source tables and limitations. Nothing is generated without data."}</div></div></div>
   <div class="chips">${EXAMPLES[S.lang].map((e) => `<button class="chip">${esc(e)}</button>`).join("")}</div>
   <div class="chat mt" id="chat"></div>
   <form class="ask" id="askf"><input id="askq" placeholder="${t("ask_ph")}" autocomplete="off"><button class="btn primary">${t("ask")}</button></form>`;
  $$(".chip").forEach((c) => (c.onclick = () => ask(c.textContent)));
  $("#askf").onsubmit = (e) => { e.preventDefault(); const q = $("#askq").value.trim(); if (q) { ask(q); $("#askq").value = ""; } };
  renderChat();
  const q0 = qs().get("q"); if (q0) ask(q0);
}
function renderChat() {
  const el = $("#chat"); if (!el) return;
  el.innerHTML = CHAT.map((m) => (m.q ? `<div class="msg q">${esc(m.q)}</div>` : m.pending ? `<div class="msg a muted">${t("loading")}</div>` : answerHtml(m.a))).join("");
  el.lastElementChild && el.lastElementChild.scrollIntoView({ block: "nearest" });
}
function answerHtml(a) {
  const cols = (a.columns || []).map((k) => ({ h: k, k, num: /value|score|n$|tenders|size|hits|points|lots|bids|wins|age|times|co_bids/.test(k),
    f: (r) => { const x = r[k]; if (k === "tender_code" && x) return tLink(x); if (/^(reg|reg_a|reg_b|loser_reg|winner_reg)$/.test(k) && x) return coLink(x); if (k === "score") return badge(x); if (/value|budget|contract_amount/.test(k)) return money(x); if (typeof x === "number" && x < 1 && x > 0 && /rate|share|ratio/.test(k)) return pct(x); return esc(x); } }));
  return `<div class="msg a"><div class="row small muted"><span class="tag">${esc(a.mode)}</span><span class="tag">${esc(a.intent)}</span>${a.link ? `<a class="right" href="${a.link}">${S.lang === "mn" ? "Хуудсанд нээх" : "Open in module"} ›</a>` : ""}</div>
    <p style="white-space:pre-wrap">${esc(a.answer)}</p>${a.rows && a.rows.length ? table(a.rows, cols, { short: 1 }) : ""}
    ${a.summary ? table(a.summary, [{ h: t("rule"), k: "rule" }, { h: t("name"), k: "name" }, { h: "n", k: "n", num: 1 }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }], { short: 1 }) : ""}
    ${a.refs && (a.refs.tenders.length || a.refs.companies.length) ? `<p class="small"><b>${S.lang === "mn" ? "Лавлагаа" : "References"}:</b> ${a.refs.tenders.slice(0, 15).map((x) => tLink(x)).join(", ")} ${a.refs.companies.slice(0, 15).map((x) => coLink(x)).join(", ")}</p>` : ""}
    <p class="small muted"><b>${t("source")}:</b> ${esc(a.source || "")}</p><details class="small"><summary>${t("limitations")}</summary><ul>${(a.limitations || []).map((l) => `<li>${esc(l)}</li>`).join("")}</ul></details></div>`;
}
async function ask(q) {
  CHAT.push({ q }); const slot = { pending: true }; CHAT.push(slot); renderChat();
  try { slot.a = await post("/api/assistant", { question: q }); } catch (e) { slot.a = { answer: String(e.message), mode: "error", intent: "", rows: [], limitations: [] }; }
  slot.pending = false; renderChat();
}

// ------------------------------------------------------------------ cases
const CASE_ST = ["open", "in_progress", "escalated", "closed_substantiated", "closed_unsubstantiated"];
async function viewCases(v) {
  const cs = await api("/api/cases");
  const canWrite = S.user && S.user.role !== "viewer";
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_cases")}</h1><div class="muted">${cs.length} ${S.lang === "mn" ? "хэрэг" : "cases"}</div></div>
   <div class="actions">${canWrite ? `<button class="btn primary" id="nc">＋ ${t("new_case")}</button>` : `<span class="muted small">${S.lang === "mn" ? "Зөвхөн унших эрхтэй" : "Read-only role"}</span>`}</div></div>
   <div class="card">${table(cs, [{ h: "#", k: "id", num: 1 }, { h: t("title"), f: (c) => `<a href="#/case/${c.id}">${esc(c.title)}</a>` }, { h: t("status"), f: (c) => `<span class="tag">${esc(c.status)}</span>` },
     { h: t("priority"), k: "priority" }, { h: t("assignee"), k: "assignee" }, { h: t("items"), k: "items", num: 1 }, { h: t("notes"), k: "notes", num: 1 }, { h: "Updated", k: "updated_at" }], { onclick: (c) => (location.hash = "#/case/" + c.id) })}</div>`;
  if (canWrite) $("#nc").onclick = async () => {
    const users = await api("/api/users");
    $("#modalBody").innerHTML = `<h2>${t("new_case")}</h2><label><span>${t("title")}</span><input id="ct"></label><label><span>${t("summary")}</span><textarea id="cs" rows="3"></textarea></label>
      <label><span>${t("priority")}</span><select id="cp"><option>high</option><option selected>medium</option><option>low</option></select></label>
      <label><span>${t("assignee")}</span><select id="ca">${users.map((u) => `<option ${u.username === S.user.username ? "selected" : ""}>${esc(u.username)}</option>`).join("")}</select></label>
      <div class="row"><button class="btn primary" id="cok">${t("create")}</button><button class="btn" id="ccx">${t("cancel")}</button></div>`;
    $("#modal").classList.remove("hidden");
    $("#ccx").onclick = () => $("#modal").classList.add("hidden");
    $("#cok").onclick = async () => { const r = await post("/api/cases", { title: $("#ct").value, summary: $("#cs").value, priority: $("#cp").value, assignee: $("#ca").value }); $("#modal").classList.add("hidden"); location.hash = "#/case/" + r.id; };
  };
}
async function viewCase(v, id) {
  const d = await api("/api/cases/" + id);
  const c = d.case, canWrite = S.user && S.user.role !== "viewer";
  const users = await api("/api/users");
  const link = (i) => ({ company: `#/company/${i.ref}`, tender: `#/tender/${encodeURIComponent(i.ref)}`, flag: null, network: `#/network/${i.ref}`, person: `#/network/${encodeURIComponent(i.ref)}`, agency: `#/agency/${i.ref}` }[i.kind]);
  v.innerHTML = `<div class="page-head"><div><div class="muted small">${t("nav_cases")} › #${c.id}</div><h1>${esc(c.title)}</h1><div class="muted small">${esc(c.created_by)} · ${esc(c.created_at)}</div></div>
   <div class="actions">${["en", "mn"].map((l) => `<a class="btn" href="${dl(`/api/report/case/${c.id}?fmt=pdf&lang=${l}`)}">⇩ PDF ${l.toUpperCase()}</a>`).join("")}<a class="btn" href="${dl(`/api/report/case/${c.id}?fmt=xlsx&lang=${S.lang}`)}">⇩ Excel</a></div></div>
  <div class="grid g23"><div class="card"><h2>${S.lang === "mn" ? "Хэргийн мэдээлэл" : "Case details"}</h2>
    <label class="small">${t("title")}<input id="et" value="${esc(c.title)}" style="width:100%" ${canWrite ? "" : "disabled"}></label>
    <label class="small">${t("summary")}<textarea id="es" rows="4" style="width:100%" ${canWrite ? "" : "disabled"}>${esc(c.summary || "")}</textarea></label>
    <div class="row"><label class="small">${t("status")} <select id="est" ${canWrite ? "" : "disabled"}>${CASE_ST.map((s) => `<option ${s === c.status ? "selected" : ""}>${s}</option>`).join("")}</select></label>
     <label class="small">${t("priority")} <select id="ep" ${canWrite ? "" : "disabled"}>${["high", "medium", "low"].map((s) => `<option ${s === c.priority ? "selected" : ""}>${s}</option>`).join("")}</select></label>
     <label class="small">${t("assignee")} <select id="ea" ${canWrite ? "" : "disabled"}>${users.map((u) => `<option ${u.username === c.assignee ? "selected" : ""}>${esc(u.username)}</option>`).join("")}</select></label></div>
    ${canWrite ? `<button class="btn primary mt" id="esave">${t("save")}</button>` : ""}
    <h2 class="mt">${t("notes")}</h2>${canWrite ? `<div class="row"><textarea id="nb" rows="2" style="flex:1"></textarea><button class="btn" id="nadd">${t("add_note")}</button></div>` : ""}
    <div class="stack mt">${d.notes.map((n) => `<div class="evidence"><div class="small muted">${esc(n.author)} · ${esc(n.created_at)}</div>${esc(n.body)}</div>`).join("") || `<p class="muted">${t("none")}</p>`}</div></div>
   <div class="card"><h2>${t("items")} (${d.items.length})</h2>${table(d.items, [{ h: S.lang === "mn" ? "Төрөл" : "Kind", f: (i) => `<span class="tag">${esc(i.kind)}</span>` },
     { h: "Ref", f: (i) => (link(i) ? `<a href="${link(i)}">${esc(i.ref)}</a>` : `<a href="javascript:void(0)" data-fl="${esc(i.ref)}">${esc(i.ref)}</a>`) }, { h: t("name"), cls: "ellipsis", k: "label" }, { h: t("notes"), cls: "ellipsis", k: "note" },
     { h: "", f: (i) => (canWrite ? `<button class="btn sm" data-del="${i.id}">✕</button>` : "") }])}
     <p class="small muted mt">${S.lang === "mn" ? "Компани, тендер, тэмдэглэгээ, сүлжээ, хүнийг тус бүрийн хуудаснаас \"Хэрэгт нэмэх\" товчоор холбоно." : "Link companies, tenders, flags, networks and persons with “Add to case” on their pages."}</p></div></div>`;
  $$("[data-fl]").forEach((a) => (a.onclick = () => openFlag(a.dataset.fl)));
  if (!canWrite) return;
  $("#esave").onclick = async () => { await post(`/api/cases/${id}`, { title: $("#et").value, summary: $("#es").value, status: $("#est").value, priority: $("#ep").value, assignee: $("#ea").value }, "PUT"); toast("✔"); route(); };
  $("#nadd").onclick = async () => { if (!$("#nb").value.trim()) return; await post(`/api/cases/${id}/notes`, { body: $("#nb").value }); route(); };
  $$("[data-del]").forEach((b) => (b.onclick = async () => { await api(`/api/cases/${id}/items/${b.dataset.del}`, { method: "DELETE" }); route(); }));
}

// ------------------------------------------------------------------ methodology
async function viewMethod(v) {
  const d = await api("/api/methodology");
  const mn = S.lang === "mn";
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_method")}</h1><div class="muted small">${mn ? "Шинжилгээ" : "Analysis run"} ${dt(d.meta.run_ts)} · ${mn ? "Эх өгөгдөл" : "Source"}: ${esc(d.ingest.source_folder)} (${mn ? "Power BI загварын CSV" : "Power BI model's CSV sources, read-only"})</div></div></div>
  <div class="grid g2"><div class="card"><h2>${mn ? "Оноо тооцох арга" : "Scoring methodology"}</h2><div class="small stack">
    <p>${mn ? "Дүрэм бүр 0–1 жинтэй, нотлох бүлэгт хамаарна. Нэг бүлэгт хамгийн хүчтэй дүрэм л тооцогдох тул хамааралтай шинж тэмдгийг давхар тоолохгүй (жишээ нь хаяг, утас нь нэг 'contact' бүлэг)." : "Each rule has a weight (0–1) and an evidence group. Within a group only the strongest hit counts, so correlated indicators are never double-counted (e.g. shared address and shared phone are one 'contact' group)."}</p>
    <p class="mono">score = 100 × (1 − Π<sub>groups</sub> (1 − max<sub>rule∈group</sub> weight × strength × recurrence))</p>
    <p>${mn ? "Тендер: тухайн тендерийн бүх тэмдэглэгээ. Компани: тэмдэглэгээг компанийн өөрийн тендерийн тоонд харьцуулж (давтамж), хэв маягийн дүрэмд давталтаар өсгөнө. Захиалагч: тухайн захиалагчийн дүрмийн давтамжийг улсын дундажтай харьцуулна. Сүлжээ: гишүүд хоорондоо өрсөлдсөн тендерийн тоо, гишүүдийн эрсдэл, хэмжээ." : "Tender: all flags on that tender. Company: tender-level rules scaled by the share of the company's own tenders affected; pattern rules by recurrence. Agency: each rule's rate relative to the national rate. Network: tenders where members competed against each other, member risk and size."}</p>
    <p>${mn ? "Түвшин: Ноцтой 80–100, Өндөр 60–79, Дунд 35–59, Бага 0–34. Оноо нь тохируулсан магадлал БИШ — шошготой хэргийн өгөгдөл байхгүй." : "Bands: Critical 80–100, High 60–79, Medium 35–59, Low 0–34. Scores are NOT calibrated probabilities — no labelled cases exist to validate against."}</p>
    <p>${mn ? "Санхүүгийн эрсдэл: 'эрсдэлд өртсөн дүн' = өндөр эрсдэлтэй тендерийн гэрээний дүн. 'Илүүдлийн баримжаа' = ганц оролцогчтой багц бүрд гэрээ − төсөв × тухайн ангиллын өрсөлдөөнт медиан харьцаа." : "Financial exposure: 'value at risk' = contract value of high-risk tenders (not a loss). 'Indicative excess' = for single-bid lots, contract − budget × competitive median price ratio of the same category."}</p></div></div>
   <div class="card"><h2>${mn ? "Хүн, компани тулгах" : "Entity resolution"}</h2><div class="small stack">
    <p>${mn ? "Компаниудыг 7 оронтой регистрээр тулгана (оролцогчийн " : "Companies are keyed on the 7-digit registration number ("}${pct(d.match.in_registry / d.match.bidders)} ${mn ? "нь бүртгэлд олдсон)." : "of bidders matched the registry)."}</p>
    <p>${mn ? "Хүмүүсийг бүртгэлийн нууцлагдсан ID-аар тулгана — нэр давхцлаар хэзээ ч нэгтгэхгүй (нэг нэртэй 40+ өөр хүн байдаг)." : "Persons are keyed on the registry's pseudonymous person ID — never merged on name (single names map to 40+ different people)."}</p>
    <p>${mn ? "Нэрийг кирилл→латин хөрвүүлж, ХХК/ХК/LLC зэрэг хэлбэрийг хасаж хайлтад хэрэглэнэ. Төстэй нэр нь зөвхөн 'unverified' сул холбоос." : "Names are normalised (Cyrillic→Latin, legal forms ХХК/ХК/LLC removed, punctuation stripped) for search; name similarity only creates 'unverified' weak links and never merges entities."}</p>
    <p>${mn ? "Хаягийг зөвхөн байр/тоот түвшинд, улсын хэмжээнд ≤5 байгууллагатай хуваалцсан үед нотолгоо болгоно." : "Addresses count only at building/door level and when ≤5 registry entities share them nationally."}</p></div>
    <h3 class="mt">${mn ? "Холбоосын төрөл" : "Link types"}</h3>${table(d.links, [{ h: "type", k: "link_type" }, { h: "strength", k: "strength" }, { h: "n", k: "n", num: 1 }], { short: 1 })}</div></div>
  <div class="card mt"><h2>${mn ? "Илрүүлэх дүрмүүд" : "Detection rules"}</h2>${table(d.rules, [{ h: "Code", k: "code" }, { h: t("name"), f: (r) => esc(ruleName(r)) }, { h: t("category"), k: "category" }, { h: "Group", k: "group" },
    { h: "Weight", k: "weight", num: 1 }, { h: t("logic"), f: (r) => `<span class="small">${esc(r.logic)}</span>` }, { h: t("alternative"), f: (r) => `<span class="small muted">${esc(r.alternative)}</span>` }, { h: "Flags", k: "n_flags", num: 1 }])}</div>
  <div class="grid g2 mt"><div class="card"><h2>${mn ? "Өгөгдлийн хамрах хүрээ" : "Data coverage by source file"}</h2>${table(d.coverage, [{ h: "File", k: "source_file" }, { h: t("lots"), k: "lots", num: 1 }, { h: t("k_tenders"), k: "tenders", num: 1 },
      { h: t("bidders"), k: "with_bidders", num: 1 }, { h: S.lang === "mn" ? "Ялагч" : "Winner", k: "with_winner", num: 1 }, { h: t("contract"), k: "with_contract_value", num: 1 }])}</div>
   <div class="card"><h2>${mn ? "Талбарын бүрэн байдал" : "Field completeness (all lots)"}</h2>${d.fields.map((f) => `<div class="row small" style="margin:6px 0"><span style="width:130px">${esc(f.field)}</span><div class="bar" style="flex:1"><i style="width:${(100 * f.filled).toFixed(1)}%"></i></div><span class="num" style="width:56px">${pct(f.filled)}</span></div>`).join("")}
    <h3 class="mt">${mn ? "Санал авах хугацааны суурь (5-р перцентиль)" : "Bid-window baselines (5th percentile)"}</h3>${table(d.windows, [{ h: t("method"), k: "method" }, { h: "p05", k: "p05", num: 1 }, { h: "median", k: "p50", num: 1 }, { h: "n", k: "n", num: 1 }], { short: 1 })}</div></div>
  <div class="grid g2 mt"><div class="card"><h2>${mn ? "Байхгүй өгөгдөл" : "Missing data & limitations"}</h2><ul class="small">
    <li>${mn ? "Оролцогч бүрийн үнийн санал зөвхөн 2019–2024 (tender_results); 2026 онд зөвхөн оролцогчдын жагсаалт, гэрээний дүн." : "Per-bidder bid amounts exist for 2019–2024 only (tender_results); 2026 has bidder lists and contract values but no bid amounts."}</li>
    <li>${mn ? "2025 оны оролцогч/ялагчийн өгөгдөл бараг байхгүй (130 тендер)." : "2025 bidder/winner data is almost absent (130 tenders) — neither source covers it."}</li>
    <li>${mn ? "2019–2024 онд 'гэрээний дүн' нь ялагчийн үнийн санал (гэрээний бодит дүн биш)." : "For 2019–2024, 'contract value' is the winning bid amount, not the signed contract value."}</li>
    <li>${mn ? "Гэрээний өөрчлөлт, төлбөр, гүйцэтгэл, туслан гүйцэтгэгч." : "Contract amendments, payments, delivery/performance, subcontractors (module I not possible)."}</li>
    <li>${mn ? "Үнэлгээний хорооны гишүүд, албан тушаалтны хөрөнгө орлогын мэдүүлэг." : "Evaluation committee members and officials' asset/interest declarations (conflict-of-interest limited to agency-entity ↔ bidder person links, T15)."}</li>
    <li>${mn ? "Компанийн утас, и-мэйл (зөвхөн салбарын утас байгаа)." : "Company phone/e-mail (only branch phones exist)."}</li>
    <li>${mn ? "Хүргэлтийн байршил — газарзүй нь захиалагчийн аймаг/сумаар." : "Delivery location — geography uses the procuring agency's province/district."}</li>
    <li>${mn ? "Өмчлөлийн мэдээлэл нь нэг агшны хуулбар; тендерийн үеийн эзэмшил өөр байж болно." : "Ownership is a single registry snapshot; roles at tender time may differ."}</li></ul></div>
   <div class="card"><h2>${mn ? "Гадаад эх сурвалж (баяжуулах)" : "External enrichment sources"}</h2>${table(SOURCES, [{ h: S.lang === "mn" ? "Эх сурвалж" : "Source", f: (s) => `<a href="${s.url}" target="_blank" rel="noopener">${esc(s.name)}</a>` }, { h: S.lang === "mn" ? "Агуулга" : "Content", k: "what" }, { h: S.lang === "mn" ? "Хандалт" : "Access", k: "access" }], { short: 1 })}
    <p class="small muted">${mn ? "Дэлгэрэнгүйг docs/EXTERNAL_SOURCES.md-аас үзнэ үү. Хандалтын хязгаарлалтыг тойрохгүй." : "Details in docs/EXTERNAL_SOURCES.md. Access controls are never bypassed; enrichment is a pluggable module."}</p></div></div>`;
}
const SOURCES = [
  { name: "tender.gov.mn (e-procurement)", url: "https://www.tender.gov.mn", what: "Invitations, bidders, awards, contracts", access: "Public portal; current extracts already used" },
  { name: "opendata.burtgel.gov.mn (State Registration)", url: "https://opendata.burtgel.gov.mn", what: "Legal entities, shareholders, beneficial owners", access: "Open data; registry snapshot already used" },
  { name: "xacxom.iaac.mn (IAAC declarations)", url: "https://xacxom.iaac.mn", what: "Public officials' asset & interest declarations", access: "Public search; per-person lookup" },
  { name: "audit.gov.mn (National Audit Office)", url: "https://audit.gov.mn", what: "Audit reports, procurement findings", access: "Public PDFs" },
  { name: "shuukh.mn (court decisions)", url: "https://shuukh.mn", what: "Court rulings incl. procurement disputes", access: "Public search" },
  { name: "legalinfo.mn", url: "https://legalinfo.mn", what: "Procurement law & thresholds", access: "Public" },
  { name: "shilendans.gov.mn (Glass Account)", url: "https://shilendans.gov.mn", what: "Budget execution & payments", access: "Public portal" },
];

// ------------------------------------------------------------------ boot
(async function boot() {
  renderShell();
  if (!S.token) return showLogin();
  try { S.user = await api("/api/auth/me"); renderShell(); route(); } catch (e) { showLogin(); }
})();
