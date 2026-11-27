import duckdb
c=duckdb.connect('data/mpiip.duckdb',read_only=True)
def q(s,n=40):
    print('>>',s.strip()[:120]); print(c.sql(s).df().head(n).to_string()[:5000]); print()
q("""select method, count(*), quantile_cont(budget,[0.5,0.9,0.95,0.99]) q, max(budget) from lots group by 1 order by 2 desc limit 8""")
q("""select floor(budget/10e6)*10 mln, count(*) from lots where method='Харьцуулалтын арга' and budget<400e6 group by 1 order by 1""",50)
q("""select method, quantile_cont(date_diff('day',publish_date,deadline_ts),[0.01,0.05,0.25,0.5]) from lots where status='Үр дүн гарсан' group by 1 order by count(*) desc limit 6""")
q("""select count(*) from rel_core r join lots l on r.subject='mn-le-'||l.agency_reg where r.status='Идэвхтэй' limit 1""")
q("""with ag as (select distinct 'mn-le-'||agency_reg id from lots)
select r.role, count(*) from relationships r join ag on r.subject=ag.id where r.status='Идэвхтэй' group by 1""")
q("""with ag as (select distinct agency_reg from lots),
ap as (select r.subject agency, r.interestedParty p, r.role from relationships r join ag on r.subject='mn-le-'||ag.agency_reg where r.status='Идэвхтэй' and r.interestedParty like 'mn-person-%'),
bp as (select distinct b.reg, b.lot_no, l.agency_reg, b.is_winner, r.interestedParty p, r.role from bids b join lots l using(lot_no) join rel_core r on r.subject='mn-le-'||b.reg where r.status='Идэвхтэй' and r.interestedParty like 'mn-person-%')
select count(*), count(distinct bp.reg), sum(is_winner) from bp join ap on ap.agency='mn-le-'||bp.agency_reg and ap.p=bp.p""")
q("""select publish_time, count(*) from lots group by 1 order by 2 desc limit 5""")
q("""select category, count(*) n, median(contract_amount/budget) from lots where contract_amount>0 and budget>0 group by 1""")
q("""select bidder_count>1 comp, count(*), median(contract_amount/budget), avg(contract_amount/budget) from lots l where contract_amount>0 and budget>0 and contract_count=1 and winner_regs not like '%;%' and (select count(*) from lots l2 where l2.tender_code=l.tender_code and l2.contract_amount=l.contract_amount)=1 group by 1""")
