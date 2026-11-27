"""Read-only access to the analysis database (DuckDB) and the read/write case store (SQLite)."""
import datetime as dt
import hashlib
import json
import math
import os
import secrets
import sqlite3
import threading

import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("MPIIP_DB", os.path.join(ROOT, "data", "mpiip.duckdb"))
STORE_PATH = os.environ.get("MPIIP_STORE", os.path.join(ROOT, "data", "cases.sqlite"))

if not os.path.exists(DB_PATH):
    raise SystemExit(
        f"Missing analysis DB: {DB_PATH}\n"
        "Download the release asset into data/mpiip.duckdb, e.g.\n"
        "  gh release download v1.0 -R Uudusb/mpiip -p mpiip.duckdb -D data\n"
        "Or rebuild from CSVs:  python pipeline/ingest.py && python pipeline/analyze.py\n"
        "See README.md."
    )

_con = duckdb.connect(DB_PATH, read_only=True)
_lock = threading.Lock()


def _clean(v):
    if v is None:
        return None
    if isinstance(v, float):
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()[:19]
    if hasattr(v, "item"):
        try:
            return _clean(v.item())
        except Exception:  # noqa: BLE001
            return str(v)
    if isinstance(v, (bytes, bytearray)):
        return v.decode("utf-8", "replace")
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


def q(sql, params=None):
    """Run a read-only query; returns list of dicts with JSON-safe values."""
    cur = _con.cursor()
    try:
        cur.execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        return [{c: _clean(v) for c, v in zip(cols, row)} for row in cur.fetchall()]
    finally:
        cur.close()


def q1(sql, params=None):
    r = q(sql, params)
    return r[0] if r else None


def jl(s, default=None):
    try:
        return json.loads(s, parse_constant=lambda _c: None) if s else default  # NaN/Infinity -> null
    except Exception:  # noqa: BLE001
        return default


# ------------------------------------------------------------------ case store
def store():
    c = sqlite3.connect(STORE_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, full_name TEXT, role TEXT, pw_hash TEXT, salt TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, username TEXT, created_at TEXT, expires_at TEXT);
CREATE TABLE IF NOT EXISTS cases (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, summary TEXT, status TEXT, priority TEXT,
    assignee TEXT, created_by TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS case_items (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, kind TEXT, ref TEXT, label TEXT,
    note TEXT, added_by TEXT, added_at TEXT, UNIQUE(case_id, kind, ref));
CREATE TABLE IF NOT EXISTS case_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, body TEXT, author TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS flag_status (flag_id TEXT PRIMARY KEY, status TEXT, updated_by TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, username TEXT, action TEXT, detail TEXT, ip TEXT);
"""


def hash_pw(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()


def init_store():
    """Create tables; on first run create seed users with random passwords written to data/credentials.local.txt."""
    with _lock:
        c = store()
        c.executescript(SCHEMA)
        n = c.execute("SELECT count(*) FROM users").fetchone()[0]
        if n == 0:
            lines = ["# MPIIP seed accounts (generated on first start). Change or delete after first login.\n"]
            for user, name, role in [("admin", "Administrator", "admin"), ("investigator", "Lead Investigator", "investigator"),
                                     ("viewer", "Read-only Analyst", "viewer")]:
                pw = secrets.token_urlsafe(12)
                salt = secrets.token_hex(8)
                c.execute("INSERT INTO users VALUES (?,?,?,?,?,?)", (user, name, role, hash_pw(pw, salt), salt, now()))
                lines.append(f"{user}\t{role}\t{pw}\n")
            with open(cred_path(), "w", encoding="utf-8") as f:
                f.writelines(lines)
        c.commit()
        c.close()


def cred_path():
    """Seed credentials live next to the store they belong to (tests use their own store and never touch this file)."""
    default = os.path.join(ROOT, "data", "cases.sqlite")
    if os.path.abspath(STORE_PATH) == os.path.abspath(default):
        return os.path.join(ROOT, "data", "credentials.local.txt")
    return STORE_PATH + ".credentials.txt"


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def audit(username, action, detail="", ip=""):
    with _lock:
        c = store()
        c.execute("INSERT INTO audit (ts, username, action, detail, ip) VALUES (?,?,?,?,?)", (now(), username, action, str(detail)[:2000], ip))
        c.commit()
        c.close()


def srows(sql, params=()):
    c = store()
    try:
        return [dict(r) for r in c.execute(sql, params).fetchall()]
    finally:
        c.close()


def sexec(sql, params=()):
    with _lock:
        c = store()
        cur = c.execute(sql, params)
        c.commit()
        rid = cur.lastrowid
        c.close()
        return rid
