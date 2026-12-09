"""
A pretend Turso server for tests.

It answers POST /<name>/v2/pipeline the way Turso's SQL-over-HTTP API does
(batons, typed values, ok/error results), but stores data in a local SQLite
file. Running the whole test suite through it checks that backend/turso.py
behaves exactly like sqlite3, without needing an internet connection or a
Turso account.

    BEEN_TEST_DB=turso python -m pytest
"""
import base64
import json
import os
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _decode(v):
    t = v["type"]
    if t == "null":
        return None
    if t == "integer":
        return int(v["value"])
    if t == "float":
        return float(v["value"])
    if t == "text":
        return v["value"]
    if t == "blob":
        return base64.b64decode(v["base64"])
    raise ValueError(t)


def _encode(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    if isinstance(v, bytes):
        return {"type": "blob", "base64": base64.b64encode(v).decode().rstrip("=")}
    return {"type": "text", "value": v}


class FakeTurso:
    def __init__(self, folder, token="test-token"):
        self.folder = folder
        self.token = token
        self.streams = {}            # baton -> sqlite3 connection
        self.lock = threading.Lock()
        self.requests = 0
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                server.requests += 1
                if self.headers.get("Authorization") != f"Bearer {server.token}":
                    return self._send(401, {"error": "Unauthorized"})
                name, _, rest = self.path.strip("/").partition("/")
                if rest != "v2/pipeline":
                    return self._send(404, {"error": "Not found"})
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                return self._send(200, server.pipeline(name, body))

            def _send(self, code, payload):
                data = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, name):
        return f"http://127.0.0.1:{self.port}/{name}"

    def pipeline(self, name, body):
        baton = body.get("baton")
        with self.lock:
            conn = self.streams.pop(baton, None) if baton else None
        if conn is None:
            conn = sqlite3.connect(os.path.join(self.folder, f"{name}.db"), isolation_level=None,
                                   check_same_thread=False, timeout=10)
        results = []
        closed = False
        for req in body["requests"]:
            if req["type"] == "close":
                conn.close()
                closed = True
                results.append({"type": "ok", "response": {"type": "close"}})
                continue
            stmt = req["stmt"]
            if "named_args" in stmt:
                params = {a["name"].lstrip(":@$"): _decode(a["value"]) for a in stmt["named_args"]}
            else:
                params = [_decode(v) for v in stmt.get("args", [])]
            try:
                cur = conn.execute(stmt["sql"], params)
                rows = cur.fetchall()
                cols = [d[0] for d in cur.description or []]
                results.append({"type": "ok", "response": {"type": "execute", "result": {
                    "cols": [{"name": c, "decltype": None} for c in cols],
                    "rows": [[_encode(v) for v in r] for r in rows],
                    "affected_row_count": 0 if cols else max(cur.rowcount, 0),
                    "last_insert_rowid": str(cur.lastrowid) if cur.lastrowid else None,
                }}})
            except sqlite3.Error as e:
                code = "SQLITE_CONSTRAINT" if isinstance(e, sqlite3.IntegrityError) else "SQLITE_ERROR"
                results.append({"type": "error", "error": {"message": str(e), "code": code}})
        new_baton = None
        if not closed:
            new_baton = secrets.token_hex(16)        # a fresh baton every time, like the real server
            with self.lock:
                self.streams[new_baton] = conn
        return {"baton": new_baton, "base_url": None, "results": results}

    def stop(self):
        self.httpd.shutdown()
