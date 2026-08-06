"""Booking flow-state repository: persists which slots are filled and
where the conversation is (collecting/confirming), keyed by user_id, so
a mid-booking page refresh - or an off-script detour - loses nothing.
"""
from app.db.connection import get_connection


def get_flow_state(user_id: str) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT state, title, date, time, duration_minutes FROM flow_state WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def save_flow_state(user_id: str, state: str, slots) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO flow_state (user_id, state, title, date, time, duration_minutes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(user_id) DO UPDATE SET
                state = excluded.state,
                title = excluded.title,
                date = excluded.date,
                time = excluded.time,
                duration_minutes = excluded.duration_minutes,
                updated_at = excluded.updated_at
            """,
            (user_id, state, slots.title, slots.date, slots.time, slots.duration_minutes),
        )
        conn.commit()
    finally:
        conn.close()


def clear_flow_state(user_id: str) -> None:
    conn = get_connection()
    try:
        conn.execute("DELETE FROM flow_state WHERE user_id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()
