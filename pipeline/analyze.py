"""MPIIP forensic detection engine.

Reads the ingested DuckDB database, builds entity / relationship / pair tables, runs the red-flag
rules and the transparent risk scoring. All outputs are tables prefixed with a_ in the same DB.
Every flag carries the source keys (lot_no, tender_code, registration numbers, relationship ids)
needed to trace it back to the original CSV rows.
"""
import json
import math
import os
import sys
import time
from collections import defaultdict
from itertools import combinations

import duckdb
import networkx as nx
import numpy as np
import pandas as pd
from scipy.stats import binomtest, hypergeom

sys.path.insert(0, os.path.dirname(__file__))
from textnorm import address_is_specific, norm_address, norm_name, translit, trigram_sim  # noqa: E402
from rules import RULES  # noqa: E402

DB = os.environ.get("MPIIP_DB", os.path.join(os.path.dirname(__file__), "..", "data", "mpiip.duckdb"))
RUN_DATE = time.strftime("%Y-%m-%d")
ACTIVE = "Идэвхтэй"
PERSON_ROLES = ("shareholderOrMember", "beneficialOwner", "executive", "governingBody", "founder")
PLACEHOLDER_PERSONS = ("Хувьцаа Олон Нийт", "- Бусад", "Бусад", "")
CANCELLED = ("Хүчингүй болгосон", "Хүчингүй болсон", "Цуцлагдсан", "Амжилтгүй болсон")
DIRECT_METHODS = ("Шууд худалдан авалт", "Гэрээ шууд байгуулах арга", "Нэг эх үүсвэрээс худалдан авах арга")
COMPARISON = "Харьцуулалтын арга"
DONE = ("Үр дүн гарсан", "Дууссан")
AGENCY_SIDE = {"T04", "T05", "T06", "T07", "T08", "T09", "T10"}
# empirical comparison-method ceilings (budget distribution cliff, see methodology)
CMP_THRESHOLD = {"Ажил": 160e6, "Бараа": 110e6, "Үйлчилгээ": 110e6}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def put(con, name, df):
    con.register("_tmp", df)
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _tmp")
    con.unregister("_tmp")


def main():
    con = duckdb.connect(DB)
    con.execute("SET preserve_insertion_order=false")

    # ------------------------------------------------------------------ rule catalogue
    put(con, "a_rules", pd.DataFrame(RULES))
    W = {r["code"]: r for r in RULES}

    # ------------------------------------------------------------------ lot enrichment
    log("lot enrichment")
    con.execute(f"""
    CREATE OR REPLACE TABLE a_lot AS
    WITH base AS (
      SELECT l.*,
        CASE WHEN winner_regs IS NULL THEN 0 ELSE len(string_split(replace(winner_regs, ',', ';'), ';')) END AS n_winners,
        date_diff('day', publish_date, deadline_ts) AS window_days,
        year(publish_date) AS pub_year
      FROM lots l),
    grp AS (  -- identical contract amount repeated on several lots of one tender = one shared contract value
      SELECT tender_code, contract_amount, winner_regs, count(*) AS n_same, sum(budget) AS sum_budget
      FROM base WHERE contract_amount > 0 AND contract_source = 'contract' GROUP BY ALL)
    SELECT b.*, g.n_same, g.sum_budget,
      CASE WHEN b.contract_amount > 0 AND b.contract_source = 'winning_bid' THEN b.contract_amount
           WHEN b.contract_amount > 0 THEN
        CASE WHEN g.sum_budget > 0 THEN b.contract_amount * b.budget / g.sum_budget ELSE b.contract_amount / g.n_same END END AS lot_value,
      CASE WHEN b.contract_amount > 0 AND b.contract_source = 'winning_bid' AND b.n_winners = 1 AND b.budget > 0 THEN b.contract_amount / b.budget
           WHEN b.contract_amount > 0 AND g.sum_budget > 0 AND b.n_winners = 1 THEN b.contract_amount / g.sum_budget END AS price_ratio,
      (b.bidder_regs IS NOT NULL) AS has_bidder_data
    FROM base b LEFT JOIN grp g
      ON g.tender_code = b.tender_code AND g.contract_amount = b.contract_amount AND g.winner_regs = b.winner_regs
    """)
    # bidding-window baseline per method (5th percentile of completed lots)
    con.execute("""CREATE OR REPLACE TABLE a_window_baseline AS
        SELECT method, quantile_cont(window_days, 0.05) AS p05, median(window_days) AS p50, count(*) AS n
        FROM a_lot WHERE status IN ('Үр дүн гарсан', 'Дууссан') AND window_days BETWEEN 0 AND 365 GROUP BY 1""")

    # ------------------------------------------------------------------ awards (lot x winner)
    con.execute("""
    CREATE OR REPLACE TABLE a_award AS
    SELECT b.lot_no, b.tender_code, b.reg, l.agency_reg, l.agency, l.category, l.method, l.aimag, l.publish_date,
           l.budget / NULLIF(l.n_winners, 0) AS budget_share, l.lot_value / NULLIF(l.n_winners, 0) AS value,
           l.n_winners, l.bidder_count, l.price_ratio
    FROM bids b JOIN a_lot l USING (lot_no) WHERE b.is_winner = 1""")

    # ------------------------------------------------------------------ companies
    log("companies")
    con.execute("""
    CREATE OR REPLACE TABLE a_company_base AS
    WITH b AS (
      SELECT reg, count(DISTINCT lot_no) AS lots_bid, count(DISTINCT tender_code) AS tenders_bid,
             count(DISTINCT CASE WHEN is_winner = 1 THEN lot_no END) AS lots_won,
             count(DISTINCT CASE WHEN is_winner = 1 THEN tender_code END) AS tenders_won
      FROM bids GROUP BY reg),
    a AS (SELECT reg, sum(value) AS award_value, count(DISTINCT agency_reg) AS agencies_won,
                 min(publish_date) AS first_win, max(publish_date) AS last_win FROM a_award GROUP BY reg),
    p AS (SELECT b.reg, min(l.publish_date) AS first_bid, max(l.publish_date) AS last_bid,
                 count(DISTINCT l.agency_reg) AS agencies_bid, count(DISTINCT l.aimag) AS aimags_bid
          FROM bids b JOIN lots l USING (lot_no) GROUP BY b.reg),
    nm AS (SELECT reg, any_value(bidder_name) AS bidder_name, min(match) AS match FROM bids GROUP BY reg)
    SELECT b.*, nm.bidder_name, coalesce(nm.match, 'register_number') AS reg_match, a.award_value, a.agencies_won, a.first_win, a.last_win, p.first_bid, p.last_bid, p.agencies_bid, p.aimags_bid,
           coalesce(e.name, nm.bidder_name) AS name, e.foundingDate::DATE AS founding_date, e.dissolutionDate::DATE AS dissolution_date, e.status AS reg_status,
           e.registeredAddress AS address, e.companyTypeName AS company_type, e.ownershipType AS ownership_type,
           e.stateRegNumber AS state_reg_no, e.founderCount::INT AS founder_count, e.registryUnit AS registry_unit,
           (e.recordId IS NOT NULL) AS in_registry
    FROM b LEFT JOIN a USING (reg) LEFT JOIN p USING (reg) LEFT JOIN nm USING (reg) LEFT JOIN entities e ON e.recordId = 'mn-le-' || b.reg""")
    comp = con.execute("SELECT * FROM a_company_base").df()
    comp["name_norm"] = comp["name"].map(norm_name)
    comp["name_latin"] = comp["name"].map(lambda s: translit(s) if isinstance(s, str) else "")
    comp["win_rate"] = (comp["lots_won"] / comp["lots_bid"]).round(4)
    put(con, "a_company", comp)

    # ------------------------------------------------------------------ people attached to companies
    log("company-person links")
    con.execute(f"""
    CREATE OR REPLACE TABLE a_person_link AS
    SELECT DISTINCT replace(r.subject, 'mn-le-', '') AS reg, r.interestedParty AS person_id, p.fullName AS person_name,
           r.role, r.roleName AS role_name, r.positionName AS position, r.recordId AS rel_id, r.statementDate AS stmt_date
    FROM rel_hop r JOIN persons p ON p.recordId = r.interestedParty
    WHERE r.status = '{ACTIVE}' AND r.role IN {PERSON_ROLES}
      AND coalesce(p.fullName, '') NOT IN {PLACEHOLDER_PERSONS}""")
    # corporate shareholders / parents
    con.execute(f"""
    CREATE OR REPLACE TABLE a_corp_link AS
    SELECT DISTINCT replace(r.subject, 'mn-le-', '') AS reg, replace(r.interestedParty, 'mn-le-', '') AS parent_reg,
           r.role, r.roleName AS role_name, r.recordId AS rel_id
    FROM relationships r
    WHERE r.status = '{ACTIVE}' AND r.interestedParty LIKE 'mn-le-%'
      AND r.subject IN (SELECT 'mn-le-' || reg FROM a_company)""")

    # ------------------------------------------------------------------ company-company links among bidders
    log("company links")
    bidders = set(comp["reg"])
    links = []  # reg_a, reg_b, link_type, evidence_group, strength, detail, ref
    pl = con.execute("SELECT * FROM a_person_link WHERE reg IN (SELECT reg FROM a_company)").df()
    for pid, g in pl.groupby("person_id"):
        regs = sorted(set(g["reg"]))
        if len(regs) < 2 or len(regs) > 60:  # >60 companies for one person = registry service agent / data artefact
            continue
        roles = g.groupby("reg")["role_name"].apply(lambda s: ", ".join(sorted(set(s)))).to_dict()
        name = g["person_name"].iloc[0]
        for a, b in combinations(regs, 2):
            links.append((a, b, "shared_person", "registry_person", "verified",
                          f"{name}: {roles[a]} / {roles[b]}", pid))
    cl = con.execute("SELECT * FROM a_corp_link").df()
    for r in cl.itertuples():
        if r.parent_reg in bidders and r.parent_reg != r.reg:
            a, b = sorted([r.reg, r.parent_reg])
            links.append((a, b, "corporate_owner", "registry_corporate", "verified", f"{r.parent_reg} is {r.role_name} of {r.reg}", r.rel_id))
    for parent, g in cl.groupby("parent_reg"):
        regs = sorted(set(g["reg"]))
        if 2 <= len(regs) <= 60:
            for a, b in combinations(regs, 2):
                links.append((a, b, "common_parent", "registry_corporate", "verified", f"common corporate owner {parent}", parent))
    # addresses (inferred) — only specific addresses, and only if few registry entities share them
    comp["addr_norm"] = comp["address"].map(norm_address)
    allc = con.execute("SELECT registeredAddress FROM entities WHERE registeredAddress IS NOT NULL").df()
    addr_freq = allc["registeredAddress"].map(norm_address).value_counts()
    for addr, g in comp[comp["addr_norm"].map(address_is_specific)].groupby("addr_norm"):
        if len(g) >= 2 and addr_freq.get(addr, 0) <= 5:
            for a, b in combinations(sorted(g["reg"]), 2):
                links.append((a, b, "shared_address", "contact", "inferred", addr, addr))
    # branch phone numbers (inferred, same evidence group as address)
    br = con.execute("SELECT replace(recordId,'mn-le-','') reg, regexp_replace(phone, '[^0-9]', '', 'g') ph FROM branches").df()
    br = br[(br.ph.str.len() >= 8) & br.reg.isin(bidders)]
    for ph, g in br.groupby("ph"):
        regs = sorted(set(g["reg"]))
        for a, b in combinations(regs, 2):
            links.append((a, b, "shared_phone", "contact", "inferred", ph, ph))
    # predecessor / successor reorganisations
    ro = con.execute("SELECT predecessorRegisterNumber a, successorRegisterNumber b, typeName t FROM reorganisations").df()
    for r in ro.itertuples():
        if r.a in bidders and r.b in bidders and r.a != r.b:
            a, b = sorted([r.a, r.b])
            links.append((a, b, "reorganisation", "registry_corporate", "verified", f"reorganisation: {r.t}", f"{r.a}>{r.b}"))
    links_df = pd.DataFrame(links, columns=["reg_a", "reg_b", "link_type", "evidence_group", "strength", "detail", "ref"]).drop_duplicates()

    # ------------------------------------------------------------------ bidder pair matrix
    log("pair matrix")
    bids = con.execute("""SELECT b.lot_no, b.tender_code, b.reg, b.is_winner, l.agency_reg, l.publish_date
                          FROM bids b JOIN lots l USING (lot_no) WHERE b.in_bidder_list = 1""").df()
    # tender-level participation (lots of one tender usually share bidders)
    tb = bids.groupby(["tender_code", "reg"]).agg(win=("is_winner", "max"), agency=("agency_reg", "first"),
                                                  date=("publish_date", "min")).reset_index()
    n_tenders = tb["tender_code"].nunique()
    bids_per = tb.groupby("reg").size().to_dict()
    wins_per = tb.groupby("reg")["win"].sum().to_dict()
    pair = defaultdict(lambda: [0, 0, 0, 0, set(), []])  # co, a_won, b_won, none_won, agencies, tenders
    for tc, g in tb.groupby("tender_code"):
        if len(g) < 2 or len(g) > 40:
            continue
        rows = sorted(zip(g["reg"], g["win"], g["agency"]))
        for (a, wa, ag), (b, wb, _) in combinations(rows, 2):
            p = pair[(a, b)]
            p[0] += 1
            p[1] += wa
            p[2] += wb
            p[3] += int(not wa and not wb)
            p[4].add(ag)
            p[5].append(tc)
    # potential pairs from links that never co-bid are kept too (network context)
    lk = links_df.groupby(["reg_a", "reg_b"]).agg(
        link_types=("link_type", lambda s: ",".join(sorted(set(s)))),
        link_groups=("evidence_group", lambda s: ",".join(sorted(set(s)))),
        link_detail=("detail", lambda s: " | ".join(list(dict.fromkeys(s))[:4])),
        verified=("strength", lambda s: int("verified" in set(s)))).reset_index()
    lkd = {(r.reg_a, r.reg_b): r for r in lk.itertuples()}
    prow = []
    for (a, b), (co, wa, wb, nn, ags, tcs) in pair.items():
        na, nb = bids_per[a], bids_per[b]
        # hypergeometric upper tail: chance of >= co shared tenders if b's tenders were a random draw
        p_val = float(hypergeom.sf(co - 1, n_tenders, na, nb)) if co >= 2 else 1.0
        l = lkd.get((a, b))
        prow.append(dict(reg_a=a, reg_b=b, co_bids=co, a_wins=wa, b_wins=wb, neither_won=nn, agencies=len(ags),
                         bids_a=na, bids_b=nb, wins_a_total=wins_per[a], wins_b_total=wins_per[b],
                         overlap_a=co / na, overlap_b=co / nb, jaccard=co / (na + nb - co), p_value=p_val,
                         tenders=",".join(tcs[:200]), link_types=l.link_types if l is not None else None,
                         link_groups=l.link_groups if l is not None else None,
                         link_detail=l.link_detail if l is not None else None,
                         linked_verified=int(l.verified) if l is not None else 0))
    pairs = pd.DataFrame(prow)
    # name similarity only among co-bidding pairs (weak, unverified)
    nm = comp.set_index("reg")["name_norm"].to_dict()
    pairs["name_sim"] = [round(trigram_sim(nm.get(a, ""), nm.get(b, "")), 3) for a, b in zip(pairs.reg_a, pairs.reg_b)]
    for r in pairs[(pairs.name_sim >= 0.6) & (pairs.co_bids >= 1)].itertuples():
        links_df.loc[len(links_df)] = [r.reg_a, r.reg_b, "similar_name", "name", "unverified", f"name similarity {r.name_sim}", ""]
    put(con, "a_links", links_df)
    put(con, "a_pairs", pairs)
    log("pairs", len(pairs), "links", len(links_df))

    # ------------------------------------------------------------------ red flags
    log("flags")
    flags = []
    names = comp.set_index("reg")["name"].to_dict()

    def add(code, *, lot=None, tender=None, agency=None, regs=(), value=None, evidence=None, ref=None, score_hint=None):
        r = W[code]
        flags.append(dict(rule=code, category=r["category"], evidence_group=r["group"], weight=r["weight"],
                          severity=r["severity"], lot_no=lot, tender_code=tender, agency_reg=agency,
                          regs=";".join(regs) if regs else None, value=value,
                          evidence=json.dumps(evidence or {}, ensure_ascii=False, default=str), ref=ref,
                          strength=score_hint))

    lots = con.execute("SELECT l.*, w.p05 FROM a_lot l LEFT JOIN a_window_baseline w USING (method)").df()
    lots_bd = lots[lots.has_bidder_data]
    # competitive baseline price ratio per category (multi-bidder lots) for indicative excess
    comp_ratio = lots_bd[(lots_bd.bidder_count > 1) & lots_bd.price_ratio.between(0.2, 1.5)].groupby("category")["price_ratio"].median().to_dict()
    put(con, "a_price_baseline", pd.DataFrame([{"category": k, "competitive_median_ratio": v} for k, v in comp_ratio.items()]))

    for r in lots.itertuples():
        win = r.winner_regs.replace(",", ";").split(";") if isinstance(r.winner_regs, str) else []
        win = [w.strip() for w in win if w.strip()]
        common = dict(lot=r.lot_no, tender=r.tender_code, agency=r.agency_reg)
        if r.has_bidder_data and r.bidder_count == 1 and r.status in DONE:
            base = comp_ratio.get(r.category)
            excess = None
            if base and r.price_ratio and r.price_ratio > base and r.lot_value:
                excess = max(0.0, r.lot_value - r.budget * base)
            add("T01", regs=win, value=r.lot_value, ref=r.lot_no, **common,
                evidence={"bidder_count": 1, "method": r.method, "price_ratio": r.price_ratio,
                          "competitive_median_ratio": base, "indicative_excess": excess})
        if r.price_ratio is not None and not math.isnan(r.price_ratio):
            if 0.98 <= r.price_ratio <= 1.0:
                add("T02", regs=win, value=r.lot_value, **common,
                    evidence={"contract": r.contract_amount, "budget": r.sum_budget, "ratio": round(r.price_ratio, 4),
                              "bidder_count": r.bidder_count})
            elif r.price_ratio > 1.05 and r.price_ratio < 20:
                add("T03", regs=win, value=r.lot_value, **common,
                    evidence={"contract": r.contract_amount, "budget": r.sum_budget, "ratio": round(r.price_ratio, 4)})
        if r.status in DONE and r.p05 is not None and r.window_days is not None and not pd.isna(r.window_days) \
                and 0 <= r.window_days < r.p05 and r.budget and r.budget >= 50e6:
            add("T04", value=r.budget, **common, regs=win,
                evidence={"window_days": int(r.window_days), "method_p05": r.p05, "method": r.method})
        if r.status in CANCELLED:
            add("T07", value=r.budget, **common, evidence={"status": r.status, "budget": r.budget})
        if r.status == "Гомдол үндэслэлтэй":
            add("T08", value=r.budget, **common, evidence={"status": r.status})
        if r.method in DIRECT_METHODS:
            add("T10", value=r.lot_value or r.budget, regs=win, **common, evidence={"method": r.method})
        thr = CMP_THRESHOLD.get(r.category)
        if r.method == COMPARISON and thr and 0.95 * thr <= (r.budget or 0) < thr:
            add("T05", value=r.budget, regs=win, **common, evidence={"budget": r.budget, "threshold": thr, "category": r.category})

    # T06 contract splitting: same agency + category + economic class, >=2 comparison lots of different tenders within 45 days,
    # each under the threshold, combined above it
    cmp = lots[(lots.method == COMPARISON) & lots.category.isin(CMP_THRESHOLD) & lots.econ_class.notna()].copy()
    cmp = cmp.sort_values("publish_date")
    for (ag, cat, ec), g in cmp.groupby(["agency_reg", "category", "econ_class"]):
        if g.tender_code.nunique() < 2:
            continue
        thr = CMP_THRESHOLD[cat]
        d = g.drop_duplicates("tender_code").reset_index(drop=True)
        nn = [norm_name(x) for x in d.tender_name]
        dates = d.publish_date.values
        used = set()
        for i in range(len(d)):
            if i in used:
                continue
            idx = [i] + [j for j in range(i + 1, len(d))
                         if (dates[j] - dates[i]) <= np.timedelta64(30, "D") and j not in used
                         and trigram_sim(nn[i], nn[j]) >= 0.5]
            win_ = d.iloc[idx]
            if len(win_) >= 2 and win_.budget.sum() > thr and (win_.budget < thr).all():
                tcs = list(win_.tender_code)
                used.update(idx)
                for tc in tcs:
                    add("T06", tender=tc, agency=ag, value=float(win_[win_.tender_code == tc].budget.sum()),
                        evidence={"cluster_tenders": tcs, "cluster_names": list(win_.tender_name)[:10],
                                  "cluster_budget": float(win_.budget.sum()), "threshold": thr, "econ_class": ec,
                                  "span_days": int((win_.publish_date.max() - win_.publish_date.min()).days)})

    # T09 re-publication after cancellation (same agency, same normalised tender name, within 120 days)
    canc = lots[lots.status.isin(CANCELLED)][["agency_reg", "tender_name", "tender_code", "publish_date"]].drop_duplicates("tender_code")
    canc["nn"] = canc.tender_name.map(norm_name)
    allt = lots[["agency_reg", "tender_name", "tender_code", "publish_date", "budget"]].drop_duplicates("tender_code").copy()
    allt["nn"] = allt.tender_name.map(norm_name)
    m = canc.merge(allt, on=["agency_reg", "nn"], suffixes=("_c", ""))
    m = m[(m.tender_code != m.tender_code_c) & ((m.publish_date - m.publish_date_c).dt.days.between(1, 120))]
    for r in m.drop_duplicates("tender_code").itertuples():
        add("T09", tender=r.tender_code, agency=r.agency_reg, value=r.budget,
            evidence={"cancelled_tender": r.tender_code_c, "days_after": int((r.publish_date - r.publish_date_c).days)})

    # company-level facts at time of award
    aw = con.execute("SELECT * FROM a_award").df().merge(comp[["reg", "founding_date", "reg_status", "in_registry", "dissolution_date"]], on="reg", how="left")
    bans = con.execute("""SELECT replace(recordId,'mn-le-','') reg, TRY_CAST(banDate AS DATE) bd, TRY_CAST(cancelDate AS DATE) cd, banOrg, banReason
                          FROM bans""").df()
    bans_by = {k: g for k, g in bans.groupby("reg")}
    agency_median = aw.groupby("agency_reg")["value"].median().to_dict()
    for r in aw.itertuples():
        common = dict(lot=r.lot_no, tender=r.tender_code, agency=r.agency_reg, regs=[r.reg], value=r.value)
        if pd.notna(r.founding_date) and pd.notna(r.publish_date):
            age = (pd.Timestamp(r.publish_date) - pd.Timestamp(r.founding_date)).days
            if 0 <= age <= 365:
                big = r.value is not None and not pd.isna(r.value) and r.value > max(agency_median.get(r.agency_reg) or 0, 100e6)
                add("T13", **common, evidence={"company_age_days": age, "founded": r.founding_date, "large_award": bool(big)},
                    score_hint=1.0 if big else 0.6)
        g = bans_by.get(r.reg)
        if g is not None and pd.notna(r.publish_date):
            pd_ = pd.Timestamp(r.publish_date)
            act = g[(g.bd <= pd_) & (g.cd.isna() | (g.cd > pd_))]
            if len(act):
                add("T14", **common, evidence={"ban_date": act.bd.iloc[0], "ban_org": act.banOrg.iloc[0], "reason": act.banReason.iloc[0]})
        if not r.in_registry:
            add("T18", **common, evidence={"registration_number": r.reg})
        elif isinstance(r.reg_status, str) and r.reg_status in ("Улсын бүртгэлээс хасагдсан", "Татан буугдсан", "Татан бууж байна"):
            add("T16", **common, evidence={"registry_status": r.reg_status, "dissolution_date": r.dissolution_date})

    # T11 / T12 linked competitors inside one tender (evidence = the link rows)
    lk_pairs = links_df.groupby(["reg_a", "reg_b"])
    lkmap = {k: g for k, g in lk_pairs}
    tender_bidders = tb.groupby("tender_code")
    tval = lots.groupby("tender_code").agg(v=("lot_value", "sum"), ag=("agency_reg", "first")).to_dict("index")
    for tc, g in tender_bidders:
        regs = sorted(g.reg)
        if len(regs) < 2:
            continue
        winners = set(g[g.win == 1].reg)
        verified, inferred = [], []
        for a, b in combinations(regs, 2):
            lg = lkmap.get((a, b))
            if lg is None:
                continue
            item = {"a": a, "b": b, "a_name": names.get(a), "b_name": names.get(b),
                    "links": lg[["link_type", "detail", "strength"]].to_dict("records"),
                    "winner_involved": bool({a, b} & winners)}
            if (lg.strength == "verified").any():
                verified.append(item)
            elif (lg.strength == "inferred").any():
                inferred.append(item)
        v = tval.get(tc, {})
        if verified:
            involved = sorted({x["a"] for x in verified} | {x["b"] for x in verified})
            add("T11", tender=tc, agency=v.get("ag"), regs=involved, value=v.get("v"),
                evidence={"pairs": verified, "winners": sorted(winners)},
                score_hint=1.0 if any(x["winner_involved"] for x in verified) else 0.7)
        if inferred:
            involved = sorted({x["a"] for x in inferred} | {x["b"] for x in inferred})
            add("T12", tender=tc, agency=v.get("ag"), regs=involved, value=v.get("v"),
                evidence={"pairs": inferred, "winners": sorted(winners)})

    # T15 insider link: bidder shares an active person with the procuring agency entity
    ins = con.execute(f"""
      WITH ap AS (SELECT DISTINCT replace(r.subject,'mn-le-','') agency_reg, r.interestedParty pid, r.roleName arole
                  FROM relationships r WHERE r.status='{ACTIVE}' AND r.interestedParty LIKE 'mn-person-%'
                  AND r.subject IN (SELECT DISTINCT 'mn-le-'||agency_reg FROM lots)),
      bp AS (SELECT b.lot_no, b.tender_code, b.reg, b.is_winner, l.agency_reg, l.lot_value FROM bids b JOIN a_lot l USING(lot_no))
      SELECT bp.*, pl.person_id, pl.person_name, pl.role_name, ap.arole
      FROM bp JOIN a_person_link pl ON pl.reg = bp.reg JOIN ap ON ap.agency_reg = bp.agency_reg AND ap.pid = pl.person_id""").df()
    for (tc, reg), g in ins.groupby(["tender_code", "reg"]):
        add("T15", tender=tc, lot=g.lot_no.iloc[0], agency=g.agency_reg.iloc[0], regs=[reg], value=g.lot_value.sum() if g.is_winner.max() else None,
            evidence={"person": g.person_name.iloc[0], "person_id": g.person_id.iloc[0], "role_in_bidder": g.role_name.iloc[0],
                      "role_in_agency": g.arole.iloc[0], "won": bool(g.is_winner.max())},
            score_hint=1.0 if g.is_winner.max() else 0.6)

    # ------------------------------------------------------------------ bid-price rules (tender_results bid amounts)
    log("bid-price rules")
    bp = con.execute("""
      SELECT b.lot_no, b.tender_code, b.reg, b.is_winner, b.bid_amount, b.bid_status, b.bid_comment, l.budget, l.agency_reg, l.lot_value
      FROM bids b JOIN a_lot l USING (lot_no)
      WHERE b.bid_amount > 0 AND l.budget > 0 AND b.bid_amount < 20 * l.budget""").df()
    pair_ratio = defaultdict(list)  # (winner, loser) -> [(lot, tender, loser_bid / winner_bid)]
    for lot, g in bp.groupby("lot_no"):
        if len(g) < 2:
            continue
        tc, ag, budget = g.tender_code.iloc[0], g.agency_reg.iloc[0], g.budget.iloc[0]
        common = dict(lot=lot, tender=tc, agency=ag)
        rows = g[["reg", "bid_amount", "is_winner", "bid_status", "bid_comment"]].to_dict("records")
        # T19 identical bids from different companies (exclude amounts that simply match the published budget —
        # common for fixed-ceiling lots such as per-khoroo voucher/shop selection where every bidder quotes the ceiling)
        dup = g[g.bid_amount >= 1e6].groupby("bid_amount").reg.apply(list)
        dup = dup[dup.map(len) >= 2]
        if budget and budget > 0:
            dup = dup[[abs(float(a) - float(budget)) / float(budget) >= 0.001 for a in dup.index]]
        if len(dup):
            regs = sorted({x for v in dup for x in v})
            add("T19", regs=regs, value=float(g.lot_value.max()) if g.lot_value.notna().any() else None, **common,
                evidence={"identical": [{"amount": float(a), "companies": [{"reg": x, "name": names.get(x)} for x in v]} for a, v in dup.items()],
                          "bids": rows, "budget": budget})
        win = g[g.is_winner == 1]
        if len(win) == 1:
            wb = float(win.bid_amount.iloc[0])
            w = win.reg.iloc[0]
            lose = g[g.is_winner == 0]
            # T20 lowest bid rejected and a dearer bid won
            rej = lose[(lose.bid_status == "Хасагдсан") & (lose.bid_amount < 0.99 * wb)]
            if len(rej):
                low = rej.sort_values("bid_amount").iloc[0]
                add("T20", regs=[w, low.reg], value=wb - float(low.bid_amount), **common,
                    evidence={"winner": w, "winner_name": names.get(w), "winning_bid": wb, "lowest_rejected": low.reg,
                              "lowest_name": names.get(low.reg), "lowest_bid": float(low.bid_amount),
                              "rejection_reason": low.bid_comment, "premium": round(wb / float(low.bid_amount) - 1, 4),
                              "n_cheaper_rejected": int(len(rej))},
                    score_hint=min(1.0, 0.3 + (wb / float(low.bid_amount) - 1)))
            for lr in lose.itertuples():
                pair_ratio[(w, lr.reg)].append((lot, tc, float(lr.bid_amount) / wb))
        # T21 tightly clustered bids (3+ distinct companies within 1% of each other, not all identical)
        if len(g) >= 3:
            lo, hi = g.bid_amount.min(), g.bid_amount.max()
            if lo > 0 and 0 < (hi - lo) / lo < 0.01:
                add("T21", regs=sorted(g.reg), value=float(g.lot_value.max()) if g.lot_value.notna().any() else None, **common,
                    evidence={"spread": round((hi - lo) / lo, 5), "bids": rows, "budget": budget})
    # P05 / P06 pricing patterns between a recurring winner and loser
    for (w, l_), obs in pair_ratio.items():
        if len(obs) < 3:
            continue
        ratios = np.array([o[2] for o in obs])
        lots_ = [o[0] for o in obs]
        tcs_ = sorted({o[1] for o in obs})
        link = lkmap.get(tuple(sorted([w, l_])))
        ev = {"winner": w, "winner_name": names.get(w), "loser": l_, "loser_name": names.get(l_), "lots": len(obs),
              "ratios": [round(x, 4) for x in ratios[:40]], "tenders": tcs_[:30], "linked": link is not None}
        just_above = ((ratios > 1.0) & (ratios <= 1.03)).mean()
        if just_above >= 0.8:
            add("P05", regs=[w, l_], ref=",".join(lots_[:50]), evidence={**ev, "share_within_3pct": round(float(just_above), 3)},
                score_hint=1.0 if link is not None else 0.7)
        elif len(obs) >= 4 and ratios.mean() > 1.001 and ratios.std() / ratios.mean() < 0.005:
            add("P06", regs=[w, l_], ref=",".join(lots_[:50]),
                evidence={**ev, "mean_ratio": round(float(ratios.mean()), 5), "cv": round(float(ratios.std() / ratios.mean()), 6)},
                score_hint=1.0 if link is not None else 0.7)

    # ------------------------------------------------------------------ pair / pattern rules
    log("pattern rules")
    pr = pairs[pairs.co_bids >= 3].copy()
    # P01 cover bidding: one side always wins when they meet, the other wins (almost) nowhere
    for r in pr.itertuples():
        for (w, l, ww, lw, lt) in ((r.reg_a, r.reg_b, r.a_wins, r.b_wins, r.wins_b_total), (r.reg_b, r.reg_a, r.b_wins, r.a_wins, r.wins_a_total)):
            if ww >= 3 and lw == 0 and ww / r.co_bids >= 0.75 and lt <= 1:
                pv = binomtest(ww, r.co_bids, 0.5, alternative="greater").pvalue
                add("P01", regs=[w, l], agency=None, value=None, ref=r.tenders,
                    evidence={"preferred": w, "preferred_name": names.get(w), "cover": l, "cover_name": names.get(l),
                              "co_bids": r.co_bids, "preferred_wins": int(ww), "cover_total_wins": int(lt), "cover_total_bids": int(r.bids_b if l == r.reg_b else r.bids_a),
                              "binomial_p": pv, "linked": r.link_types, "tenders": r.tenders.split(",")[:30]},
                    score_hint=1.0 if r.linked_verified else 0.7)
    # P03 shadow bidder: >=80% of B's participation is alongside A, >=4 tenders, statistically unlikely
    for r in pr.itertuples():
        for (shadow, host, ov, nb) in ((r.reg_b, r.reg_a, r.overlap_b, r.bids_b), (r.reg_a, r.reg_b, r.overlap_a, r.bids_a)):
            if nb >= 4 and ov >= 0.8 and r.p_value < 1e-4:
                add("P03", regs=[shadow, host], value=None, ref=r.tenders,
                    evidence={"shadow": shadow, "shadow_name": names.get(shadow), "host": host, "host_name": names.get(host),
                              "shadow_bids": int(nb), "together": int(r.co_bids), "overlap": round(ov, 3),
                              "hypergeom_p": r.p_value, "linked": r.link_types, "tenders": r.tenders.split(",")[:30]},
                    score_hint=1.0 if r.linked_verified else 0.6)
    # P02 rotation: within a group of companies that repeatedly bid together, wins are shared out
    G = nx.Graph()
    for r in pairs[(pairs.co_bids >= 3) & (pairs.p_value < 1e-3)].itertuples():
        G.add_edge(r.reg_a, r.reg_b, w=r.co_bids)
    tb_by_tender = {tc: set(g.reg) for tc, g in tender_bidders}
    tenders_of = defaultdict(set)
    for tc, bs in tb_by_tender.items():
        for x in bs:
            tenders_of[x].add(tc)
    tdate = tb.groupby("tender_code").date.min().to_dict()
    win_by_tender = {tc: set(g[g.win == 1].reg) for tc, g in tender_bidders}
    rot_groups = []
    for cl in nx.find_cliques(G):
        if len(cl) < 2 or len(cl) > 8:
            continue
        S = set(cl)
        cnt_ = defaultdict(int)
        for x in S:
            for tc in tenders_of[x]:
                cnt_[tc] += 1
        tcs = [tc for tc, n in cnt_.items() if n >= 2]
        if len(tcs) < 4:
            continue
        wins = defaultdict(int)
        outside = 0
        for tc in tcs:
            w = win_by_tender[tc]
            inside = w & S
            for x in inside:
                wins[x] += 1
            if w and not inside:
                outside += 1
        winners_in = [x for x in S if wins[x] > 0]
        in_share = 1 - outside / len(tcs)
        if len(winners_in) >= 2 and in_share >= 0.8:
            seq = []
            for tc in sorted(tcs, key=lambda t: tdate.get(t) or pd.Timestamp(0)):
                ws = sorted(win_by_tender[tc] & S)
                seq.append({"tender": tc, "winner": ws[0] if ws else None})
            # alternation: share of consecutive tenders whose group winner changes
            seqw = [s["winner"] for s in seq if s["winner"]]
            alt = sum(1 for i in range(1, len(seqw)) if seqw[i] != seqw[i - 1]) / max(1, len(seqw) - 1)
            evenness = 1 - (max(wins.values()) / sum(wins.values()))
            rot_groups.append((sorted(S), tcs, dict(wins), alt, evenness, in_share, seq))
    for S, tcs, wins, alt, even, ins_, seq in rot_groups:
        linked = any(lkmap.get(tuple(sorted(p))) is not None for p in combinations(S, 2))
        add("P02", regs=S, value=float(lots[lots.tender_code.isin(tcs)].lot_value.sum()), ref=",".join(tcs),
            evidence={"members": [{"reg": x, "name": names.get(x), "wins": wins.get(x, 0)} for x in S],
                      "tenders": len(tcs), "alternation": round(alt, 3), "evenness": round(even, 3),
                      "group_win_share": round(ins_, 3), "linked": linked, "sequence": seq[:40]},
            score_hint=min(1.0, 0.4 + 0.6 * alt) if linked else min(0.8, 0.3 + 0.5 * alt))
    # P04 perennial loser: >=6 tenders, never won, and >=50% of losses to one winner
    loss = tb.merge(tb[tb.win == 1][["tender_code", "reg"]].rename(columns={"reg": "winner"}), on="tender_code")
    loss = loss[(loss.win == 0) & (loss.reg != loss.winner)]
    for reg, g in loss.groupby("reg"):
        if bids_per.get(reg, 0) >= 6 and wins_per.get(reg, 0) == 0:
            top = g.winner.value_counts()
            share = top.iloc[0] / g.tender_code.nunique()
            if share >= 0.5 and top.iloc[0] >= 3:
                link = lkmap.get(tuple(sorted([reg, top.index[0]])))
                add("P04", regs=[reg, top.index[0]], ref=",".join(g.tender_code.unique()[:50]),
                    evidence={"loser": reg, "loser_name": names.get(reg), "beneficiary": top.index[0],
                              "beneficiary_name": names.get(top.index[0]), "bids": int(bids_per[reg]),
                              "losses_to_beneficiary": int(top.iloc[0]), "share": round(share, 3), "linked": link is not None},
                    score_hint=1.0 if link is not None else 0.6)

    # ------------------------------------------------------------------ agency rules
    log("agency rules")
    ag = con.execute("""
      WITH a AS (SELECT agency_reg, reg, sum(value) v, count(*) n FROM a_award GROUP BY ALL),
      t AS (SELECT agency_reg, sum(v) tv, sum(n) tn FROM a GROUP BY 1),
      h AS (SELECT a.agency_reg, sum(power(a.v / NULLIF(t.tv,0), 2)) hhi, max(a.v / NULLIF(t.tv,0)) top_share,
                   arg_max(a.reg, a.v) top_reg, max(t.tn) awards, max(t.tv) award_value, count(*) suppliers
            FROM a JOIN t USING (agency_reg) GROUP BY 1),
      s AS (SELECT agency_reg, avg(CASE WHEN bidder_count = 1 THEN 1.0 ELSE 0 END) single_rate, count(*) lots_bd
            FROM a_lot WHERE has_bidder_data AND status IN ('Үр дүн гарсан', 'Дууссан') GROUP BY 1),
      c AS (SELECT agency_reg, any_value(agency) agency, count(*) lots_all, count(DISTINCT tender_code) tenders_all, sum(budget) budget_all,
                   avg(CASE WHEN status IN ('Хүчингүй болгосон','Хүчингүй болсон','Цуцлагдсан','Амжилтгүй болсон') THEN 1.0 ELSE 0 END) cancel_rate,
                   avg(CASE WHEN status = 'Гомдол үндэслэлтэй' THEN 1.0 ELSE 0 END) complaint_rate,
                   any_value(aimag) aimag, any_value(budget_governor) governor
            FROM a_lot GROUP BY 1)
      SELECT c.*, h.hhi, h.top_share, h.top_reg, h.awards, h.award_value, h.suppliers, s.single_rate, s.lots_bd
      FROM c LEFT JOIN h USING (agency_reg) LEFT JOIN s USING (agency_reg)""").df()
    for col in ["hhi", "top_share", "awards", "award_value", "suppliers", "single_rate", "lots_bd", "cancel_rate", "complaint_rate", "lots_all"]:
        ag[col] = pd.to_numeric(ag[col], errors="coerce").astype(float).fillna(0)
    nat_single = float(lots_bd[lots_bd.status.isin(DONE)].bidder_count.eq(1).mean())
    nat_cancel = float(lots.status.isin(CANCELLED).mean())
    for r in ag.itertuples():
        if r.awards and r.awards >= 5 and r.hhi and r.hhi >= 0.25:
            add("A01", agency=r.agency_reg, regs=[r.top_reg], value=r.award_value,
                evidence={"hhi": round(r.hhi, 3), "awards": int(r.awards), "suppliers": int(r.suppliers),
                          "top_supplier": r.top_reg, "top_name": names.get(r.top_reg), "top_share": round(r.top_share, 3)},
                score_hint=min(1.0, r.hhi))
        if r.lots_bd and r.lots_bd >= 10 and r.single_rate and r.single_rate >= max(0.6, 1.5 * nat_single):
            add("A02", agency=r.agency_reg, evidence={"single_bid_rate": round(r.single_rate, 3), "lots": int(r.lots_bd),
                                                       "national_rate": round(nat_single, 3)})
        if r.lots_all >= 20 and r.cancel_rate >= max(0.05, 3 * nat_cancel):
            add("A03", agency=r.agency_reg, value=None,
                evidence={"cancel_rate": round(r.cancel_rate, 3), "lots": int(r.lots_all), "national_rate": round(nat_cancel, 4)})
    # C01 company revenue dependent on one agency
    cdep = aw.groupby(["reg", "agency_reg"]).agg(v=("value", "sum"), n=("lot_no", "nunique")).reset_index()
    tot = cdep.groupby("reg").agg(tv=("v", "sum"), tn=("n", "sum"))
    cdep = cdep.merge(tot, on="reg")
    for r in cdep[(cdep.tn >= 4) & (cdep.n / cdep.tn >= 0.8) & (cdep.n >= 4)].itertuples():
        add("C01", regs=[r.reg], agency=r.agency_reg, value=r.v,
            evidence={"awards_from_agency": int(r.n), "awards_total": int(r.tn),
                      "value_share": round(r.v / r.tv, 3) if r.tv else None})

    fl = pd.DataFrame(flags)
    fl.insert(0, "flag_id", [f"F{idx + 1:06d}" for idx in range(len(fl))])
    fl["detected_at"] = RUN_DATE
    fl["strength"] = fl["strength"].fillna(1.0)
    put(con, "a_flags", fl)
    log("flags", len(fl))
    put(con, "a_agency_base", ag)

    # ------------------------------------------------------------------ scoring
    log("scores")
    score_all(con, fl, comp, ag, pairs, links_df, lots)
    con.execute("CREATE OR REPLACE TABLE a_meta AS SELECT ? AS run_date, now() AS run_ts, ? AS nat_single_rate, ? AS nat_cancel_rate",
                [RUN_DATE, nat_single, nat_cancel])
    con.close()
    log("done")


def noisy_or(contribs):
    """contribs: list of (group, points 0..1). Max within a group (no double counting), noisy-OR across groups."""
    best = {}
    for g, p in contribs:
        best[g] = max(best.get(g, 0), p)
    prod = 1.0
    for p in best.values():
        prod *= (1 - p)
    return round(100 * (1 - prod), 1), best


def score_all(con, fl, comp, ag, pairs, links_df, lots):
    # tender risk: flags attached to a tender_code
    t = fl[fl.tender_code.notna()]
    rows = []
    nlots = lots.groupby("tender_code").lot_no.nunique().to_dict()
    for tc, g in t.groupby("tender_code"):
        contribs = []
        n_l = max(1, nlots.get(tc, 1))
        for rule, gg in g.groupby("rule"):
            base = gg.weight.iloc[0] * gg.strength.max()
            if gg.lot_no.notna().any() and n_l > 1:  # lot-level rule in a multi-lot tender: scale by share of lots hit
                base *= 0.4 + 0.6 * min(1.0, 2 * gg.lot_no.nunique() / n_l)
            contribs.append((gg.evidence_group.iloc[0], base))
        s, best = noisy_or(contribs)
        rows.append(dict(tender_code=tc, score=s, n_flags=len(g), n_groups=len(best), rules=",".join(sorted(set(g.rule))),
                         contributions=json.dumps(best), exposure=float(g.value.max()) if g.value.notna().any() else None))
    ts = pd.DataFrame(rows)
    lots = lots.assign(tot_budget=lots.budget.where(lots.in_totals, 0.0))
    tinfo = lots.groupby("tender_code").agg(tender_name=("tender_name", "first"), agency=("agency", "first"),
                                            agency_reg=("agency_reg", "first"), aimag=("aimag", "first"),
                                            year=("pub_year", "min"), budget=("tot_budget", "sum"), value=("lot_value", "sum"),
                                            method=("method", "first"), category=("category", "first"),
                                            has_bidder_data=("has_bidder_data", "max"), lots=("lot_no", "nunique")).reset_index()
    ts = tinfo.merge(ts, on="tender_code", how="left")
    ts["score"] = ts["score"].fillna(0)
    ts["n_flags"] = ts["n_flags"].fillna(0).astype(int)
    put(con, "a_tender_score", ts)

    # company risk: own flags + recurrence + network
    rows = []
    fx = fl[fl.regs.notna()].assign(reg=lambda d: d.regs.str.split(";")).explode("reg")
    byreg = {k: g for k, g in fx.groupby("reg")}
    for c in comp.itertuples():
        g = byreg.get(c.reg)
        contribs = []
        detail = []
        if g is not None:
            for rule, gg in g.groupby("rule"):
                if rule in AGENCY_SIDE:
                    continue  # procedure choices are made by the agency, not the supplier
                n = gg.tender_code.nunique() if gg.tender_code.notna().any() else len(gg)
                base = gg.weight.iloc[0] * gg.strength.max() * (0.5 if rule in ("T01", "T02", "T03") else 1.0)
                if rule.startswith("T"):
                    # share of the company's own tenders carrying this flag (bids for collusion/conflict, wins otherwise)
                    den = (c.tenders_bid if rule in ("T11", "T12", "T15") else c.tenders_won) or 1
                    rec = 0.4 + 0.6 * min(1.0, 2 * n / den)
                else:  # pattern / concentration rules: recurrence
                    rec = min(1.0, 0.7 + 0.1 * n)
                contribs.append((gg.evidence_group.iloc[0], base * rec))
                detail.append({"rule": rule, "hits": int(n), "points": round(base * rec, 3)})
        s, best = noisy_or(contribs)
        rows.append(dict(reg=c.reg, score=s, n_rules=len(detail), contributions=json.dumps(detail),
                         groups=json.dumps(best), flagged_value=float(g.value.sum()) if g is not None and g.value.notna().any() else 0.0))
    cs = pd.DataFrame(rows)
    put(con, "a_company_score", cs)

    # agency risk
    fa = fl[fl.agency_reg.notna()]
    BD_RULES = {"T01", "T02", "T03", "T11", "T12", "T13", "T14", "T15", "T16", "T18"}
    tend_all = lots.groupby("agency_reg").tender_code.nunique().to_dict()
    tend_bd = lots[lots.has_bidder_data].groupby("agency_reg").tender_code.nunique().to_dict()
    n_all, n_bd = lots.tender_code.nunique(), lots[lots.has_bidder_data].tender_code.nunique()
    nat_rate = {r: fl[fl.rule == r].tender_code.nunique() / (n_bd if r in BD_RULES else n_all) for r in fl.rule.unique()}
    rows = []
    for a, g in fa.groupby("agency_reg"):
        contribs = []
        detail = []
        for rule, gg in g.groupby("rule"):
            n = gg.tender_code.nunique() if gg.tender_code.notna().any() else len(gg)
            base = gg.weight.iloc[0] * gg.strength.max()
            if not rule.startswith("T"):
                pts = base
            else:  # agency rate relative to national rate; small agencies need >=2 hits
                den = (tend_bd.get(a, 0) if rule in BD_RULES else tend_all.get(a, 0)) or 1
                rel = (n / den) / max(nat_rate.get(rule, 1e-6), 1e-6)
                if n < 2 and rule not in ("T11", "T15", "T08"):
                    rel = min(rel, 1.0)
                pts = base * min(1.0, rel / 4)
            contribs.append((gg.evidence_group.iloc[0], pts))
            detail.append({"rule": rule, "hits": int(n), "points": round(pts, 3)})
        s, best = noisy_or(contribs)
        rows.append(dict(agency_reg=a, score=s, contributions=json.dumps(detail), n_flags=len(g)))
    as_ = ag.merge(pd.DataFrame(rows), on="agency_reg", how="left")
    as_["score"] = as_["score"].fillna(0)
    put(con, "a_agency_score", as_)

    # networks: connected components over verified registry links among bidders
    G = nx.Graph()
    for r in links_df[links_df.strength == "verified"].itertuples():
        G.add_edge(r.reg_a, r.reg_b)
    cobid = {(r.reg_a, r.reg_b): r for r in pairs.itertuples()}
    sc = cs.set_index("reg")["score"].to_dict()
    cv = comp.set_index("reg")
    nets, members = [], []
    comps = []
    for cc in nx.connected_components(G):
        if len(cc) > 40:  # long chains through hub persons/parents: split into tightly-knit communities
            comps += [c for c in nx.community.louvain_communities(G.subgraph(cc), seed=7, resolution=1.0) if len(c) >= 2]
        else:
            comps.append(cc)
    for i, cc in enumerate(sorted(comps, key=len, reverse=True)):
        cc = sorted(cc)
        co_pairs = [(a, b) for a, b in combinations(cc, 2) if (a, b) in cobid]
        co_tenders = set()
        for p in co_pairs:
            co_tenders.update(cobid[p].tenders.split(","))
        value = float(np.nansum([cv.award_value.get(x, 0) or 0 for x in cc]))
        wins = int(np.nansum([cv.lots_won.get(x, 0) or 0 for x in cc]))
        # network risk: competing-together evidence, scale, member risk
        s = 100 * (1 - (1 - min(1, len(co_tenders) / 10) * 0.6) * (1 - min(1, max(sc.get(x, 0) for x in cc) / 100) * 0.5)
                   * (1 - min(1, len(cc) / 10) * 0.2))
        nid = f"N{i + 1:04d}"
        nets.append(dict(network_id=nid, size=len(cc), co_bidding_pairs=len(co_pairs), co_bid_tenders=len(co_tenders),
                         award_value=value, lots_won=wins, score=round(s, 1),
                         top_member=max(cc, key=lambda x: cv.award_value.get(x, 0) or 0),
                         tenders=",".join(sorted(co_tenders)[:300])))
        for x in cc:
            members.append(dict(network_id=nid, reg=x))
    put(con, "a_network", pd.DataFrame(nets))
    put(con, "a_network_member", pd.DataFrame(members))


if __name__ == "__main__":
    main()
