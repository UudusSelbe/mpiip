"""End-to-end API tests against the real analysis database.  Run:  python -m pytest tests -q   (or python tests/test_api.py)"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("MPIIP_STORE", os.path.join(ROOT, "data", "test_cases.sqlite"))
if os.path.exists(os.environ["MPIIP_STORE"]):
    os.remove(os.environ["MPIIP_STORE"])
sys.path.insert(0, os.path.join(ROOT, "backend"))

from fastapi.testclient import TestClient  # noqa: E402

import app as A  # noqa: E402
from data import hash_pw, sexec  # noqa: E402

c = TestClient(A.app)
for user, role in (("t_admin", "admin"), ("t_inv", "investigator"), ("t_view", "viewer")):
    sexec("INSERT OR REPLACE INTO users VALUES (?,?,?,?,?,?)", (user, user, role, hash_pw("test-password-1", "s"), "s", "now"))


def tok(user):
    r = c.post("/api/auth/login", json={"username": user, "password": "test-password-1"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


ADMIN, INV, VIEW = tok("t_admin"), tok("t_inv"), tok("t_view")


def get(path, h=VIEW, code=200):
    r = c.get(path, headers=h)
    assert r.status_code == code, (path, r.status_code, r.text[:300])
    return r.json() if code == 200 and "json" in r.headers.get("content-type", "") else r


def test_auth():
    assert c.get("/api/overview").status_code == 401
    assert c.post("/api/auth/login", json={"username": "t_view", "password": "x"}).status_code == 401
    assert c.post("/api/cases", json={"title": "x"}, headers=VIEW).status_code == 403
    assert c.get("/api/audit", headers=INV).status_code == 403


def test_overview_consistent():
    o = get("/api/overview")
    k = o["kpi"]
    assert k["tenders"] > 90000 and k["companies"] > 5000 and k["flags"] > 1000
    # KPI must equal an independent recount
    n = A.S.q1("SELECT count(*) n FROM a_tender_score WHERE score >= 60")["n"]
    assert k["high_tenders"] == n
    assert sum(r["n"] for r in o["risk_by_year"]) > 0


def test_flags_filters_and_detail():
    f = get("/api/flags?rule=T11&limit=5")
    assert f["total"] == A.S.q1("SELECT count(*) n FROM a_flags WHERE rule='T11'")["n"]
    assert all(r["rule"] == "T11" for r in f["rows"])
    d = get(f"/api/flags/{f['rows'][0]['flag_id']}")
    assert d["evidence"]["pairs"] and d["source"]  # evidence + lineage to CSV rows
    s = get("/api/flags?sort=score&limit=10")["rows"]
    assert [r["score"] for r in s] == sorted([r["score"] for r in s], reverse=True)
    y = get("/api/flags?year=2023&limit=20")["rows"]
    assert all(r["year"] == 2023 for r in y)


def test_company_tender_graph():
    top = get("/api/companies?limit=3")["rows"][0]
    co = get(f"/api/company/{top['reg']}")
    assert co["profile"]["score"] == top["score"] and co["bids"]
    code = co["bids"][0]["tender_code"]
    t = get(f"/api/tender/{code}")
    assert any(b["reg"] == top["reg"] for b in t["bidders"])
    g = get(f"/api/graph?center={top['reg']}&depth=1")
    assert any(n["id"] == top["reg"] for n in g["nodes"])
    ids = {n["id"] for n in g["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    get("/api/company/0000000", code=404)


def test_linked_flag_is_real():
    """Every T11 flag must be backed by a shared active person or corporate link in the raw registry."""
    for r in A.S.q("SELECT evidence FROM a_flags WHERE rule='T11' LIMIT 20"):
        p = A.S.jl(r["evidence"])["pairs"][0]
        lk = p["links"][0]
        if lk["link_type"] == "shared_person":
            n = A.S.q1("""SELECT count(*) n FROM (SELECT interestedParty FROM relationships WHERE subject = ? AND status='Идэвхтэй'
                          INTERSECT SELECT interestedParty FROM relationships WHERE subject = ? AND status='Идэвхтэй')""",
                       ["mn-le-" + p["a"], "mn-le-" + p["b"]])["n"]
            assert n >= 1


def test_modules():
    for path in ("/api/bidrigging", "/api/price", "/api/agencies", "/api/geo", "/api/geo?level=soum&aimag=Улаанбаатар",
                 "/api/methodology", "/api/networks", "/api/search?q=Сод", "/api/search?q=sodmongol", "/api/pairs?min_co=3"):
        get(path)
    a = get("/api/agencies?limit=1")["rows"][0]
    get(f"/api/agency/{a['agency_reg']}")


def test_assistant():
    cases = {
        "Which companies appear to be competing against their own related companies?": "linked_bidders",
        "Which company networks have the highest risk?": "networks",
        "Which agencies repeatedly award contracts to connected companies?": "agency_linked",
        "Find all cases of potential bid rotation": "rotation",
        "Which tenders have suspiciously similar bid prices?": "similar_prices",
        "Show companies that repeatedly lose to one specific competitor": "lose_to",
        "Which newly established companies won unusually large contracts?": "new_companies",
        "Find all procurement anomalies in 2025": "year",
        "Өөрийн холбоотой компанитайгаа өрсөлдсөн компаниуд аль вэ?": "linked_bidders",
        "2025 оны зөрчлүүдийг харуул": "year",
    }
    for qn, intent in cases.items():
        r = c.post("/api/assistant", json={"question": qn}, headers=VIEW).json()
        assert r["intent"] == intent, (qn, r["intent"])
        assert r["rows"] and r["limitations"]
    top = get("/api/companies?limit=1")["rows"][0]
    r = c.post("/api/assistant", json={"question": f"Why does {top['reg']} have a high risk score?"}, headers=VIEW).json()
    assert r["intent"] == "explain" and str(top["score"]) in r["answer"]
    r = c.post("/api/assistant", json={"question": "2025 оны зөрчил"}, headers=VIEW).json()
    assert r["lang"] == "mn"


def test_cases_and_exports():
    cid = c.post("/api/cases", json={"title": "Test case"}, headers=INV).json()["id"]
    top = get("/api/companies?limit=1")["rows"][0]
    assert c.post(f"/api/cases/{cid}/items", json={"kind": "company", "ref": top["reg"], "label": top["name"]}, headers=INV).status_code == 200
    assert c.post(f"/api/cases/{cid}/notes", json={"body": "note"}, headers=INV).status_code == 200
    assert len(get(f"/api/cases/{cid}")["items"]) == 1
    for path, magic in ((f"/api/report/case/{cid}?fmt=pdf", b"%PDF"), (f"/api/report/company/{top['reg']}?fmt=pdf&lang=mn", b"%PDF"),
                        (f"/api/report/company/{top['reg']}?fmt=xlsx", b"PK"), ("/api/export/flags.xlsx?rule=T11", b"PK")):
        r = c.get(path, headers=VIEW)
        assert r.status_code == 200 and r.content[:4].startswith(magic), path
    t = c.get("/api/export/flags.csv?rule=T13", headers=VIEW)
    assert t.status_code == 200 and t.text.count("\n") - 1 == A.S.q1("SELECT count(*) n FROM a_flags WHERE rule='T13'")["n"]
    assert any(a["action"] == "case_create" for a in get("/api/audit", h=ADMIN))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_bid_price_flags_backed_by_bids():
    """T19 must point at >=2 different companies with the same bid amount in that lot; T20 rejected bid must be cheaper than the winner."""
    for r in A.S.q("SELECT lot_no, evidence FROM a_flags WHERE rule='T19' LIMIT 25"):
        e = A.S.jl(r["evidence"])
        for x in e["identical"]:
            n = A.S.q1("SELECT count(DISTINCT reg) n FROM bids WHERE lot_no = ? AND bid_amount = ?", [r["lot_no"], x["amount"]])["n"]
            assert n >= 2
    for r in A.S.q("SELECT lot_no, evidence FROM a_flags WHERE rule='T20' LIMIT 25"):
        e = A.S.jl(r["evidence"])
        assert e["lowest_bid"] < e["winning_bid"]
        st = A.S.q1("SELECT bid_status FROM bids WHERE lot_no = ? AND reg = ?", [r["lot_no"], e["lowest_rejected"]])
        assert st["bid_status"] == "Хасагдсан"


def test_budget_totals_not_double_counted():
    k = get("/api/overview")["kpi"]
    naive = A.S.q1("SELECT sum(budget) b FROM a_lot")["b"]
    assert k["budget_total"] < naive


def test_audience_views():
    a = get("/api/agencies?sort=tenders&limit=1")["rows"][0]["agency_reg"]
    f = get(f"/api/aud/agency/{a}")
    assert f["agency"]["tenders"] > 0 and f["reasons"] and f["winners"]
    tc = A.S.q1("SELECT tender_code FROM a_flags WHERE rule='T11' LIMIT 1")["tender_code"]
    c1, c2 = get("/api/aud/check?tender=" + tc), get("/api/aud/check?tender=" + tc)
    assert [x["reg"] for x in c1["companies"]] == [x["reg"] for x in c2["companies"]]  # deterministic
    assert c1["links"] or c1["shared_persons"] or c1["parents"]  # a T11 tender must show its registry link
    loc = get("/api/aud/local?aimag=Увс&year=2023")
    assert loc["summary"]["purchases"] > 0 and loc["rows"]
    assert get("/api/aud/places")
