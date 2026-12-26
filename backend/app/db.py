"""Small data layer. SQL is kept portable (TEXT ids, no SQLite-only types)
so a PostgreSQL driver can replace this module later."""
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0,
  disabled INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, name TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS images (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, filename TEXT NOT NULL,
  width INTEGER NOT NULL, height INTEGER NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, type TEXT NOT NULL, status TEXT NOT NULL,
  stage TEXT NOT NULL DEFAULT '', params TEXT NOT NULL, result TEXT NOT NULL DEFAULT '{}',
  error TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, finished_at REAL);
CREATE TABLE IF NOT EXISTS designs (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, job_id TEXT NOT NULL, source_id TEXT NOT NULL,
  result_id TEXT NOT NULL, project_id TEXT, settings TEXT NOT NULL, saved INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS logs (
  id TEXT PRIMARY KEY, level TEXT NOT NULL, message TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

_lock = threading.RLock()
_conn = None


def init() -> None:
    global _conn
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        if _conn:
            _conn.close()
        _conn = sqlite3.connect(config.DATA_DIR / "app.db", check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.executescript(SCHEMA)


@contextmanager
def tx():
    with _lock:
        try:
            yield _conn
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise


def run(sql, args=()):
    with tx() as c:
        return c.execute(sql, args).rowcount


def all_(sql, args=()):
    with tx() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def one(sql, args=()):
    rows = all_(sql, args)
    return rows[0] if rows else None


def insert(table: str, **values) -> str:
    values.setdefault("id", uuid.uuid4().hex)
    values.setdefault("created_at", time.time())
    cols = ",".join(values)
    marks = ",".join("?" for _ in values)
    run(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(values.values()))
    return values["id"]


def log(level: str, message: str) -> None:
    insert("logs", level=level, message=str(message)[:2000])


def get_setting(key: str, default=None):
    row = one("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(row["value"]) if row else default


def set_setting(key: str, value) -> None:
    run(
        "INSERT INTO settings (key,value) VALUES (?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )
