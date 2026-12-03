"""PostgreSQL compatibility layer for the existing parameterized repository queries.
SQLite remains available only for local development and existing smoke tests.
"""
import os
import re
import time
import sqlite3
import threading
from pathlib import Path

_pool = []
_pool_lock = threading.Lock()
_NO_RETURNING = {"sessions", "schema_versions", "rate_limits", "mfa_replay"}

def connect():
    import psycopg
    from psycopg.rows import dict_row
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=10)

def pool_size():
    with _pool_lock:
        return len(_pool)

def checkout():
    with _pool_lock:
        while _pool:
            conn = _pool.pop()
            try:
                if conn.closed:
                    continue
                conn.execute("SELECT 1")
                conn.rollback()
                return conn
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
    return connect()

def release(conn, reuse):
    if not reuse:
        try:
            conn.close()
        except Exception:
            pass
        return
    limit = max(1, min(int(os.getenv("PG_POOL_SIZE", "8")), 32))
    with _pool_lock:
        if len(_pool) < limit:
            _pool.append(conn)
            return
    try:
        conn.close()
    except Exception:
        pass

class Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)

class Result:
    def __init__(self, cursor, lastrowid=None):
        self.cursor = cursor
        self.lastrowid = lastrowid
        self.rowcount = cursor.rowcount
    def fetchone(self):
        row = self.cursor.fetchone()
        return Row(row) if row is not None else None
    def fetchall(self):
        return [Row(row) for row in self.cursor.fetchall()]
    def __iter__(self):
        return iter(self.fetchall())

class Postgres:
    def __init__(self):
        self.conn = checkout()
        self._reuse = True
    def __enter__(self):
        return self
    def __exit__(self, typ, value, traceback):
        try:
            if typ is None:
                self.conn.commit()
            else:
                self.conn.rollback()
                self._reuse = False
        except Exception:
            self._reuse = False
            try:
                self.conn.close()
            except Exception:
                pass
            return False
        release(self.conn, self._reuse)
    def commit(self):
        self.conn.commit()
    def execute(self, sql, params=()):
        import psycopg
        if sql.strip().upper() == "BEGIN IMMEDIATE":
            sql = "SELECT 1"
        ignore = sql.startswith("INSERT OR IGNORE INTO")
        if ignore:
            sql = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO", 1) + " ON CONFLICT DO NOTHING"
        sql = sql.replace("max(0,", "greatest(0,").replace("?", "%s")
        match = re.match(r"INSERT INTO ([a-z_]+)\(", sql, re.I)
        needs_id = bool(match and match.group(1) not in _NO_RETURNING and "RETURNING" not in sql.upper() and not ignore)
        if needs_id:
            sql += " RETURNING id"
        try:
            cur = self.conn.execute(sql, params)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError("Invalid or duplicate record") from exc
        last = None
        if needs_id:
            row = cur.fetchone()
            last = row["id"] if row else None
        return Result(cur, last)

def postgres():
    return Postgres()

def migrate(c):
    c.execute("SELECT pg_advisory_xact_lock(73192301)")
    c.execute("CREATE TABLE IF NOT EXISTS schema_versions(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
    for path in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
        version = int(path.name.split("_")[0])
        if c.execute("SELECT version FROM schema_versions WHERE version=?", (version,)).fetchone():
            continue
        for statement in path.read_text().split(";"):
            if statement.strip():
                c.execute(statement)
        c.execute("INSERT INTO schema_versions VALUES(?,CURRENT_TIMESTAMP::text)", (version,))

def pg_rate_limit(key, count, window):
    bucket = int(time.time()) // window * window
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO rate_limits(bucket,window_start,hits) VALUES(%s,%s,1) "
            "ON CONFLICT(bucket,window_start) DO UPDATE SET hits=rate_limits.hits+1 RETURNING hits",
            (key, bucket)).fetchone()
        if bucket % 3600 == 0:
            conn.execute("DELETE FROM rate_limits WHERE window_start < %s", (bucket - 86400,))
        return row["hits"] <= count
