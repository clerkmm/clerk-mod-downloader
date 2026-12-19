import os
import sqlite3
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL")

def get_conn():
    if DATABASE_URL:
        import psycopg2
        from psycopg2.extras import RealDictCursor
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    conn = sqlite3.connect("apps.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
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
    conn.close()

def query_db(query, args=(), one=False, commit=False):
    if DATABASE_URL:
        query = query.replace("?", "%s")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(query, args)
    rv = None
    if commit:
        conn.commit()
    else:
        rv = cur.fetchall()
    cur.close()
    conn.close()
    if commit:
        return None
    return (rv[0] if rv else None) if one else rv

def add_app(name, version, category, platform, size, description, icon_url, file_type, file_source):
    now = datetime.utcnow().strftime("%Y-%m-%d")
    query_db(
        """INSERT INTO apps (name, version, category, platform, size, description, icon_url, file_type, file_source, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, version, category, platform, size, description, icon_url, file_type, file_source, now),
        commit=True
    )

def get_all_apps(search=None, category=None):
    if search:
        like = f"%{search}%"
        return query_db("SELECT * FROM apps WHERE name LIKE ? OR description LIKE ? ORDER BY id DESC", (like, like))
    if category and category != "All":
        return query_db("SELECT * FROM apps WHERE category = ? ORDER BY id DESC", (category,))
    return query_db("SELECT * FROM apps ORDER BY id DESC")

def get_app(app_id):
    return query_db("SELECT * FROM apps WHERE id = ?", (app_id,), one=True)

def increment_download(app_id):
    query_db("UPDATE apps SET downloads = downloads + 1 WHERE id = ?", (app_id,), commit=True)

def update_app_field(app_id, field, value):
    allowed = {"name", "version", "category", "platform", "size", "description", "icon_url", "file_source"}
    if field in allowed:
        query_db(f"UPDATE apps SET {field} = ? WHERE id = ?", (value, app_id), commit=True)

def delete_app(app_id):
    query_db("DELETE FROM apps WHERE id = ?", (app_id,), commit=True)

def get_stats():
    total_apps = query_db("SELECT COUNT(*) as cnt FROM apps", one=True)["cnt"]
    total_dl = query_db("SELECT COALESCE(SUM(downloads), 0) as total FROM apps", one=True)["total"]
    return total_apps, total_dl
