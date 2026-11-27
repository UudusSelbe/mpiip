"""Investigation assistant.

Default mode is deterministic: the question is routed (Mongolian or English keywords) to a fixed,
parameterised query over the analysis tables, and the answer is composed only from the rows returned.
Optional Claude mode (MPIIP_ASSISTANT=claude + Anthropic credentials) lets Claude choose among the same
read-only tools; it still only sees tool results, never writes, and every figure comes from the tools.
"""
import json
import os
import re

from data import jl, q, q1
import services as S

CYR = re.compile(r"[а-яөүё]", re.I)
YEAR = re.compile(r"\b(20[12]\d)\b")
REG = re.compile(r"\b(\d{7})\b")


def lang_of(text):
    return "mn" if CYR.search(text or "") else "en"


def fmt_mnt(v):
    if v is None:
        return "—"
    v = float(v)
    if abs(v) >= 1e9:
        return f"{v / 1e9:,.2f} bn MNT"
    if abs(v) >= 1e6:
        return f"{v / 1e6:,.1f} M MNT"
    return f"{v:,.0f} MNT"


def T(lang, en, mn):
    return mn if lang == "mn" else en


BASE_LIMITS = {
    "en": ["Bidders, winners and bid amounts cover 2019-2024; 2026 has bidders and contract values without bid amounts; 2025 bidder data is almost absent.",
           "For 2019-2024 the contract value is the winning bid amount, not the signed contract value.",
           "Flags are risk indicators for investigation, not findings of corruption."],
    "mn": ["Оролцогч, ялагч, үнийн санал 2019-2024 онд бий; 2026 онд оролцогч, гэрээний дүн (үнийн саналгүй); 2025 оны өгөгдөл бараг байхгүй.",
           "2019-2024 онд гэрээний дүн нь ялагчийн үнийн санал (гэрээний бодит дүн биш).",
           "Тэмдэглэгээ нь шалгах шаардлагатай эрсдэлийн шинж тэмдэг бөгөөд авлигын дүгнэлт биш."],
}


def res(lang, intent, answer, rows=None, columns=None, link=None, extra_limits=(), source=""):
    tenders = sorted({r.get("tender_code") for r in rows or [] if r.get("tender_code")})[:50]
    regs = set()
    for r in rows or []:
        for k in ("reg", "reg_a", "reg_b", "winner", "regs"):
            v = r.get(k)
            if isinstance(v, str):
                regs.update(x for x in v.split(";") if REG.fullmatch(x or ""))
    return dict(mode="rules", lang=lang, intent=intent, answer=answer, rows=rows or [], columns=columns or [],
                refs=dict(tenders=tenders, companies=sorted(regs)[:50]), link=link,
                limitations=list(extra_limits) + BASE_LIMITS[lang], source=source)


# ------------------------------------------------------------------ intents
def i_linked(lang, text, year=None):
    rows = q(S.FLAG_SELECT + " WHERE f.rule = 'T11' ORDER BY f.strength DESC, f.value DESC NULLS LAST LIMIT 25")
    out = []
    for r in rows:
        e = jl(r["evidence"], {})
        p = e.get("pairs", [{}])[0]
        lk = (p.get("links") or [{}])[0]
        out.append(dict(tender_code=r["tender_code"], agency=r["agency"], reg_a=p.get("a"), name_a=p.get("a_name"), reg_b=p.get("b"),
                        name_b=p.get("b_name"), connection=lk.get("detail"), winner_involved=p.get("winner_involved"), value=r["value"]))
    tot = q1("SELECT count(*) n, count(DISTINCT agency_reg) ag, sum(value) v FROM a_flags WHERE rule='T11'")
    ans = T(lang,
            f"{tot['n']} tenders had at least two competing bidders that share an active owner, manager, board member or corporate parent in the company registry "
            f"(across {tot['ag']} agencies, awarded value {fmt_mnt(tot['v'])}). The strongest cases, where the linked company also won, are listed first.",
            f"{tot['n']} тендерт улсын бүртгэлээр нийтлэг эзэмшигч, удирдлага, ТУЗ-ийн гишүүн эсвэл толгой компанитай хоёр ба түүнээс дээш оролцогч өрсөлдсөн "
            f"({tot['ag']} захиалагч, гэрээний дүн {fmt_mnt(tot['v'])}). Холбоотой компани ялсан тохиолдлуудыг эхэнд жагсаав.")
    return res(lang, "linked_bidders", ans, out, ["tender_code", "agency", "name_a", "name_b", "connection", "winner_involved", "value"],
               link="#/bidrigging?tab=linked", source="a_flags rule T11 (a_links: shared_person / corporate)",
               extra_limits=[T(lang, "Persons are matched by the registry's pseudonymous person ID, never by name.",
                               "Хүмүүсийг нэрээр бус бүртгэлийн нууцлагдсан ID-аар тулгасан.")])


def i_networks(lang, text, year=None):
    rows = S.top_networks(15)
    out = [dict(network_id=r["network_id"], size=r["size"], co_bid_tenders=r["co_bid_tenders"], score=r["score"], award_value=r["award_value"],
                top_member=r["top_name"], members=", ".join((m["name"] or m["reg"]) for m in r["members"][:6])) for r in rows]
    ans = T(lang, f"Top {len(out)} company networks (companies joined by verified registry links) ranked by network risk. "
                  f"The highest is {out[0]['network_id']} with {out[0]['size']} companies whose members bid against each other in {out[0]['co_bid_tenders']} tenders.",
            f"Бүртгэлээр батлагдсан холбоотой компаниудын {len(out)} сүлжээг эрсдэлээр эрэмбэлэв. Хамгийн өндөр нь {out[0]['network_id']}: "
            f"{out[0]['size']} компани, гишүүд нь хоорондоо {out[0]['co_bid_tenders']} тендерт өрсөлдсөн.") if out else T(lang, "No networks found.", "Сүлжээ олдсонгүй.")
    return res(lang, "networks", ans, out, ["network_id", "size", "co_bid_tenders", "score", "award_value", "top_member", "members"],
               link="#/network", source="a_network, a_network_member")


def i_agency_linked(lang, text, year=None):
    rows = q("""SELECT f.agency_reg, any_value(t.agency) agency, count(DISTINCT f.tender_code) linked_tenders, sum(f.value) AS value,
                       count(DISTINCT f.tender_code) FILTER (WHERE f.strength = 1.0) winner_linked
                FROM a_flags f LEFT JOIN a_tender_score t USING (tender_code) WHERE f.rule IN ('T11', 'T15')
                GROUP BY 1 ORDER BY linked_tenders DESC, value DESC NULLS LAST LIMIT 20""")
    ans = T(lang, f"Agencies ranked by the number of tenders where connected companies competed (T11) or a bidder was linked to the agency itself (T15). "
                  f"{rows[0]['agency']} leads with {rows[0]['linked_tenders']} such tenders." if rows else "None found.",
            f"Холбоотой компаниуд өрсөлдсөн (T11) эсвэл оролцогч нь захиалагчтай холбоотой (T15) тендерийн тоогоор эрэмбэлсэн захиалагчид. "
            f"Тэргүүлэгч: {rows[0]['agency']} – {rows[0]['linked_tenders']} тендер." if rows else "Олдсонгүй.")
    return res(lang, "agency_linked", ans, rows, ["agency", "linked_tenders", "winner_linked", "value"], link="#/agencies", source="a_flags T11/T15 by agency")


def i_rotation(lang, text, year=None):
    rows = q(S.FLAG_SELECT + " WHERE f.rule = 'P02' ORDER BY f.strength DESC, f.value DESC NULLS LAST LIMIT 20")
    out = []
    for r in rows:
        e = jl(r["evidence"], {})
        out.append(dict(flag_id=r["flag_id"], members=", ".join(f"{m.get('name') or m['reg']} ({m['wins']})" for m in e.get("members", [])),
                        tenders=e.get("tenders"), alternation=e.get("alternation"), group_win_share=e.get("group_win_share"),
                        linked=e.get("linked"), value=r["value"], regs=r["regs"]))
    n_p02 = q1("SELECT count(*) n FROM a_flags WHERE rule='P02'")["n"]
    ans = T(lang, f"{n_p02} company groups repeatedly bid together and share the wins among themselves "
                  "(>=80% of their shared tenders won inside the group). Alternation close to 1 means the winner changes almost every time.",
            f"{n_p02} бүлэг компани байнга хамт оролцож, ялалтаа хооронд нь хуваасан "
            "(хамтарсан тендерийн 80%-иас дээшийг бүлэг дотроо ялсан). Ээлжлэлт 1-д ойр бол ялагч бараг бүр солигддог.")
    return res(lang, "rotation", ans, out, ["members", "tenders", "alternation", "group_win_share", "linked", "value"],
               link="#/bidrigging?tab=P02", source="a_flags rule P02",
               extra_limits=[T(lang, "Small regional markets with few suppliers can produce the same pattern legitimately.",
                               "Нийлүүлэгч цөөтэй бүс нутагт энэ хэв маяг хууль ёсоор ч үүсч болно.")])


def i_similar_prices(lang, text, year=None):
    rows = []
    for r in q(S.FLAG_SELECT + " WHERE f.rule IN ('T19', 'T21') ORDER BY f.rule, f.value DESC NULLS LAST LIMIT 40"):
        e = jl(r["evidence"], {})
        bids = sorted(e.get("bids", []), key=lambda x: x.get("bid_amount") or 0)
        rows.append(dict(rule=r["rule"], tender_code=r["tender_code"], lot_no=r["lot_no"], agency=r["agency"], regs=r["regs"],
                         bids="; ".join(f"{x['reg']}: {x['bid_amount']:,.0f}" for x in bids[:6]), spread=e.get("spread"), value=r["value"]))
    n = q1("SELECT count(*) FILTER (WHERE rule='T19') a, count(*) FILTER (WHERE rule='T21') b FROM a_flags")
    ans = T(lang, f"{n['a']} lots received identical bid amounts from different companies (T19) and {n['b']} lots had 3+ bids within 1% of each other (T21). "
                  "Bid amounts come from the 2019-2024 bid-level results; 2026 has no per-bidder amounts.",
            f"{n['a']} багцад өөр компаниуд яг ижил үнийн санал ирүүлсэн (T19), {n['b']} багцад 3+ санал хоорондоо 1%-иас бага зөрүүтэй (T21). "
            "Үнийн санал 2019-2024 оны оролцогч бүрийн өгөгдлөөс; 2026 онд оролцогч бүрийн үнэ байхгүй.")
    return res(lang, "similar_prices", ans, rows, ["rule", "tender_code", "agency", "bids", "spread", "value"],
               link="#/flags?rule=T19,T21", source="a_flags T19/T21 (bids.bid_amount)",
               extra_limits=[T(lang, "Identical prices can come from catalogue/regulated prices or bids copied from the published budget.",
                               "Ижил үнэ нь каталог/зохицуулалттай үнэ эсвэл төсвийг хуулсан саналаас үүсч болно.")])


def i_lose_to(lang, text, year=None):
    rows = []
    for code in ("P04", "P01"):
        for r in q(S.FLAG_SELECT + " WHERE f.rule = ? ORDER BY f.strength DESC LIMIT 20", [code]):
            e = jl(r["evidence"], {})
            rows.append(dict(rule=code, loser=e.get("loser_name") or e.get("cover_name"), loser_reg=e.get("loser") or e.get("cover"),
                             winner=e.get("beneficiary_name") or e.get("preferred_name"), winner_reg=e.get("beneficiary") or e.get("preferred"),
                             times=e.get("losses_to_beneficiary") or e.get("preferred_wins"), co_bids=e.get("co_bids") or e.get("bids"),
                             linked=e.get("linked"), regs=r["regs"]))
    ans = T(lang, f"{len(rows)} company pairs where one company repeatedly loses to the same competitor: P04 = never won anywhere and >=50% of losses to one winner; "
                  "P01 = the pair met >=3 times, one side won >=75% and the other has at most one win anywhere.",
            f"Нэг компани нэг өрсөлдөгчдөө байнга ялагддаг {len(rows)} хос: P04 = хаана ч ялаагүй, ялагдлын 50%+ нэг ялагчид; "
            "P01 = 3+ удаа таарч, нэг тал нь 75%+ ялсан, нөгөө нь бүхэлдээ 1-ээс илүүгүй ялалттай.")
    return res(lang, "lose_to", ans, rows, ["rule", "loser", "winner", "times", "co_bids", "linked"], link="#/bidrigging?tab=P04", source="a_flags P01, P04")


def i_new_companies(lang, text, year=None):
    rows = q("""SELECT f.tender_code, c.name, f.regs reg, f.value, json_extract_string(f.evidence, '$.company_age_days') age_days,
                       json_extract_string(f.evidence, '$.founded') founded, t.agency
                FROM a_flags f LEFT JOIN a_company c ON c.reg = f.regs LEFT JOIN a_tender_score t USING (tender_code)
                WHERE f.rule = 'T13' ORDER BY f.value DESC NULLS LAST LIMIT 25""")
    ans = T(lang, f"Awards to companies founded less than a year before the tender, largest first. The largest is {rows[0]['name']} "
                  f"({fmt_mnt(rows[0]['value'])}, company age {rows[0]['age_days']} days)." if rows else "None found.",
            f"Тендер зарлахаас өмнө нэг жил хүрэхгүй хугацаанд байгуулагдсан компанид олгосон гэрээ (их дүнгээс). Хамгийн том нь {rows[0]['name']} "
            f"({fmt_mnt(rows[0]['value'])}, {rows[0]['age_days']} хоногтой)." if rows else "Олдсонгүй.")
    return res(lang, "new_companies", ans, rows, ["tender_code", "name", "founded", "age_days", "value", "agency"], link="#/flags?rule=T13",
               source="a_flags rule T13", extra_limits=[T(lang, "A new company is not suspicious by itself; check whether it is a subsidiary of an experienced firm.",
                                                           "Шинэ компани дангаараа сэжигтэй биш; туршлагатай компанийн охин компани эсэхийг шалгана уу.")])


def i_year(lang, text, year=None):
    y = int(year or 2025)
    rows = q("""SELECT f.rule, r.name_en, r.name_mn, count(*) n, count(DISTINCT f.tender_code) tenders, sum(f.value) AS value
                FROM a_flags f JOIN a_rules r ON r.code = f.rule JOIN a_tender_score t USING (tender_code)
                WHERE t.year = ? GROUP BY ALL ORDER BY n DESC""", [y])
    top = q("""SELECT tender_code, tender_name, agency, score, rules, value FROM a_tender_score WHERE year = ? ORDER BY score DESC LIMIT 15""", [y])
    for r in rows:
        r["name"] = r["name_mn"] if lang == "mn" else r["name_en"]
    ans = T(lang, f"Procurement anomalies for tenders published in {y}: {sum(r['n'] for r in rows)} flags across {len(rows)} rule types. "
                  f"Highest-risk tender: {top[0]['tender_code']} ({top[0]['agency']}, score {top[0]['score']})." if top else f"No flags for {y}.",
            f"{y} онд нийтлэгдсэн тендерийн зөрчлийн шинж: {len(rows)} төрлийн {sum(r['n'] for r in rows)} тэмдэглэгээ. "
            f"Хамгийн өндөр эрсдэлтэй: {top[0]['tender_code']} ({top[0]['agency']}, оноо {top[0]['score']})." if top else f"{y} онд тэмдэглэгээ алга.")
    out = res(lang, "year", ans, top, ["tender_code", "tender_name", "agency", "score", "rules", "value"], link=f"#/flags?year={y}", source="a_flags x a_tender_score")
    out["summary"] = rows
    if y < 2025:
        out["limitations"].insert(0, T(lang, f"{y} has no bidder or winner data, so only procedural rules (windows, cancellations, splitting, methods) apply.",
                                       f"{y} онд оролцогч/ялагчийн өгөгдөл байхгүй тул зөвхөн журмын дүрмүүд (хугацаа, хүчингүй, хуваалт, арга) хэрэглэгдэнэ."))
    return out


def i_explain(lang, text, year=None, reg=None):
    reg = reg or find_company(text)
    if not reg:
        return res(lang, "explain", T(lang, "Which company? Include its 7-digit registration number or name.",
                                      "Аль компани вэ? 7 оронтой регистр эсвэл нэрийг бичнэ үү."))
    c = S.company(reg)
    if not c or not c["profile"]:
        return res(lang, "explain", T(lang, f"Company {reg} did not bid in tenders with bidder data, so it has no procurement risk score.",
                                      f"{reg} компани оролцогчийн өгөгдөлтэй тендерт оролцоогүй тул эрсдэлийн оноо байхгүй."))
    p = c["profile"]
    rows = [dict(rule=d["rule"], name=d["name_mn"] if lang == "mn" else d["name_en"], hits=d["hits"], points=round(100 * d["points"], 1))
            for d in sorted(p["contributions"], key=lambda d: -d["points"])]
    ans = T(lang, f"{p['name']} ({reg}) scores {p['score']}/100 ({S.band(p['score'])}). It bid in {p['tenders_bid']} tenders and won {p['tenders_won']} "
                  f"({fmt_mnt(p['award_value'])}). The score combines {len(rows)} rules; within one evidence group only the strongest counts, "
                  f"and groups combine as 1 - Π(1 - points). Largest contributors: " + "; ".join(f"{r['rule']} {r['name']} ×{r['hits']} (+{r['points']})" for r in rows[:4]) + ".",
            f"{p['name']} ({reg}) – {p['score']}/100 ({S.band(p['score'])}). {p['tenders_bid']} тендерт оролцож {p['tenders_won']}-д ялсан "
            f"({fmt_mnt(p['award_value'])}). Оноо {len(rows)} дүрмээс бүрдэнэ; нэг нотлох бүлэгт хамгийн хүчтэй нь л тооцогдож, бүлгүүд 1 - Π(1 - оноо) томъёогоор нийлнэ. "
            "Гол хувь нэмэр: " + "; ".join(f"{r['rule']} {r['name']} ×{r['hits']} (+{r['points']})" for r in rows[:4]) + ".")
    out = res(lang, "explain", ans, rows, ["rule", "name", "hits", "points"], link=f"#/company/{reg}", source="a_company_score.contributions")
    out["refs"]["companies"] = [reg]
    return out


def i_single(lang, text, year=None):
    rows = q("""SELECT agency, lots_bd AS lots, round(single_rate, 3) single_rate, award_value, score FROM a_agency_score
                WHERE lots_bd >= 10 ORDER BY single_rate DESC LIMIT 20""")
    nat = q1("SELECT nat_single_rate FROM a_meta")["nat_single_rate"]
    ans = T(lang, f"Nationally {nat:.1%} of completed lots with bidder data had a single bidder. Agencies with the highest single-bid rate (>=10 lots):",
            f"Улсын хэмжээнд оролцогчийн өгөгдөлтэй дууссан багцын {nat:.1%} нь ганц оролцогчтой. Ганц оролцогчийн хувь хамгийн өндөр захиалагчид (10+ багц):")
    return res(lang, "single_bid", ans, rows, ["agency", "lots", "single_rate", "award_value", "score"], link="#/agencies?sort=single", source="a_agency_score")


def i_rule(code):
    def f(lang, text, year=None):
        info = q1("SELECT * FROM a_rules WHERE code = ?", [code])
        rows = q(S.FLAG_SELECT + " WHERE f.rule = ? ORDER BY f.strength DESC, f.value DESC NULLS LAST LIMIT 25", [code])
        n = q1("SELECT count(*) n, sum(value) v FROM a_flags WHERE rule = ?", [code])
        out = [dict(flag_id=r["flag_id"], tender_code=r["tender_code"], agency=r["agency"], regs=r["regs"], value=r["value"], score=r["score"],
                    evidence=json.dumps(jl(r["evidence"], {}), ensure_ascii=False)[:220]) for r in rows]
        ans = T(lang, f"{info['name_en']}: {n['n']} flags (value {fmt_mnt(n['v'])}). Rule: {info['logic']}",
                f"{info['name_mn']}: {n['n']} тэмдэглэгээ (дүн {fmt_mnt(n['v'])}). Дүрэм: {info['logic']}")
        return res(lang, code, ans, out, ["flag_id", "tender_code", "agency", "regs", "value", "score", "evidence"], link=f"#/flags?rule={code}",
                   source=f"a_flags rule {code}", extra_limits=[T(lang, "Alternative explanation: " + info["alternative"], "Өөр тайлбар: " + info["alternative"])])
    return f


def i_top_companies(lang, text, year=None):
    rows = q("""SELECT s.reg, c.name, s.score, c.tenders_bid, c.tenders_won, c.award_value FROM a_company_score s JOIN a_company c USING (reg)
                ORDER BY s.score DESC LIMIT 20""")
    ans = T(lang, "Companies with the highest procurement risk scores (explainable, not a probability of corruption):",
            "Худалдан авалтын эрсдэлийн оноо хамгийн өндөр компаниуд (тайлбарлагдах оноо, авлигын магадлал биш):")
    return res(lang, "top_companies", ans, rows, ["reg", "name", "score", "tenders_bid", "tenders_won", "award_value"], link="#/companies", source="a_company_score")


def i_top_tenders(lang, text, year=None):
    where = "WHERE year = ?" if year else ""
    rows = q(f"SELECT tender_code, tender_name, agency, year, score, rules, value FROM a_tender_score {where} ORDER BY score DESC, value DESC NULLS LAST LIMIT 20",
             [int(year)] if year else [])
    ans = T(lang, "Highest-risk tenders:", "Эрсдэл хамгийн өндөр тендерүүд:")
    return res(lang, "top_tenders", ans, rows, ["tender_code", "tender_name", "agency", "year", "score", "rules", "value"], link="#/flags", source="a_tender_score")


def i_company(lang, text, year=None, reg=None):
    return i_explain(lang, text, year, reg)


def find_company(text):
    m = REG.search(text or "")
    if m:
        return m.group(1)
    # longest company name contained in the question
    words = [w for w in re.findall(r"[\wөүё-]{4,}", text.lower())]
    for w in sorted(words, key=len, reverse=True):
        r = q1("SELECT reg FROM a_company WHERE lower(name) = ? OR lower(name) LIKE ? ORDER BY lots_bid DESC LIMIT 1", [w, w + " %"])
        if r:
            return r["reg"]
    return None


INTENTS = [
    # (keywords any-of, handler) checked in order
    (("why", "explain", "яагаад", "тайлбарла", "шалтгаан"), i_explain),
    (("rotation", "taking turns", "turns", "ээлж"), i_rotation),
    (("similar bid", "identical", "similar price", "ижил үн", "төстэй үн", "давхц"), i_similar_prices),
    (("lose", "loses", "losing", "ялагд"), i_lose_to),
    (("newly", "new compan", "recently registered", "шинээр", "шинэ компан", "шинэ байгуул"), i_new_companies),
    (("agenc", "захиалагч", "байгууллага") , None),  # resolved below with linked keywords
    (("network", "сүлжээ"), i_networks),
    (("related", "own related", "linked", "connected", "common owner", "shared owner", "холбоотой", "өөрийн", "нийтлэг эзэмш"), i_linked),
    (("anomal", "зөрчил", "гажуудал", "сэжигтэй", "онд", " in 20"), i_year),
    (("single bid", "single-bid", "one bidder", "ганц"), i_single),
    (("split", "хуваа"), i_rule("T06")),
    (("cover", "халхавч"), i_rule("P01")),
    (("shadow", "сүүдэр"), i_rule("P03")),
    (("conflict", "insider", "ашиг сонирхол", "дотоод"), i_rule("T15")),
    (("ban", "restriction", "хориг"), i_rule("T14")),
    (("concentration", "hhi", "төвлөрөл"), i_rule("A01")),
    (("short window", "deadline", "хугацаа богино"), i_rule("T04")),
    (("cancel", "хүчингүй"), i_rule("T07")),
    (("complaint", "гомдол"), i_rule("T08")),
    (("near budget", "close to budget", "төсөвт ойр", "budget utilization"), i_rule("T02")),
    (("company", "companies", "компани"), i_top_companies),
    (("tender", "тендер"), i_top_tenders),
]


def answer_rules(text):
    lang = lang_of(text)
    tl = (text or "").lower()
    ym = YEAR.search(tl)
    year = ym.group(1) if ym else None
    agency_q = any(k in tl for k in ("agenc", "захиалагч", "байгууллага"))
    linked_q = any(k in tl for k in ("related", "linked", "connected", "холбоотой"))
    if agency_q and linked_q:
        return i_agency_linked(lang, text, year)
    if REG.search(tl) and not any(k in tl for k in ("anomal", "зөрчил")):
        return i_company(lang, text, year, REG.search(tl).group(1))
    for keys, fn in INTENTS:
        if fn and any(k in tl for k in keys):
            if fn is i_year and not year:
                continue
            return fn(lang, text, year)
    if year:
        return i_year(lang, text, year)
    reg = find_company(text)
    if reg:
        return i_company(lang, text, year, reg)
    hits = S.search(text)
    if any(hits.values()):
        out = res(lang, "search", T(lang, "I could not map the question to an analysis; here are matching records.",
                                    "Асуултыг шинжилгээтэй холбож чадсангүй; тохирох бичлэгүүд:"),
                  hits["companies"] + hits["tenders"], ["reg", "name", "tender_code", "tender_name", "score"], source="search")
        return out
    return res(lang, "help", T(lang, "Try: 'Which companies compete against their own related companies?', 'Find bid rotation', "
                                     "'Which new companies won large contracts?', 'Anomalies in 2025', 'Why is 5375185 high risk?'",
                               "Жишээ: 'Өөрийн холбоотой компанитайгаа өрсөлдсөн компаниуд?', 'Ялалтыг ээлжилсэн тохиолдол', "
                               "'Шинээр байгуулагдсан компаниуд том гэрээ авсан уу?', '2025 оны зөрчил', '5375185 яагаад өндөр эрсдэлтэй вэ?'"))


# ------------------------------------------------------------------ optional Claude mode
TOOLS = [
    {"name": "ask_analysis", "description": "Run one of the platform's fixed forensic analyses by describing it in a short question "
     "(e.g. 'linked bidders', 'bid rotation', 'new companies', 'anomalies in 2025', 'single bid agencies', 'why is 5375185 high risk'). "
     "Returns rows from the analysis database.",
     "input_schema": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"], "additionalProperties": False}},
    {"name": "get_company", "description": "Profile, risk contributions, links and bid history of a company by 7-digit registration number.",
     "input_schema": {"type": "object", "properties": {"reg": {"type": "string"}}, "required": ["reg"], "additionalProperties": False}},
    {"name": "get_tender", "description": "Lots, bidders, flags and timeline of a tender by tender code (e.g. 'ТБ/20260202232').",
     "input_schema": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"], "additionalProperties": False}},
    {"name": "search", "description": "Search companies, tenders, agencies and persons by name or code.",
     "input_schema": {"type": "object", "properties": {"term": {"type": "string"}}, "required": ["term"], "additionalProperties": False}},
]

SYSTEM = """You are the investigation assistant of the Mongolian Procurement Integrity Intelligence Platform.
Answer only from tool results; never invent tender codes, registration numbers or amounts. Cite tender codes and company
registration numbers for every claim, state the rule codes behind each finding, give alternative explanations and data
limitations, and remember that flags are risk indicators, not proof. Per-bidder bid amounts cover 2019-2024; 2026 has bidder
lists and contract values without bid amounts; 2025 bidder data is almost absent. Answer in the language of the question (Mongolian or English)."""


def _tool(name, args):
    if name == "ask_analysis":
        r = answer_rules(args["question"])
        return json.dumps({k: r[k] for k in ("answer", "rows", "limitations", "source")}, ensure_ascii=False, default=str)[:30000]
    if name == "get_company":
        c = S.company(args["reg"])
        if not c:
            return "not found"
        c = {k: c[k] for k in ("profile", "persons", "links", "pairs", "flags", "network")}
        c["flags"] = c["flags"][:30]
        return json.dumps(c, ensure_ascii=False, default=str)[:30000]
    if name == "get_tender":
        t = S.tender(args["code"])
        return json.dumps(t, ensure_ascii=False, default=str)[:30000] if t else "not found"
    if name == "search":
        return json.dumps(S.search(args["term"]), ensure_ascii=False, default=str)
    return "unknown tool"


def answer_claude(text):
    import anthropic

    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": text}]
    used = []
    for _ in range(8):
        resp = client.beta.messages.create(
            model=os.environ.get("MPIIP_MODEL", "claude-opus-5-5"), max_tokens=16000, system=SYSTEM, tools=TOOLS, messages=messages,
            thinking={"type": "adaptive"}, output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"], extra_body={"fallbacks": "default"})
        if resp.stop_reason == "refusal":
            return None
        if resp.stop_reason != "tool_use":
            txt = "\n".join(b.text for b in resp.content if b.type == "text")
            base = answer_rules(text)  # deterministic rows alongside the narrative, for traceability
            base.update(mode="claude", answer=txt, tools_used=used)
            return base
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                used.append({"tool": b.name, "input": b.input})
                try:
                    out = _tool(b.name, dict(b.input))
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
                except Exception as e:  # noqa: BLE001
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": f"Error: {e}", "is_error": True})
        messages.append({"role": "user", "content": results})
    return None


def answer(text):
    if os.environ.get("MPIIP_ASSISTANT") == "claude":
        try:
            r = answer_claude(text)
            if r:
                return r
        except Exception as e:  # noqa: BLE001  - fall back to deterministic mode, report why
            out = answer_rules(text)
            out["limitations"].insert(0, f"Claude mode unavailable ({type(e).__name__}); deterministic answer shown.")
            return out
    return answer_rules(text)
