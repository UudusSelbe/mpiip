/* Plain-language "warning signs": 30 rules grouped into 6 schemes a child can follow. No scores, no rule codes.
   Loaded after audience.js, before app.js; uses helpers ($, api, money, pct, L, ...) at call time. */
"use strict";
Object.assign(I18N.en, { nav_learn: "6 tricks, simply" });
Object.assign(I18N.mn, { nav_learn: "Тендерийн 6 заль" });

const SCHEMES = [
  { k: "alone", ic: "🚪", codes: ["T01", "T04", "T07", "T08", "T09", "T10", "A02", "A03"],
    title: ["Others were kept out", "Бусдыг оруулаагүй"],
    kid: ["A race with only one runner. That runner always wins.",
      "Ганцхан хүүхэд гүйж байгаа уралдаан. Тэр заавал түрүүлнэ."],
    adult: ["Only one bidder, a very short deadline, a direct award, or a tender cancelled and announced again.",
      "Ганцхан оролцогчтой, санал хүлээн авах хугацаа хэт богино, шууд гэрээ байгуулсан, эсвэл тендерээ хүчингүй болгоод дахин зарласан."],
    ok: ["In a remote soum there may truly be only one seller.",
      "Алслагдсан суманд үнэхээр ганцхан нийлүүлэгч байж болно."] },
  { k: "split", ic: "✂️", codes: ["T05", "T06"],
    title: ["Cut into small pieces", "Жижиглэж хуваасан"],
    kid: ["A big cake cut into small slices, so nobody notices how big it was.",
      "Том бялууг жижиг хэсэг болгоод \"том биш шүү\" гэж хэлсэн."],
    adult: ["Purchases kept just under the amount that requires a full open tender, or split into several.",
      "Нээлттэй тендер зарлах босгоос арай доогуур байлгасан, эсвэл хэд хэдэн хэсэгт хувааж худалдан авсан."],
    ok: ["The money may really have arrived in parts.",
      "Төсөв үнэхээр хэсэг хэсгээр ирсэн байж болно."] },
  { k: "fake", ic: "🎭", codes: ["T11", "T12", "T19", "T21", "P01", "P02", "P03", "P04", "P05", "P06"],
    title: ["Pretend competition", "Жүжиглэсэн өрсөлдөөн"],
    kid: ["Two teams play, but they have the same coach. Who wins is decided before the game.",
      "Хоёр баг тоглож байгаа ч дасгалжуулагч нь нэг. Хэн хожхийг урьдчилан шийдсэн."],
    adult: ["\"Competing\" bidders share an owner, address or phone, bid the exact same price, or take turns winning.",
      "\"Өрсөлдөгч\" компаниуд нэг эзэнтэй, нэг хаяг эсвэл утастай, яг ижил үнэ өгсөн, эсвэл ээлжлэн ялдаг."],
    ok: ["Sister companies may bid openly; many firms share one office building.",
      "Охин компаниуд ил тод оролцож болно. Мөн нэг байранд олон компани байрладаг."] },
  { k: "friend", ic: "🤝", codes: ["T15", "A01", "C01"],
    title: ["Given to someone close", "Өөрийн хүндээ өгсөн"],
    kid: ["The teacher always buys the ball from her brother's shop.",
      "Багш бөмбөгийг үргэлж ахынхаа дэлгүүрээс авдаг."],
    adult: ["A manager of the buying organisation also owns the winner, or one company gets almost all of its work.",
      "Захиалагчийн удирдлага ялагч компанийн эзэн байдаг, эсвэл нэг компани бараг бүх ажлыг нь авдаг."],
    ok: ["Companies in one group buy from each other; small places have few suppliers.",
      "Нэг бүлгийн компаниуд хоорондоо худалдаа хийж болно. Жижиг суманд нийлүүлэгч цөөн байдаг."] },
  { k: "overpay", ic: "💸", codes: ["T02", "T03", "T20"],
    title: ["Paid too much", "Илүү төлсөн"],
    kid: ["One shop says 5, another says 8, and they pay 8.",
      "Нэг дэлгүүр 5 төгрөг, нөгөө нь 8 төгрөг гэхэд 8 төгрөгтэйг нь сонгосон."],
    adult: ["A cheaper offer was thrown out, the price ate the whole budget, or the contract cost more than planned.",
      "Хямд үнийн санал хасагдсан, үнэ төсөвтэй яг тэнцүү, эсвэл гэрээний дүн төлөвлөсөн төсвөөс их болсон."],
    ok: ["The cheaper offer may have missed a required document.",
      "Хямд санал шаардлагатай бичиг баримт дутуу байсан байж болно."] },
  { k: "ghost", ic: "👻", codes: ["T13", "T14", "T16", "T18"],
    title: ["Strange company", "Сэжигтэй компани"],
    kid: ["A shop that opened yesterday, with empty shelves, wins the big order.",
      "Өчигдөр нээгдсэн, лангуу нь хоосон дэлгүүр том захиалга авсан."],
    adult: ["The winner is brand new, under a court restriction, closed down, or missing from the company registry.",
      "Ялагч компани шинээр байгуулагдсан, шүүхийн хоригтой, татан буугдсан, эсвэл улсын бүртгэлд байхгүй."],
    ok: ["New companies can be honest; a restriction may be about an unrelated debt.",
      "Шинэ компани шударга байж болно. Хориг өөр өр төлбөрөөс үүдсэн байж болно."] },
];
const schemeOf = (code) => SCHEMES.find((s) => s.codes.includes(code));
const LL = (pair) => L(pair[0], pair[1]);
window.SCHEMES = SCHEMES;

const bname = (name, reg) => `<b>${esc(name || reg || "?")}</b>`;
function plainFact(f) {
  const e = f.evidence || {}, mn = S.lang === "mn";
  const pair = (p) => `${bname(p.a_name, p.a)} ${mn ? "ба" : "and"} ${bname(p.b_name, p.b)}`;
  switch (f.rule) {
    case "T01": return L("Only one company offered a price.", "Ганцхан компани үнийн санал өгсөн.");
    case "T02": return L(`The price was ${pct(e.ratio, 0)} of the budget — almost all of it.`,
      `Үнэ нь төсвийн ${pct(e.ratio, 0)} буюу бараг бүхэлдээ тэнцүү.`);
    case "T03": return L(`The contract was ${(e.ratio || 0).toFixed(1)}× the planned budget.`,
      `Гэрээний дүн төлөвлөсөн төсвөөс ${(e.ratio || 0).toFixed(1)} дахин их.`);
    case "T04": return L(`Companies had only ${e.window_days} days to apply (usually more than ${e.method_p05}).`,
      `Компаниудад ердөө ${e.window_days} хоног өгсөн (ихэвчлэн ${e.method_p05}-аас олон хоног өгдөг).`);
    case "T05": return L(`Budget ${money(e.budget)} — just under the ${money(e.threshold)} limit for an open tender.`,
      `Төсөв ${money(e.budget)} буюу нээлттэй тендерийн ${money(e.threshold)} босгоос арай бага.`);
    case "T06": return L(`${(e.cluster_tenders || []).length} small purchases together make ${money(e.cluster_budget)} — above the ${money(e.threshold)} limit.`,
      `${(e.cluster_tenders || []).length} жижиг худалдан авалт нийлээд ${money(e.cluster_budget)} болж, ${money(e.threshold)} босгоос давсан.`);
    case "T07": return L("The tender was cancelled.", "Тендер хүчингүй болсон.");
    case "T08": return L("A company complained and the complaint was found to be right.",
      "Нэг компани гомдол гаргасан бөгөөд гомдол нь үндэслэлтэй гэж тогтоогдсон.");
    case "T09": return L(`Announced again ${e.days_after} days after a cancelled tender.`,
      `Хүчингүй болсон тендерийг ${e.days_after} хоногийн дараа дахин зарласан.`);
    case "T10": return L(`No competition: ${esc(e.method || "direct award")}.`,
      `Өрсөлдөөнгүй худалдан авалт: ${esc(e.method || "шууд гэрээ")}.`);
    case "T11": return (e.pairs || []).slice(0, 3).map((p) => L(`${pair(p)} have the same owner or manager.`,
      `${pair(p)} нэг эзэн эсвэл удирдлагатай.`)).join("<br>");
    case "T12": return (e.pairs || []).slice(0, 3).map((p) => L(`${pair(p)} have the same address or phone.`,
      `${pair(p)} ижил хаяг эсвэл утастай.`)).join("<br>");
    case "T13": return L(`The winner was created only ${e.company_age_days} days before the tender.`,
      `Ялагч компани тендерээс ердөө ${e.company_age_days} хоногийн өмнө байгуулагдсан.`);
    case "T14": return L(`The winner had a court restriction (${dt(e.ban_date)}).`,
      `Ялагч компанид шүүхийн хориг тогтоосон байсан (${dt(e.ban_date)}).`);
    case "T15": return L(`The same person is a ${esc(e.role_in_agency)} at the buyer and a ${esc(e.role_in_bidder)} of the bidder.`,
      `Нэг хүн захиалагч байгууллагад ${esc(e.role_in_agency)}, оролцогч компанид ${esc(e.role_in_bidder)} байна.`);
    case "T16": return L(`The winner is now: ${esc(e.registry_status)}.`,
      `Ялагч компанийн одоогийн бүртгэлийн төлөв: ${esc(e.registry_status)}.`);
    case "T18": return L("The winner was not found in the company registry.",
      "Ялагч компани улсын бүртгэлд олдсонгүй.");
    case "T19": return (e.identical || []).slice(0, 2).map((x) => L(
      `${x.companies.map((c) => bname(c.name, c.reg)).join(", ")} offered exactly the same price: ${money(x.amount, false)}.`,
      `${x.companies.map((c) => bname(c.name, c.reg)).join(", ")} яг ижил үнэ өгсөн: ${money(x.amount, false)}.`)).join("<br>");
    case "T20": return L(
      `${bname(e.lowest_name, e.lowest_rejected)} offered ${money(e.lowest_bid, false)} and was thrown out; ${bname(e.winner_name, e.winner)} won with ${money(e.winning_bid, false)}. Reason given: “${esc(e.rejection_reason || "—")}”.`,
      `${bname(e.lowest_name, e.lowest_rejected)} ${money(e.lowest_bid, false)} санал өгөөд хасагдсан. ${bname(e.winner_name, e.winner)} ${money(e.winning_bid, false)}-өөр ялсан. Бичсэн шалтгаан: “${esc(e.rejection_reason || "—")}”.`);
    case "T21": return L(`${(e.bids || []).length} offers were almost the same (less than ${pct(Math.max(e.spread || 0, 0.001), 1)} apart).`,
      `${(e.bids || []).length} санал бараг ижил (${pct(Math.max(e.spread || 0, 0.001), 1)}-иас бага зөрүүтэй).`);
    case "P01": return L(`${bname(e.cover_name)} bid ${e.co_bids} times next to ${bname(e.preferred_name)}, and ${bname(e.preferred_name)} won ${e.preferred_wins} of them.`,
      `${bname(e.cover_name)} ${e.co_bids} удаа ${bname(e.preferred_name)}-тай хамт оролцож, тэдгээрийн ${e.preferred_wins}-д нь ${bname(e.preferred_name)} ялсан.`);
    case "P02": return L(`${(e.members || []).map((m) => bname(m.name)).join(", ")} took turns winning ${e.tenders} tenders.`,
      `${(e.members || []).map((m) => bname(m.name)).join(", ")} ${e.tenders} тендерт ээлжлэн ялсан.`);
    case "P03": return L(`${bname(e.shadow_name)} came to ${e.together} of its ${e.shadow_bids} tenders together with ${bname(e.host_name)}.`,
      `${bname(e.shadow_name)} оролцсон ${e.shadow_bids} тендерийн ${e.together}-д нь ${bname(e.host_name)}-тай хамт ирсэн.`);
    case "P04": return L(`${bname(e.loser_name)} bid ${e.bids} times, never won, and lost ${e.losses_to_beneficiary} times to ${bname(e.beneficiary_name)}.`,
      `${bname(e.loser_name)} ${e.bids} удаа оролцож нэг ч удаа ялаагүй, ${e.losses_to_beneficiary} удаа ${bname(e.beneficiary_name)}-д ялагдсан.`);
    case "P05": return L(`${bname(e.loser_name)} lost to ${bname(e.winner_name)} ${e.lots} times, each time just 0–3% more expensive.`,
      `${bname(e.loser_name)} ${bname(e.winner_name)}-д ${e.lots} удаа ялагдсан бөгөөд үнэ нь үргэлж ердөө 0–3 хувиар өндөр байсан.`);
    case "P06": return L(`${bname(e.loser_name)}'s price was always about ${e.mean_ratio}× ${bname(e.winner_name)}'s (${e.lots} times).`,
      `${bname(e.loser_name)}-ийн үнэ ${e.lots} удаа ${bname(e.winner_name)}-ийнхээс тогтмол ${e.mean_ratio} дахин байсан.`);
    case "A01": return L(`${bname(e.top_name)} received ${pct(e.top_share, 0)} of this buyer's money.`,
      `Энэ захиалагчийн мөнгөний ${pct(e.top_share, 0)}-ийг ${bname(e.top_name)} авсан.`);
    case "A02": return L(`${pct(e.single_bid_rate, 0)} of this buyer's tenders had only one bidder (country: ${pct(e.national_rate, 0)}).`,
      `Энэ захиалагчийн тендерийн ${pct(e.single_bid_rate, 0)} нь ганц оролцогчтой (улсын дундаж ${pct(e.national_rate, 0)}).`);
    case "A03": return L(`This buyer cancelled ${pct(e.cancel_rate, 1)} of its tenders (country: ${pct(e.national_rate, 1)}).`,
      `Энэ захиалагч тендерийнхээ ${pct(e.cancel_rate, 1)}-ийг хүчингүй болгосон (улсын дундаж ${pct(e.national_rate, 1)}).`);
    case "C01": return L(`${e.awards_from_agency} of this company's ${e.awards_total} wins came from one buyer.`,
      `Энэ компанийн ${e.awards_total} ялалтын ${e.awards_from_agency} нь нэг захиалагчаас гарсан.`);
  }
  return esc(ruleName(f));
}

const LOT_SUMMARY = {
  T01: ["In {n} lots only one company offered a price.", "{n} багцад ганцхан компани үнийн санал өгсөн."],
  T02: ["In {n} lots the price was 98–100% of the budget — almost all of it.", "{n} багцад үнэ нь төсвийн 98–100 хувь буюу бараг бүхэлдээ тэнцүү."],
  T03: ["In {n} lots the contract cost more than the planned budget.", "{n} багцад гэрээний дүн төлөвлөсөн төсвөөс их болсон."],
  T07: ["{n} lots were cancelled.", "{n} багц хүчингүй болсон."],
};

/* Common or weak on their own (single bidder ~37% of tenders, price at budget ~28%, cheaper bid rejected ~14%): yellow, not red.
   A rejected cheaper bid turns red when the dearer winner cost >= 10% more. */
const WEAK = new Set(["T01", "T02", "T04", "T05", "T07", "T09", "T18", "T20", "A03", "C01"]);
const strong = (f) => !WEAK.has(f.rule) || (f.rule === "T20" && ((f.evidence || {}).premium || 0) >= 0.1);
const level = (s, flags) => { const hit = flags.filter((f) => s.codes.includes(f.rule)); return !hit.length ? 0 : hit.some(strong) ? 2 : 1; };

function signIcons(rules) {
  const fl = (rules || []).map((rule) => ({ rule }));
  const lit = SCHEMES.map((s) => [s, level(s, fl)]).filter(([, lv]) => lv);
  return lit.length ? `<span class="sign-icons">${lit.map(([s, lv]) => `<a class="lv${lv}" href="#/learn?s=${s.k}" title="${esc(LL(s.title) + (lv === 1 ? " — " + L("weak sign", "сул шинж") : ""))}">${s.ic}</a>`).join("")}</span>`
    : `<span class="sign-ok" title="${esc(L("Nothing unusual found", "Сэжигтэй зүйл илрээгүй"))}">✓</span>`;
}

function simpleSigns(flags, opts = {}) {
  const by = Object.fromEntries(SCHEMES.map((s) => [s.k, []]));
  (flags || []).forEach((f) => { const s = schemeOf(f.rule); if (s) by[s.k].push(f); });
  const lv = Object.fromEntries(SCHEMES.map((s) => [s.k, level(s, by[s.k])]));
  const nRed = SCHEMES.filter((s) => lv[s.k] === 2).length, nYel = SCHEMES.filter((s) => lv[s.k] === 1).length;
  const ST = { 2: "🔴 " + L("Look closer", "Анхаар"), 1: "🟡 " + L("A little", "Бага зэрэг"), 0: "🟢 " + L("Not seen", "Илрээгүй") };
  const tiles = SCHEMES.map((s) => `<a class="sign-tile lv${lv[s.k]}" href="#/learn?s=${s.k}">
      <span class="ic">${s.ic}</span><span class="nm">${LL(s.title)}</span><span class="st">${ST[lv[s.k]]}</span></a>`).join("");
  const summary = nRed
    ? L(`${nRed} of 6 need a closer look.`, `6-аас ${nRed} нь анхаарал татаж байна.`) + (nYel ? " " + L(`${nYel} more show a weak sign.`, `Мөн ${nYel} нь сул шинжтэй.`) : "")
    : nYel
      ? L(`Only weak signs (${nYel} of 6). These are common and usually harmless on their own.`,
          `Зөвхөн сул шинж илэрлээ (6-аас ${nYel}). Ийм зүйл түгээмэл бөгөөд ганцаараа ихэвчлэн хор хөнөөлгүй.`)
      : L("None of the 6 tricks was seen.", "6 заль аль нь ч илрээгүй.");
  const facts = (list) => {
    const seen = new Set(), out = [];
    if (!opts.links) {
      Object.entries(LOT_SUMMARY).forEach(([rule, txt]) => {
        const n = list.filter((f) => f.rule === rule).length;
        if (n > 1) { out.push(LL(txt).replace("{n}", n)); list = list.filter((f) => f.rule !== rule); }
      });
    }
    list.forEach((f) => {
      const txt = plainFact(f) + (opts.links && f.tender_code ? ` <span class="small">${tLink(f.tender_code)}</span>` : "");
      if (!seen.has(txt)) { seen.add(txt); out.push(txt); }
    });
    const more = out.length > 4 ? `<li class="muted">${L(`…and ${out.length - 4} more`, `…болон өөр ${out.length - 4}`)}</li>` : "";
    return out.slice(0, 4).map((x) => `<li>${x}</li>`).join("") + more;
  };
  const detail = SCHEMES.filter((s) => lv[s.k]).sort((a, b) => lv[b.k] - lv[a.k]).map((s) => `<div class="sign-box lv${lv[s.k]}">
      <div class="sign-head"><span class="ic">${s.ic}</span><div><h3>${LL(s.title)}</h3><div class="kid">“${LL(s.kid)}”</div></div></div>
      <ul class="sign-facts">${facts(by[s.k])}</ul>
      <div class="sign-ok-why">💡 ${L("Not always wrong:", "Энэ заавал буруу гэсэн үг биш:")} ${LL(s.ok)}</div></div>`).join("");
  return `<div class="card mt simple-signs">
    <div class="row"><h2 style="margin:0">${opts.title || L("We checked this tender for 6 tricks", "Энэ тендерт 6 заль байгаа эсэхийг шалгалаа")}</h2>
      <a class="right small" href="#/learn">${L("What are the 6 tricks?", "6 заль гэж юу вэ?")} ›</a></div>
    <p class="sign-sum lv${nRed ? 2 : nYel ? 1 : 0}">${summary}</p>
    <div class="sign-tiles">${tiles}</div>${detail}
    <p class="small muted mt">${L("These are signs worth asking about, not proof that someone did wrong.",
      "Эдгээр нь асууж тодруулах шинж тэмдэг бөгөөд хэн нэгэн буруу зүйл хийсний нотолгоо биш.")}</p></div>`;
}

async function viewLearn(v) {
  const p = qs(), focus = p.get("s");
  const stats = await api("/api/aud/signs").catch(() => []);
  const by = Object.fromEntries(stats.map((r) => [r.rule, r]));
  const card = (s) => {
    const rs = s.codes.map((c) => by[c]).filter(Boolean);
    const hits = rs.reduce((a, r) => a + (r.n || 0), 0);
    const ex = rs.filter((r) => r.example).sort((a, b) => b.tenders - a.tenders)[0];
    return `<div class="learn-card ${focus === s.k ? "focus" : ""}" id="s-${s.k}">
      <div class="big">${s.ic}</div><h2>${LL(s.title)}</h2>
      <p class="kid">${LL(s.kid)}</p>
      <div class="lvl"><b>${L("In a tender:", "Тендерт:")}</b> ${LL(s.adult)}</div>
      <div class="lvl ok">💡 <b>${L("Not always wrong:", "Энэ заавал буруу гэсэн үг биш:")}</b> ${LL(s.ok)}</div>
      <div class="lvl n">${hits ? L(`Noticed <b>${num(hits)}</b> times in our data.`, `Манай өгөгдөлд <b>${num(hits)}</b> удаа илэрчээ.`) : ""}
        ${ex ? `<br><a href="#/tender/${encodeURIComponent(ex.example)}">${L("See a real example", "Бодит жишээ үзэх")} › </a><span class="small muted">${esc((ex.example_name || "").slice(0, 70))}</span>` : ""}</div></div>`;
  };
  v.innerHTML = `<div class="learn">
    <h1>${L("How a fair tender works", "Шударга тендер ингэж явагдана")}</h1>
    <div class="steps">
      <div class="step"><div class="big">🏫</div><b>1.</b> ${L("A school needs something — desks, coal, food.", "Сургуульд юм хэрэгтэй — ширээ, нүүрс, хоол.")}</div>
      <div class="arrow">→</div>
      <div class="step"><div class="big">🏪🏪🏪</div><b>2.</b> ${L("Many companies say their price.", "Олон компани үнээ хэлнэ.")}</div>
      <div class="arrow">→</div>
      <div class="step"><div class="big">🏆</div><b>3.</b> ${L("The best and cheapest one wins.", "Хамгийн сайн, хямд нь ялна.")}</div>
      <div class="arrow">=</div>
      <div class="step good"><div class="big">💰</div>${L("Everyone's tax money is saved.", "Бүхний татварын мөнгө хэмнэгдэнэ.")}</div>
    </div>
    <h1 class="mt">${L("But sometimes there are 6 tricks", "Гэвч заримдаа 6 заль тохиолддог")}</h1>
    <p class="muted">${L("On every tender page we show which of these 6 we noticed, like a traffic light:",
      "Тендер бүрийн хуудсанд эдгээр 6-аас алийг нь анзаарсныг гэрлэн дохио шиг харуулна:")}</p>
    <div class="lights">
      <span>🟢 ${L("Not seen", "Илрээгүй")}</span>
      <span>🟡 ${L("A little — common, usually fine on its own", "Бага зэрэг — түгээмэл, ганцаараа ихэвчлэн зүгээр")}</span>
      <span>🔴 ${L("Look closer — worth asking about, not proof of guilt", "Анхаар — асууж тодруулах хэрэгтэй, буруутай гэсэн нотолгоо биш")}</span>
    </div>
    <div class="learn-grid">${SCHEMES.map(card).join("")}</div>
    <div class="card mt"><h2>${L("If you see a 🔴, what can you do?", "🔴 харвал юу хийж болох вэ?")}</h2>
      <ol class="todo">
        <li>❓ ${L("Ask the buying organisation in writing to explain.", "Захиалагч байгууллагаас бичгээр тайлбар хүснэ үү.")}</li>
        <li>📣 ${L("If you are a bidder: file a complaint with the Ministry of Finance procurement unit.",
          "Хэрэв та оролцогч бол Сангийн яамны худалдан авах ажиллагааны нэгжид гомдол гаргана уу.")}</li>
        <li>🛡 ${L("If you suspect corruption: report to the Independent Authority Against Corruption (iaac.mn).",
          "Авлига гэж сэжиглэвэл Авлигатай тэмцэх газарт мэдээлнэ үү (iaac.mn).")}</li>
      </ol></div></div>`;
  if (focus) setTimeout(() => { const el = $("#s-" + focus); if (el) el.scrollIntoView({ behavior: "smooth", block: "center" }); }, 50);
}
