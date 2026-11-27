"""Query services shared by the REST API, the investigation assistant and the report generator."""
import re

from data import jl, q, q1
from textnorm import norm_name, translit

BAND_SQL = """CASE WHEN {s} >= 80 THEN 'critical' WHEN {s} >= 60 THEN 'high' WHEN {s} >= 35 THEN 'medium' ELSE 'low' END"""


def band(s):
    s = s or 0
    return "critical" if s >= 80 else "high" if s >= 60 else "medium" if s >= 35 else "low"


def rules_map():
    return {r["code"]: r for r in q("SELECT * FROM a_rules")}


# ------------------------------------------------------------------ overview
def overview():
    k = q1("""SELECT count(DISTINCT tender_code) tenders, count(*) AS lots, sum(budget) FILTER (WHERE in_totals) budget_total,
                     count(DISTINCT agency_reg) agencies, min(publish_date) first_date, max(publish_date) last_date,
                     sum(lot_value) contract_value, count(*) FILTER (WHERE has_bidder_data) lots_with_bidders,
                     count(DISTINCT tender_code) FILTER (WHERE has_bidder_data) tenders_with_bidders
              FROM a_lot""")
    k.update(q1("SELECT count(*) companies, sum(lots_won) awards FROM a_company"))
    k.update(q1("""SELECT count(*) FILTER (WHERE score >= 35) flagged_tenders, count(*) FILTER (WHERE score >= 60) high_tenders,
                          sum(coalesce(value, 0)) FILTER (WHERE score >= 60) high_value FROM a_tender_score"""))
    k.update(q1("""SELECT count(*) FILTER (WHERE score >= 35) flagged_companies, count(*) FILTER (WHERE score >= 60) high_companies
                   FROM a_company_score"""))
    k.update(q1("SELECT count(*) FILTER (WHERE score >= 60) high_networks, count(*) networks FROM a_network"))
    k.update(q1("SELECT count(*) flags FROM a_flags"))
    k.update(q1("""SELECT sum(TRY_CAST(json_extract(evidence, '$.indicative_excess') AS DOUBLE)) indicative_excess,
                          sum(value) FILTER (WHERE rule = 'T11') linked_value,
                          sum(value) FILTER (WHERE rule = 'T01') single_bid_value,
                          sum(value) FILTER (WHERE rule = 'T20') rejected_premium, count(*) FILTER (WHERE rule = 'T19') identical_bids FROM a_flags"""))
    by_year = q(f"""SELECT year, {BAND_SQL.format(s='score')} band, count(*) n FROM a_tender_score
                    WHERE year BETWEEN 2020 AND 2026 GROUP BY ALL ORDER BY year""")
    trend = q("""SELECT pub_year AS year, count(DISTINCT tender_code) tenders, sum(budget) FILTER (WHERE in_totals) budget,
                        avg(CASE WHEN status IN ('Хүчингүй болгосон','Хүчингүй болсон','Цуцлагдсан','Амжилтгүй болсон') THEN 1.0 ELSE 0 END) cancel_rate,
                        avg(CASE WHEN method IN ('Шууд худалдан авалт','Гэрээ шууд байгуулах арга','Нэг эх үүсвэрээс худалдан авах арга') THEN 1.0 ELSE 0 END) direct_rate
                 FROM a_lot WHERE pub_year BETWEEN 2020 AND 2026 GROUP BY 1 ORDER BY 1""")
    monthly = q("""SELECT strftime(publish_date, '%Y-%m') AS month, count(*) AS lots,
                          avg(CASE WHEN bidder_count = 1 THEN 1.0 ELSE 0 END) single_rate, avg(bidder_count) avg_bidders,
                          median(price_ratio) median_ratio
                   FROM a_lot WHERE has_bidder_data AND status = 'Үр дүн гарсан' AND publish_date >= '2025-01-01'
                   GROUP BY 1 ORDER BY 1""")
    rules = q("""SELECT f.rule, r.name_en, r.name_mn, r.category, count(*) n, count(DISTINCT tender_code) tenders, sum(value) AS value
                 FROM a_flags f JOIN a_rules r ON r.code = f.rule GROUP BY ALL ORDER BY n DESC""")
    agencies = q("""SELECT agency_reg, agency, aimag, score, hhi, single_rate, cancel_rate, awards, award_value, tenders_all
                    FROM a_agency_score ORDER BY score DESC, award_value DESC NULLS LAST LIMIT 10""")
    networks = top_networks(8)
    tenders = q("""SELECT tender_code, tender_name, agency, score, rules, value, budget, year FROM a_tender_score
                   ORDER BY score DESC, value DESC NULLS LAST LIMIT 10""")
    meta = q1("SELECT * FROM a_meta")
    return dict(kpi=k, risk_by_year=by_year, trend=trend, monthly=monthly, rules=rules, top_agencies=agencies,
                top_networks=networks, top_tenders=tenders, meta=meta)


def top_networks(limit=20, offset=0):
    rows = q("""SELECT n.*, c.name top_name FROM a_network n LEFT JOIN a_company c ON c.reg = n.top_member
                WHERE n.co_bidding_pairs > 0 ORDER BY score DESC LIMIT ? OFFSET ?""", [limit, offset])
    for r in rows:
        r["members"] = q("""SELECT m.reg, c.name, c.lots_bid, c.lots_won, c.award_value, s.score
                            FROM a_network_member m LEFT JOIN a_company c USING (reg) LEFT JOIN a_company_score s USING (reg)
                            WHERE m.network_id = ? ORDER BY c.award_value DESC NULLS LAST LIMIT 40""", [r["network_id"]])
        r.pop("tenders", None)
    return rows


# ------------------------------------------------------------------ flags
FLAG_SELECT = """
SELECT f.flag_id, f.rule, r.name_en, r.name_mn, f.category, f.severity, f.evidence_group,
       round(CASE WHEN f.tender_code IS NOT NULL THEN coalesce(t.score, 0) ELSE 100 * f.weight * f.strength END, 1) AS score,
       f.tender_code, t.tender_name, f.lot_no, f.agency_reg, coalesce(t.agency, ag.agency) agency, f.regs, f.value,
       f.detected_at, coalesce(t.year, NULL) AS year, f.evidence, f.ref
FROM a_flags f JOIN a_rules r ON r.code = f.rule
LEFT JOIN a_tender_score t ON t.tender_code = f.tender_code
LEFT JOIN (SELECT agency_reg, any_value(agency) agency FROM a_agency_score GROUP BY 1) ag ON ag.agency_reg = f.agency_reg
"""


def flags(rule=None, category=None, severity=None, search=None, agency=None, year=None, reg=None, min_score=None,
          sort="score", order="desc", limit=50, offset=0, statuses=None):
    where, p = [], []
    if rule:
        where.append("f.rule IN (SELECT unnest(string_split(?, ',')))"); p.append(rule)
    if category:
        where.append("f.category = ?"); p.append(category)
    if severity:
        where.append("f.severity = ?"); p.append(severity)
    if agency:
        where.append("f.agency_reg = ?"); p.append(agency)
    if year:
        where.append("t.year = ?"); p.append(int(year))
    if reg:
        where.append("list_contains(string_split(f.regs, ';'), ?)"); p.append(reg)
    if search:
        where.append("(f.tender_code ILIKE ? OR t.tender_name ILIKE ? OR t.agency ILIKE ? OR f.regs ILIKE ? OR f.flag_id ILIKE ?)")
        p += [f"%{search}%"] * 5
    base = FLAG_SELECT + (" WHERE " + " AND ".join(where) if where else "")
    outer = []
    if min_score:
        outer.append(f"score >= {float(min_score)}")
    if statuses is not None:
        outer.append("flag_id IN (SELECT unnest(?::VARCHAR[]))")
        p.append(statuses)
    sql = f"SELECT * FROM ({base}) x" + (" WHERE " + " AND ".join(outer) if outer else "")
    total = q1(f"SELECT count(*) n, sum(value) AS value FROM ({sql}) y", p)
    sort_col = {"score": "score", "value": "value", "date": "detected_at", "rule": "rule", "tender": "tender_code"}.get(sort, "score")
    rows = q(f"{sql} ORDER BY {sort_col} {'ASC' if order == 'asc' else 'DESC'} NULLS LAST, value DESC NULLS LAST LIMIT ? OFFSET ?",
             p + [int(limit), int(offset)])
    names = company_names({r for x in rows for r in (x["regs"] or "").split(";") if r})
    for x in rows:
        x["companies"] = [{"reg": r, "name": names.get(r)} for r in (x["regs"] or "").split(";") if r]
        x["evidence"] = jl(x["evidence"], {})
        x["evidence_count"] = evidence_count(x)
        x["band"] = band(x["score"])
    return dict(total=total["n"], total_value=total["value"], rows=rows)


def evidence_count(f):
    e = f.get("evidence") or {}
    for k in ("pairs", "members", "cluster_tenders", "tenders", "sequence"):
        if isinstance(e.get(k), list):
            return len(e[k])
    return 1


def flag_detail(fid):
    r = q1(FLAG_SELECT + " WHERE f.flag_id = ?", [fid])
    if not r:
        return None
    r["evidence"] = jl(r["evidence"], {})
    r["rule_info"] = q1("SELECT * FROM a_rules WHERE code = ?", [r["rule"]])
    names = company_names(set((r["regs"] or "").split(";")) - {""})
    r["companies"] = [{"reg": x, "name": names.get(x)} for x in (r["regs"] or "").split(";") if x]
    r["source"] = source_rows(r.get("lot_no"), r.get("tender_code"))
    return r


def source_rows(lot_no=None, tender_code=None):
    """Lineage: original CSV file + row for the lot(s) behind a finding."""
    if lot_no:
        return q("SELECT lot_no, source_file, source_row FROM lots WHERE lot_no = ?", [lot_no])
    if tender_code:
        return q("SELECT lot_no, source_file, source_row FROM lots WHERE tender_code = ? ORDER BY lot_no LIMIT 50", [tender_code])
    return []


def company_names(regs):
    regs = [r for r in regs if r]
    if not regs:
        return {}
    rows = q("SELECT replace(recordId, 'mn-le-', '') reg, name FROM entities WHERE recordId IN (SELECT 'mn-le-' || unnest(?::VARCHAR[]))", [regs])
    return {r["reg"]: r["name"] for r in rows}


# ------------------------------------------------------------------ search
def search(term, limit=8):
    t = (term or "").strip()
    if len(t) < 2:
        return dict(companies=[], tenders=[], agencies=[], persons=[], registry=[])
    like = f"%{t}%"
    lat = f"%{translit(t)}%"
    nn = f"%{norm_name(t)}%"
    companies = q("""SELECT c.reg, c.name, c.lots_bid, c.lots_won, c.award_value, s.score FROM a_company c LEFT JOIN a_company_score s USING (reg)
                     WHERE c.reg = ? OR c.name ILIKE ? OR c.name_latin ILIKE ? OR c.name_norm ILIKE ? OR c.state_reg_no = ?
                     ORDER BY (c.reg = ?) DESC, c.lots_bid DESC LIMIT ?""", [t, like, lat, nn, t, t, limit])
    tenders = q("""SELECT tender_code, tender_name, agency, year, score FROM a_tender_score
                   WHERE tender_code ILIKE ? OR tender_name ILIKE ? ORDER BY score DESC LIMIT ?""", [like, like, limit])
    agencies = q("""SELECT agency_reg, agency, aimag, score, tenders_all FROM a_agency_score WHERE agency ILIKE ? OR agency_reg = ?
                    ORDER BY tenders_all DESC LIMIT ?""", [like, t, limit])
    persons = q("""SELECT person_id, any_value(person_name) person_name, count(DISTINCT reg) companies,
                          count(DISTINCT reg) FILTER (WHERE reg IN (SELECT reg FROM a_company)) bidders
                   FROM a_person_link WHERE person_name ILIKE ? GROUP BY person_id ORDER BY bidders DESC, companies DESC LIMIT ?""",
                [like, limit])
    registry = []
    if not companies:
        registry = q("""SELECT replace(recordId,'mn-le-','') reg, name, status, foundingDate FROM entities
                        WHERE name ILIKE ? OR registerNumber = ? LIMIT ?""", [like, t, limit])
    return dict(companies=companies, tenders=tenders, agencies=agencies, persons=persons, registry=registry)


# ------------------------------------------------------------------ company
def company(reg):
    c = q1("SELECT c.*, s.score, s.contributions, s.flagged_value FROM a_company c LEFT JOIN a_company_score s USING (reg) WHERE c.reg = ?", [reg])
    ent = q1("SELECT * FROM entities WHERE recordId = ?", ["mn-le-" + reg])
    if not c and not ent:
        return None
    out = dict(reg=reg, profile=c, registry=ent, band=band(c["score"]) if c else None)
    if c:
        c["contributions"] = jl(c["contributions"], [])
        rm = rules_map()
        for d in c["contributions"]:
            d["name_en"], d["name_mn"] = rm[d["rule"]]["name_en"], rm[d["rule"]]["name_mn"]
    out["persons"] = q("""SELECT person_id, person_name, string_agg(DISTINCT role_name, ', ') roles, any_value(position) AS position,
                                 (SELECT count(DISTINCT reg) FROM a_person_link p2 WHERE p2.person_id = p.person_id) other_companies
                          FROM a_person_link p WHERE reg = ? GROUP BY person_id, person_name ORDER BY other_companies DESC""", [reg])
    if not out["persons"]:  # company outside the procurement universe: fall back to the full registry
        out["persons"] = q("""SELECT r.interestedParty person_id, p.fullName person_name, string_agg(DISTINCT r.roleName, ', ') roles,
                                     any_value(r.positionName) AS position, NULL other_companies
                              FROM relationships r LEFT JOIN persons p ON p.recordId = r.interestedParty
                              WHERE r.subject = ? AND r.status = 'Идэвхтэй' GROUP BY ALL""", ["mn-le-" + reg])
    out["corporate"] = q("""SELECT r.interestedParty party, e.name, r.roleName AS role, r.subject
                            FROM relationships r LEFT JOIN entities e ON e.recordId = r.interestedParty
                            WHERE r.status = 'Идэвхтэй' AND r.interestedParty LIKE 'mn-le-%' AND r.subject = ?
                            UNION ALL
                            SELECT r.subject, e.name, 'owns: ' || r.roleName, r.subject FROM relationships r LEFT JOIN entities e ON e.recordId = r.subject
                            WHERE r.status = 'Идэвхтэй' AND r.interestedParty = ? LIMIT 100""", ["mn-le-" + reg, "mn-le-" + reg])
    out["links"] = q("""SELECT CASE WHEN reg_a = ? THEN reg_b ELSE reg_a END other, link_type, strength, detail, ref
                        FROM a_links WHERE reg_a = ? OR reg_b = ?""", [reg, reg, reg])
    nm = company_names({x["other"] for x in out["links"]})
    for x in out["links"]:
        x["other_name"] = nm.get(x["other"])
    out["bids"] = q("""SELECT b.tender_code, b.lot_no, b.is_winner, l.tender_name, l.agency, l.agency_reg, l.publish_date, l.budget,
                              l.lot_value, l.bidder_count, l.method, l.category, l.aimag, t.score
                       FROM bids b JOIN a_lot l USING (lot_no) LEFT JOIN a_tender_score t ON t.tender_code = b.tender_code
                       WHERE b.reg = ? ORDER BY l.publish_date DESC LIMIT 500""", [reg])
    out["agencies"] = q("""SELECT l.agency_reg, any_value(l.agency) agency, count(DISTINCT b.lot_no) bids,
                                  count(DISTINCT b.lot_no) FILTER (WHERE b.is_winner = 1) wins,
                                  sum(a.value) AS value FROM bids b JOIN a_lot l USING (lot_no)
                           LEFT JOIN a_award a ON a.lot_no = b.lot_no AND a.reg = b.reg
                           WHERE b.reg = ? GROUP BY 1 ORDER BY bids DESC""", [reg])
    out["pairs"] = q("""SELECT CASE WHEN reg_a = ? THEN reg_b ELSE reg_a END other, co_bids,
                               CASE WHEN reg_a = ? THEN a_wins ELSE b_wins END my_wins, CASE WHEN reg_a = ? THEN b_wins ELSE a_wins END their_wins,
                               neither_won, p_value, link_types, name_sim
                        FROM a_pairs WHERE reg_a = ? OR reg_b = ? ORDER BY co_bids DESC LIMIT 40""", [reg] * 5)
    nm = company_names({x["other"] for x in out["pairs"]})
    for x in out["pairs"]:
        x["other_name"] = nm.get(x["other"])
    out["flags"] = flags(reg=reg, limit=200)["rows"]
    out["network"] = q1("""SELECT n.network_id, n.size, n.score, n.co_bid_tenders FROM a_network_member m JOIN a_network n USING (network_id)
                           WHERE m.reg = ?""", [reg])
    out["bans"] = q("SELECT * FROM bans WHERE recordId = ?", ["mn-le-" + reg])
    out["capital"] = q("SELECT amount, currency, registeredDate, status FROM capital WHERE recordId = ? ORDER BY registeredDate DESC LIMIT 5", ["mn-le-" + reg])
    out["activities"] = q("SELECT code, name, status, licenseOrg, startDate FROM activities WHERE recordId = ? LIMIT 30", ["mn-le-" + reg])
    out["branches"] = q("SELECT branchName, address, phone, status FROM branches WHERE recordId = ?", ["mn-le-" + reg])
    return out


def person(pid):
    rows = q("""SELECT p.reg, p.role_name, p.position, e.name, e.status, c.lots_bid, c.lots_won, c.award_value, s.score
                FROM a_person_link p LEFT JOIN entities e ON e.recordId = 'mn-le-' || p.reg
                LEFT JOIN a_company c USING (reg) LEFT JOIN a_company_score s USING (reg)
                WHERE p.person_id = ? ORDER BY c.award_value DESC NULLS LAST""", [pid])
    info = q1("SELECT recordId person_id, fullName, nationality FROM persons WHERE recordId = ?", [pid])
    return dict(person=info, companies=rows)


# ------------------------------------------------------------------ tender
def tender(code):
    lots = q("SELECT * EXCLUDE (bidder_regs) FROM a_lot WHERE tender_code = ? ORDER BY lot_no", [code])
    if not lots:
        return None
    score = q1("SELECT * FROM a_tender_score WHERE tender_code = ?", [code])
    if score:
        score["contributions"] = jl(score.get("contributions"), {})
    bids = q("""SELECT b.lot_no, b.reg, coalesce(c.name, b.bidder_name) AS name, b.is_winner, b.bid_amount, b.bid_status, b.bid_comment,
                       b.match, l.budget, round(b.bid_amount / NULLIF(l.budget, 0), 4) AS bid_ratio
                FROM bids b JOIN a_lot l USING (lot_no) LEFT JOIN a_company c USING (reg)
                WHERE b.tender_code = ? ORDER BY b.lot_no, b.bid_amount NULLS LAST LIMIT 2000""", [code])
    bidders = q("""SELECT b.reg, c.name, max(b.is_winner) won, count(DISTINCT b.lot_no) AS lots, c.founding_date, c.reg_status, c.in_registry,
                          c.lots_bid total_bids, c.lots_won total_wins, s.score
                   FROM bids b LEFT JOIN a_company c USING (reg) LEFT JOIN a_company_score s USING (reg)
                   WHERE b.tender_code = ? GROUP BY ALL ORDER BY won DESC, c.name""", [code])
    regs = [b["reg"] for b in bidders]
    links = q("""SELECT * FROM a_links WHERE reg_a IN (SELECT unnest(?::VARCHAR[])) AND reg_b IN (SELECT unnest(?::VARCHAR[]))""", [regs, regs]) if regs else []
    portal = q("""SELECT invitationNumber, publishDate, receiveDate, openDate, actionDate, docStatusName, isElectronic, detail_url, fetched_at
                  FROM portal_lots WHERE tenderCode = ? ORDER BY invitationNumber""", [code])
    fl = q(FLAG_SELECT + " WHERE f.tender_code = ? ORDER BY f.weight DESC", [code])
    for f in fl:
        f["evidence"] = jl(f["evidence"], {})
    l0 = lots[0]
    timeline = [e for e in [
        {"date": l0.get("publish_date"), "event": "published"},
        {"date": l0.get("deadline_ts"), "event": "bid deadline"},
        {"date": l0.get("open_date"), "event": "bids opened"},
        {"date": (portal[0]["actionDate"] if portal else None), "event": "last portal action"},
        {"date": l0.get("first_contract_date"), "event": "contract signed"},
    ] if e["date"]]
    similar = q("""SELECT tender_code, tender_name, year, budget, score FROM a_tender_score
                   WHERE agency_reg = ? AND tender_code <> ? AND jaro_winkler_similarity(lower(tender_name), lower(?)) > 0.85
                   ORDER BY year DESC LIMIT 15""", [l0["agency_reg"], code, l0["tender_name"] or ""])
    return dict(code=code, lots=lots, score=score, bidders=bidders, bids=bids, links=links, portal=portal, flags=fl,
                timeline=sorted(timeline, key=lambda e: e["date"]), similar=similar,
                source=source_rows(None, code), band=band(score["score"] if score else 0))


# ------------------------------------------------------------------ graph
def graph(center, depth=1, include_cobid=True, max_nodes=220):
    """Ownership / management / co-bidding graph around a company (reg) or person (mn-person-...)."""
    nodes, edges = {}, []

    def add_company(reg, hop):
        if reg in nodes:
            return
        c = q1("""SELECT c.reg, coalesce(c.name, e.name) AS name, c.lots_bid, c.lots_won, c.award_value, s.score
                  FROM (SELECT ? reg) x LEFT JOIN a_company c USING (reg) LEFT JOIN a_company_score s USING (reg)
                  LEFT JOIN entities e ON e.recordId = 'mn-le-' || x.reg""", [reg])
        nodes[reg] = dict(id=reg, type="company", label=c["name"] or reg, bidder=c["lots_bid"] is not None,
                          bids=c["lots_bid"], wins=c["lots_won"], value=c["award_value"], score=c["score"], hop=hop)

    frontier = []
    if center.startswith("mn-person-"):
        p = q1("SELECT fullName FROM persons WHERE recordId = ?", [center])
        nodes[center] = dict(id=center, type="person", label=(p or {}).get("fullName") or center, hop=0)
        for r in q("SELECT DISTINCT reg, role_name FROM a_person_link WHERE person_id = ?", [center]):
            add_company(r["reg"], 1)
            edges.append(dict(source=center, target=r["reg"], type="role", label=r["role_name"], strength="verified"))
            frontier.append(r["reg"])
    else:
        add_company(center, 0)
        frontier = [center]
    for hop in range(depth):
        nxt = []
        for reg in frontier:
            if len(nodes) > max_nodes:
                break
            for r in q("""SELECT person_id, any_value(person_name) AS name, string_agg(DISTINCT role_name, ', ') roles
                          FROM a_person_link WHERE reg = ? GROUP BY person_id""", [reg]):
                pid = r["person_id"]
                if pid not in nodes:
                    nodes[pid] = dict(id=pid, type="person", label=r["name"], hop=hop + 1)
                edges.append(dict(source=pid, target=reg, type="role", label=r["roles"], strength="verified"))
                for o in q("""SELECT reg, string_agg(DISTINCT role_name, ', ') roles FROM a_person_link
                              WHERE person_id = ? AND reg <> ? GROUP BY reg LIMIT 25""", [pid, reg]):
                    if o["reg"] not in nodes:
                        add_company(o["reg"], hop + 1)
                        nxt.append(o["reg"])
                    edges.append(dict(source=pid, target=o["reg"], type="role", label=o["roles"], strength="verified"))
            for o in q("""SELECT replace(interestedParty,'mn-le-','') other, roleName AS role, 'up' dir FROM relationships
                          WHERE subject = ? AND status = 'Идэвхтэй' AND interestedParty LIKE 'mn-le-%'
                          UNION ALL SELECT replace(subject,'mn-le-',''), roleName, 'down' FROM relationships
                          WHERE interestedParty = ? AND status = 'Идэвхтэй' LIMIT 30""", ["mn-le-" + reg, "mn-le-" + reg]):
                if o["other"] not in nodes:
                    add_company(o["other"], hop + 1)
                    nxt.append(o["other"])
                s, t = (o["other"], reg) if o["dir"] == "up" else (reg, o["other"])
                edges.append(dict(source=s, target=t, type="owns", label=o["role"], strength="verified"))
            for o in q("""SELECT CASE WHEN reg_a = ? THEN reg_b ELSE reg_a END other, link_type, detail, strength FROM a_links
                          WHERE (reg_a = ? OR reg_b = ?) AND link_type IN ('shared_address','shared_phone','similar_name')""", [reg] * 3):
                if o["other"] not in nodes:
                    add_company(o["other"], hop + 1)
                edges.append(dict(source=reg, target=o["other"], type=o["link_type"], label=o["detail"], strength=o["strength"]))
        frontier = nxt
    if include_cobid:
        regs = [n for n, v in nodes.items() if v["type"] == "company"]
        for r in q("""SELECT reg_a, reg_b, co_bids, a_wins, b_wins FROM a_pairs
                      WHERE reg_a IN (SELECT unnest(?::VARCHAR[])) AND reg_b IN (SELECT unnest(?::VARCHAR[])) AND co_bids >= 1""", [regs, regs]):
            edges.append(dict(source=r["reg_a"], target=r["reg_b"], type="cobid",
                              label=f"co-bid {r['co_bids']} (wins {r['a_wins']}:{r['b_wins']})", strength="observed", weight=r["co_bids"]))
    seen, uniq = set(), []
    for e in edges:
        k = (e["source"], e["target"], e["type"])
        if k not in seen and e["source"] in nodes and e["target"] in nodes:
            seen.add(k)
            uniq.append(e)
    return dict(nodes=list(nodes.values()), edges=uniq)


# ------------------------------------------------------------------ bid rigging
def bidrigging():
    out = {}
    for code in ("P01", "P02", "P03", "P04", "P05", "P06", "T19", "T20", "T21"):
        rows = q(FLAG_SELECT + " WHERE f.rule = ? ORDER BY f.strength DESC, f.value DESC NULLS LAST LIMIT 150", [code])
        for r in rows:
            r["evidence"] = jl(r["evidence"], {})
        out[code] = rows
    linked = q(FLAG_SELECT + " WHERE f.rule IN ('T11','T12') ORDER BY f.strength DESC, f.value DESC NULLS LAST LIMIT 200")
    for r in linked:
        r["evidence"] = jl(r["evidence"], {})
    out["linked"] = linked
    out["matrix"] = pairs(min_co=3, limit=300)
    out["summary"] = q1("""SELECT count(*) pairs, count(*) FILTER (WHERE co_bids >= 3) repeat_pairs,
                                  count(*) FILTER (WHERE linked_verified = 1) linked_pairs,
                                  count(*) FILTER (WHERE linked_verified = 1 AND co_bids >= 1) linked_cobid_pairs,
                                  count(*) FILTER (WHERE p_value < 1e-4 AND co_bids >= 3) significant_pairs FROM a_pairs""")
    return out


def pairs(reg=None, min_co=1, linked_only=False, limit=200):
    where, p = ["co_bids >= ?"], [int(min_co)]
    if reg:
        where.append("(reg_a = ? OR reg_b = ?)"); p += [reg, reg]
    if linked_only:
        where.append("linked_verified = 1")
    rows = q(f"""SELECT reg_a, reg_b, co_bids, a_wins, b_wins, neither_won, agencies, bids_a, bids_b, wins_a_total, wins_b_total,
                        round(overlap_a, 3) overlap_a, round(overlap_b, 3) overlap_b, round(jaccard, 3) jaccard, p_value,
                        link_types, link_detail, linked_verified, name_sim, tenders
                 FROM a_pairs WHERE {' AND '.join(where)} ORDER BY linked_verified DESC, co_bids DESC, p_value LIMIT ?""", p + [int(limit)])
    nm = company_names({x for r in rows for x in (r["reg_a"], r["reg_b"])})
    for r in rows:
        r["name_a"], r["name_b"] = nm.get(r["reg_a"]), nm.get(r["reg_b"])
        r["tenders"] = (r["tenders"] or "").split(",")[:50]
    return rows


# ------------------------------------------------------------------ price intelligence
def price(category=None):
    cat_where = "AND category = ?" if category else ""
    p = [category] if category else []
    hist = q(f"""SELECT bidder_count > 1 competitive, least(floor(price_ratio * 20) / 20, 1.3) AS bin, count(*) n FROM a_lot
                 WHERE price_ratio BETWEEN 0.2 AND 1.5 AND bidder_count IS NOT NULL {cat_where} GROUP BY ALL ORDER BY bin""", p)
    by_cat = q("""SELECT category, count(*) n, median(price_ratio) median_ratio,
                         median(price_ratio) FILTER (WHERE bidder_count = 1) single_median,
                         median(price_ratio) FILTER (WHERE bidder_count > 1) competitive_median,
                         avg(CASE WHEN price_ratio BETWEEN 0.98 AND 1 THEN 1.0 ELSE 0 END) near_budget_share
                  FROM a_lot WHERE price_ratio BETWEEN 0.2 AND 1.5 GROUP BY 1 ORDER BY n DESC""")
    by_bidders = q(f"""SELECT least(bidder_count, 8) AS bidders, count(*) n, median(price_ratio) median_ratio, quantile_cont(price_ratio, 0.25) q1,
                              quantile_cont(price_ratio, 0.75) q3 FROM a_lot WHERE price_ratio BETWEEN 0.2 AND 1.5 AND bidder_count IS NOT NULL {cat_where}
                       GROUP BY 1 ORDER BY 1""", p)
    by_aimag = q(f"""SELECT aimag, count(*) n, median(price_ratio) median_ratio, avg(CASE WHEN bidder_count = 1 THEN 1.0 ELSE 0 END) single_rate
                     FROM a_lot WHERE price_ratio BETWEEN 0.2 AND 1.5 AND aimag IS NOT NULL {cat_where} GROUP BY 1 HAVING n >= 15 ORDER BY median_ratio DESC""", p)
    by_method = q(f"""SELECT method, count(*) n, median(price_ratio) median_ratio FROM a_lot WHERE price_ratio BETWEEN 0.2 AND 1.5 {cat_where}
                      GROUP BY 1 HAVING n >= 10 ORDER BY n DESC""", p)
    by_agency = q(f"""SELECT agency_reg, any_value(agency) agency, count(*) n, median(price_ratio) median_ratio,
                             avg(CASE WHEN price_ratio BETWEEN 0.98 AND 1 THEN 1.0 ELSE 0 END) near_budget_share, sum(lot_value) AS value
                      FROM a_lot WHERE price_ratio BETWEEN 0.2 AND 1.5 {cat_where} GROUP BY 1 HAVING n >= 8 ORDER BY near_budget_share DESC, n DESC LIMIT 40""", p)
    by_supplier = q(f"""SELECT a.reg, c.name, count(*) n, median(a.price_ratio) median_ratio, sum(a.value) AS value,
                               avg(CASE WHEN a.price_ratio BETWEEN 0.98 AND 1 THEN 1.0 ELSE 0 END) near_budget_share
                        FROM a_award a LEFT JOIN a_company c USING (reg) WHERE a.price_ratio BETWEEN 0.2 AND 1.5 {cat_where.replace('category', 'a.category')}
                        GROUP BY ALL HAVING n >= 5 ORDER BY near_budget_share DESC, n DESC LIMIT 40""", p)
    over = q(f"""SELECT tender_code, lot_no, tender_name, agency, category, budget, contract_amount, price_ratio, bidder_count
                 FROM a_lot WHERE price_ratio > 1.05 AND price_ratio < 20 {cat_where} ORDER BY contract_amount - sum_budget DESC LIMIT 30""", p)
    repeated = q(f"""SELECT agency_reg, any_value(agency) agency, category, budget, count(DISTINCT tender_code) tenders,
                            min(publish_date) AS first, max(publish_date) AS last, list(DISTINCT tender_code)[:10] codes
                     FROM a_lot WHERE budget >= 10e6 {cat_where} GROUP BY agency_reg, category, budget
                     HAVING count(DISTINCT tender_code) >= 4 ORDER BY tenders DESC LIMIT 40""", p)
    years = q(f"""SELECT pub_year AS year, category, median(budget) median_budget, count(*) n FROM a_lot
                  WHERE pub_year BETWEEN 2020 AND 2026 AND budget > 0 {cat_where} GROUP BY ALL ORDER BY 1""", p)
    baseline = q("SELECT * FROM a_price_baseline")
    return dict(hist=hist, by_category=by_cat, by_bidders=by_bidders, by_aimag=by_aimag, by_method=by_method, by_agency=by_agency,
                by_supplier=by_supplier, over_budget=over, repeated_budgets=repeated, budget_by_year=years, baseline=baseline)


# ------------------------------------------------------------------ agencies & geography
def agencies(sort="score", search=None, limit=100, offset=0):
    col = {"score": "score", "hhi": "hhi", "single": "single_rate", "cancel": "cancel_rate", "value": "award_value",
           "tenders": "tenders_all"}.get(sort, "score")
    where, p = "", []
    if search:
        where, p = "WHERE agency ILIKE ? OR aimag ILIKE ?", [f"%{search}%"] * 2
    rows = q(f"""SELECT agency_reg, agency, aimag, governor, score, hhi, top_share, top_reg, single_rate, lots_bd, cancel_rate, complaint_rate,
                        awards, award_value, suppliers, lots_all, tenders_all, coalesce(bt.b, budget_all) AS budget_all, n_flags, contributions
                 FROM a_agency_score LEFT JOIN (SELECT agency_reg, sum(budget) FILTER (WHERE in_totals) b FROM a_lot GROUP BY 1) bt USING (agency_reg) {where} ORDER BY {col} DESC NULLS LAST LIMIT ? OFFSET ?""", p + [limit, offset])
    nm = company_names({r["top_reg"] for r in rows if r["top_reg"]})
    for r in rows:
        r["contributions"] = jl(r["contributions"], [])
        r["top_name"] = nm.get(r["top_reg"])
        r["band"] = band(r["score"])
    total = q1(f"SELECT count(*) n FROM a_agency_score {where}", p)["n"]
    return dict(total=total, rows=rows)


def agency(reg):
    a = q1("SELECT * FROM a_agency_score WHERE agency_reg = ?", [reg])
    if not a:
        return None
    a["contributions"] = jl(a["contributions"], [])
    suppliers = q("""SELECT a.reg, c.name, count(*) awards, sum(a.value) AS value, s.score FROM a_award a LEFT JOIN a_company c USING (reg)
                     LEFT JOIN a_company_score s USING (reg) WHERE a.agency_reg = ? GROUP BY ALL ORDER BY value DESC NULLS LAST LIMIT 30""", [reg])
    years = q("""SELECT pub_year AS year, count(DISTINCT tender_code) tenders, sum(budget) FILTER (WHERE in_totals) budget, sum(lot_value) AS value,
                        avg(CASE WHEN bidder_count = 1 THEN 1.0 END) single_rate FROM a_lot WHERE agency_reg = ? GROUP BY 1 ORDER BY 1""", [reg])
    methods = q("SELECT method, count(*) n, sum(budget) FILTER (WHERE in_totals) budget FROM a_lot WHERE agency_reg = ? GROUP BY 1 ORDER BY n DESC", [reg])
    rules = q("""SELECT f.rule, r.name_en, r.name_mn, count(*) n, sum(f.value) AS value FROM a_flags f JOIN a_rules r ON r.code = f.rule
                 WHERE f.agency_reg = ? GROUP BY ALL ORDER BY n DESC""", [reg])
    tenders = q("""SELECT tender_code, tender_name, year, score, rules, value, budget FROM a_tender_score WHERE agency_reg = ?
                   ORDER BY score DESC, year DESC LIMIT 100""", [reg])
    linked = q("""SELECT f.tender_code, f.regs, f.value FROM a_flags f WHERE f.agency_reg = ? AND f.rule IN ('T11', 'T15')""", [reg])
    return dict(agency=a, suppliers=suppliers, years=years, methods=methods, rules=rules, tenders=tenders, linked=linked, band=band(a["score"]))


UB_DISTRICTS = ["Багануур дүүрэг", "Багахангай дүүрэг", "Баянгол дүүрэг", "Баянзүрх дүүрэг", "Налайх дүүрэг",
                "Сонгинохайрхан дүүрэг", "Сүхбаатар дүүрэг", "Хан-Уул дүүрэг", "Чингэлтэй дүүрэг"]


def geo(level="aimag", aimag=None):
    if level == "soum":
        rows = q("""SELECT l.soum AS name, count(DISTINCT l.tender_code) tenders, sum(l.budget) FILTER (WHERE l.in_totals) budget, sum(l.lot_value) AS value,
                           avg(CASE WHEN l.bidder_count = 1 THEN 1.0 END) single_rate, avg(t.score) avg_score,
                           count(DISTINCT l.tender_code) FILTER (WHERE t.score >= 60) high_tenders
                    FROM a_lot l LEFT JOIN a_tender_score t USING (tender_code) WHERE l.aimag = ? AND l.soum IS NOT NULL
                    GROUP BY 1 ORDER BY tenders DESC""", [aimag])
        return dict(level="soum", aimag=aimag, rows=rows)
    rows = q("""SELECT l.aimag AS name, count(DISTINCT l.tender_code) tenders, sum(l.budget) FILTER (WHERE l.in_totals) budget, sum(l.lot_value) AS value,
                       avg(CASE WHEN l.bidder_count = 1 THEN 1.0 END) single_rate, avg(t.score) avg_score,
                       count(DISTINCT l.tender_code) FILTER (WHERE t.score >= 60) high_tenders,
                       count(DISTINCT l.tender_code) FILTER (WHERE t.score >= 35) flagged_tenders,
                       count(DISTINCT l.agency_reg) agencies
                FROM a_lot l LEFT JOIN a_tender_score t USING (tender_code) WHERE l.aimag IS NOT NULL GROUP BY 1 ORDER BY tenders DESC""")
    return dict(level="aimag", rows=rows)


# ------------------------------------------------------------------ methodology & data quality
def methodology():
    rules = q("""SELECT r.*, count(f.flag_id) n_flags FROM a_rules r LEFT JOIN a_flags f ON f.rule = r.code GROUP BY ALL ORDER BY r.code""")
    coverage = q("""SELECT source_file, count(*) AS lots, count(DISTINCT tender_code) tenders,
                           count(*) FILTER (WHERE bidder_regs IS NOT NULL) with_bidders, count(*) FILTER (WHERE winner_regs IS NOT NULL) with_winner,
                           count(*) FILTER (WHERE contract_amount > 0) with_contract_value, min(publish_date) AS first, max(publish_date) AS last
                    FROM lots GROUP BY 1 ORDER BY 1""")
    fields = q("""SELECT 'budget' field, avg(CASE WHEN budget IS NOT NULL THEN 1.0 ELSE 0 END) filled FROM lots
                  UNION ALL SELECT 'bidder list', avg(CASE WHEN bidder_regs IS NOT NULL THEN 1.0 ELSE 0 END) FROM lots
                  UNION ALL SELECT 'winner', avg(CASE WHEN winner_regs IS NOT NULL THEN 1.0 ELSE 0 END) FROM lots
                  UNION ALL SELECT 'contract amount', avg(CASE WHEN contract_amount IS NOT NULL THEN 1.0 ELSE 0 END) FROM lots
                  UNION ALL SELECT 'contract date', avg(CASE WHEN contract_dates IS NOT NULL THEN 1.0 ELSE 0 END) FROM lots
                  UNION ALL SELECT 'economic class', avg(CASE WHEN econ_class IS NOT NULL THEN 1.0 ELSE 0 END) FROM lots
                  UNION ALL SELECT 'soum/district', avg(CASE WHEN soum IS NOT NULL THEN 1.0 ELSE 0 END) FROM lots
                  UNION ALL SELECT 'bid security', avg(CASE WHEN bid_security IS NOT NULL THEN 1.0 ELSE 0 END) FROM lots""")
    match = q1("""SELECT count(*) bidders, count(*) FILTER (WHERE in_registry) in_registry FROM a_company""")
    windows = q("SELECT * FROM a_window_baseline ORDER BY n DESC")
    baseline = q("SELECT * FROM a_price_baseline")
    links = q("SELECT link_type, strength, count(*) n FROM a_links GROUP BY ALL ORDER BY n DESC")
    meta = q1("SELECT * FROM a_meta")
    ingest = q1("SELECT * FROM ingest_meta")
    return dict(rules=rules, coverage=coverage, fields=fields, match=match, windows=windows, baseline=baseline, links=links,
                meta=meta, ingest=ingest)


REG_RE = re.compile(r"\b(\d{7})\b")
