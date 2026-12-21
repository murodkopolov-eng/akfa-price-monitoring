import sqlite3, os
from datetime import datetime, timezone

DB_PATH = os.environ.get("DB_PATH", "prices.db")


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS prices(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            material TEXT NOT NULL,
            price REAL NOT NULL,
            fetched_at TEXT NOT NULL)""")
        cols = {r["name"] for r in c.execute("PRAGMA table_info(prices)")}
        for col in ("change", "change_pct", "fx"):      # migrate older databases
            if col not in cols:
                c.execute(f"ALTER TABLE prices ADD COLUMN {col} REAL")


def save_price(material, price, change=None, change_pct=None, fx=None):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _conn() as c:
        c.execute("INSERT INTO prices(material, price, fetched_at, change, change_pct, fx) "
                  "VALUES (?,?,?,?,?,?)", (material, price, ts, change, change_pct, fx))


def latest():
    """Each material's most recent row."""
    with _conn() as c:
        return c.execute("""SELECT p.* FROM prices p JOIN
            (SELECT material, MAX(id) mid FROM prices GROUP BY material) m
            ON p.id = m.mid""").fetchall()


def history(limit=None):
    """Newest first."""
    q = ("SELECT material, price, change, change_pct, fx, fetched_at FROM prices "
         "ORDER BY id DESC")
    if limit:
        q += f" LIMIT {int(limit)}"
    with _conn() as c:
        return c.execute(q).fetchall()