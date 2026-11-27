/* Audience pages: start (who are you?), supplier, buyer, citizen. Facts only — risk scores stay in investigator mode.
   Loaded before app.js; uses its helpers ($, api, table, chart, money, ...) at call time. */
"use strict";
Object.assign(I18N.en, {
  nav_start: "Change role", nav_supplier: "Buyer insights", nav_buyer: "Check bidders", nav_citizen: "My area",
  sec_supplier: "For companies", sec_buyer: "For procuring agencies", sec_citizen: "For citizens",
  aud_supplier: "Company", aud_buyer: "Procuring agency", aud_citizen: "Citizen", aud_investigator: "Investigator",
});
Object.assign(I18N.mn, {
  nav_start: "Хэрэглэгч солих", nav_supplier: "Захиалагч судлах", nav_buyer: "Оролцогч шалгах", nav_citizen: "Миний орон нутаг",
  sec_supplier: "Компанид", sec_buyer: "Захиалагчид", sec_citizen: "Иргэнд",
  aud_supplier: "Компани", aud_buyer: "Захиалагч", aud_citizen: "Иргэн", aud_investigator: "Шалгагч",
});
/* Prefer Mongolian when the user has never chosen a language. */
if (!localStorage.mpiip_lang) localStorage.mpiip_lang = "mn";
const L = (en, mn) => (S.lang === "mn" ? mn : en);
const HOME = { supplier: "#/supplier", buyer: "#/buyer", citizen: "#/citizen", investigator: "#/dashboard" };

function setAud(a) {
  S.aud = a; localStorage.mpiip_aud = a;
  renderShell();
  location.hash = HOME[a];
}
window.setAud = setAud;

async function viewHome(v) {
  if (S.aud && HOME[S.aud]) { location.replace(HOME[S.aud]); return; }
  return viewStart(v);
}

async function viewStart(v) {
  const card = (key, ic, who, items, cls = "") => `<button class="aud-card ${cls}" onclick="setAud('${key}')"><div class="ic">${ic}</div>
    <h2>${t("aud_" + key)}</h2><div class="who">${who}</div><ul>${items.map((i) => `<li>${i}</li>`).join("")}</ul></button>`;
  v.innerHTML = `<div class="start"><h1>${L("Who are you?", "Та хэн бэ?")}</h1>
   <p class="muted">${L("Pick what you need. Every page shows facts from the procurement and company registries — tender codes, registration numbers, amounts — not accusations.",
     "Хэрэгцээгээ сонгоно уу. Хуудас бүр худалдан авалт, компанийн бүртгэлийн баримтыг (тендерийн код, регистр, дүн) харуулна. Энэ нь буруутгал биш.")}</p>
   <a class="btn" href="#/learn">🧒 ${L("New here? How tenders work and the 6 tricks — explained simply", "Анх удаа юу? Тендер гэж юу вэ, 6 заль юу вэ — энгийнээр")} ›</a>
   <div class="start-grid">
    ${card("supplier", "⌂", L("Businesses that bid in tenders", "Тендерт оролцдог бизнес эрхлэгчид"), [
      L("How competitive is a buyer: how many bid, who usually wins", "Захиалагч хэр өрсөлдөөнтэй вэ: хэдэн компани оролцдог, хэн ихэвчлэн ялдаг"),
      L("At what share of the budget contracts are won", "Төсвийн хэдэн хувиар шалгардаг вэ"),
      L("Why this buyer rejects bids — and when a cheaper bid lost", "Энэ захиалагч саналыг яагаад хасдаг вэ, хямд санал хасагдсан тохиолдол")])}
    ${card("buyer", "✓", L("Procurement units and evaluation committees", "Худалдан авах алба, үнэлгээний хороо"), [
      L("Check bidders before awarding: shared owners, managers, parent companies", "Гэрээ байгуулахаас өмнө оролцогчдыг шалгах: нийтлэг эзэмшигч, удирдлага, толгой компани"),
      L("Company age, registry status and active restrictions", "Компанийн нас, бүртгэлийн төлөв, хүчин төгөлдөр хориг"),
      L("Past competition between the same bidders and their prices", "Ижил оролцогчдын өмнөх өрсөлдөөн, үнийн хэв маяг")])}
    ${card("citizen", "◎", L("Residents, local journalists, school and hospital boards", "Иргэд, орон нутгийн сэтгүүлч, сургууль, эмнэлгийн зөвлөл"), [
      L("What was bought in my province or soum", "Миний аймаг, суманд юу худалдаж авсан бэ"),
      L("From whom, for how much, with how many bidders", "Хэнээс, хэдээр, хэдэн оролцогчтой"),
      L("Which suppliers receive the most local money", "Орон нутгийн мөнгийг аль нийлүүлэгч хамгийн их авдаг вэ")])}
    ${card("investigator", "⚑", L("Auditors, anti-corruption investigators, investigative journalists", "Аудитор, авлигатай тэмцэх шалгагч, эрэн сурвалжлах сэтгүүлч"), [
      L("Risk indicators and explainable risk scores", "Эрсдэлийн шинж тэмдэг, тайлбарлагдах эрсдэлийн оноо"),
      L("Bid-rigging patterns, ownership networks, price anomalies", "Тохиролцооны хэв маяг, өмчлөлийн сүлжээ, үнийн гажуудал"),
      L("Case management, evidence and reports", "Хэрэг хөтлөлт, нотолгоо, тайлан")], "inv")}
   </div>
   <p class="small muted mt">${L("Risk scores are shown only in the investigator section — they are prioritisation aids for trained reviewers, not findings.",
     "Эрсдэлийн оноо зөвхөн шалгагчийн хэсэгт харагдана. Энэ нь мэргэжлийн шалгагчид эрэмбэлэх хэрэгсэл бөгөөд дүгнэлт биш.")}</p></div>`;
}

// ------------------------------------------------------------------ supplier
const REASON = {
  non_compliant: ["Did not meet requirements (unspecified)", "Шаардлага хангаагүй (тодорхойгүй)"], law_citation_only: ["Only a law article cited", "Зөвхөн хуулийн заалт иш татсан"],
  not_selected: ["'Not selected' without reason", "\"Шалгараагүй\" (шалтгаангүй)"], price_high: ["Price too high / above budget", "Үнэ өндөр / төсвөөс давсан"],
  tax_debt: ["Tax debt", "Татварын өртэй"], social_insurance: ["Social insurance debt/documents", "Нийгмийн даатгал"], bid_security: ["Bid security", "Тендерийн баталгаа"],
  experience_finance: ["Experience / financial capacity", "Туршлага / санхүүгийн чадавх"], licence: ["Licence / permit", "Тусгай зөвшөөрөл"],
  technical_spec: ["Technical specification", "Техникийн тодорхойлолт"], no_reason: ["No reason given", "Шалтгаан бичээгүй"], other: ["Other", "Бусад"],
};
async function viewSupplier(v) {
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_supplier")}</h1><div class="muted">${L("Find a procuring agency to see how its tenders are actually decided.",
      "Захиалагчийг хайж, тендерүүд нь бодитоор хэрхэн шийдэгддэгийг харна уу.")}</div></div></div>
    <div class="card"><div class="filters" style="margin:0"><input id="sq" style="flex:1;min-width:280px" placeholder="${L("Agency name, e.g. Erdenet, hospital, school, soum governor…", "Захиалагчийн нэр: эмнэлэг, сургууль, сумын ЗДТГ…")}"></div><div id="sres" class="mt"></div></div>
    <div class="card mt"><h2>${L("Largest buyers", "Хамгийн их худалдан авалттай захиалагчид")}</h2><div id="stop"></div></div>`;
  const top = await api("/api/agencies?sort=tenders&limit=30");
  const cols = [{ h: t("agency"), f: (r) => `<a href="#/supplier/agency/${r.agency_reg}">${esc(r.agency)}</a>` }, { h: L("Province", "Аймаг"), k: "aimag" },
    { h: t("k_tenders"), k: "tenders_all", num: 1 }, { h: L("Single-bidder share", "Ганц оролцогчтой"), k: "single_rate", num: 1, f: (r) => (r.single_rate == null ? "—" : pct(r.single_rate, 0)) },
    { h: L("Largest supplier's share", "Тэргүүлэх нийлүүлэгчийн хувь"), k: "top_share", num: 1, f: (r) => (r.top_share ? pct(r.top_share, 0) : "—") }];
  $("#stop").innerHTML = table(top.rows, cols, { onclick: (r) => (location.hash = "#/supplier/agency/" + r.agency_reg) });
  let tm;
  $("#sq").oninput = (e) => { clearTimeout(tm); tm = setTimeout(async () => {
    const x = e.target.value.trim(); if (x.length < 2) { $("#sres").innerHTML = ""; return; }
    const r = await api("/api/agencies?q=" + encodeURIComponent(x) + "&sort=tenders&limit=20");
    $("#sres").innerHTML = table(r.rows, cols, { onclick: (a) => (location.hash = "#/supplier/agency/" + a.agency_reg), short: 1 });
  }, 250); };
}

async function viewSupplierAgency(v, reg) {
  const d = await api("/api/aud/agency/" + encodeURIComponent(reg));
  const a = d.agency, n = d.national, rj = d.rejections;
  const rejShare = rj.bids ? rj.rejected / rj.bids : null;
  const tile = (label, val, cmp) => `<div class="kpi"><div class="l">${label}</div><div class="v">${val}</div><div class="cmp">${cmp || ""}</div></div>`;
  const nat = (x) => L("national: ", "улсын дундаж: ") + x;
  v.innerHTML = `<div class="page-head"><div><div class="muted small">${t("nav_supplier")} ›</div><h1>${esc(a.agency)}</h1>
     <div class="muted small">${esc(a.aimag || "")} · ${L("tenders", "тендер")} ${dt(a.first)} – ${dt(a.last)}</div></div>
     <div class="actions no-print"><button class="btn" onclick="window.print()">⎙ ${L("Print", "Хэвлэх")}</button></div></div>
   <div class="kpis">
    ${tile(L("Tenders", "Тендер"), num(a.tenders), `${num(a.tenders_bd)} ${L("with bidder data", "оролцогчийн мэдээлэлтэй")}`)}
    ${tile(L("Average bidders per lot", "Багцад ногдох оролцогч"), a.avg_bidders ? a.avg_bidders.toFixed(1) : "—", nat(n.avg_bidders.toFixed(1)))}
    ${tile(L("Lots with a single bidder", "Ганц оролцогчтой багц"), pct(a.single_share, 0), nat(pct(n.single_share, 0)))}
    ${tile(L("Winning price ÷ budget (median)", "Шалгарсан үнэ ÷ төсөв (медиан)"), pct(a.median_ratio, 1), nat(pct(n.median_ratio, 1)))}
    ${tile(L("Bids rejected", "Хасагдсан санал"), pct(rejShare, 0), nat(pct(d.national_reject_share, 0)))}
    ${tile(L("Cheaper bid rejected, dearer won", "Хямд санал хасагдаж үнэтэй нь шалгарсан"), num(d.cheaper_rejected.n), L("premium paid: ", "илүү төлсөн: ") + money(d.cheaper_rejected.v))}
   </div>
   <div class="grid g2 mt">
    <div class="card"><h2>${L("Who wins here", "Энд хэн ялдаг вэ")}</h2>${table(d.winners, [{ h: t("name"), f: (r) => coLink(r.reg, r.name) }, { h: t("wins"), k: "wins", num: 1 },
      { h: L("Share of wins", "Ялалтын хувь"), k: "win_share", num: 1, f: (r) => `<div class="row" style="justify-content:flex-end"><div class="bar" style="width:70px"><i style="width:${(100 * r.win_share).toFixed(0)}%"></i></div>${pct(r.win_share, 0)}</div>` },
      { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }], { short: 1 })}</div>
    <div class="card"><h2>${L("Why bids are rejected here", "Энд саналыг юуны улмаас хасдаг вэ")}</h2><div id="rc" class="chart" style="height:${60 + 26 * d.reasons.length}px"></div>
      <p class="small muted">${L("Grouped from the rejection comments written by the buyer. 'Only a law article cited' and 'unspecified' mean the bidder was not told the concrete reason — useful grounds to ask or complain.",
        "Захиалагчийн бичсэн хасалтын тайлбараас ангилсан. \"Зөвхөн хуулийн заалт\", \"тодорхойгүй\" нь оролцогчид бодит шалтгааныг хэлээгүй гэсэн үг — тодруулга, гомдлын үндэс болно.")}</p></div>
   </div>
   <div class="grid g2 mt">
    <div class="card"><h2>${L("Average bidders per year", "Жил бүрийн дундаж оролцогч")}</h2><div id="yc" class="chart"></div></div>
    <div class="card"><h2>${L("Recent tenders", "Сүүлийн тендерүүд")}</h2>${table(d.recent, [{ h: t("tender"), f: (r) => tLink(r.tender_code) }, { h: t("name"), cls: "ellipsis", k: "tender_name" },
      { h: L("Published", "Нийтэлсэн"), f: (r) => dt(r.published) }, { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) }, { h: t("bidders"), k: "bidders", num: 1 }, { h: t("status"), k: "status" }], { short: 1 })}</div>
   </div>
   <div class="card mt"><h2>${L("Recent rejections and the stated reason", "Сүүлд хасагдсан саналууд ба бичсэн шалтгаан")}</h2>${table(d.examples, [{ h: t("tender"), f: (r) => tLink(r.tender_code) },
     { h: L("Item", "Юу"), cls: "ellipsis", k: "what" }, { h: L("Bidder", "Оролцогч"), f: (r) => coLink(r.reg, r.name) }, { h: L("Bid", "Санал"), k: "bid_amount", num: 1, f: (r) => money(r.bid_amount, false) },
     { h: L("Reason given", "Бичсэн шалтгаан"), f: (r) => `<span class="small">${esc(r.bid_comment)}</span>` }])}</div>
   <p class="small muted mt">${L("Facts from tender.gov.mn result records. A high rejection rate or a dominant supplier can have legitimate causes; use this to decide where to bid and what to ask.",
     "tender.gov.mn-ийн үр дүнгийн бичлэгээс. Хасалт өндөр эсвэл нэг нийлүүлэгч давамгайлах нь хууль ёсны шалтгаантай байж болно; хаана оролцох, юуг тодруулахаа шийдэхэд ашиглана уу.")}</p>`;
  const rs = [...d.reasons].reverse();
  chart("rc", { grid: { left: 10, right: 50, top: 6, bottom: 20 }, legend: false, tooltip: { trigger: "item" }, xAxis: { type: "value" },
    yAxis: { type: "category", data: rs.map((r) => L(...(REASON[r.reason] || [r.reason, r.reason]))), axisLabel: { width: 210, overflow: "truncate" } },
    series: [{ type: "bar", data: rs.map((r) => r.n), itemStyle: { borderRadius: [0, 4, 4, 0] }, label: { show: true, position: "right", color: css("--ink-2") } }] });
  chart("yc", { legend: false, xAxis: { type: "category", data: d.years.map((y) => y.year) }, yAxis: { type: "value" }, tooltip: { valueFormatter: (x) => (x ? x.toFixed(2) : "—") },
    series: [{ type: "bar", data: d.years.map((y) => y.avg_bidders), itemStyle: { borderRadius: [4, 4, 0, 0] }, barMaxWidth: 34 }] });
}

// ------------------------------------------------------------------ buyer: bidder check
async function viewBuyer(v) {
  const p = qs();
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_buyer")}</h1><div class="muted">${L("Before awarding: enter a tender code, or the registration numbers of the bidders.",
      "Гэрээ байгуулахаас өмнө: тендерийн код эсвэл оролцогчдын регистрийг оруулна уу.")}</div></div></div>
   <div class="card no-print"><div class="grid g2">
     <label class="small">${L("Tender code", "Тендерийн код")}<input id="bt" style="width:100%" placeholder="ЭҮТӨҮГ/20260102763" value="${esc(p.get("tender") || "")}"></label>
     <label class="small">${L("…or registration numbers (comma or line separated)", "…эсвэл регистрийн дугаарууд (таслал эсвэл мөрөөр)")}<textarea id="br" rows="2" style="width:100%" placeholder="5375185, 6137415, 2763877">${esc(p.get("regs") || "")}</textarea></label></div>
     <div class="row mt"><button class="btn primary" id="bgo">✓ ${L("Check", "Шалгах")}</button><span class="small muted">${L("Searches the company registry (owners, beneficial owners, managers, parent companies, addresses) and 2019–2026 tender history.",
       "Компанийн бүртгэл (эзэмшигч, эцсийн өмчлөгч, удирдлага, толгой компани, хаяг) болон 2019–2026 оны тендерийн түүхээс хайна.")}</span></div></div>
   <div id="bout"></div>`;
  const go = () => {
    const tc = $("#bt").value.trim(), rg = $("#br").value.split(/[\s,;]+/).filter(Boolean).join(",");
    location.hash = "#/buyer?" + new URLSearchParams(tc ? { tender: tc } : { regs: rg });
  };
  $("#bgo").onclick = go;
  if (p.get("tender") || p.get("regs")) await runCheck(p.get("tender"), p.get("regs"));
}

async function runCheck(tender, regs) {
  const d = await api("/api/aud/check?" + new URLSearchParams(tender ? { tender } : { regs: regs || "" }));
  const nm = Object.fromEntries(d.companies.map((c) => [c.reg, c.name || c.reg]));
  const co = (r) => coLink(r, nm[r] || r);
  const facts = [];
  const verified = d.links.filter((l) => l.strength === "verified"), inferred = d.links.filter((l) => l.strength !== "verified");
  d.shared_persons.forEach((p) => facts.push(["attn", L(`<b>${esc(p.person_name)}</b> is ${esc(p.roles)} in ${p.regs.map(co).join(" and ")}.`,
    `<b>${esc(p.person_name)}</b> нь ${p.regs.map(co).join(", ")} компаниудад ${esc(p.roles)}.`)]));
  (d.parents || []).forEach((g) => facts.push(["attn", L(`${g.regs.map(co).join(", ")} share the same parent company ${coLink(g.parent, g.name || g.parent)}.`,
    `${g.regs.map(co).join(", ")} нь ижил толгой компанитай: ${coLink(g.parent, g.name || g.parent)}.`)]));
  verified.filter((l) => l.link_type === "corporate_owner").forEach((l) => facts.push(["attn", L(`${co(l.reg_a)} and ${co(l.reg_b)}: one owns a stake in the other.`,
    `${co(l.reg_a)} ба ${co(l.reg_b)}: нэг нь нөгөөгийнхөө хувьцааг эзэмшдэг.`)]));
  verified.filter((l) => l.link_type === "reorganisation").forEach((l) => facts.push(["attn", L(`${co(l.reg_a)} and ${co(l.reg_b)} are linked by a company reorganisation (${esc(l.detail)}).`,
    `${co(l.reg_a)} ба ${co(l.reg_b)} компани өөрчлөн байгуулалтаар холбоотой (${esc(l.detail)}).`)]));
  inferred.forEach((l) => facts.push(["attn", `${co(l.reg_a)} ⇄ ${co(l.reg_b)}: ${l.link_type === "shared_phone" ? L("same phone", "ижил утас") : l.link_type === "shared_address" ? L("same registered address", "ижил бүртгэлтэй хаяг") : L("similar name", "төстэй нэр")} — ${esc(l.detail)} <span class="tag i">${L("to verify", "шалгах")}</span>`]));
  d.price_patterns.forEach((p) => facts.push(["attn", p.rule === "P05"
    ? L(`In ${p.evidence.lots} earlier lots ${co(p.evidence.loser)} lost to ${co(p.evidence.winner)} while bidding 0–3% higher in ${pct(p.evidence.share_within_3pct, 0)} of them.`,
        `Өмнөх ${p.evidence.lots} багцад ${co(p.evidence.loser)} нь ${co(p.evidence.winner)}-д ялагдсан бөгөөд ${pct(p.evidence.share_within_3pct, 0)}-д нь 0–3% өндөр үнэ өгсөн.`)
    : L(`In ${p.evidence.lots} earlier lots ${co(p.evidence.loser)}'s bid was a near-constant ${p.evidence.mean_ratio}× of ${co(p.evidence.winner)}'s.`,
        `Өмнөх ${p.evidence.lots} багцад ${co(p.evidence.loser)}-ийн үнэ ${co(p.evidence.winner)}-ийнхээс бараг тогтмол ${p.evidence.mean_ratio} дахин байсан.`)]));
  d.history.filter((h) => h.co_bids >= 3 && (h.a_wins === 0 || h.b_wins === 0) && h.a_wins + h.b_wins >= 3).forEach((h) => {
    const [w, l] = h.a_wins > 0 ? [h.reg_a, h.reg_b] : [h.reg_b, h.reg_a];
    facts.push(["attn", L(`${co(w)} and ${co(l)} met ${h.co_bids} times before; ${co(l)} never won against ${co(w)}.`,
      `${co(w)} ба ${co(l)} өмнө ${h.co_bids} удаа хамт оролцож, ${co(l)} нэг ч удаа ялаагүй.`)]);
  });
  const today = new Date();
  d.companies.forEach((c) => {
    if (!c.in_registry) facts.push(["attn", L(`${co(c.reg)}: not found in the company registry.`, `${co(c.reg)}: улсын бүртгэлд олдсонгүй.`)]);
    if (c.founded && (today - new Date(c.founded)) / 864e5 < 365) facts.push(["attn", L(`${co(c.reg)} was registered on ${dt(c.founded)} (less than a year ago).`, `${co(c.reg)} ${dt(c.founded)}-нд бүртгэгдсэн (1 жил хүрэхгүй).`)]);
    if (c.active_bans > 0) facts.push(["attn", L(`${co(c.reg)} has ${c.active_bans} active registry restriction(s).`, `${co(c.reg)}-д ${c.active_bans} хүчин төгөлдөр хориг бий.`)]);
    if (c.reg_status && c.reg_status !== "Хэвийн") facts.push(["attn", `${co(c.reg)}: ${L("registry status", "бүртгэлийн төлөв")} “${esc(c.reg_status)}”.`]);
  });
  if (!facts.length) facts.push(["ok", L("No ownership, management, address or pricing connections found between these bidders, and no registry issues.",
    "Эдгээр оролцогчдын хооронд өмчлөл, удирдлага, хаяг, үнийн холбоос олдсонгүй; бүртгэлийн асуудалгүй.")]);
  $("#bout").innerHTML = `<div class="card mt"><div class="row"><h2 style="margin:0">${L("What the records show", "Бүртгэлд юу харагдаж байна")}${d.tender ? ` — ${tLink(d.tender)}` : ""}</h2>
      <button class="btn sm right no-print" onclick="window.print()">⎙ ${L("Print / save PDF", "Хэвлэх / PDF")}</button></div>
     <p class="small muted">${L(`${facts.filter((f) => f[0] === "attn").length} fact(s) worth a look among ${d.companies.length} bidders. These are records, not conclusions — ask the bidders to explain any connection.`,
       `${d.companies.length} оролцогчийн дунд анхаарах ${facts.filter((f) => f[0] === "attn").length} баримт. Эдгээр нь дүгнэлт биш бүртгэл — холбоосын талаар оролцогчдоос тайлбар авна уу.`)}</p>
     ${d.total > d.companies.length ? `<div class="note warn">${L(`This tender has ${d.total} bidders; the first ${d.companies.length} (by registration number) are checked.`, `Энэ тендерт ${d.total} оролцогч байна; регистрийн дарааллаар эхний ${d.companies.length}-г шалгав.`)}</div>` : ""}
     ${facts.map(([c, txt]) => `<div class="fact f-${c}"><span class="dot"></span><div>${txt}</div></div>`).join("")}</div>
   <div class="card mt"><h2>${L("Bidders", "Оролцогчид")}</h2>${table(d.companies, [{ h: t("name"), f: (c) => co(c.reg) }, { h: t("reg"), f: (c) => `<span class="mono">${esc(c.reg)}</span>` },
     { h: t("founded"), f: (c) => dt(c.founded) }, { h: t("status"), k: "reg_status" }, { h: L("Restrictions", "Хориг"), k: "active_bans", num: 1 },
     { h: L("Tenders bid / won", "Оролцсон / ялсан"), f: (c) => `${c.tenders_bid ?? 0} / ${c.tenders_won ?? 0}` }, { h: t("award_value"), k: "award_value", num: 1, f: (c) => money(c.award_value) },
     { h: L("Registered address", "Бүртгэлтэй хаяг"), cls: "ellipsis", k: "address" }])}</div>
   <div class="grid g2 mt"><div class="card"><h2>${L("Registry connections", "Бүртгэлийн холбоос")}</h2>${table(d.links, [{ h: "A", f: (l) => co(l.reg_a) }, { h: "B", f: (l) => co(l.reg_b) },
       { h: L("Type", "Төрөл"), f: (l) => `<span class="tag ${l.strength === "verified" ? "v" : "i"}">${esc(l.link_type)}</span>` }, { h: L("Detail", "Дэлгэрэнгүй"), k: "detail" }], { short: 1 })}</div>
     <div class="card"><h2>${L("Competed before", "Өмнө хамт оролцсон")}</h2>${table(d.history, [{ h: "A", f: (h) => co(h.reg_a) }, { h: "B", f: (h) => co(h.reg_b) },
       { h: L("Together", "Хамт"), k: "co_bids", num: 1 }, { h: L("A won", "A ялсан"), k: "a_wins", num: 1 }, { h: L("B won", "B ялсан"), k: "b_wins", num: 1 }, { h: L("Neither", "Аль нь ч биш"), k: "neither_won", num: 1 }], { short: 1 })}</div></div>`;
}

// ------------------------------------------------------------------ citizen
async function viewCitizen(v) {
  const p = qs();
  const st = { aimag: p.get("aimag") || "", soum: p.get("soum") || "", year: p.get("year") || "", q: p.get("q") || "", offset: 0 };
  const places = await api("/api/aud/places");
  const soums = () => ((places.find((x) => x.aimag === st.aimag) || {}).soums || []);
  v.innerHTML = `<div class="page-head"><div><h1>${t("nav_citizen")}</h1><div class="muted">${L("What public bodies in your area bought, from whom, and for how much.",
      "Таны орон нутгийн төрийн байгууллагууд юу, хэнээс, хэдээр худалдан авсан бэ.")}</div></div></div>
   <div class="filters"><select id="ca"><option value="">${L("Province / capital", "Аймаг / нийслэл")}</option>${places.map((x) => `<option ${x.aimag === st.aimag ? "selected" : ""}>${esc(x.aimag)}</option>`).join("")}</select>
     <select id="cs"></select>
     <select id="cyr"><option value="">${L("All years", "Бүх он")}</option>${[2026, 2025, 2024, 2023, 2022, 2021, 2020, 2019].map((y) => `<option ${String(y) === st.year ? "selected" : ""}>${y}</option>`).join("")}</select>
     <input id="cq" placeholder="${L("What: school lunch, coal, road, medicine…", "Юу: үдийн цай, нүүрс, зам, эм…")}" value="${esc(st.q)}" style="width:260px"></div>
   <div id="cbody"><p class="muted">${L("Choose a province to start.", "Эхлэхийн тулд аймгаа сонгоно уу.")}</p></div>`;
  const fillSoums = () => ($("#cs").innerHTML = `<option value="">${L("All soums / districts", "Бүх сум / дүүрэг")}</option>` + soums().map((s) => `<option ${s === st.soum ? "selected" : ""}>${esc(s)}</option>`).join(""));
  fillSoums();
  const nav = () => (location.hash = "#/citizen?" + new URLSearchParams(Object.entries(st).filter(([k, x]) => x && k !== "offset")));
  $("#ca").onchange = (e) => { st.aimag = e.target.value; st.soum = ""; nav(); };
  $("#cs").onchange = (e) => { st.soum = e.target.value; nav(); };
  $("#cyr").onchange = (e) => { st.year = e.target.value; nav(); };
  let tm; $("#cq").oninput = (e) => { clearTimeout(tm); tm = setTimeout(() => { st.q = e.target.value; nav(); }, 500); };
  if (!st.aimag && !st.q) return;
  const load = async (append) => {
    const prm = new URLSearchParams(Object.entries({ aimag: st.aimag, soum: st.soum, year: st.year, q: st.q, limit: 60, offset: st.offset }).filter(([, x]) => x !== ""));
    const d = await api("/api/aud/local?" + prm);
    const rowsHtml = (rows) => table(rows, [{ h: L("Date", "Огноо"), f: (r) => dt(r.publish_date) }, { h: L("What", "Юу"), f: (r) => `${esc(r.what)}<div class="small muted">${tLink(r.tender_code)}</div>` },
      { h: L("Buyer", "Захиалагч"), f: (r) => `${agLink(r.agency_reg, r.agency)}<div class="small muted">${esc(r.soum || "")}</div>` }, { h: t("budget"), k: "budget", num: 1, f: (r) => money(r.budget) },
      { h: L("Paid / winning price", "Төлсөн / шалгарсан үнэ"), k: "paid", num: 1, f: (r) => money(r.paid) }, { h: t("bidders"), k: "bidder_count", num: 1 },
      { h: L("Signs", "Анхаарах"), f: (r) => signIcons(r.rules) },
      { h: L("Supplier", "Нийлүүлэгч"), f: (r) => r.winners.map((w) => coLink(w.reg, w.name || w.reg)).join(", ") || `<span class="muted small">${esc(r.status || "—")}</span>` }]);
    if (append) { $("#crows").insertAdjacentHTML("beforeend", rowsHtml(d.rows)); return d; }
    const s = d.summary;
    $("#cbody").innerHTML = `<div class="kpis">
       <div class="kpi"><div class="l">${L("Purchases", "Худалдан авалт")}</div><div class="v">${num(s.purchases)}</div><div class="cmp">${num(s.tenders)} ${L("tenders", "тендер")}</div></div>
       <div class="kpi"><div class="l">${L("Planned budget", "Төлөвлөсөн төсөв")}</div><div class="v">${money(s.budget)}</div></div>
       <div class="kpi"><div class="l">${L("Awarded (contract or winning bid)", "Олгосон (гэрээ эсвэл шалгарсан үнэ)")}</div><div class="v">${money(s.paid)}</div></div>
       <div class="kpi"><div class="l">${L("Buying organisations", "Худалдан авагч байгууллага")}</div><div class="v">${num(s.agencies)}</div></div>
       <div class="kpi"><div class="l">${L("Average bidders", "Дундаж оролцогч")}</div><div class="v">${s.avg_bidders ? s.avg_bidders.toFixed(1) : "—"}</div></div></div>
     <div class="grid g2 mt"><div class="card"><h2>${L("Suppliers receiving the most", "Хамгийн их мөнгө авсан нийлүүлэгчид")}</h2>${table(d.top_suppliers, [{ h: t("name"), f: (r) => coLink(r.reg, r.name || r.reg) },
         { h: t("wins"), k: "wins", num: 1 }, { h: t("value"), k: "value", num: 1, f: (r) => money(r.value) }], { short: 1 })}</div>
       <div class="card"><h2>${L("Buying organisations", "Худалдан авагч байгууллагууд")}</h2>${table(d.agencies, [{ h: t("agency"), f: (r) => agLink(r.agency_reg, r.agency) },
         { h: t("k_tenders"), k: "tenders", num: 1 }, { h: L("Awarded", "Олгосон"), k: "paid", num: 1, f: (r) => money(r.paid) }], { short: 1 })}</div></div>
     <div class="card mt"><h2>${L("What was bought", "Юу худалдаж авсан бэ")}</h2><div id="crows">${rowsHtml(d.rows)}</div>
       <div class="row mt"><button class="btn" id="cmore">${L("Show more", "Цааш харах")}</button></div>
       <p class="small muted">${L("For 2019–2024 the awarded amount is the winning bid; for 2025–2026 it is the contract value where recorded. Location is the buying organisation's province/soum.",
         "2019–2024 онд олгосон дүн нь шалгарсан үнийн санал; 2025–2026 онд бүртгэгдсэн гэрээний дүн. Байршил нь худалдан авагч байгууллагын аймаг/сум.")}</p></div>`;
    $("#cmore").onclick = async () => { st.offset += 60; const r = await load(true); if (!r.rows.length) $("#cmore").disabled = true; };
    return d;
  };
  await load(false);
}
