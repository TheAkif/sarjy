"""SQLite connection + schema setup. Business logic never touches SQL
directly - it goes through the repository modules in this package
(conversation_store.py, later flow_store.py) - so swapping to Postgres
later means rewriting this module, not the rest of the app.
"""
import sqlite3
from pathlib import Path

from app.config import settings

DB_PATH = Path(settings.db_path)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_user_id ON messages (user_id, id)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS flow_state (
                user_id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                title TEXT,
                date TEXT,
                time TEXT,
                duration_minutes INTEGER,
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
