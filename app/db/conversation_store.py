"""Conversation history repository: append + replay, keyed by user_id.
Full-history replay of the last N messages, not fact-extraction - the
simplest thing that satisfies cross-session memory per the PRD.
"""
from app.db.connection import get_connection


def append_message(user_id: str, role: str, content: str) -> None:
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO messages (user_id, role, content) VALUES (?, ?, ?)",
            (user_id, role, content),
        )
        conn.commit()
    finally:
        conn.close()


def get_recent_messages(user_id: str, limit: int) -> list[dict[str, str]]:
    """Last `limit` messages for this user, oldest first - ready to drop
    straight into the LLM's messages list or replay into the UI on load.
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT role, content FROM (
                SELECT role, content, id FROM messages
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
            )
            ORDER BY id ASC
            """,
            (user_id, limit),
        ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in rows]
    finally:
        conn.close()
