"""MPIIP API server (FastAPI). Run:  python backend/app.py   (http://127.0.0.1:8765)"""
import os
import secrets
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pipeline"))

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import assistant  # noqa: E402
import audience as AUD  # noqa: E402
import reports  # noqa: E402
import services as S  # noqa: E402
from data import ROOT, audit, hash_pw, init_store, now, sexec, srows  # noqa: E402

app = FastAPI(title="MPIIP — Mongolian Procurement Integrity Intelligence Platform", version="1.0")
init_store()
ROLES = {"viewer": 1, "investigator": 2, "admin": 3}


# ------------------------------------------------------------------ auth
def current_user(request: Request, authorization: str = Header(default="")):
    tok = authorization.removeprefix("Bearer ").strip() or request.query_params.get("token", "")
    if not tok:
        raise HTTPException(401, "login required")
    r = srows("SELECT s.username, s.expires_at, u.role, u.full_name FROM sessions s JOIN users u USING (username) WHERE token = ?", (tok,))
    if not r or r[0]["expires_at"] < now():
        raise HTTPException(401, "session expired")
    u = r[0]
    u["ip"] = request.client.host if request.client else ""
    return u


def need(role):
    def dep(u=Depends(current_user)):
        if ROLES[u["role"]] < ROLES[role]:
            raise HTTPException(403, f"{role} role required")
        return u
    return dep


@app.post("/api/auth/login")
def login(request: Request, body: dict = Body(...)):
    r = srows("SELECT * FROM users WHERE username = ?", (body.get("username", ""),))
    if not r or hash_pw(body.get("password", ""), r[0]["salt"]) != r[0]["pw_hash"]:
        audit(body.get("username", "?"), "login_failed", "", request.client.host if request.client else "")
        raise HTTPException(401, "invalid credentials")
    tok = secrets.token_urlsafe(32)
    sexec("INSERT INTO sessions VALUES (?,?,?,?)", (tok, r[0]["username"], now(), (datetime.now() + timedelta(hours=12)).isoformat(timespec="seconds")))
    audit(r[0]["username"], "login", "", request.client.host if request.client else "")
    return dict(token=tok, username=r[0]["username"], role=r[0]["role"], full_name=r[0]["full_name"])


@app.post("/api/auth/logout")
def logout(u=Depends(current_user), authorization: str = Header(default="")):
    sexec("DELETE FROM sessions WHERE token = ?", (authorization.removeprefix("Bearer ").strip(),))
    return dict(ok=True)


@app.get("/api/auth/me")
def me(u=Depends(current_user)):
    return u


@app.post("/api/auth/password")
def change_password(body: dict = Body(...), u=Depends(current_user)):
    pw = body.get("password", "")
    if len(pw) < 10:
        raise HTTPException(400, "password must be at least 10 characters")
    salt = secrets.token_hex(8)
    sexec("UPDATE users SET pw_hash = ?, salt = ? WHERE username = ?", (hash_pw(pw, salt), salt, u["username"]))
    audit(u["username"], "password_change", "", u["ip"])
    return dict(ok=True)


# ------------------------------------------------------------------ read endpoints (viewer+)
def nf(x):
    if x is None:
        raise HTTPException(404, "not found")
    return x


@app.get("/api/overview")
def overview(u=Depends(current_user)):
    return S.overview()


@app.get("/api/search")
def search(q: str, u=Depends(current_user)):
    return S.search(q)


@app.get("/api/flags")
def flags(rule: str = None, category: str = None, severity: str = None, q: str = None, agency: str = None, year: int = None,
          reg: str = None, min_score: float = None, status: str = None, sort: str = "score", order: str = "desc",
          limit: int = 50, offset: int = 0, u=Depends(current_user)):
    statuses = None
    if status:
        ids = [r["flag_id"] for r in srows("SELECT flag_id FROM flag_status WHERE status = ?", (status,))]
        statuses = ids if status != "new" else None
    out = S.flags(rule, category, severity, q, agency, year, reg, min_score, sort, order, min(limit, 500), offset, statuses)
    st = {r["flag_id"]: r for r in srows("SELECT * FROM flag_status")}
    if status == "new":
        out["rows"] = [r for r in out["rows"] if r["flag_id"] not in st]
    for r in out["rows"]:
        r["status"] = st.get(r["flag_id"], {}).get("status", "new")
    return out


@app.get("/api/flags/{fid}")
def flag(fid: str, u=Depends(current_user)):
    f = nf(S.flag_detail(fid))
    f["status"] = (srows("SELECT * FROM flag_status WHERE flag_id = ?", (fid,)) or [{"status": "new"}])[0]
    return f


@app.post("/api/flags/{fid}/status")
def set_flag_status(fid: str, body: dict = Body(...), u=Depends(need("investigator"))):
    st = body.get("status")
    if st not in ("new", "reviewing", "escalated", "dismissed", "confirmed"):
        raise HTTPException(400, "bad status")
    sexec("INSERT OR REPLACE INTO flag_status VALUES (?,?,?,?)", (fid, st, u["username"], now()))
    audit(u["username"], "flag_status", f"{fid}={st}", u["ip"])
    return dict(ok=True)


@app.get("/api/rules")
def rules(u=Depends(current_user)):
    return S.q("SELECT * FROM a_rules")


@app.get("/api/companies")
def companies(sort: str = "score", q: str = None, limit: int = 100, offset: int = 0, u=Depends(current_user)):
    col = {"score": "s.score", "value": "c.award_value", "bids": "c.lots_bid", "wins": "c.lots_won", "winrate": "c.win_rate"}.get(sort, "s.score")
    where, p = "", []
    if q:
        where, p = "WHERE c.name ILIKE ? OR c.reg = ? OR c.name_latin ILIKE ?", [f"%{q}%", q, f"%{q.lower()}%"]
    rows = S.q(f"""SELECT c.reg, c.name, c.founding_date, c.reg_status, c.tenders_bid, c.tenders_won, c.lots_bid, c.lots_won, c.win_rate,
                          c.award_value, c.agencies_won, s.score, s.n_rules FROM a_company c LEFT JOIN a_company_score s USING (reg)
                   {where} ORDER BY {col} DESC NULLS LAST LIMIT ? OFFSET ?""", p + [min(limit, 500), offset])
    total = S.q1(f"SELECT count(*) n FROM a_company c {where}", p)["n"]
    return dict(total=total, rows=rows)


@app.get("/api/company/{reg}")
def company(reg: str, u=Depends(current_user)):
    audit(u["username"], "view_company", reg, u["ip"])
    return nf(S.company(reg))


@app.get("/api/person/{pid}")
def person(pid: str, u=Depends(current_user)):
    return S.person(pid)


@app.get("/api/tender/{code:path}")
def tender(code: str, u=Depends(current_user)):
    audit(u["username"], "view_tender", code, u["ip"])
    return nf(S.tender(code))


@app.get("/api/graph")
def graph(center: str, depth: int = 1, cobid: bool = True, u=Depends(current_user)):
    return S.graph(center, max(1, min(depth, 3)), cobid)


@app.get("/api/networks")
def networks(limit: int = 30, offset: int = 0, u=Depends(current_user)):
    return S.top_networks(limit, offset)


@app.get("/api/bidrigging")
def bidrigging(u=Depends(current_user)):
    return S.bidrigging()


@app.get("/api/pairs")
def pairs(reg: str = None, min_co: int = 1, linked: bool = False, limit: int = 200, u=Depends(current_user)):
    return S.pairs(reg, min_co, linked, min(limit, 1000))


@app.get("/api/price")
def price(category: str = None, u=Depends(current_user)):
    return S.price(category)


@app.get("/api/agencies")
def agencies(sort: str = "score", q: str = None, limit: int = 100, offset: int = 0, u=Depends(current_user)):
    return S.agencies(sort, q, min(limit, 500), offset)


@app.get("/api/agency/{reg}")
def agency(reg: str, u=Depends(current_user)):
    return nf(S.agency(reg))


@app.get("/api/geo")
def geo(level: str = "aimag", aimag: str = None, u=Depends(current_user)):
    return S.geo(level, aimag)


@app.get("/api/methodology")
def methodology(u=Depends(current_user)):
    return S.methodology()


@app.get("/api/aud/agency/{reg}")
def aud_agency(reg: str, u=Depends(current_user)):
    return nf(AUD.agency_facts(reg))


@app.get("/api/aud/check")
def aud_check(regs: str = "", tender: str = None, u=Depends(current_user)):
    audit(u["username"], "bidder_check", tender or regs, u["ip"])
    return AUD.check_bidders(regs.replace(";", ",").split(","), tender)


@app.get("/api/aud/local")
def aud_local(aimag: str = None, soum: str = None, year: int = None, q: str = None, limit: int = 60, offset: int = 0, u=Depends(current_user)):
    return AUD.local_view(aimag, soum, year, q, min(limit, 300), offset)


@app.get("/api/aud/signs")
def aud_signs(u=Depends(current_user)):
    return AUD.signs()


@app.get("/api/aud/places")
def aud_places(u=Depends(current_user)):
    return AUD.places()


@app.post("/api/assistant")
def ask(body: dict = Body(...), u=Depends(current_user)):
    text = (body.get("question") or "").strip()[:1000]
    audit(u["username"], "assistant", text, u["ip"])
    return assistant.answer(text)


# ------------------------------------------------------------------ cases (investigator+ to write)
@app.get("/api/cases")
def cases(u=Depends(current_user)):
    return srows("""SELECT c.*, (SELECT count(*) FROM case_items i WHERE i.case_id = c.id) items,
                           (SELECT count(*) FROM case_notes n WHERE n.case_id = c.id) notes FROM cases c ORDER BY updated_at DESC""")


@app.post("/api/cases")
def create_case(body: dict = Body(...), u=Depends(need("investigator"))):
    cid = sexec("INSERT INTO cases (title, summary, status, priority, assignee, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (body.get("title") or "Untitled case", body.get("summary", ""), "open", body.get("priority", "medium"),
                 body.get("assignee") or u["username"], u["username"], now(), now()))
    audit(u["username"], "case_create", cid, u["ip"])
    return dict(id=cid)


@app.get("/api/cases/{cid}")
def get_case(cid: int, u=Depends(current_user)):
    c = srows("SELECT * FROM cases WHERE id = ?", (cid,))
    if not c:
        raise HTTPException(404)
    return dict(case=c[0], items=srows("SELECT * FROM case_items WHERE case_id = ? ORDER BY added_at", (cid,)),
                notes=srows("SELECT * FROM case_notes WHERE case_id = ? ORDER BY created_at DESC", (cid,)))


@app.put("/api/cases/{cid}")
def update_case(cid: int, body: dict = Body(...), u=Depends(need("investigator"))):
    allowed = {k: v for k, v in body.items() if k in ("title", "summary", "status", "priority", "assignee")}
    if allowed.get("status") and allowed["status"] not in ("open", "in_progress", "escalated", "closed_substantiated", "closed_unsubstantiated"):
        raise HTTPException(400, "bad status")
    for k, v in allowed.items():
        sexec(f"UPDATE cases SET {k} = ?, updated_at = ? WHERE id = ?", (v, now(), cid))
    audit(u["username"], "case_update", f"{cid} {allowed}", u["ip"])
    return dict(ok=True)


@app.post("/api/cases/{cid}/items")
def add_item(cid: int, body: dict = Body(...), u=Depends(need("investigator"))):
    if body.get("kind") not in ("company", "tender", "flag", "network", "person", "agency"):
        raise HTTPException(400, "bad kind")
    sexec("INSERT OR IGNORE INTO case_items (case_id, kind, ref, label, note, added_by, added_at) VALUES (?,?,?,?,?,?,?)",
          (cid, body["kind"], body["ref"], body.get("label", ""), body.get("note", ""), u["username"], now()))
    sexec("UPDATE cases SET updated_at = ? WHERE id = ?", (now(), cid))
    audit(u["username"], "case_add_item", f"{cid} {body['kind']}:{body['ref']}", u["ip"])
    return dict(ok=True)


@app.delete("/api/cases/{cid}/items/{iid}")
def del_item(cid: int, iid: int, u=Depends(need("investigator"))):
    sexec("DELETE FROM case_items WHERE id = ? AND case_id = ?", (iid, cid))
    audit(u["username"], "case_remove_item", f"{cid} {iid}", u["ip"])
    return dict(ok=True)


@app.post("/api/cases/{cid}/notes")
def add_note(cid: int, body: dict = Body(...), u=Depends(need("investigator"))):
    sexec("INSERT INTO case_notes (case_id, body, author, created_at) VALUES (?,?,?,?)", (cid, body.get("body", "")[:5000], u["username"], now()))
    sexec("UPDATE cases SET updated_at = ? WHERE id = ?", (now(), cid))
    audit(u["username"], "case_note", cid, u["ip"])
    return dict(ok=True)


@app.get("/api/users")
def users(u=Depends(current_user)):
    return srows("SELECT username, full_name, role FROM users ORDER BY username")


@app.post("/api/users")
def create_user(body: dict = Body(...), u=Depends(need("admin"))):
    if body.get("role") not in ROLES or len(body.get("password", "")) < 10:
        raise HTTPException(400, "role must be viewer/investigator/admin and password >= 10 chars")
    salt = secrets.token_hex(8)
    sexec("INSERT INTO users VALUES (?,?,?,?,?,?)", (body["username"], body.get("full_name", ""), body["role"], hash_pw(body["password"], salt), salt, now()))
    audit(u["username"], "user_create", body["username"], u["ip"])
    return dict(ok=True)


@app.get("/api/audit")
def audit_log(limit: int = 200, u=Depends(need("admin"))):
    return srows("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (min(limit, 2000),))


# ------------------------------------------------------------------ exports
def _file(content, name, mime):
    return Response(content, media_type=mime, headers={"Content-Disposition": f"attachment; filename=\"{name}\""})


@app.get("/api/export/flags.{fmt}")
def export_flags(fmt: str, rule: str = None, category: str = None, q: str = None, agency: str = None, year: int = None,
                 reg: str = None, min_score: float = None, u=Depends(current_user)):
    rows = S.flags(rule, category, None, q, agency, year, reg, min_score, "score", "desc", 20000, 0)["rows"]
    for r in rows:
        r["companies"] = "; ".join(f"{c['name']} ({c['reg']})" for c in r["companies"])
        r.pop("regs", None)
    audit(u["username"], "export_flags", f"{fmt} n={len(rows)}", u["ip"])
    cols = ["flag_id", "rule", "name_en", "name_mn", "category", "severity", "score", "tender_code", "tender_name", "lot_no", "agency",
            "companies", "value", "year", "detected_at", "evidence"]
    if fmt == "csv":
        return _file(reports.rows_to_csv(rows, cols).encode("utf-8"), "mpiip_flags.csv", "text/csv")
    return _file(reports.rows_to_xlsx(rows, cols, "flags"), "mpiip_flags.xlsx",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/export/{what}.{fmt}")
def export_table(what: str, fmt: str, u=Depends(current_user)):
    data = {"companies": lambda: companies("score", None, 500, 0, u)["rows"],
            "agencies": lambda: S.agencies("score", None, 500, 0)["rows"],
            "pairs": lambda: S.pairs(None, 2, False, 1000),
            "networks": lambda: S.top_networks(500)}.get(what)
    if not data:
        raise HTTPException(404)
    rows = data()
    audit(u["username"], "export", f"{what}.{fmt}", u["ip"])
    if fmt == "csv":
        return _file(reports.rows_to_csv(rows).encode("utf-8"), f"mpiip_{what}.csv", "text/csv")
    return _file(reports.rows_to_xlsx(rows, None, what), f"mpiip_{what}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/report/{kind}/{ref:path}")
def report(kind: str, ref: str, fmt: str = "pdf", lang: str = "en", u=Depends(current_user)):
    lang = "mn" if lang == "mn" else "en"
    build = {"company": reports.build_company, "tender": reports.build_tender, "case": lambda r, l: reports.build_case(int(r), l)}.get(kind)
    if not build:
        raise HTTPException(404)
    rep = nf(build(ref, lang))
    audit(u["username"], "report", f"{kind}:{ref} {fmt} {lang}", u["ip"])
    safe = "".join(ch if ch.isalnum() else "_" for ch in ref)[:40]
    if fmt == "xlsx":
        return _file(reports.to_xlsx(rep), f"mpiip_{kind}_{safe}_{lang}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return _file(reports.to_pdf(rep), f"mpiip_{kind}_{safe}_{lang}.pdf", "application/pdf")


@app.exception_handler(Exception)
async def err(request: Request, exc: Exception):
    return JSONResponse({"detail": f"{type(exc).__name__}: {exc}"}, status_code=500)


FRONT = os.path.join(ROOT, "frontend")
app.mount("/static", StaticFiles(directory=FRONT), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(FRONT, "index.html"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.environ.get("MPIIP_HOST", "127.0.0.1"), port=int(os.environ.get("MPIIP_PORT", "8765")))
