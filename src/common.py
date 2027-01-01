"""Shared paths + DB loader for Mini #42 (SAMPLE data).

The SQLite database is a rebuildable scratch artefact (gitignored,
never uploaded): raw messy CSV -> raw_customers table ->
sql/staging_build.sql (lookup tables + customers_clean view +
v_match_keys view) -> lesson queries.

CSV note: an empty field loads as an empty string '' (CSV cannot
distinguish '' from NULL). Every cleaning expression therefore
treats NULL and '' identically (COALESCE / NULLIF), and checks.py
probes true NULLs on a scratch database.
"""
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SQL_DIR = ROOT / "sql"
OUT = ROOT / "outputs"
DB_PATH = ROOT / "data" / "saffron_lane_SAMPLE.db"


def load_db():
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.execute(
        "CREATE TABLE raw_customers ("
        " customer_id INTEGER PRIMARY KEY,"
        " full_name TEXT, phone TEXT, email TEXT,"
        " address TEXT, city TEXT,"
        " source_channel TEXT, created_at TEXT)")
    with (RAW / "customers_messy_SAMPLE.csv").open(
            newline="", encoding="utf-8") as fh:
        rows = [(int(r["customer_id"]), r["full_name"], r["phone"],
                 r["email"], r["address"], r["city"],
                 r["source_channel"], r["created_at"])
                for r in csv.DictReader(fh)]
    con.executemany("INSERT INTO raw_customers VALUES (?,?,?,?,?,?,?,?)",
                    rows)
    con.executescript((SQL_DIR / "staging_build.sql").read_text(
        encoding="utf-8"))
    con.commit()
    return con


def run_sql_file(con, path):
    """Execute one lesson .sql file; return (header, rows)."""
    cur = con.execute(path.read_text(encoding="utf-8"))
    header = [d[0] for d in cur.description]
    return header, cur.fetchall()
