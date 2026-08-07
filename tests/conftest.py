"""Shared fixtures. No test in this suite hits a real external service
(Groq, Google Calendar) or the real dev database - everything external is
monkeypatched or given a fresh temp SQLite file, so the suite is fast,
deterministic, and safe to run without any API keys configured.
"""
import pytest

from app.db.connection import init_db


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point the DB layer at a fresh temp file for this test only.

    app/db/connection.py resolves DB_PATH at import time, so later calls
    to get_connection() still read the module-level DB_PATH global each
    time - patching that attribute after import is enough, no need to
    reload the module.
    """
    db_file = tmp_path / "test.db"
    monkeypatch.setattr("app.db.connection.DB_PATH", db_file)
    init_db()
    return db_file
