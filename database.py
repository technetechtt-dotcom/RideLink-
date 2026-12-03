"""PostgreSQL compatibility layer for the existing parameterized repository queries.
SQLite remains available only for local development and existing smoke tests.
"""
import os
import re
import time
import sqlite3
from pathlib import Path

def connect():
    import psycopg
    from psycopg.rows import dict_row
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=10)

class Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)

class Result:
    def __init__(self, cursor, lastrowid=None):
        self.cursor = cursor
        self.lastrowid = lastrowid
    def fetchone(self):
        row = self.cursor.fetchone()
        return Row(row) if row is not None else None
    def fetchall(self):
        return [Row(row) for row in self.cursor.fetchall()]
    def __iter__(self):
        return iter(self.fetchall())

class Postgres:
    def __init__(self):
        self.conn = connect()
    def __enter__(self):
        return self
    def __exit__(self, typ, value, traceback):
        try:
            if typ is None:
                self.conn.commit()
            else:
                self.conn.rollback()
        finally:
            self.conn.close()
    def commit(self):
        self.conn.commit()
    def execute(self, sql, params=()):
        import psycopg
        if sql.strip().upper() == "BEGIN IMMEDIATE":
            sql = "SELECT pg_advisory_xact_lock(73192301)"
        ignore = sql.startswith("INSERT OR IGNORE INTO")
        if ignore:
            sql = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO", 1) + " ON CONFLICT DO NOTHING"
        sql = sql.replace("max(0,", "greatest(0,").replace("?", "%s")
        needs_id = bool(re.match(r"INSERT INTO (bookings|requests|trips)\(", sql))
        if needs_id:
            sql += " RETURNING id"
        try:
            cur = self.conn.execute(sql, params)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError("Invalid or duplicate record") from exc
        return Result(cur, cur.fetchone()["id"] if needs_id else None)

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
