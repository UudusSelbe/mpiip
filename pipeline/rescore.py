"""Re-run only the scoring step on existing flags (after weight/calibration changes)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import analyze as A  # noqa: E402
from rules import RULES  # noqa: E402

con = A.duckdb.connect(A.DB)
W = {r["code"]: r for r in RULES}
A.put(con, "a_rules", A.pd.DataFrame(RULES))
fl = con.execute("SELECT * FROM a_flags").df()
fl["weight"] = fl.rule.map(lambda r: W[r]["weight"])
fl["severity"] = fl.rule.map(lambda r: W[r]["severity"])
m = fl.rule == "T20"
fl.loc[m, "strength"] = [min(1.0, 0.3 + (json.loads(e).get("premium") or 0)) for e in fl.loc[m, "evidence"]]
A.put(con, "a_flags", fl)
comp = con.execute("SELECT * FROM a_company").df()
ag = con.execute("SELECT * FROM a_agency_base").df()
pairs = con.execute("SELECT * FROM a_pairs").df()
links = con.execute("SELECT * FROM a_links").df()
lots = con.execute("SELECT * FROM a_lot").df()
A.score_all(con, fl, comp, ag, pairs, links, lots)
con.close()
print("rescored")
