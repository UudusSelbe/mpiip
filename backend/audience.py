"""Audience views for suppliers, buyers and citizens. Plain facts only — no risk scores."""
from data import jl, q, q1
from services import company_names

REASON_SQL = """CASE
  WHEN r LIKE '%татвар%' THEN 'tax_debt'
  WHEN r LIKE '%даатгал%' THEN 'social_insurance'
  WHEN r LIKE '%баталгаа%' THEN 'bid_security'
  WHEN r LIKE '%туршлага%' OR r LIKE '%санхүү%' OR r LIKE '%чадавх%' THEN 'experience_finance'
  WHEN r LIKE '%үнийн санал өндөр%' OR r LIKE '%үнэ өндөр%' OR r LIKE '%төсвөөс%' OR r LIKE '%өндөр үнэ%' THEN 'price_high'
  WHEN r LIKE '%зөвшөөрөл%' THEN 'licence'
  WHEN r LIKE '%техникийн%' OR r LIKE '%тодорхойлолт%' THEN 'technical_spec'
  WHEN r LIKE '%шаардлага%' OR r LIKE '%нийцээгүй%' OR r LIKE '%нийцсэн%' THEN 'non_compliant'
  WHEN r LIKE '%шалгараагүй%' THEN 'not_selected'
  WHEN r LIKE '%хууль%' OR r LIKE '%тбонөх%' OR r LIKE '%заалт%' OR regexp_matches(r, '[0-9]+[.][0-9]') THEN 'law_citation_only'
  WHEN r = '' THEN 'no_reason'
  ELSE 'other' END"""

SOUM_MAP = "(SELECT agency_reg, aimag, mode(soum) AS soum FROM a_lot WHERE soum IS NOT NULL GROUP BY 1, 2)"


def agency_facts(reg):
    """For suppliers: how competitive is this buyer, who wins, at what price level, and why bids get rejected."""
    a = q1("""SELECT agency_reg, any_value(agency) AS agency, any_value(aimag) AS aimag, count(DISTINCT tender_code) AS tenders,
                     count(DISTINCT tender_code) FILTER (WHERE has_bidder_data) AS tenders_bd,
                     avg(bidder_count) FILTER (WHERE has_bidder_data) AS avg_bidders,
                     avg(CASE WHEN bidder_count = 1 THEN 1.0 ELSE 0 END) FILTER (WHERE has_bidder_data) AS single_share,
                     median(price_ratio) FILTER (WHERE price_ratio BETWEEN 0.2 AND 1.5) AS median_ratio,
                     sum(budget) FILTER (WHERE in_totals) AS budget, min(publish_date) AS first, max(publish_date) AS last
              FROM a_lot WHERE agency_reg = ? GROUP BY 1""", [reg])
    if not a:
        return None
    nat = q1("""SELECT avg(bidder_count) AS avg_bidders, avg(CASE WHEN bidder_count = 1 THEN 1.0 ELSE 0 END) AS single_share,
                       median(price_ratio) FILTER (WHERE price_ratio BETWEEN 0.2 AND 1.5) AS median_ratio FROM a_lot WHERE has_bidder_data""")
    years = q("""SELECT pub_year AS year, count(DISTINCT tender_code) AS tenders, avg(bidder_count) FILTER (WHERE has_bidder_data) AS avg_bidders,
                        sum(lot_value) AS value FROM a_lot WHERE agency_reg = ? AND pub_year BETWEEN 2019 AND 2026 GROUP BY 1 ORDER BY 1""", [reg])
    winners = q("""WITH w AS (SELECT reg, count(DISTINCT lot_no) AS wins, sum(value) AS value FROM a_award WHERE agency_reg = ? GROUP BY 1),
                   t AS (SELECT sum(wins) AS tw, sum(value) AS tv FROM w)
                   SELECT w.reg, c.name, w.wins, w.value, w.wins / t.tw AS win_share, w.value / NULLIF(t.tv, 0) AS value_share
                   FROM w CROSS JOIN t LEFT JOIN a_company c ON c.reg = w.reg ORDER BY w.wins DESC LIMIT 15""", [reg])
    reasons = q(f"""WITH x AS (SELECT lower(coalesce(b.bid_comment, '')) AS r FROM bids b JOIN a_lot l USING (lot_no)
                               WHERE l.agency_reg = ? AND b.bid_status = 'Хасагдсан')
                    SELECT {REASON_SQL} AS reason, count(*) AS n FROM x GROUP BY 1 ORDER BY n DESC""", [reg])
    rej = q1("""SELECT count(*) FILTER (WHERE b.bid_status = 'Хасагдсан') AS rejected, count(*) FILTER (WHERE b.bid_status IS NOT NULL) AS bids
                FROM bids b JOIN a_lot l USING (lot_no) WHERE l.agency_reg = ?""", [reg])
    nat_rej = q1("""SELECT avg(CASE WHEN bid_status = 'Хасагдсан' THEN 1.0 ELSE 0 END) AS share FROM bids WHERE bid_status IS NOT NULL""")
    cheaper = q1("SELECT count(*) AS n, sum(value) AS v FROM a_flags WHERE rule = 'T20' AND agency_reg = ?", [reg])
    examples = q("""SELECT b.lot_no, l.tender_code, coalesce(l.lot_name, l.tender_name) AS what, b.reg, coalesce(c.name, b.bidder_name) AS name,
                           b.bid_amount, b.bid_comment
                    FROM bids b JOIN a_lot l USING (lot_no) LEFT JOIN a_company c USING (reg)
                    WHERE l.agency_reg = ? AND b.bid_status = 'Хасагдсан' AND b.bid_comment IS NOT NULL
                    ORDER BY l.publish_date DESC LIMIT 25""", [reg])
    recent = q("""SELECT tender_code, any_value(tender_name) AS tender_name, min(publish_date) AS published, sum(budget) FILTER (WHERE in_totals) AS budget,
                         any_value(status) AS status, max(bidder_count) AS bidders, any_value(method) AS method
                  FROM a_lot WHERE agency_reg = ? GROUP BY 1 ORDER BY published DESC LIMIT 25""", [reg])
    return dict(agency=a, national=nat, years=years, winners=winners, reasons=reasons, rejections=rej, national_reject_share=nat_rej["share"],
                cheaper_rejected=cheaper, examples=examples, recent=recent)


def check_bidders(regs=None, tender=None):
    """For buyers: facts about a set of bidders and the connections between them (registry + past competition)."""
    if tender:
        regs = [r["reg"] for r in q("SELECT DISTINCT reg FROM bids WHERE tender_code = ? ORDER BY reg", [tender])]
    regs = list(dict.fromkeys(r.strip() for r in (regs or []) if r and r.strip()))
    total = len(regs)
    regs = regs[:150]
    if not regs:
        return dict(companies=[], links=[], history=[], shared_persons=[], price_patterns=[], tender=tender)
    comps = q("""SELECT x.reg, coalesce(c.name, e.name) AS name, e.foundingDate::DATE AS founded, e.status AS reg_status,
                        (e.recordId IS NOT NULL) AS in_registry, c.tenders_bid, c.tenders_won, c.award_value, c.agencies_won,
                        (SELECT count(*) FROM bans b WHERE b.recordId = 'mn-le-' || x.reg AND b.status <> 'Цуцалсан') AS active_bans,
                        e.registeredAddress AS address
                 FROM (SELECT unnest(?::VARCHAR[]) AS reg) x LEFT JOIN a_company c USING (reg) LEFT JOIN entities e ON e.recordId = 'mn-le-' || x.reg""", [regs])
    links = q("""SELECT reg_a, reg_b, link_type, strength, detail, ref FROM a_links
                 WHERE reg_a IN (SELECT unnest(?::VARCHAR[])) AND reg_b IN (SELECT unnest(?::VARCHAR[]))
                 ORDER BY strength DESC, link_type""", [regs, regs])
    hist = q("""SELECT reg_a, reg_b, co_bids, a_wins, b_wins, neither_won FROM a_pairs
                WHERE reg_a IN (SELECT unnest(?::VARCHAR[])) AND reg_b IN (SELECT unnest(?::VARCHAR[])) ORDER BY co_bids DESC""", [regs, regs])
    price = q("""SELECT f.rule, f.regs, f.evidence FROM a_flags f WHERE f.rule IN ('P05', 'P06')
                 AND list_has_all(?::VARCHAR[], string_split(f.regs, ';'))""", [regs])
    for p in price:
        p["evidence"] = jl(p["evidence"], {})
    persons = q("""SELECT person_id, any_value(person_name) AS person_name, list(DISTINCT reg) AS regs, string_agg(DISTINCT role_name, ', ') AS roles
                   FROM a_person_link WHERE reg IN (SELECT unnest(?::VARCHAR[])) GROUP BY person_id HAVING count(DISTINCT reg) >= 2""", [regs])
    groups = {}
    for l in links:
        if l["link_type"] == "common_parent":
            groups.setdefault(l["ref"], set()).update([l["reg_a"], l["reg_b"]])
    pn = company_names(set(groups))
    parents = [dict(parent=k, name=pn.get(k), regs=sorted(v)) for k, v in groups.items()]
    return dict(companies=comps, links=links, history=hist, price_patterns=price, shared_persons=persons, parents=parents, tender=tender, total=total)


def local_view(aimag=None, soum=None, year=None, text=None, limit=60, offset=0):
    """For citizens: what was bought in my province / district, from whom, for how much."""
    where, p = ["1=1"], []
    if aimag:
        where.append("l.aimag = ?"); p.append(aimag)
    if soum:
        where.append("coalesce(l.soum, sm.soum) = ?"); p.append(soum)
    if year:
        where.append("l.pub_year = ?"); p.append(int(year))
    if text:
        where.append("(l.tender_name ILIKE ? OR l.lot_name ILIKE ? OR l.agency ILIKE ?)"); p += [f"%{text}%"] * 3
    w = " AND ".join(where)
    # one row per purchase: result sub-lots where they exist, invitation rows otherwise
    base = f"""FROM a_lot l LEFT JOIN {SOUM_MAP} sm USING (agency_reg, aimag)
               WHERE {w} AND (l.lot_source = 'tender_results' OR l.in_totals)
                 AND NOT (l.lot_source = 'invitations' AND l.tender_code IN (SELECT tender_code FROM a_lot WHERE lot_source = 'tender_results'))"""
    summary = q1(f"""SELECT count(DISTINCT l.tender_code) AS tenders, count(*) AS purchases, sum(l.budget) AS budget, sum(l.lot_value) AS paid,
                            count(DISTINCT l.agency_reg) AS agencies, avg(l.bidder_count) FILTER (WHERE l.has_bidder_data) AS avg_bidders {base}""", p)
    rows = q(f"""SELECT l.lot_no, l.tender_code, coalesce(l.lot_name, l.tender_name) AS what, l.agency, l.agency_reg, coalesce(l.soum, sm.soum) AS soum,
                        l.publish_date, l.budget, l.lot_value AS paid, l.bidder_count, l.winner_regs, l.status
                 {base} ORDER BY l.publish_date DESC NULLS LAST LIMIT ? OFFSET ?""", p + [int(limit), int(offset)])
    names = company_names({x.strip() for r in rows for x in (r["winner_regs"] or "").replace(",", ";").split(";") if x.strip()})
    codes = list({r["tender_code"] for r in rows if r["tender_code"]})
    rules = {x["tender_code"]: x["rules"] for x in q(f"""SELECT tender_code, list(DISTINCT rule) AS rules FROM a_flags
                                                        WHERE tender_code IN ({",".join("?" * len(codes))}) GROUP BY 1""", codes)} if codes else {}
    for r in rows:
        r["winners"] = [{"reg": x.strip(), "name": names.get(x.strip())} for x in (r.pop("winner_regs") or "").replace(",", ";").split(";") if x.strip()]
        r["rules"] = rules.get(r["tender_code"], [])
    top = q(f"""SELECT a.reg, c.name, count(DISTINCT a.lot_no) AS wins, sum(a.value) AS value
                FROM a_award a JOIN a_lot l USING (lot_no) LEFT JOIN a_company c ON c.reg = a.reg LEFT JOIN {SOUM_MAP} sm ON sm.agency_reg = l.agency_reg AND sm.aimag = l.aimag
                WHERE {w} GROUP BY ALL ORDER BY value DESC NULLS LAST LIMIT 10""", p)
    agencies = q(f"""SELECT l.agency_reg, any_value(l.agency) AS agency, count(DISTINCT l.tender_code) AS tenders, sum(l.lot_value) AS paid
                     {base} GROUP BY 1 ORDER BY tenders DESC LIMIT 15""", p)
    return dict(summary=summary, rows=rows, top_suppliers=top, agencies=agencies)


_SIGNS = None


def signs():
    """Per rule: how often it appears and one real example tender (largest value, most recent first)."""
    global _SIGNS
    if _SIGNS is None:
        _SIGNS = q("""WITH f AS (SELECT rule, tender_code, value, row_number() OVER (PARTITION BY rule ORDER BY value DESC NULLS LAST, tender_code DESC) AS rn
                                 FROM a_flags WHERE tender_code IS NOT NULL)
                      SELECT r.code AS rule, (SELECT count(*) FROM a_flags x WHERE x.rule = r.code) AS n,
                             (SELECT count(DISTINCT tender_code) FROM a_flags x WHERE x.rule = r.code) AS tenders,
                             (SELECT tender_code FROM f WHERE f.rule = r.code AND rn = 1) AS example,
                             (SELECT any_value(tender_name) FROM a_lot l WHERE l.tender_code = (SELECT tender_code FROM f WHERE f.rule = r.code AND rn = 1)) AS example_name
                      FROM a_rules r ORDER BY r.code""")
    return _SIGNS


def places():
    return q(f"""SELECT l.aimag, list(DISTINCT coalesce(l.soum, sm.soum) ORDER BY coalesce(l.soum, sm.soum))
                        FILTER (WHERE coalesce(l.soum, sm.soum) IS NOT NULL) AS soums
                 FROM a_lot l LEFT JOIN {SOUM_MAP} sm USING (agency_reg, aimag) WHERE l.aimag IS NOT NULL GROUP BY 1 ORDER BY 1""")
