"""Google Calendar tool: conflict-check (read) and event creation
(write), authenticated server-to-server via a service account - no OAuth
consent flow, so the demo can't break on an interactive login or an
expired token.

Wrapped in the typed Result pattern, same resilience boundary as the LLM
client: a failure here is never allowed to surface as "booked" unless
the API actually confirmed it, and a read failure degrades (tell the
user honestly, offer retry) rather than blocking the flow outright.
"""
import datetime as dt
import json
import logging
from zoneinfo import ZoneInfo

from google.oauth2 import service_account
from googleapiclient.discovery import build

from app.config import settings
from app.core.result import Err, Ok, Result

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",  # create/edit events
    "https://www.googleapis.com/auth/calendar.freebusy",  # conflict-check reads
]
TIMEZONE = ZoneInfo("Asia/Riyadh")
SLOT_SEARCH_STEP_MINUTES = 30
SLOT_SEARCH_MAX_STEPS = 12  # up to 6 hours forward


def _get_credentials():
    # Deployed hosts rarely offer a place to put an actual key file, so
    # the full JSON can be pasted directly into an env var instead - that
    # takes priority if set, with the file path as the local-dev path.
    if settings.google_service_account_json:
        info = json.loads(settings.google_service_account_json)
        return service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    return service_account.Credentials.from_service_account_file(
        settings.google_service_account_file, scopes=SCOPES
    )


def _get_service():
    credentials = _get_credentials()
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def _parse_start(date: str, time: str) -> dt.datetime:
    return dt.datetime.fromisoformat(f"{date}T{time}:00").replace(tzinfo=TIMEZONE)


def _overlaps(start: dt.datetime, end: dt.datetime, busy_periods: list[dict]) -> bool:
    for period in busy_periods:
        busy_start = dt.datetime.fromisoformat(period["start"])
        busy_end = dt.datetime.fromisoformat(period["end"])
        if start < busy_end and end > busy_start:
            return True
    return False


def check_conflict(date: str, time: str, duration_minutes: int) -> Result[dict]:
    """Ok({"conflict": bool, "start": datetime|None, "end": datetime|None}).
    When the requested slot is taken, searches forward in fixed steps for
    the nearest free slot of the same duration on the same day.
    """
    try:
        service = _get_service()
        start = _parse_start(date, time)
        end = start + dt.timedelta(minutes=duration_minutes)

        day_start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + dt.timedelta(days=1)

        response = (
            service.freebusy()
            .query(
                body={
                    "timeMin": day_start.isoformat(),
                    "timeMax": day_end.isoformat(),
                    "items": [{"id": settings.google_calendar_id}],
                }
            )
            .execute()
        )
        busy_periods = response["calendars"][settings.google_calendar_id]["busy"]

        if not _overlaps(start, end, busy_periods):
            return Ok({"conflict": False, "start": start, "end": end})

        candidate = start
        for _ in range(SLOT_SEARCH_MAX_STEPS):
            candidate = candidate + dt.timedelta(minutes=SLOT_SEARCH_STEP_MINUTES)
            candidate_end = candidate + dt.timedelta(minutes=duration_minutes)
            if not _overlaps(candidate, candidate_end, busy_periods):
                return Ok({"conflict": True, "start": candidate, "end": candidate_end})

        return Ok({"conflict": True, "start": None, "end": None})
    except Exception as exc:
        logger.error("Calendar conflict check failed: %s", exc)
        return Err(str(exc))


def create_event(title: str, date: str, time: str, duration_minutes: int) -> Result[str]:
    """Ok(event_html_link) only if the API actually confirmed creation -
    never inferred or assumed."""
    try:
        service = _get_service()
        start = _parse_start(date, time)
        end = start + dt.timedelta(minutes=duration_minutes)

        event = {
            "summary": title,
            "start": {"dateTime": start.isoformat(), "timeZone": "Asia/Riyadh"},
            "end": {"dateTime": end.isoformat(), "timeZone": "Asia/Riyadh"},
        }
        created = (
            service.events().insert(calendarId=settings.google_calendar_id, body=event).execute()
        )
        return Ok(created.get("htmlLink", ""))
    except Exception as exc:
        logger.error("Calendar event creation failed: %s", exc)
        return Err(str(exc))
