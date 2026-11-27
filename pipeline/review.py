import duckdb,json
c=duckdb.connect('data/mpiip.duckdb',read_only=True)
def q(s,n=25):
    print('>>',s.strip()[:100]); print(c.sql(s).df().head(n).to_string()[:6000]); print()
q("select rule, count(*) n, count(distinct tender_code) tenders, round(sum(value)/1e9,1) bn from a_flags group by 1 order by 1")
q("select link_type, strength, count(*) from a_links group by all order by 3 desc")
q("select case when score>=80 then 'crit' when score>=60 then 'high' when score>=35 then 'med' else 'low' end b, count(*) from a_tender_score group by 1")
q("select case when score>=80 then 'crit' when score>=60 then 'high' when score>=35 then 'med' else 'low' end b, count(*) from a_company_score group by 1")
q("select tender_code, score, rules, agency, round(value/1e6) mn from a_tender_score order by score desc limit 15")
q("select s.reg, c.name, s.score, c.lots_bid, c.lots_won, round(c.award_value/1e6) mn, s.contributions from a_company_score s join a_company c using(reg) order by score desc limit 12")
q("select network_id,size,co_bidding_pairs,co_bid_tenders,round(award_value/1e6) mn,score from a_network order by score desc limit 12")
q("select agency, score, round(hhi,2) hhi, single_rate, cancel_rate, awards from a_agency_score order by score desc limit 12")
q("select evidence from a_flags where rule='T11' order by value desc nulls last limit 2")
q("select evidence from a_flags where rule='P02' limit 2")
