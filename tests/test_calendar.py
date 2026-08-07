"""app/tools/calendar.py - the Google Calendar tool. Never hits the real
API: _get_service is monkeypatched to return a MagicMock double, so these
tests run offline and don't touch (or need credentials for) a real
calendar. Focused on the parts with real logic: overlap detection, the
nearest-free-slot search and its bound, and that a real Result is
returned rather than an exception ever escaping - the same "never claim
success that didn't happen" property the rest of the app depends on.
"""
import datetime as dt
from unittest.mock import MagicMock

import pytest

from app.config import settings
from app.core.result import Err, Ok
from app.tools import calendar

CAL_ID = "test-calendar@example.com"
DATE = "2025-06-10"  # a Tuesday, arbitrary


@pytest.fixture(autouse=True)
def calendar_id():
    original = settings.google_calendar_id
    settings.google_calendar_id = CAL_ID
    yield
    settings.google_calendar_id = original


def iso(time_str: str) -> str:
    return dt.datetime.fromisoformat(f"{DATE}T{time_str}:00").replace(tzinfo=calendar.TIMEZONE).isoformat()


def fake_service(busy_periods):
    service = MagicMock()
    service.freebusy.return_value.query.return_value.execute.return_value = {
        "calendars": {CAL_ID: {"busy": busy_periods}}
    }
    return service


class TestOverlaps:
    def test_overlapping_periods_overlap(self):
        start = dt.datetime.fromisoformat(f"{DATE}T14:00:00")
        end = dt.datetime.fromisoformat(f"{DATE}T14:30:00")
        busy = [{"start": f"{DATE}T14:15:00", "end": f"{DATE}T14:45:00"}]
        assert calendar._overlaps(start, end, busy) is True

    def test_non_overlapping_periods_do_not_overlap(self):
        start = dt.datetime.fromisoformat(f"{DATE}T14:00:00")
        end = dt.datetime.fromisoformat(f"{DATE}T14:30:00")
        busy = [{"start": f"{DATE}T09:00:00", "end": f"{DATE}T09:30:00"}]
        assert calendar._overlaps(start, end, busy) is False

    def test_back_to_back_meetings_do_not_overlap(self):
        """A meeting ending exactly when another starts shouldn't be flagged
        as a conflict - a real edge case in the strict < / > comparison."""
        start = dt.datetime.fromisoformat(f"{DATE}T14:30:00")
        end = dt.datetime.fromisoformat(f"{DATE}T15:00:00")
        busy = [{"start": f"{DATE}T14:00:00", "end": f"{DATE}T14:30:00"}]
        assert calendar._overlaps(start, end, busy) is False


class TestCheckConflict:
    def test_no_conflict_when_slot_is_free(self, monkeypatch):
        monkeypatch.setattr(calendar, "_get_service", lambda: fake_service([]))
        result = calendar.check_conflict(DATE, "14:00", 30)
        assert isinstance(result, Ok)
        assert result.value["conflict"] is False

    def test_conflict_offers_nearest_free_slot(self, monkeypatch):
        # 14:00-14:30 is taken; 14:30-15:00 is free - the search should land there.
        busy = [{"start": iso("14:00"), "end": iso("14:30")}]
        monkeypatch.setattr(calendar, "_get_service", lambda: fake_service(busy))
        result = calendar.check_conflict(DATE, "14:00", 30)
        assert isinstance(result, Ok)
        assert result.value["conflict"] is True
        assert result.value["start"].strftime("%H:%M") == "14:30"

    def test_fully_booked_day_returns_no_slot_found(self, monkeypatch):
        # One giant busy block covering the entire day - every candidate in
        # the search window overlaps it, so the search should exhaust its
        # bound (SLOT_SEARCH_MAX_STEPS) rather than loop forever or crash.
        busy = [{"start": iso("00:00"), "end": iso("23:59")}]
        monkeypatch.setattr(calendar, "_get_service", lambda: fake_service(busy))
        result = calendar.check_conflict(DATE, "09:00", 30)
        assert isinstance(result, Ok)
        assert result.value["conflict"] is True
        assert result.value["start"] is None
        assert result.value["end"] is None

    def test_api_failure_returns_err_not_exception(self, monkeypatch):
        def broken_service():
            service = MagicMock()
            service.freebusy.return_value.query.return_value.execute.side_effect = Exception("API down")
            return service

        monkeypatch.setattr(calendar, "_get_service", broken_service)
        result = calendar.check_conflict(DATE, "14:00", 30)
        assert isinstance(result, Err)


class TestCreateEvent:
    def test_success_returns_ok_with_link(self, monkeypatch):
        service = MagicMock()
        service.events.return_value.insert.return_value.execute.return_value = {
            "htmlLink": "https://calendar.google.com/event?abc"
        }
        monkeypatch.setattr(calendar, "_get_service", lambda: service)
        result = calendar.create_event("Standup", DATE, "09:00", 30)
        assert isinstance(result, Ok)
        assert result.value == "https://calendar.google.com/event?abc"

    def test_failure_returns_err_not_exception(self, monkeypatch):
        service = MagicMock()
        service.events.return_value.insert.return_value.execute.side_effect = Exception("insert failed")
        monkeypatch.setattr(calendar, "_get_service", lambda: service)
        result = calendar.create_event("Standup", DATE, "09:00", 30)
        assert isinstance(result, Err)
