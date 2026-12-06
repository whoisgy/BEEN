"""
Database access.

One SQLite connection per HTTP request, stored on Flask's `g` object and
closed automatically when the request ends.

The connection runs in *autocommit* mode (isolation_level=None): each
statement is saved immediately — unless we open a transaction ourselves
with `with transaction(db):`. Inside that block, every statement succeeds
together or is undone together. That is how credit transfers stay
consistent (Section 3.6.2: "all balance changes succeed or fail together").
"""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from flask import current_app, g


def connect(path):
    conn = sqlite3.connect(path, isolation_level=None, timeout=10)
    conn.row_factory = sqlite3.Row            # rows behave like dicts: row["email"]
    conn.execute("PRAGMA foreign_keys = ON")   # SQLite needs this per connection
    conn.execute("PRAGMA journal_mode = WAL")  # readers don't block the writer
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction(db):
    """All-or-nothing block.

    BEGIN IMMEDIATE takes the write lock straight away, so two requests
    cannot both read "slot is open" and then both book it.
    """
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    else:
        db.execute("COMMIT")


def init_db(path):
    """Create a fresh database from schema.sql."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    for f in (path, path + "-wal", path + "-shm"):   # WAL mode keeps two side files
        if os.path.exists(f):
            os.remove(f)
    conn = connect(path)
    with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.close()


def now():
    """Current local time as 'YYYY-MM-DD HH:MM:SS' — the format used in every table."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def rows(cursor):
    """Turn sqlite3.Row objects into plain dicts so Flask can send them as JSON."""
    return [dict(r) for r in cursor.fetchall()]


def one(cursor):
    r = cursor.fetchone()
    return dict(r) if r else None
