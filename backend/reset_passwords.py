"""Regenerate passwords for the seed accounts (admin / investigator / viewer) and write them to data/credentials.local.txt.
Usage:  python backend/reset_passwords.py"""
import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data import cred_path, hash_pw, init_store, now, sexec, srows  # noqa: E402

init_store()
lines = ["# MPIIP seed accounts (regenerated). Change or delete after first login.\n"]
for user, name, role in [("admin", "Administrator", "admin"), ("investigator", "Lead Investigator", "investigator"), ("viewer", "Read-only Analyst", "viewer")]:
    pw = secrets.token_urlsafe(12)
    salt = secrets.token_hex(8)
    if srows("SELECT 1 FROM users WHERE username = ?", (user,)):
        sexec("UPDATE users SET pw_hash = ?, salt = ? WHERE username = ?", (hash_pw(pw, salt), salt, user))
    else:
        sexec("INSERT INTO users VALUES (?,?,?,?,?,?)", (user, name, role, hash_pw(pw, salt), salt, now()))
    sexec("DELETE FROM sessions WHERE username = ?", (user,))
    lines.append(f"{user}\t{role}\t{pw}\n")
with open(cred_path(), "w", encoding="utf-8") as f:
    f.writelines(lines)
print("seed passwords written to", cred_path())
