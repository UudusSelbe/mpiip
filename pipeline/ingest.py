"""MPIIP ingestion: read-only load of the Power BI source CSVs into a DuckDB analysis database.

Source: the CSV folder used by the Power BI model's fxLoad() function. Nothing in the
source folder or the .pbix is modified. Every derived row keeps a pointer back to its
source file and source key (lineage).
"""
import glob
import os
import sys
import time

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SRC = os.environ.get("MPIIP_SRC", "C:/Users/Uudus/Downloads/Hackathon/")
DB = os.environ.get("MPIIP_DB", os.path.join(os.path.dirname(__file__), "..", "data", "mpiip.duckdb"))


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def rc(name, **kw):
    """read_csv expression for a big source file (CRLF, quoted, UTF-8 BOM)."""
    path = SRC + name + ".csv"
    return (f"read_csv('{path}', header=true, all_varchar=true, new_line='\\r\\n', quote='\"', escape='\"', "
            f"max_line_size=20000000, parallel=true)")


def num(s):
    return pd.to_numeric(s.astype(str).str.replace("'", "", regex=False).str.replace(",", "", regex=False), errors="coerce")


INV_COLS = {
    "Урилгын дугаар": "lot_no", "Тендерийн код": "tender_code", "Тендерийн нэр": "tender_name",
    "Багцын нэр": "lot_name", "Төлөв": "status", "Төрөл": "category", "Худалдан авах арга": "method",
    "Эдийн засгийн ангилал": "econ_class", "Санхүүжилт": "funding", "Захиалагч": "agency",
    "Захиалагчийн регистр": "agency_reg", "Төсвийн ерөнхийлөн захирагч": "budget_governor",
    "Аймаг/хот": "aimag", "Сум/дүүрэг": "soum", "Нийт төсөв": "budget", "Тухайн жилийн төсөв": "year_budget",
    "Баталгааны дүн": "bid_security", "Тендерийн он": "tender_year", "Зарласан огноо": "announce_date",
    "Нийтэлсэн огноо": "publish_date", "Нийтэлсэн цаг": "publish_time", "Хүлээн авах огноо": "deadline_date",
    "Хүлээн авах цаг": "deadline_time", "Нээх огноо": "open_date", "Нээх цаг": "open_time",
    "Оролцогчийн тоо": "bidder_count", "Гэрээ байгуулсан": "contract_signed", "Гэрээний тоо": "contract_count",
    "Гэрээний дугаар": "contract_no", "Гэрээний дүн": "contract_amount", "Валют": "currency",
    "Гэрээний огноо": "contract_dates", "Ялагчийн регистр": "winner_regs", "Оролцогчдын регистр": "bidder_regs",
}


def split_regs(s):
    if not isinstance(s, str):
        return []
    out = []
    for p in s.replace(",", ";").split(";"):
        p = p.strip().lstrip("'")
        if p and p not in out:
            out.append(p)
    return out


RES_SRC = os.environ.get("MPIIP_RESULTS_SRC", "C:/Users/Uudus/Downloads/")
RES_FILES = ["MN-2019.csv", "MN-2020.csv", "MN-2021.csv", "MN-2022.csv", "MN-2023.csv", "MN-2024-hybrid.csv"]
NO_BID = "Үнийн санал ирүүлээгүй"
WIN = "Шалгарсан"


def merge_results(inv, con):
    """Merge the bid-level tender_results files (one row per bidder, with bid amount and status) into the lot table.

    * Each result row is mapped to an existing lot (exact lot number, tender code + sub-lot number, single-lot tender,
      or same lot name); unmatched sub-lots (mostly 2019) become new lots keyed CODE/R<id>.
    * Bidders are keyed by registration number. Rows without one are matched to the registry only on an exact,
      unique normalised name (match = 'name_unique'); otherwise kept as 'NM:<normalised name>' (match = 'name_only').
    * Invitation data (contract value, bidder list) always takes precedence; results only fill gaps.
    """
    from textnorm import norm_name

    fr = []
    for f in RES_FILES:
        p = RES_SRC + f
        if not os.path.exists(p):
            log("  results file missing, skipped:", f)
            continue
        d = pd.read_csv(p, dtype=str, encoding="utf-8-sig")
        d["res_file"] = f
        d["res_row"] = range(2, len(d) + 2)
        fr.append(d)
    if not fr:
        return inv, pd.DataFrame(columns=["lot_no", "reg", "bid_amount", "bid_status", "bid_comment", "bidder_name", "match"])
    r = pd.concat(fr, ignore_index=True)
    log("  results rows", len(r))
    for c in ["bid_amount", "subtender_budget", "budget"]:
        r[c] = num(r[c])
    r["publish_date"] = pd.to_datetime(r["publish_date"], errors="coerce")
    r["tender_code"] = r["tender_code"].fillna("").str.strip()
    r["tc2"] = r["tender_code"].str.split("/").str[:2].str.join("/")
    r["sub_key"] = r["subtender_source_id"].fillna(r["subtender_id"]).fillna(r["subtender_name"]).fillna("1")

    # ---- lot grain: every result sub-lot is its own lot (CODE/R<sub-lot id>); invitation rows are often
    #      re-announcements that repeat the whole tender budget, so they are not used as the sub-lot grain
    r["lot_no"] = (r["tc2"].where(r["tc2"] != "", r["tender_id"]) + "/R" + r["sub_key"].astype(str).str.slice(0, 24))
    r["synthetic"] = True
    # ---- bidder keys
    b = r[r["bidder_name"].notna() & (r["bidder_status"].fillna("") != NO_BID)].copy()
    reg = b["register_number"].fillna("").str.strip().str.replace(r"\.0$", "", regex=True)
    b["reg"] = reg.where(reg.str.fullmatch(r"\d{7}"), None)
    ents = con.execute(f"SELECT trim(recordId) id, name FROM read_csv('{SRC}entities.csv', header=true, all_varchar=true, "
                       "new_line='\\r\\n', quote='\"', escape='\"', max_line_size=20000000)").df()
    ents["nn"] = ents["name"].map(norm_name)
    cnt = ents.groupby("nn")["id"].agg(["first", "size"])
    uniq = cnt[(cnt["size"] == 1) & (cnt.index.str.len() >= 4)]["first"].str.replace("mn-le-", "", regex=False).to_dict()
    b["nn"] = b["bidder_name"].map(norm_name)
    need = b["reg"].isna()
    b.loc[need, "reg"] = b.loc[need, "nn"].map(uniq)
    b["match"] = np.where(~need, "register_number", np.where(b["reg"].notna(), "name_unique", "name_only"))
    b.loc[b["reg"].isna(), "reg"] = "NM:" + b.loc[b["reg"].isna(), "nn"].str.slice(0, 60)
    b = b[b["reg"] != "NM:"]
    log("  bidder match:", b["match"].value_counts().to_dict())
    b["is_win"] = (b["bidder_status"] == WIN).astype(int)
    b = b.sort_values(["is_win", "bid_amount"], ascending=[False, True]).drop_duplicates(["lot_no", "reg"])
    amt_ok = b["bid_amount"].where(b["bid_amount"] > 0)

    # ---- per-lot aggregates
    b["amt_ok"] = amt_ok
    agg = b.groupby("lot_no").agg(
        res_bidders=("reg", lambda s: "; ".join(s)),
        res_winners=("reg", lambda s: "; ".join(s[b.loc[s.index, "is_win"] == 1])),
        res_count=("reg", "size"),
        res_win_amount=("amt_ok", lambda s: s[b.loc[s.index, "is_win"] == 1].sum(min_count=1)),
    ).reset_index()
    agg.loc[agg.res_winners == "", "res_winners"] = None

    # ---- result sub-lots as lots
    agency_map = inv.dropna(subset=["agency_reg"]).groupby("agency")["agency_reg"].agg(lambda s: s.value_counts().index[0]).to_dict()
    aimag_map = inv.dropna(subset=["aimag"]).groupby("agency_reg")["aimag"].agg(lambda s: s.value_counts().index[0]).to_dict()
    ent_exact = ents.assign(ln=ents["name"].str.lower().str.strip()).groupby("ln")["id"].agg(["first", "size"])
    ent_exact = ent_exact[ent_exact["size"] == 1]["first"].str.replace("mn-le-", "", regex=False).to_dict()
    s = r.sort_values("res_row").drop_duplicates("lot_no")
    new = pd.DataFrame({
        "lot_no": s.lot_no, "tender_code": s.tc2.where(s.tc2 != "", s.tender_id), "tender_name": s.tender_name, "lot_name": s.subtender_name,
        "status": s.status, "category": s.tender_type, "method": s.procurement_method, "funding": s.get("fund_source"),
        "agency": s.organization, "budget": s.subtender_budget.fillna(s.budget),
        "tender_year": pd.to_numeric(s.get("tender_year"), errors="coerce").fillna(s.publish_date.dt.year).astype("Int64"),
        "publish_date": s.publish_date, "deadline_ts": pd.to_datetime(s.get("receive_date"), errors="coerce"),
        "source_file": s.res_file, "source_row": s.res_row,
    })
    new["agency_reg"] = new["agency"].map(agency_map).fillna(new["agency"].str.lower().str.strip().map(ent_exact))
    new["aimag"] = new["agency_reg"].map(aimag_map)
    new = new.merge(agg, on="lot_no", how="left").rename(columns={"res_bidders": "bidder_regs", "res_winners": "winner_regs", "res_count": "bidder_count"})
    new["contract_amount"] = new["res_win_amount"].where(new["winner_regs"].notna())
    new["contract_source"] = np.where(new["contract_amount"].notna(), "winning_bid", None)
    new = new.drop(columns=["res_win_amount"])
    new["deadline_date"] = new["deadline_ts"]
    new["bidder_count"] = new["bidder_count"].astype("Int64")
    new["lot_source"] = "tender_results"
    inv["lot_source"] = "invitations"
    # one bidder source per tender: results sub-lots when they carry bidders, otherwise the invitation rows
    res_tc = set(new.loc[new["bidder_regs"].notna(), "tender_code"])
    alt = inv["tender_code"].isin(res_tc)
    for c in ["bidder_regs", "winner_regs", "bidder_count", "contract_amount", "contract_source"]:
        inv["inv_" + c] = inv[c]
        inv.loc[alt, c] = None
    log("  invitation lots superseded by result sub-lots for bidder analysis", int(alt.sum()))
    inv = pd.concat([inv, new], ignore_index=True)
    # budget totals: count each (tender, lot name, budget) once; result sub-lots only where the tender has no invitation rows
    inv_tc = set(inv.loc[inv["lot_source"] == "invitations", "tender_code"])
    inv["in_totals"] = False
    first = ~inv[inv["lot_source"] == "invitations"].duplicated(["tender_code", "lot_name", "budget"])
    inv.loc[first[first].index, "in_totals"] = True
    inv.loc[(inv["lot_source"] == "tender_results") & ~inv["tender_code"].isin(inv_tc), "in_totals"] = True
    inv["lot_seq"] = inv["lot_no"].str.split("/").str[-2]
    log("  result sub-lots", len(new))

    res_bids = b[["lot_no", "reg", "bid_amount", "bidder_status", "bidder_comment", "bidder_name", "match", "res_file", "res_row"]].rename(
        columns={"bidder_status": "bid_status", "bidder_comment": "bid_comment"})
    return inv, res_bids


def main():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    if os.path.exists(DB):
        os.remove(DB)
    con = duckdb.connect(DB)
    con.execute("SET preserve_insertion_order=false")

    # ---------------- invitations (lot grain) ----------------
    log("invitations")
    frames = []
    for f in sorted(glob.glob(SRC + "invitations-*.csv")):
        d = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
        d["source_file"] = os.path.basename(f)
        d["source_row"] = range(2, len(d) + 2)
        frames.append(d)
    inv = pd.concat(frames, ignore_index=True).rename(columns=INV_COLS)
    for c in ["budget", "year_budget", "bid_security", "contract_amount"]:
        inv[c] = num(inv[c])
    for c in ["tender_year", "bidder_count", "contract_count"]:
        inv[c] = num(inv[c]).astype("Int64")
    for c in ["announce_date", "publish_date", "deadline_date", "open_date"]:
        inv[c] = pd.to_datetime(inv[c], errors="coerce")
    inv["deadline_ts"] = pd.to_datetime(inv["deadline_date"].dt.strftime("%Y-%m-%d") + " " + inv["deadline_time"].fillna("00:00"), errors="coerce")
    inv["first_contract_date"] = pd.to_datetime(inv["contract_dates"].fillna("").str.split(";").str[0].str.strip(), errors="coerce")
    # the same lot appears in two yearly extract files in a few cases: keep the most complete copy
    inv["_completeness"] = inv.notna().sum(axis=1)
    inv = inv.sort_values("_completeness", ascending=False).drop_duplicates("lot_no").drop(columns="_completeness")
    inv["lot_seq"] = inv["lot_no"].str.split("/").str[-2]
    con.register("inv_df", inv)
    con.execute("CREATE TABLE lots AS SELECT * FROM inv_df")
    log("lots", len(inv))

    # ---------------- bid-level results (tender_results in the Power BI model) ----------------
    inv["contract_source"] = np.where(inv["contract_amount"].notna(), "contract", None)
    inv, res_bids = merge_results(inv, con)
    con.execute("DROP TABLE lots")
    con.register("inv_df2", inv)
    con.execute("CREATE TABLE lots AS SELECT * FROM inv_df2")
    log("lots after merge", len(inv))

    # ---------------- bids (lot x bidder) ----------------
    rows = []
    for r in inv[["lot_no", "tender_code", "bidder_regs", "winner_regs", "agency_reg"]].itertuples(index=False):
        bidders = split_regs(r.bidder_regs)
        winners = split_regs(r.winner_regs)
        for b in bidders:
            rows.append((r.lot_no, r.tender_code, b, int(b in winners), 1))
        for w in winners:
            if w not in bidders:
                rows.append((r.lot_no, r.tender_code, w, 1, 0))  # winner not in bidder list
    bids = pd.DataFrame(rows, columns=["lot_no", "tender_code", "reg", "is_winner", "in_bidder_list"])
    # attach bid amounts / statuses / names from the bid-level results
    bids = bids.merge(res_bids, on=["lot_no", "reg"], how="left")
    bids["bid_source"] = np.where(bids["bid_status"].notna(), "tender_results", "invitations")
    con.register("bids_df", bids)
    con.execute("CREATE TABLE bids AS SELECT * FROM bids_df")
    log("bids", len(bids))

    # ---------------- tenders portal metadata ----------------
    log("tenders")
    tf = []
    for f in sorted(glob.glob(SRC + "tenders_*.csv")):
        d = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
        d["source_file"] = os.path.basename(f)
        tf.append(d)
    t = pd.concat(tf, ignore_index=True)
    for c in ["totalBudget", "yearBudget"]:
        t[c] = num(t[c])
    for c in ["publishDate", "receiveDate", "openDate", "actionDate"]:
        t[c] = pd.to_datetime(t[c], errors="coerce")
    t = t.drop_duplicates("invitationNumber")
    con.register("t_df", t)
    con.execute("CREATE TABLE portal_lots AS SELECT * FROM t_df")
    log("portal_lots", len(t))

    # ---------------- company registry (filtered to procurement universe + 1 hop) ----------------
    log("entities")
    con.execute(f"CREATE TABLE entities_all AS SELECT * EXCLUDE(statementId) FROM {rc('entities')}")
    con.execute("CREATE TABLE entities AS SELECT DISTINCT ON (trim(recordId)) * REPLACE(trim(recordId) AS recordId) FROM entities_all WHERE recordId IS NOT NULL")
    con.execute("DROP TABLE entities_all")
    log("persons")
    con.execute(f"CREATE TABLE persons AS SELECT * EXCLUDE(statementId) FROM {rc('persons')}")
    log("relationships")
    con.execute(f"CREATE TABLE relationships AS SELECT * EXCLUDE(statementId) FROM {rc('relationships')}")
    con.execute("""CREATE TABLE universe AS
        SELECT DISTINCT 'mn-le-' || reg AS id FROM bids
        UNION SELECT DISTINCT 'mn-le-' || agency_reg FROM lots WHERE agency_reg IS NOT NULL""")
    # persons attached to universe companies, and every company those persons are attached to (1 hop)
    con.execute("""CREATE TABLE rel_core AS SELECT r.* FROM relationships r JOIN universe u ON r.subject = u.id""")
    con.execute("""CREATE TABLE rel_hop AS SELECT r.* FROM relationships r
        WHERE r.interestedParty IN (SELECT DISTINCT interestedParty FROM rel_core)""")
    log("interests (filtered)")
    con.execute(f"""CREATE TABLE interests AS SELECT * FROM {rc('interests')}
        WHERE subject IN (SELECT id FROM universe)""")
    for name in ["bans", "capital", "closures", "deregistrations", "reorganisations", "branches"]:
        log(name)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM {rc(name)}")
    log("activities (filtered)")
    con.execute(f"CREATE TABLE activities AS SELECT * FROM {rc('activities')} WHERE recordId IN (SELECT id FROM universe)")
    for name in ["aimag_city", "soum_district"]:
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM {rc(name)}")
    con.execute("CREATE TABLE ingest_meta AS SELECT now() AS ingested_at, ? AS source_folder", [SRC])
    for tname, in con.execute("SHOW TABLES").fetchall():
        n = con.execute(f"SELECT count(*) FROM {tname}").fetchone()[0]
        log(f"  {tname}: {n:,}")
    con.close()


if __name__ == "__main__":
    sys.exit(main())
