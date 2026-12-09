"""
A tiny Turso client that looks like Python's sqlite3.

WHY THIS EXISTS
---------------
On Vercel there is no permanent disk: a SQLite file written during one
request may be gone by the next. Turso hosts SQLite databases in the cloud
and lets you run SQL over HTTPS, so we keep the same SQL, the same schema
and the same rules, and only change *where* the database lives.

The rest of BEEN calls  db.execute(sql, params)  and reads rows with
row["column"], exactly like sqlite3. This class provides those same methods,
but each call becomes an HTTPS request to Turso's  /v2/pipeline  endpoint.

HOW TRANSACTIONS WORK OVER HTTP
-------------------------------
Every reply from Turso includes a "baton": a ticket that says "keep using
the same database connection". We send the latest baton with every request,
so BEGIN IMMEDIATE ... COMMIT across several HTTP requests all happen on
one connection, and our  with transaction(db):  blocks keep working.

Only the Python standard library is used (urllib, json), so there's nothing
extra to install.
"""
import json
import sqlite3
import urllib.error
import urllib.request

# Errors are raised as sqlite3's own exception classes, so code that does
# `except sqlite3.IntegrityError` works the same with either database.
IntegrityError = sqlite3.IntegrityError
OperationalError = sqlite3.OperationalError


class Row:
    """Behaves like sqlite3.Row: row["email"], row[0], dict(row)."""

    __slots__ = ("_cols", "_vals")

    def __init__(self, cols, vals):
        self._cols = cols
        self._vals = vals

    def keys(self):
        return list(self._cols)

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._vals[key]
        try:
            return self._vals[self._cols.index(key)]
        except ValueError:
            raise IndexError(f"No column named {key}") from None

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)


class Cursor:
    def __init__(self, cols=(), rows=(), rowcount=-1, lastrowid=None):
        self._rows = list(rows)
        self.rowcount = rowcount
        self.lastrowid = lastrowid
        self.description = [(c, None, None, None, None, None, None) for c in cols] or None

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows

    def __iter__(self):
        while self._rows:
            yield self._rows.pop(0)


# ------------------------------------------------------------------ value encoding
def _encode(value):
    """Python value -> Turso's typed JSON value. Integers travel as strings so
    large numbers keep full precision."""
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, str):
        return {"type": "text", "value": value}
    raise TypeError(f"Unsupported value type for Turso: {type(value).__name__}")


def _decode(v):
    t = v.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(v["value"])
    if t == "float":
        return float(v["value"])
    if t == "text":
        return v["value"]
    if t == "blob":
        import base64
        data = v.get("base64", "")
        return base64.b64decode(data + "=" * (-len(data) % 4))
    raise OperationalError(f"Unknown value type from Turso: {t}")


def _raise_for(error):
    message = error.get("message", "Database error")
    code = error.get("code") or ""
    if "CONSTRAINT" in code.upper() or "constraint failed" in message.lower():
        raise IntegrityError(message)
    raise OperationalError(message)


def split_sql(script):
    """Split a .sql file into statements, ignoring ';' inside quotes and -- comments."""
    statements, current, i, quote = [], [], 0, None
    while i < len(script):
        ch = script[i]
        if quote:
            current.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            current.append(ch)
        elif ch == "-" and script[i:i + 2] == "--":
            while i < len(script) and script[i] != "\n":
                i += 1
            continue
        elif ch == ";":
            stmt = "".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
        else:
            current.append(ch)
        i += 1
    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


# ------------------------------------------------------------------ connection
class TursoConnection:
    def __init__(self, url, auth_token, timeout=15):
        # Turso shows URLs as libsql://name-org.turso.io; over HTTP it's https://
        if url.startswith("libsql://"):
            url = "https://" + url[len("libsql://"):]
        self._url = url.rstrip("/")
        self._token = auth_token
        self._timeout = timeout
        self._baton = None
        self._base_url = None

    def _pipeline(self, requests):
        body = json.dumps({"baton": self._baton, "requests": requests}).encode()
        url = (self._base_url or self._url).rstrip("/") + "/v2/pipeline"
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                data = json.load(resp)
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace")
            raise OperationalError(f"Turso returned HTTP {e.code}: {detail}") from None
        except urllib.error.URLError as e:
            raise OperationalError(f"Can't reach the database: {e.reason}") from None
        self._baton = data.get("baton")                 # keep the same connection next time
        self._base_url = data.get("base_url") or self._base_url
        return data["results"]

    @staticmethod
    def _stmt(sql, params):
        stmt = {"sql": sql, "want_rows": True}
        if isinstance(params, dict):
            stmt["named_args"] = [{"name": f":{k}", "value": _encode(v)} for k, v in params.items()]
        elif params:
            stmt["args"] = [_encode(v) for v in params]
        return stmt

    @staticmethod
    def _cursor(result):
        if result["type"] == "error":
            _raise_for(result["error"])
        r = result["response"]["result"]
        cols = [c.get("name") for c in r.get("cols", [])]
        rows = [Row(cols, [_decode(v) for v in row]) for row in r.get("rows", [])]
        last = r.get("last_insert_rowid")
        return Cursor(cols, rows, r.get("affected_row_count", 0), int(last) if last is not None else None)

    def execute(self, sql, params=()):
        result = self._pipeline([{"type": "execute", "stmt": self._stmt(sql, params)}])[0]
        return self._cursor(result)

    def executemany(self, sql, seq_of_params):
        seq = list(seq_of_params)
        if not seq:
            return Cursor()
        results = self._pipeline([{"type": "execute", "stmt": self._stmt(sql, p)} for p in seq])
        total = 0
        for result in results:
            total += self._cursor(result).rowcount
        return Cursor(rowcount=total)

    def executescript(self, script):
        """Run a whole .sql file in one round trip."""
        statements = split_sql(script)
        results = self._pipeline([{"type": "execute", "stmt": {"sql": s, "want_rows": False}} for s in statements])
        for result in results:
            self._cursor(result)       # raises on the first error
        return Cursor()

    def close(self):
        if self._baton:
            try:
                self._pipeline([{"type": "close"}])
            except Exception:
                pass
        self._baton = None
