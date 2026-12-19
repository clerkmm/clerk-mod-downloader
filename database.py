import os
import threading
import time
import sqlite3
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL")

_pool = None
_pool_lock = threading.Lock()

# Short in-memory cache (seconds). Neon is a long round-trip away, so serving
# repeated reads from memory keeps pages fast. Writes made by the admin bot
# (same process) clear the cache immediately.
_CACHE_TTL = float(os.environ.get("WEB_CACHE_TTL", "30"))
_cache = {}
_cache_lock = threading.Lock()


def invalidate_cache():
    with _cache_lock:
        _cache.clear()


def _cached(key, loader):
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    value = loader()
    with _cache_lock:
        _cache[key] = (time.time() + _CACHE_TTL, value)
    return value


def _get_pool():
    """Lazily create a pooled set of Postgres connections.

    Neon connections take ~1.6s to establish from the VPS because of the
    TLS handshake and RTT. Opening one per request made every page and bot
    action slow, so reuse a small pool instead.
    """
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                from psycopg2.pool import ThreadedConnectionPool
                _pool = ThreadedConnectionPool(1, 12, dsn=DATABASE_URL)
    return _pool


def get_conn():
    if DATABASE_URL:
        return _get_pool().getconn()
    conn = sqlite3.connect("apps.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _put_conn(conn, close=False):
    if DATABASE_URL:
        try:
            _get_pool().putconn(conn, close=close)
        except Exception:
            pass
    else:
        try:
            conn.close()
        except Exception:
            pass


def init_db():
    conn = get_conn()
    try:
        cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS apps (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    category TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    size TEXT NOT NULL,
                    description TEXT NOT NULL,
                    icon_url TEXT,
                    file_type TEXT NOT NULL,
                    file_source TEXT NOT NULL,
                    downloads INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            """)
        else:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS apps (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    category TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    size TEXT NOT NULL,
                    description TEXT NOT NULL,
                    icon_url TEXT,
                    file_type TEXT NOT NULL,
                    file_source TEXT NOT NULL,
                    downloads INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            """)
        conn.commit()
        cur.close()
    finally:
        _put_conn(conn, close=bool(DATABASE_URL and getattr(conn, "closed", 0)))


def query_db(query, args=(), one=False, commit=False):
    if DATABASE_URL:
        import psycopg2
        from psycopg2.extras import RealDictCursor

        query = query.replace("?", "%s")
        for attempt in (1, 2):
            conn = get_conn()
            try:
                cur = conn.cursor(cursor_factory=RealDictCursor)
                cur.execute(query, args)
                if commit:
                    conn.commit()
                    rv = None
                else:
                    rv = cur.fetchall()
                cur.close()
                _put_conn(conn)
                if commit:
                    return None
                return (rv[0] if rv else None) if one else rv
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                # Stale/closed connection (e.g. Neon idle timeout): drop it
                # and retry once with a fresh one.
                try:
                    conn.rollback()
                except Exception:
                    pass
                _put_conn(conn, close=True)
                if attempt == 2:
                    raise
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
                _put_conn(conn)
                raise

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(query, args)
        if commit:
            conn.commit()
            return None
        rv = cur.fetchall()
        cur.close()
        return (rv[0] if rv else None) if one else rv
    finally:
        conn.close()


def add_app(name, version, category, platform, size, description, icon_url, file_type, file_source):
    now = datetime.utcnow().strftime("%Y-%m-%d")
    query_db(
        """INSERT INTO apps (name, version, category, platform, size, description, icon_url, file_type, file_source, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, version, category, platform, size, description, icon_url, file_type, file_source, now),
        commit=True
    )
    invalidate_cache()


def get_all_apps(search=None, category=None):
    def load():
        if search:
            like = f"%{search}%"
            return query_db("SELECT * FROM apps WHERE name LIKE ? OR description LIKE ? ORDER BY id DESC", (like, like))
        if category and category != "All":
            return query_db("SELECT * FROM apps WHERE category = ? ORDER BY id DESC", (category,))
        return query_db("SELECT * FROM apps ORDER BY id DESC")
    return _cached(("apps", search, category), load)


def get_app(app_id):
    return _cached(("app", app_id), lambda: query_db("SELECT * FROM apps WHERE id = ?", (app_id,), one=True))


def increment_download(app_id):
    query_db("UPDATE apps SET downloads = downloads + 1 WHERE id = ?", (app_id,), commit=True)


def update_app_field(app_id, field, value):
    allowed = {"name", "version", "category", "platform", "size", "description", "icon_url", "file_source"}
    if field in allowed:
        query_db(f"UPDATE apps SET {field} = ? WHERE id = ?", (value, app_id), commit=True)
        invalidate_cache()


def delete_app(app_id):
    query_db("DELETE FROM apps WHERE id = ?", (app_id,), commit=True)
    invalidate_cache()


def get_stats():
    def load():
        total_apps = query_db("SELECT COUNT(*) as cnt FROM apps", one=True)["cnt"]
        total_dl = query_db("SELECT COALESCE(SUM(downloads), 0) as total FROM apps", one=True)["total"]
        return total_apps, total_dl
    return _cached(("stats",), load)
