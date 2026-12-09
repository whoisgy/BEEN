"""
Database access.

One database connection per HTTP request, stored on Flask's `g` object and
closed automatically when the request ends.

Two kinds of database, same code:
  * a local SQLite file (instance/been.db)         — when you run on your laptop
  * a Turso database in the cloud (libsql://...)   — when deployed to Vercel
`connect()` picks one from the DATABASE setting. Both give back an object
with .execute(), and rows you read with row["column"].

Connections run in *autocommit* mode: each statement is saved immediately,
unless we open a transaction ourselves with `with transaction(db):`. Inside
that block, every statement succeeds together or is undone together. That
is how credit transfers stay consistent (Section 3.6.2: "all balance
changes succeed or fail together").
"""
import os
import sqlite3
from contextlib import contextmanager

from flask import current_app, g

from .clock import stamp
from .turso import TursoConnection


def is_remote(database):
    return database.startswith(("libsql://", "https://", "http://"))


def connect(database, auth_token=None):
    if is_remote(database):
        conn = TursoConnection(database, auth_token)
    else:
        conn = sqlite3.connect(database, isolation_level=None, timeout=10)
        conn.row_factory = sqlite3.Row             # rows behave like dicts: row["email"]
        conn.execute("PRAGMA journal_mode = WAL")  # readers don't block the writer
    conn.execute("PRAGMA foreign_keys = ON")       # SQLite needs this per connection
    return conn


def connect_app_db(app=None):
    cfg = (app or current_app).config
    return connect(cfg["DATABASE"], cfg.get("DATABASE_AUTH_TOKEN"))


def get_db():
    if "db" not in g:
        g.db = connect_app_db()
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


def init_db(database, auth_token=None):
    """Create a fresh, empty database from schema.sql (deleting what was there)."""
    with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as f:
        schema = f.read()

    if is_remote(database):
        conn = connect(database, auth_token)
        conn.execute("PRAGMA foreign_keys = OFF")
        existing = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_litestream%' AND name NOT LIKE 'libsql_%'"
        ).fetchall()
        for row in existing:                       # dropping a table also drops its indexes
            conn.execute(f'DROP TABLE IF EXISTS "{row[0]}"')
        conn.executescript(schema)
        conn.close()
        return

    os.makedirs(os.path.dirname(database) or ".", exist_ok=True)
    for f in (database, database + "-wal", database + "-shm"):   # WAL mode keeps two side files
        if os.path.exists(f):
            os.remove(f)
    conn = connect(database)
    conn.executescript(schema)
    conn.close()


def now():
    """Current platform time as 'YYYY-MM-DD HH:MM:SS' — the format used in every table."""
    return stamp()


def rows(cursor):
    """Turn rows into plain dicts so Flask can send them as JSON."""
    return [dict(r) for r in cursor.fetchall()]


def one(cursor):
    r = cursor.fetchone()
    return dict(r) if r else None
